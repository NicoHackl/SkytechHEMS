"""Geräteklasse Wallbox: Watt-Ladeziel mit Ladeplan, Profil und Zeitschutz.

Baut auf dem Watt-Ladeziel (`ChargingDevice`) auf. Das HEMS gibt nur Watt vor;
Strom und Phasen wählt der Empfänger (Watt-Ladeprotokoll 1). Neu gegenüber dem
regelbaren Verbraucher:

- Ladeplan „Überschuss“ oder „Schnell“. „Schnell“ reserviert das wirksame
  Maximum vor allen anderen Verbrauchern; Fehlendes liefert das Netz oder – nur
  mit beiden Schaltern – ein Speicher.
- Profil „Ladepunkt“ oder „Fahrzeug“. Beim Fahrzeugprofil stammen Ladeplan und
  Priorität vom EVMS (`sensor.evms_schnittstelle`).
- Mindestlaufzeit und Mindestauszeit am Ladepunkt.
- Kein Zwang: „Schnell“ ersetzt ihn.

Verbindlich: Vertrag HEMS–EVMS 0.13 und Watt-Ladeprotokoll 1, Abschnitt
„Zusatzfelder der geplanten Wallbox-Klasse“.
"""

import logging
import math
from typing import Dict, List, Optional

from .charging import ChargingDevice
from .devices import EPS_W
from .ops import WriteOp
from .state import (SOURCE_ADDON, SOURCE_HA, SOURCE_HEMS, SOURCE_INTERNAL, STATE_VALID,
                    StateProxy, parse_ts)

log = logging.getLogger(__name__)

PLAN_UEBERSCHUSS = "ueberschuss"
PLAN_SCHNELL = "schnell"
PROFIL_LADEPUNKT = "ladepunkt"
PROFIL_FAHRZEUG = "fahrzeug"

# Optionen der HA-Helfer (Anzeigetexte) und ihre Werte in der Schnittstelle.
PLAN_OPTIONS = {"Überschuss": PLAN_UEBERSCHUSS, "Schnell": PLAN_SCHNELL}
PROFIL_OPTIONS = {"Ladepunkt": PROFIL_LADEPUNKT, "Fahrzeug": PROFIL_FAHRZEUG}
ZUGANG_OPTIONS = {"Nur bekannte Fahrzeuge": "nur_bekannte", "Frei": "frei"}
ZUORDNUNG_ARTEN = ("fahrzeug", "gast", "keine")

# Herkunft eines wirksamen Werts in `ladeziele.<prefix>.quelle`.
_QUELLE = {SOURCE_HA: "helfer", SOURCE_HEMS: "hems", SOURCE_ADDON: "addon",
           SOURCE_INTERNAL: "intern"}
QUELLE_EVMS = "evms"


class WallboxDevice(ChargingDevice):
    """Ladepunkt der Klasse `wallbox`."""

    def __init__(self, *, min_runtime_s: float = 0.0, min_offtime_s: float = 0.0, **kwargs):
        kwargs.setdefault("entity_actual_w", "")
        super().__init__(output_unit="watt", allowed_phases=[1], **kwargs)
        self._addon_min_runtime_s = float(min_runtime_s)
        self._addon_min_offtime_s = float(min_offtime_s)
        self.mindestlaufzeit_s = self._addon_min_runtime_s
        self.mindestauszeit_s = self._addon_min_offtime_s

        # Wirksame Werte dieses Zyklus und ihre Herkunft.
        self.profil = PROFIL_LADEPUNKT
        self.profil_gewaehlt = PROFIL_LADEPUNKT
        self.zugang: Optional[str] = None
        self.ladeplan = PLAN_UEBERSCHUSS
        self.ladepunkt_freigabe: Optional[bool] = None
        self.schnell_aus_speicher_decken = False
        self._quelle: Dict[str, str] = {}

        # Werte vom EVMS (nur Anbindung evms).
        # Zählerstand der Ladeenergie (Watt-Ladeprotokoll, optional) mit der
        # Prozesskennung der Gegenstelle; nur Datenhaltung, keine Regelgröße.
        self.energie_wh: Optional[float] = None
        self.feedback_instance: Optional[str] = None
        self.zuordnung_art: Optional[str] = None
        self.fahrzeugplatz: Optional[str] = None
        self.fahrzeug_name: Optional[str] = None

        # Zeitschutz. `None` heißt: kein bekannter Übergang. Nach einem Neustart
        # wird er einmal aus `last_changed` des Anforderungshelfers übernommen –
        # wie beim Binärgerät aus dem Schalter (siehe _restore_timers).
        self._on_since_ts: Optional[float] = None
        self._off_since_ts: Optional[float] = None
        self._timers_restored = False
        self._min_runtime_active = False
        self._start_blocked = False

        # Planwechsel: der Zyklus nach einem Wechsel springt ohne Rampe.
        self._last_plan: Optional[str] = None
        self._plan_jump = False

    # ------------------------------------------------------------------
    # Lesen
    # ------------------------------------------------------------------

    def resolve_force(self, st: StateProxy) -> None:
        """Die Wallbox-Klasse hat keinen Zwang; „Schnell“ ersetzt ihn."""
        self._force_was_active = False

    def _select(self, st: StateProxy, suffix: str, role: str,
                options: Dict[str, str], fallback: str):
        entity = f"input_select.ems_{self._entity_prefix}_{suffix}"
        resolved = self._note(entity, role, st.resolve_select(
            entity, tuple(options), fallback=fallback))
        return options[str(resolved.value)], _QUELLE.get(resolved.source, "intern")

    def _diag_quelle(self, entity: str) -> str:
        return _QUELLE.get((self._entity_diagnostics.get(entity) or {}).get("source"), "intern")

    def update_from_ha(self, st: StateProxy, now_ts: float, global_puffer_w: float) -> None:
        super().update_from_ha(st, now_ts, global_puffer_w)
        pfx = self._entity_prefix
        self._read_energy_counter(st)
        quelle: Dict[str, str] = {}

        self.profil_gewaehlt, quelle["profil"] = self._select(
            st, "profil", "profil", PROFIL_OPTIONS, "Ladepunkt")
        if self.charging_backend == "evms":
            self.zugang, quelle["zugang"] = self._select(
                st, "zugang", "zugang", ZUGANG_OPTIONS, "Nur bekannte Fahrzeuge")
        else:
            self.zugang = None
        ladeplan, quelle["ladeplan"] = self._select(
            st, "ladeplan", "ladeplan", PLAN_OPTIONS, "Überschuss")
        quelle["prioritat"] = self._diag_quelle(f"input_number.ems_{pfx}_prioritat")
        quelle["minimum_w"] = self._diag_quelle(f"input_number.ems_{pfx}_min_technisch_w")
        quelle["maximum_w"] = self._diag_quelle(f"input_number.ems_{pfx}_max_technisch_w")

        self.ladepunkt_freigabe = self._flag(
            st, f"input_boolean.ems_{pfx}_freigabe", "freigabe")
        self.mindestlaufzeit_s = self._num(
            st, f"input_number.ems_{pfx}_mindestlaufzeit_s", "min_runtime_s",
            addon=self._addon_min_runtime_s, internal=0.0, minimum=0.0)
        self.mindestauszeit_s = self._num(
            st, f"input_number.ems_{pfx}_mindestauszeit_s", "min_offtime_s",
            addon=self._addon_min_offtime_s, internal=0.0, minimum=0.0)
        self.schnell_aus_speicher_decken = self._flag(
            st, f"input_boolean.ems_{pfx}_schnell_aus_speicher_decken",
            "schnell_aus_speicher_decken")

        # Profil: „Fahrzeug“ wirkt nur über das EVMS und nur mit zugeordnetem Fahrzeug.
        self._read_vehicle(st)
        self.profil = PROFIL_LADEPUNKT
        if (self.charging_backend == "evms" and self.profil_gewaehlt == PROFIL_FAHRZEUG
                and self.zuordnung_art != "gast" and self.zuordnung_art != "keine"):
            self.profil = PROFIL_FAHRZEUG
            ladeplan, prioritat = self._vehicle_values(st)
            if ladeplan is None or prioritat is None or self.zuordnung_art != "fahrzeug":
                self.mark_inactive("fahrzeugprofil_ungueltig")
                ladeplan = PLAN_UEBERSCHUSS
            else:
                self.priority = prioritat
            quelle["ladeplan"] = quelle["prioritat"] = QUELLE_EVMS
        self.ladeplan = ladeplan
        self._quelle = quelle

        # Speicherdeckung: je Plan ein eigener Schalter (D-060 bzw. „Schnell“).
        if self.ladeplan == PLAN_SCHNELL:
            self.aus_speicher_decken = self.schnell_aus_speicher_decken

        self._plan_jump = self._last_plan is not None and self._last_plan != self.ladeplan
        if self._plan_jump:
            log.info("EMS [%s] Planwechsel %s → %s", self.id, self._last_plan, self.ladeplan)
        self._last_plan = self.ladeplan

        running = self._anforderung_current_w >= EPS_W
        self._restore_timers(st, running)
        # Ein Planwechsel springt auch über eine laufende Mindestlaufzeit hinweg.
        self._min_runtime_active = (
            running and not self._plan_jump and self._on_since_ts is not None
            and now_ts - self._on_since_ts < self.mindestlaufzeit_s)
        self._start_blocked = (
            not running and self.ladeplan == PLAN_UEBERSCHUSS
            and self._off_since_ts is not None
            and now_ts - self._off_since_ts < self.mindestauszeit_s)

    def _read_energy_counter(self, st: StateProxy) -> None:
        """Gemessener Zählerstand `<prefix>_energie_wh`; fehlt er, gibt es keine Energie."""
        attrs = st.getattr(self.interface_entity) or {}
        instance = attrs.get("instanz_id")
        counter = st.resolve_attribute_number(
            self.interface_entity, f"{self._entity_prefix}_energie_wh", minimum=0)
        valid = (counter.state == STATE_VALID and isinstance(instance, str) and instance
                 and st.availability(self.interface_entity) == STATE_VALID)
        self.energie_wh = float(counter.value) if valid else None
        self.feedback_instance = instance if valid else None

    def _restore_timers(self, st: StateProxy, running: bool) -> None:
        """Startpunkt des Zeitschutzes nach einem Neustart aus Home Assistant.

        Wie beim Binärgerät zählt `last_changed` des Helfers. Bei 0 W ist das
        genau der Stopp. Bei laufender Ladung kann es ein späterer Rampenschritt
        sein; der Schutz dauert dann höchstens länger, nie kürzer.
        """
        if self._timers_restored:
            return
        self._timers_restored = True
        changed_ts = parse_ts(st.get(self.entity_anforderung_w + ".last_changed"))
        if changed_ts <= 0:
            return
        if running:
            self._on_since_ts = changed_ts
        else:
            self._off_since_ts = changed_ts

    def _read_vehicle(self, st: StateProxy) -> None:
        self.zuordnung_art = self.fahrzeugplatz = self.fahrzeug_name = None
        if self.charging_backend != "evms":
            return
        attrs = st.getattr(self.interface_entity) or {}
        p = self._entity_prefix
        art = attrs.get(f"{p}_zuordnung_art")
        self.zuordnung_art = art if art in ZUORDNUNG_ARTEN else None
        platz = attrs.get(f"{p}_fahrzeugplatz")
        name = attrs.get(f"{p}_fahrzeug_name")
        self.fahrzeugplatz = platz if isinstance(platz, str) and platz else None
        self.fahrzeug_name = name if isinstance(name, str) and name else None

    def _vehicle_values(self, st: StateProxy):
        """Ladeplan und Priorität des Fahrzeugplatzes; None heißt ungültig."""
        p = self._entity_prefix
        attrs = st.getattr(self.interface_entity) or {}
        plan = attrs.get(f"{p}_fahrzeug_ladeplan")
        prio = st.resolve_attribute_number(self.interface_entity, f"{p}_fahrzeug_prioritat")
        plan = plan if plan in (PLAN_UEBERSCHUSS, PLAN_SCHNELL) else None
        prioritat = (int(prio.value) if prio.state == STATE_VALID
                     and float(prio.value).is_integer() else None)
        return plan, prioritat

    # ------------------------------------------------------------------
    # Zuteilung
    # ------------------------------------------------------------------

    @property
    def fast_plan_active(self) -> bool:
        return self.ladeplan == PLAN_SCHNELL and self.eligible and self.runtime_active

    def reserve_fast(self, remaining_w: float) -> float:
        """„Schnell“: Soll = wirksames Maximum, vor allen anderen Verbrauchern.

        Reserviert wird der Sollwert, nicht die Istleistung. Der Rest darf negativ
        werden; der Controller klemmt ihn für die übrigen Geräte auf 0.
        """
        target = self.max_technisch_w if self.max_technisch_w >= self.min_technisch_w else 0.0
        self._alloc_w = max(target, 0.0)
        return remaining_w - self._alloc_w

    def consume_from_pool(self, remaining_w: float, reserve_w: float) -> float:
        if self.ladeplan == PLAN_SCHNELL:
            return remaining_w  # bereits vor Schritt 6 reserviert
        if self._start_blocked:
            return remaining_w
        return super().consume_from_pool(remaining_w, reserve_w)

    def _hold_minimum(self, remaining_w: float) -> float:
        """Während der Mindestlaufzeit wird höchstens bis zum technischen Minimum abgeregelt."""
        if (self._min_runtime_active and self.eligible and self.min_technisch_w > 0
                and self._alloc_w < self.min_technisch_w):
            need = self.min_technisch_w - self._alloc_w
            self._alloc_w = self.min_technisch_w
            return max(remaining_w - need, 0.0)
        return remaining_w

    def allocate_minimum(self, remaining_w: float) -> float:
        if self.ladeplan == PLAN_SCHNELL:
            if not self.fast_plan_active:
                self._alloc_w = 0.0
            return remaining_w
        if self._start_blocked:
            self._alloc_w = 0.0
            return remaining_w
        return self._hold_minimum(super().allocate_minimum(remaining_w))

    def allocate_protected_minimum(self, remaining_w: float) -> float:
        if self.ladeplan == PLAN_SCHNELL:
            if not self.fast_plan_active:
                self._alloc_w = 0.0
            return remaining_w
        if self._start_blocked:
            self._alloc_w = 0.0
            return remaining_w
        return self._hold_minimum(super().allocate_protected_minimum(remaining_w))

    def allocate_surplus(self, remaining_w: float) -> float:
        if self.ladeplan == PLAN_SCHNELL or self._start_blocked:
            return remaining_w
        return super().allocate_surplus(remaining_w)

    @property
    def max_relief_w(self) -> float:
        # Eine Ladung auf „Schnell“ wird bei Defizit nicht abgeregelt.
        return 0.0 if self.ladeplan == PLAN_SCHNELL else super().max_relief_w

    # ------------------------------------------------------------------
    # Rampe und Schreiben
    # ------------------------------------------------------------------

    def _jump(self) -> None:
        new_w = self._alloc_w
        if 0 < new_w < self.min_technisch_w:
            new_w = 0.0
        self._new_w = round(max(min(new_w, self.max_technisch_w), 0.0))

    def calculate_ramp(self) -> None:
        if not self.eligible:
            self._new_w = 0.0
            return
        if self.ladeplan == PLAN_SCHNELL or self._plan_jump:
            # „Schnell“ und jeder Planwechsel: ohne Regelzeit, Schrittweite und
            # Mindestlaufzeit. Unter der Startschwelle gilt sofort 0 W.
            self._jump()
            return
        super().calculate_ramp()
        if self._start_blocked:
            self._new_w = 0.0
        elif (self._min_runtime_active and self.min_technisch_w > 0
              and self._new_w < self.min_technisch_w):
            self._new_w = round(min(self.min_technisch_w, self.max_technisch_w))

    def get_write_ops(self) -> List[WriteOp]:
        previous_w = self._anforderung_current_w
        deadband = self.deadband_w
        if self.ladeplan == PLAN_SCHNELL or self._plan_jump:
            self.deadband_w = 0.0
        try:
            ops = super().get_write_ops()
        finally:
            self.deadband_w = deadband
        if any(op.data.get("entity_id") == self.entity_anforderung_w for op in ops):
            if previous_w < EPS_W <= self._new_w:
                self._on_since_ts, self._off_since_ts = self._now_ts, None
            elif self._new_w < EPS_W <= previous_w:
                self._on_since_ts, self._off_since_ts = None, self._now_ts
        return ops

    # ------------------------------------------------------------------
    # Ausgabe
    # ------------------------------------------------------------------

    def zero_reason(self, active: bool, write_failed: bool) -> Optional[str]:
        """Grund für `leistung_w` = 0 in `ladeziele.<prefix>.grund`."""
        if not active:
            return "notabschaltung"
        if write_failed:
            return "schreiben_fehlgeschlagen"
        if self.runtime_active and self.eligible and self._new_w >= EPS_W:
            return None
        if self._inactive_reasons:
            return self._inactive_reasons[0]
        if self.source == "aus":
            modus = (self._entity_diagnostics.get(
                f"input_select.ems_{self._entity_prefix}_modus") or {}).get("value")
            return "modus_aus" if modus == "aus" else "regelung_aus"
        if self._freigabe_technisch is False:
            return "technische_freigabe"
        if self._freigabe_bedien is False:
            return "keine_freigabe"
        if self._start_blocked:
            return "mindestauszeit"
        if self.ladeplan == PLAN_SCHNELL:
            return "unter_startschwelle"
        return "kein_ueberschuss"

    def interface_fields(self, leistung_w: float, active: bool, write_failed: bool) -> Dict:
        """Zusatzfelder der Wallbox-Klasse in `ladeziele.<prefix>`."""
        return {
            "profil": self.profil,
            "profil_gewaehlt": self.profil_gewaehlt,
            "zugang": self.zugang,
            "ladeplan": self.ladeplan,
            "prioritat": self.priority,
            "minimum_w": self.min_technisch_w,
            "maximum_w": self.max_technisch_w,
            "freigabe": bool(self.ladepunkt_freigabe),
            "grund": None if leistung_w > 0 else self.zero_reason(active, write_failed),
            "quelle": dict(self._quelle),
        }

    def _remaining(self, since: Optional[float], duration: float) -> Optional[float]:
        if since is None:
            return None
        return max(0.0, math.ceil(duration - (self._now_ts - since)))

    def to_status_dict(self) -> Dict:
        d = super().to_status_dict()
        d.update({
            "type": "wallbox",
            "profil": self.profil,
            "profil_gewaehlt": self.profil_gewaehlt,
            "zugang": self.zugang,
            "ladeplan": self.ladeplan,
            "quelle": dict(self._quelle),
            # Warum gerade 0 W gelten; null bei positivem Sollwert (Werte wie `ladeziele.grund`).
            "grund": (None if self._new_w >= EPS_W and self.runtime_active and self.eligible
                      else self.zero_reason(True, bool(self._write_error))),
            "schnell_aus_speicher_decken": self.schnell_aus_speicher_decken,
            "zuordnung_art": self.zuordnung_art,
            "fahrzeugplatz": self.fahrzeugplatz,
            "fahrzeug_name": self.fahrzeug_name,
            "energie_wh": self.energie_wh,
            "mindestlaufzeit_s": self.mindestlaufzeit_s,
            "mindestauszeit_s": self.mindestauszeit_s,
            "mindestlaufzeit_rest_s": (self._remaining(self._on_since_ts, self.mindestlaufzeit_s)
                                       if self._min_runtime_active else None),
            "mindestauszeit_rest_s": (self._remaining(self._off_since_ts, self.mindestauszeit_s)
                                      if self._start_blocked else None),
        })
        return d
