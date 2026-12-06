"""
EMSController – orchestriert den vollständigen Regelzyklus.

Geräte werden EINMAL beim Start erzeugt und bleiben über alle Zyklen hinweg
bestehen, damit interner Zustand (z. B. BinaryDevice._off_since_ts) zwischen
Aufrufen erhalten bleibt, ohne HA-Helfer-Entitäten zu benötigen.
"""

import collections
import datetime
import logging
import time
from dataclasses import asdict
from typing import Dict, List, Optional, Tuple

from configuration import (
    DEFAULT_RESIDUAL_ENTITY,
    NORMAL_MODES,
    PROTECTED_MINIMUM_SCOPE_BINARY_AND_CONTROLLABLE,
    PROTECTED_MINIMUM_SCOPE_BINARY_ONLY,
    PROTECTED_MINIMUM_SCOPES,
    SPECIAL_MODES,
    parse_modes,
    serialize_modes,
    validate_options,
)

from formula import run_formula

from .ops import WriteOp, WriteResult
from .state import (SOURCE_FORMULA, SOURCE_HA, SOURCE_INTERNAL, STATE_VALID, Resolved, StateProxy,
                    safe_float)
from .devices import Device, ControllableDevice, BinaryDevice, BatteryDevice
from .charging import ChargingDevice
from .wallbox import WallboxDevice

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Globale HA-Entitätsnamen
# ---------------------------------------------------------------------------

HA_EMS_ENABLED               = "input_boolean.ems_pv_regelung_aktiv"
HA_GLOBAL_MODE               = "input_select.ems_regelmodus"
HA_GLOBAL_PUFFER_W           = "input_number.ems_globaler_puffer_w"
HA_GLOBAL_EINSCHALTRESERVE_W = "input_number.ems_einschaltreserve_global_w"
HA_DEBUG_OUTPUT              = "input_boolean.ems_pyems_debug_output"
# Der Entlade-Abschlag ist eine SYSTEMgrösse und wird genau einmal auf das
# Hausdefizit angewandt – je Speicher wäre er bei n Speichern n-fach wirksam.
# Namensraum ems_ac_speicher_*, weil ems_speicher_* der bestehenden
# E3DC-Regelung in Home Assistant gehört.
HA_AC_SPEICHER_ENTLADE_ABSCHLAG_W = "input_number.ems_ac_speicher_entlade_abschlag_w"

# Standard-Entität für den verfügbaren PV-Überschuss (aus configuration.py
# re-exportiert, damit Bestandskonsumenten sie weiter hier finden).

HARD_LOCKOUT_THRESHOLD_W = -50000.0

# Energie je Minute aus dem Wallbox-Zähler (Vertrag HEMS–Data Insight 0.5).
ENERGY_MAX_AGE_S = 120.0
ENERGY_MAX_WH_PER_MIN = 1000.0


# ---------------------------------------------------------------------------
# Geräte-Registry – beim Start aus der Add-on-Konfiguration aufgebaut
# ---------------------------------------------------------------------------

def _build_devices(device_configs: List[dict]) -> List[Device]:
    """Instanziiert BEREITS VALIDIERTE Geräteeinträge.

    Prüfen und Bauen sind getrennt: was hier ankommt, ist gültig – das hat
    configuration.validate_options() entschieden. Ungültige Einträge sind dort
    schon als inactive_devices ausgesondert worden und tauchen mit ihren
    Feldfehlern im Status auf, statt in einer Log-Zeile zu verschwinden.
    """
    devices: List[Device] = []
    for cfg in device_configs:
        name   = cfg["name"]
        cls    = cfg["class"]
        prefix = cfg["entity_prefix"]
        label  = cfg["label"] or None
        modes  = parse_modes(cfg["allowed_modes"])

        if cls == "wallbox":
            devices.append(WallboxDevice(
                id=name,
                allowed_modes=modes,
                entity_anforderung_w=f"input_number.ems_{prefix}_anforderung_leistung_w",
                entity_prefix=prefix,
                label=label,
                technical_minimum=cfg["technical_minimum"],
                technical_maximum=cfg["technical_maximum"],
                increase_delay_s=cfg["increase_delay_s"],
                decrease_delay_s=cfg["decrease_delay_s"],
                maximum_step_change=cfg["maximum_step_change"],
                minimum_step_change=cfg["minimum_step_change"],
                charging_backend=cfg["charging_backend"],
                feedback_timeout_s=cfg["charging_feedback_timeout_s"],
                min_runtime_s=cfg["min_runtime_s"],
                min_offtime_s=cfg["min_offtime_s"],
            ))

        elif cls == "controllable":
            output_unit = cfg["output_unit"]
            suffix      = "a" if output_unit == "ampere" else "w"
            device_type = ChargingDevice if cfg["charging_backend"] else ControllableDevice
            charging_options = ({
                "charging_backend": cfg["charging_backend"],
                "feedback_timeout_s": cfg["charging_feedback_timeout_s"],
            } if cfg["charging_backend"] else {})
            devices.append(device_type(
                id=name,
                allowed_modes=modes,
                entity_actual_w=cfg["actual_power_entity"],
                entity_anforderung_w=f"input_number.ems_{prefix}_anforderung_leistung_{suffix}",
                entity_prefix=prefix,
                label=label,
                output_unit=output_unit,
                allowed_phases=[int(value) for value in cfg["phases"].split(",")],
                voltage_l1_entity=cfg["voltage_l1_entity"] or None,
                voltage_l2_entity=cfg["voltage_l2_entity"] or None,
                voltage_l3_entity=cfg["voltage_l3_entity"] or None,
                phase_switch_delay_s=cfg["phase_switch_delay_s"],
                technical_minimum=cfg["technical_minimum"],
                technical_maximum=cfg["technical_maximum"],
                increase_delay_s=cfg["increase_delay_s"],
                decrease_delay_s=cfg["decrease_delay_s"],
                maximum_step_change=cfg["maximum_step_change"],
                minimum_step_change=cfg["minimum_step_change"],
                **charging_options,
            ))

        elif cls == "binary":
            devices.append(BinaryDevice(
                id=name,
                allowed_modes=modes,
                entity_switch=cfg["switch_entity"],
                entity_anforderung_an=f"input_boolean.ems_{prefix}_anforderung_an",
                entity_prefix=prefix,
                label=label,
                power_w=cfg["power_w"],
                on_reserve_w=cfg["on_reserve_w"],
                min_runtime_s=cfg["min_runtime_s"],
                min_offtime_s=cfg["min_offtime_s"],
                off_delay_s=cfg["off_delay_s"],
                on_delay_s=cfg.get("on_delay_s"),
                power_actual_entity=cfg["power_actual_entity"] or None,
            ))

        else:
            devices.append(BatteryDevice(
                id=name,
                allowed_modes=modes,
                soc_entity=cfg["soc_entity"],
                charge_power_entity=cfg["charge_power_entity"] or None,
                discharge_power_entity=cfg["discharge_power_entity"] or None,
                power_entity=cfg["power_entity"] or None,
                power_sign=cfg["power_sign"],
                available_charge_power_w=cfg["available_charge_power_w"],
                available_discharge_power_w=cfg["available_discharge_power_w"],
                capacity_kwh=cfg["capacity_kwh"],
                soc_max_hysteresis_percent=cfg["soc_max_hysteresis_percent"],
                direction_switch_delay_s=cfg["direction_switch_delay_s"],
                entity_prefix=prefix,
                label=label,
            ))

        log.info("Gerät registriert: '%s' (%s, prefix='%s', modi=%s)",
                 name, cls, prefix, modes or ["nur Energy Pilot"])

    return devices


# ---------------------------------------------------------------------------
# EMSController
# ---------------------------------------------------------------------------

class EMSController:
    """
    Zustandsbehafteter EMS-Controller. Wird einmal in HEMSApp instanziiert;
    Geräteobjekte und ihr interner Zustand bleiben über alle Zyklen erhalten.
    """

    def __init__(self, device_configs: List[dict],
                 residual_power_entity: Optional[str] = None,
                 battery_residual_power_entity: Optional[str] = None,
                 speicher_in_residual_enthalten: bool = True,
                 protected_minimum_scope: Optional[str] = None,
                 available_modes: Optional[object] = None,
                 residual_formula_variables: Optional[List[Dict[str, str]]] = None,
                 residual_formula_code: Optional[str] = None,
                 battery_residual_formula_variables: Optional[List[Dict[str, str]]] = None,
                 battery_residual_formula_code: Optional[str] = None):
        # Die globalen Felder prüft der Aufrufer; hier interessiert nur, welche
        # Geräteeinträge instanziierbar sind und welche normalen Regelmodi gelten.
        self._available_modes: List[str] = (
            list(NORMAL_MODES) if available_modes is None
            else parse_modes(available_modes if isinstance(available_modes, str)
                             else ",".join(available_modes))
        )
        self._residual_entity = (residual_power_entity or "").strip() or DEFAULT_RESIDUAL_ENTITY
        # `None` ist nur die abwärtskompatible Python-API: direkte Konsumenten
        # des Controllers behalten damit den bisherigen einen Sensor. Die
        # Add-on-Konfiguration übergibt immer einen String; ein leerer String
        # sperrt AC-Speicher sicher, statt auf den Überschuss-Sensor zu fallen.
        self._battery_residual_entity = (
            self._residual_entity if battery_residual_power_entity is None
            else battery_residual_power_entity.strip()
        )
        # Direkte Python-Konsumenten erhalten bei einem fehlenden oder
        # unbekannten Wert sicher den bisherigen Regelpfad. Die Add-on-
        # Konfiguration wird vorher validiert und kann einen Tippfehler nicht
        # speichern.
        requested_scope = (protected_minimum_scope or "").strip()
        self._protected_minimum_scope = (
            requested_scope if requested_scope in PROTECTED_MINIMUM_SCOPES
            else PROTECTED_MINIMUM_SCOPE_BINARY_ONLY
        )
        validated = validate_options({
            "devices": device_configs,
            "available_modes": serialize_modes(self._available_modes),
            "residual_power_entity": self._residual_entity,
            "battery_residual_power_entity": self._battery_residual_entity,
            "protected_minimum_scope": self._protected_minimum_scope,
        })
        self._device_configs: List[Dict] = validated.devices
        self._devices: List[Device] = _build_devices(validated.devices)
        self._inactive_devices: List[Dict] = [asdict(issue)
                                              for issue in validated.inactive_devices]
        for issue in validated.inactive_devices:
            log.error("Gerät '%s' (%s) ist inaktiv: %s",
                      issue.name or f"Position {issue.index + 1}", issue.device_class or "?",
                      "; ".join(f"{key}: {text}" for key, text in issue.errors.items()))
        # Ein global nicht aktivierter Regelmodus wird gemeldet, sobald er sich
        # ändert – jeden Zyklus zu warnen macht das Log unlesbar.
        self._last_unconfigured_mode: Optional[str] = None
        # Letzter Schreibfehler je Geräte-ID. Er stammt aus dem VORHERIGEN
        # Zyklus und gilt genau einen Zyklus: das Gerät fährt dann seinen
        # sicheren Zustand. Klappt das, ist es im Zyklus darauf wieder aktiv.
        self._write_failures: Dict[str, str] = {}
        # Ist die Speicherleistung im Überschuss-Sensor enthalten (Messpunkt an
        # der Netzübergabe, Normalfall bei AC-Kopplung), muss sie herausgerechnet
        # werden – sonst liest das EMS die eigene Entladung als PV-Überschuss.
        self._speicher_in_residual = bool(speicher_in_residual_enthalten)
        self._last_battery_residual_problem: Optional[str] = None
        # Formel-basierte Sensorwerte (D-045): liefert der Code einen gültigen
        # Wert, ersetzt er die jeweilige Entität oben vollständig – geprüft wird
        # das pro Zyklus in run_cycle(), leerer Code lässt das Verhalten exakt
        # unverändert (siehe app/formula.py).
        self._residual_formula_variables = residual_formula_variables or []
        self._residual_formula_code = residual_formula_code or ""
        self._battery_residual_formula_variables = battery_residual_formula_variables or []
        self._battery_residual_formula_code = battery_residual_formula_code or ""
        # Zuteilungsrang je Zyklus mit Zeitstempel (Vertrag HEMS–Data Insight 0.4).
        # Kurz gepuffert, damit je Minute der Rang des letzten Zyklus VOR dem
        # Minutenbeginn geschrieben werden kann.
        self._rank_history: collections.deque = collections.deque(maxlen=400)
        # Zählerstände der Wallboxen je Zyklus (Vertrag HEMS–Data Insight 0.5).
        self._energy_history: collections.deque = collections.deque(maxlen=400)
        log.info("EMSController bereit – %d Geräte registriert, Überschuss-Sensor='%s', "
                 "Hausleistungsbilanz='%s', Speicher im Überschuss-Sensor=%s, "
                 "Mindestleistung=%s.",
                 len(self._devices), self._residual_entity,
                 self._battery_residual_entity or "nicht konfiguriert",
                 self._speicher_in_residual, self._protected_minimum_scope)

    def battery_interface_values(self, with_actuals: bool = True
                                 ) -> List[Tuple[str, Optional[float], Optional[float]]]:
        """Präfix und Ist-Lade-/Entladeleistung je Speicher für sensor.hems_schnittstelle (D-069).

        Ohne gültige Messwerte – oder mit `with_actuals=False`, wenn in diesem
        Zyklus nicht gemessen wurde (Notabschaltung) – sind beide Werte None.
        """
        values: List[Tuple[str, Optional[float], Optional[float]]] = []
        for d in self._devices:
            if not isinstance(d, BatteryDevice):
                continue
            if with_actuals and d.sensoren_gueltig:
                values.append((d.entity_prefix, d.lade_ist_w, d.entlade_ist_w))
            else:
                values.append((d.entity_prefix, None, None))
        return values

    def battery_latches(self) -> Dict[str, bool]:
        """Sperre am Ladedeckel je Speicher, zum Speichern unter /data (D-066)."""
        return {d.id: d.soc_max_latch for d in self._devices if isinstance(d, BatteryDevice)}

    def charging_interface_values(self, active: bool = True) -> Dict[str, dict]:
        """Bindet erfolgreich geschriebene Wattvorgaben an die aktuelle Zuordnung.

        Empfänger prüfen Helfer UND diesen Commit im HEMS-Schnittstellensensor.
        Bei Notabschaltung oder Schreibfehler ist das Budget stets null. Geräte
        der Klasse wallbox tragen zusätzlich die Felder aus dem Watt-Ladeprotokoll,
        Abschnitt „Zusatzfelder der geplanten Wallbox-Klasse“.
        """
        values: Dict[str, dict] = {}
        for d in self._devices:
            if not isinstance(d, ChargingDevice):
                continue
            write_failed = d.id in self._write_failures
            leistung_w = (d.new_w if active and d.runtime_active and not write_failed
                          else 0.0)
            entry = {"anbindung": d.charging_backend, "zuordnung_id": d.assignment_id,
                     "leistung_w": leistung_w}
            if isinstance(d, WallboxDevice):
                entry.update(d.interface_fields(leistung_w, active, write_failed))
            values[d.entity_prefix] = entry
        return values

    def allocation_ranks(self, now_ts: float) -> Dict[str, int]:
        """Tatsächliche Bedienreihenfolge dieses Zyklus, Rang ab 1 je Geräte-ID.

        Wallboxen auf „Schnell“ zuerst (untereinander nach Priorität und Liste),
        danach alle übrigen nach Priorität und Geräteliste – wie Schritt 6 und 9.
        Für Speicher gilt die Ladepriorität. Geräte ohne Zuteilung im Zyklus
        (inaktiv, nicht freigegeben) erhalten keinen Rang.
        """
        ordered = sorted(self._devices, key=lambda d: d.priority)
        fast = [d for d in ordered if isinstance(d, WallboxDevice) and d.fast_plan_active]
        rest = [d for d in ordered if d not in fast and d.eligible and d.runtime_active]
        ranks = {d.id: rank for rank, d in enumerate(fast + rest, start=1)}
        self._rank_history.append((now_ts, ranks))
        return ranks

    def ranks_before(self, moment_ts: float) -> Optional[Dict[str, int]]:
        """Rang des letzten Zyklus vor `moment_ts`; None, wenn keiner bekannt ist."""
        found: Optional[Dict[str, int]] = None
        for ts, ranks in self._rank_history:
            if ts >= moment_ts:
                break
            found = ranks
        return found

    def record_energy_counters(self, now_ts: float) -> None:
        """Merkt sich je Wallbox Prozesskennung und Zählerstand dieses Zyklus."""
        self._energy_history.append((now_ts, {
            d.id: (d.feedback_instance, d.energie_wh) for d in self._devices
            if isinstance(d, WallboxDevice) and d.energie_wh is not None}))

    def _counter_before(self, moment_ts: float):
        found = None
        for ts, counters in self._energy_history:
            if ts >= moment_ts:
                break
            found = (ts, counters)
        return found

    def energy_between(self, start_ts: float, end_ts: float) -> Dict[str, float]:
        """Gemessene Energie je Wallbox zwischen zwei Zeitpunkten in Wh (Vertrag 0.5).

        Zählerstand des letzten Zyklus vor `end_ts` minus dem vor `start_ts`. Kein
        Wert bei fehlendem oder über 120 s altem Stand, anderer Prozesskennung,
        Rücksprung oder mehr als 1000 Wh je Minute.
        """
        before = self._counter_before(start_ts)
        after = self._counter_before(end_ts)
        if before is None or after is None:
            return {}
        if start_ts - before[0] > ENERGY_MAX_AGE_S or end_ts - after[0] > ENERGY_MAX_AGE_S:
            return {}
        limit_wh = ENERGY_MAX_WH_PER_MIN * max(end_ts - start_ts, 0.0) / 60.0
        result: Dict[str, float] = {}
        for device_id, (instance, end_wh) in after[1].items():
            start = before[1].get(device_id)
            if start is None or start[0] != instance:
                continue
            delta = end_wh - start[1]
            if 0.0 <= delta <= limit_wh:
                result[device_id] = round(delta, 3)
        return result

    def note_no_allocation(self, now_ts: float) -> None:
        """Zyklus ohne Zuteilung (Notabschaltung): kein Gerät hat einen Rang."""
        self._rank_history.append((now_ts, {}))

    def restore_battery_latches(self, latches: Dict[str, bool]) -> None:
        """Übernimmt gespeicherte Sperren. Unbekannte IDs (umbenannte oder
        gelöschte Speicher) fallen weg und verschwinden beim nächsten Speichern."""
        for device in self._devices:
            if isinstance(device, BatteryDevice) and device.id in latches:
                device.restore_soc_max_latch(latches[device.id])
                if latches[device.id]:
                    log.info("Speicher '%s': Sperre am SoC-Maximum aus dem letzten Lauf "
                             "übernommen.", device.id)

    def report_write_results(self, results: List[WriteResult]) -> None:
        """Ordnet fehlgeschlagene Schreiboperationen ihrem Gerät zu (behebt B-2).

        Bisher wurden sie nur geloggt, der Zyklus galt als erfolgreich und in
        der Oberfläche war nichts zu sehen. Die Karte wird bei jedem Zyklus neu
        aufgebaut: ein Gerät, das nichts geschrieben hat oder dessen Schreiben
        durchging, steht danach nicht mehr darin.
        """
        self._write_failures = {
            result.op.owner: result.error
            for result in results
            if result.op.owner and not result.ok
        }
        for device_id, error in self._write_failures.items():
            log.error("Gerät '%s': Schreiben fehlgeschlagen (%s) – nur sicherer "
                      "Zustand bis das Ziel wieder funktioniert.", device_id, error)

    @property
    def device_configs(self) -> List[Dict]:
        """Die validierten Konfigurationen der tatsächlich registrierten Geräte."""
        return self._device_configs

    @property
    def inactive_devices(self) -> List[Dict]:
        """Beim Start übersprungene Geräteeinträge samt Feldfehlern."""
        return self._inactive_devices

    @property
    def available_modes(self) -> List[str]:
        return list(self._available_modes)

    @property
    def residual_power_entity(self) -> str:
        """Öffentliche, aufgelöste Entität des Überschusssensors für den API-Vertrag."""
        return self._residual_entity

    @property
    def battery_residual_power_entity(self) -> str:
        """Entität der Hausleistungsbilanz für die AC-Speicher-Entladung."""
        return self._battery_residual_entity

    # ------------------------------------------------------------------
    # Öffentlicher Einstiegspunkt
    # ------------------------------------------------------------------

    def run_cycle(self, st: StateProxy) -> Dict:
        """
        Führt einen Regelzyklus aus.

        Returns:
            {
                "status":    { ... },              # Web-UI-Snapshot
                "write_ops": [(domain, svc, data)] # auszuführende HA-Service-Aufrufe
            }
        """
        # Einheitliche Zeitquelle für den gesamten Zyklus: time.time() (Wanduhr-Epoch),
        # konsistent mit parse_ts() der HA-last_changed-Zeitstempel.
        now_ts = time.time()
        now_dt = datetime.datetime.fromtimestamp(now_ts).strftime("%Y-%m-%d %H:%M:%S")

        # ── 1. Globale Eingänge ─────────────────────────────────────────
        # Alle globalen Helfer laufen über den Resolve-Vertrag, damit ein im HEMS
        # gesetzter Ersatzwert (D-061) greift und sichtbar ist, woher jeder Wert
        # stammt. Bei gültigem HA-State bleibt das Ergebnis das bisherige.
        global_diagnostics: Dict[str, Dict] = {}
        note = self._note_global(global_diagnostics)
        debug_output  = bool(note(HA_DEBUG_OUTPUT, "debug_output",
                                  st.resolve_bool(HA_DEBUG_OUTPUT)).value)
        # Hauptschalter: nie ein HEMS-interner Ersatzwert (Gate, D-061).
        ems_enabled   = bool(note(HA_EMS_ENABLED, "pv_regelung_aktiv",
                                  st.resolve_bool(HA_EMS_ENABLED)).value)
        # Roh statt gegen eine Optionsliste: ein unbekannter Modus muss als
        # global_mode im Status sichtbar bleiben (global_mode_configured).
        mode_resolved = st.resolve_raw(HA_GLOBAL_MODE)
        global_mode   = (str(mode_resolved.value) if mode_resolved.value is not None
                         else (st.get(HA_GLOBAL_MODE) or "aus"))
        note(HA_GLOBAL_MODE, "regelmodus", mode_resolved, value=global_mode)
        global_puffer = float(note(HA_GLOBAL_PUFFER_W, "globaler_puffer_w",
                                   st.resolve_number(HA_GLOBAL_PUFFER_W, internal=0.0)).value)

        # Hinter einem normalen Modus, der global nicht aktiviert ist, steht keine
        # Regellogik – dieser Zyklus ist deshalb sicher inaktiv. Der rohe HA-State
        # bleibt im Status sichtbar; die Optionen des Helfers legt oder ändert das
        # Add-on nicht.
        global_mode_configured = (global_mode in SPECIAL_MODES
                                  or global_mode in self._available_modes)
        if not global_mode_configured and global_mode != self._last_unconfigured_mode:
            log.warning("EMS: Regelmodus '%s' ist nicht konfiguriert (aktiviert: %s) – "
                        "Zyklus bleibt sicher inaktiv.",
                        global_mode, ", ".join(self._available_modes) or "keiner")
        self._last_unconfigured_mode = None if global_mode_configured else global_mode
        effective_mode = global_mode if global_mode_configured else "aus"
        global_einschaltreserve = float(note(
            HA_GLOBAL_EINSCHALTRESERVE_W, "einschaltreserve_global_w",
            st.resolve_number(HA_GLOBAL_EINSCHALTRESERVE_W, internal=0.0)).value)

        # Formel wird VOR der konfigurierten Einzel-Entität ausgewertet (D-045):
        # liefert sie einen gültigen Wert, ersetzt sie die Entität vollständig;
        # leerer oder ungültiger Code lässt den bisherigen Pfad unverändert.
        # Welche Quelle gerade wirkt, steht im Status (residual_source).
        residual_source = SOURCE_HA
        residual_formula = None
        if self._residual_formula_code:
            residual_namespace, _ = st.resolve_formula_namespace(self._residual_formula_variables)
            residual_formula = run_formula(self._residual_formula_code, residual_namespace,
                                           "ueberschuss")
            if not residual_formula.valid and debug_output:
                log.warning("EMS Formel Überschuss ungültig, falle auf Entität zurück: %s",
                            residual_formula.error)

        if residual_formula and residual_formula.valid:
            residual_w, residual_sensor_valid, residual_source = (
                residual_formula.value, True, SOURCE_FORMULA)
        else:
            residual_raw          = st.get(self._residual_entity)
            residual_sensor_valid = residual_raw not in ("unavailable", "unknown", None)
            residual_w            = safe_float(residual_raw) if residual_sensor_valid else 0.0
        hard_lockout = (not residual_sensor_valid
                       or residual_w <= HARD_LOCKOUT_THRESHOLD_W)

        if not residual_sensor_valid:
            log.error("EMS SENSOR LOCKOUT: %s ist '%s' – alle Verbraucher abschalten",
                      self._residual_entity, st.get(self._residual_entity))
        elif hard_lockout and debug_output:
            log.warning("EMS LOCKOUT: residual=%.0fW <= %.0fW",
                        residual_w, HARD_LOCKOUT_THRESHOLD_W)

        battery_residual_source = None
        battery_residual_formula = None
        if self._battery_residual_formula_code:
            battery_namespace, _ = st.resolve_formula_namespace(
                self._battery_residual_formula_variables)
            battery_residual_formula = run_formula(
                self._battery_residual_formula_code, battery_namespace, "hausbilanz")
            if not battery_residual_formula.valid and debug_output:
                log.warning("EMS Formel Hausbilanz ungültig, falle auf Entität zurück: %s",
                            battery_residual_formula.error)

        if battery_residual_formula and battery_residual_formula.valid:
            battery_residual_w = battery_residual_formula.value
            battery_residual_sensor_valid = True
            battery_residual_source = SOURCE_FORMULA
        else:
            battery_residual = (
                st.resolve_number(self._battery_residual_entity)
                if self._battery_residual_entity else None
            )
            battery_residual_sensor_valid = (
                battery_residual is not None and battery_residual.state == STATE_VALID
            )
            battery_residual_w = (
                float(battery_residual.value) if battery_residual_sensor_valid else 0.0
            )
            battery_residual_source = (
                battery_residual.source if battery_residual is not None else SOURCE_INTERNAL
            )

        # ── 2. Alle Geräte aus HA aktualisieren ─────────────────────────
        for device in self._devices:
            device.begin_cycle(now_ts)
            device.source   = device.resolve_source(
                st, ems_enabled, effective_mode, hard_lockout
            )
            device.eligible = device.check_eligible(st)
            device.update_from_ha(st, now_ts, global_puffer)
            # Hartes Gate VOR der Pool-Verteilung: ein Gerät, dessen Sollwert
            # nirgends ankommt, darf keine Leistung reservieren, die dann
            # niemand abruft. Es fährt weiter seinen sicheren Zustand, damit ein
            # repariertes Ziel ohne Neustart wieder eingefangen wird.
            device.check_runtime_health(st, self._write_failures.get(device.id, ""))
            if not device.runtime_active:
                device.eligible = False
            # Zwang (D-053) NACH der Laufzeitprüfung: er übersteuert Freigaben
            # und globale Gates, aber nie ein kaputtes Schreibziel.
            device.resolve_force(st)

        batteries = [d for d in self._devices if isinstance(d, BatteryDevice)]
        for battery in batteries:
            battery.set_battery_residual_sensor_valid(battery_residual_sensor_valid)

        if batteries and not battery_residual_sensor_valid:
            problem = self._battery_residual_entity or "nicht konfiguriert"
            if problem != self._last_battery_residual_problem:
                log.error("EMS Speicher-Standby: Hausleistungsbilanz '%s' liefert keinen "
                          "brauchbaren Wert.", problem)
            self._last_battery_residual_problem = problem
        else:
            self._last_battery_residual_problem = None

        # ── 3. Netz-Bereinigung ─────────────────────────────────────────
        # Ein Speicher ist kein Verbraucher mit Vorzeichen: seine Entladung
        # erhöht residual_w, ist aber kein PV-Überschuss. Erst bereinigen,
        # dann regeln – sonst schaukelt sich der Pool auf (H-1).
        netz_support_w = sum(d.netz_support_w for d in self._devices)
        residual_bereinigt_w = (residual_w - netz_support_w
                                if self._speicher_in_residual else residual_w)

        # ── 4. Pool und Hausdefizit ─────────────────────────────────────
        # Zwei Summen, weil "was kann ich freigeben?" und "was soll der
        # Speicher decken?" zwei verschiedene Fragen sind:
        #   current_w        filtert Fremdsteuerung und Zwang heraus -> Pool
        #   gemessene_last_w filtert nur den Zwang heraus            -> Entladung
        # Eine fremdgesteuerte HEMS-Last ist weiterhin ein Überschussverbraucher
        # und wird vom Speicher nicht gedeckt. Eine Zwangslast (D-053) ist
        # dagegen Hausverbrauch: sie steckt im Residual, wird nirgends
        # zurückaddiert und darf vom Speicher gedeckt werden.
        hems_last_w          = sum(d.current_w        for d in self._devices)
        hems_last_gemessen_w = sum(d.gemessene_last_w for d in self._devices)
        # D-060: HEMS-Last, die ein freigegebener Speicher überbrücken darf. Sie
        # bleibt in entlade_basis_w zurückaddiert – das Hausdefizit ändert sich
        # nicht –, und wird unten als eigener Verbraucheranteil ausgewiesen.
        speicher_deckbar_w   = sum(d.speicher_deckbare_last_w for d in self._devices)

        pool_roh_w = residual_bereinigt_w + hems_last_w

        # Die Entladeplanung des AC-Speichers nutzt bewusst eine eigene,
        # signierte Hausleistungsbilanz. Sie rechnet Netz und E3DC-Batterie
        # zusammen, während der Überschuss-Sensor konservativ für Verbraucher
        # und Laden bleibt. Die gemessene AC-Entladung muss immer heraus: Bei
        # 0 W Bilanz hält der Speicher sonst seinen bereits nötigen Sollwert
        # nicht, sondern würde fälschlich auf 0 W zurückfallen.
        if batteries and battery_residual_sensor_valid:
            battery_residual_bereinigt_w = battery_residual_w - netz_support_w
            entlade_basis_w = (
                battery_residual_bereinigt_w + hems_last_gemessen_w
            )
        elif batteries:
            battery_residual_bereinigt_w = 0.0
            entlade_basis_w = 0.0
        else:
            # Ohne Speicher bleibt der bisherige Statusvertrag unverändert.
            battery_residual_bereinigt_w = 0.0
            entlade_basis_w = residual_bereinigt_w + hems_last_gemessen_w

        # Bewusst nicht max(x, 0.0): das liefert bei x == -0.0 ein negatives Null
        # zurueck, und die Oberflaeche zeigte dann "-0 W".
        if not ems_enabled or effective_mode == "aus" or hard_lockout:
            pool_w = hausdefizit_w = verbraucherdefizit_w = 0.0
        else:
            pool_w        = pool_roh_w if pool_roh_w > 0 else 0.0
            hausdefizit_w = (
                -entlade_basis_w
                if (not batteries or battery_residual_sensor_valid) and entlade_basis_w < 0
                else 0.0
            )
            # Der Teil des Fehlbetrags, der erst entsteht, wenn die freigegebenen
            # Überschussverbraucher NICHT zurückaddiert werden. Nur mit Speicher:
            # ohne bleibt der Statusvertrag bit-identisch (P7).
            gesamt_basis_w = entlade_basis_w - speicher_deckbar_w
            verbraucherdefizit_w = (
                -gesamt_basis_w - hausdefizit_w
                if batteries and battery_residual_sensor_valid and gesamt_basis_w < 0
                else 0.0
            )

        # ── 5. Defizit ──────────────────────────────────────────────────
        current_deficit_w    = (-residual_bereinigt_w
                                if residual_bereinigt_w < 0 else 0.0)
        total_relief_w       = sum(d.max_relief_w for d in self._devices)
        binary_immediate_off = current_deficit_w > total_relief_w

        if current_deficit_w > 0 and debug_output:
            log.warning("EMS DEFIZIT: %.0fW  hausdefizit=%.0fW  sofort_aus=%s",
                        current_deficit_w, hausdefizit_w, binary_immediate_off)

        # Ein Speicher, der entlädt, während nennenswerter Überschuss verteilt
        # wird, ist physikalisch fast immer ein Konfigurationsfehler. Bewusst
        # ohne debug_output-Bedingung – das ist keine Debug-Information.
        # Eine Überbrückung nach D-060 ist genau dieser Fall, aber gewollt: der
        # Pool regelt herunter, während der Speicher die Lücke schließt.
        if netz_support_w - verbraucherdefizit_w > 200 and pool_w > 200:
            log.warning("EMS Speicher: Entladung %.0fW UND Pool %.0fW gleichzeitig – "
                        "Speicher entlädt in den PV-Überschuss hinein. Prüfen: "
                        "speicher_in_residual_enthalten, Summensensor doppelt gezählt, "
                        "Umschaltsperre zu lang.", netz_support_w, pool_w)

        # ── 5b. Wallboxen auf „Schnell“ ─────────────────────────────────
        # Sie reservieren ihren Sollwert (das wirksame Maximum) vor allen
        # anderen Verbrauchern – untereinander nach Priorität und Geräteliste.
        # Fehlendes liefert das Netz; der Rest steht den übrigen Geräten offen.
        schnell_reserviert_w = 0.0
        for device in sorted(self._devices, key=lambda d: d.priority):
            if isinstance(device, WallboxDevice) and device.fast_plan_active:
                schnell_reserviert_w -= device.reserve_fast(0.0)
        verteil_pool_w = pool_w - schnell_reserviert_w
        verteil_pool_w = verteil_pool_w if verteil_pool_w > 0 else 0.0

        # ── 6. Binärer Wunschzustand (Pool in Prioritätsreihenfolge verbraucht) ──
        remaining_w = verteil_pool_w
        for device in sorted(self._devices, key=lambda d: d.priority):
            remaining_w = device.consume_from_pool(remaining_w, global_einschaltreserve)

        # ── 7. Binärer Kandidat (Zeit-Guards, off_delay) ────────────────
        binary_devices = [d for d in self._devices if isinstance(d, BinaryDevice)]
        for device in binary_devices:
            device.calculate_candidate(now_ts)

        # ── 8. Kandidat → final kopieren, dann Kaskade + One-Change anwenden ──
        for device in binary_devices:
            device.final_on = device.candidate_on

        self._apply_priority_cascade(binary_devices)
        self._limit_one_change(binary_devices, binary_immediate_off)

        # off_delay-Timer für final als AUS bestimmte Geräte zurücksetzen
        for device in binary_devices:
            if not device.final_on:
                device.reset_off_timer()

        # ── 9. Regelbare Geräte zuteilen ────────────────────────────────
        # Zwangsgeräte werden hier NICHT abgezogen: ihre Last steckt im
        # Residual und current_w rechnet sie nicht zurück – der Pool ist also
        # bereits um sie reduziert. Ein zweiter Abzug wäre Doppelzählung.
        binary_total_w = sum(d.power_w for d in binary_devices
                             if d.final_on and not d.force_active)
        remaining_w    = max(verteil_pool_w - binary_total_w, 0.0)
        sorted_ctrl    = [d for d in sorted(self._devices, key=lambda d: d.priority)
                          if isinstance(d, ControllableDevice)]

        if self._protected_minimum_scope == PROTECTED_MINIMUM_SCOPE_BINARY_AND_CONTROLLABLE:
            # Neuer Kaskadenmodus: Ein regelbares Gerät erhält seine geschützte
            # Mindestleistung in Prioritätsreihenfolge, bevor ein niedriger-priores
            # regelbares Gerät Leistung oberhalb seines technischen Starts
            # beanspruchen kann. Der Sockel ist der reine Helferwert, nicht
            # schutz_w: reserve_w und globaler Puffer bleiben Reservierung
            # gegenüber Binärgeräten. Binärgeräte wurden oben bereits in
            # dieselbe Prioritätsfolge einbezogen.
            for device in sorted_ctrl:
                device.select_phases(remaining_w, now_ts)
                remaining_w = device.allocate_protected_minimum(remaining_w)
        else:
            # Bestandsverhalten: Die geschützte Mindestleistung wirkt nur bei
            # der Binärentscheidung; regelbare Geräte erhalten zunächst allein
            # ihr technisches Minimum.
            for device in sorted_ctrl:
                device.select_phases(remaining_w, now_ts)
                remaining_w = device.allocate_minimum(remaining_w)

        # Danach fließt jeder noch freie Watt nach Priorität bis zur jeweiligen
        # technischen Obergrenze. Bei einem fallenden Pool verschwindet damit
        # zuerst Leistung oberhalb des Schutzsockels; reicht das nicht, fällt
        # der niedrigste Teilnehmer im vorigen Durchlauf unter seinen Sockel.
        for device in sorted_ctrl:
            remaining_w = device.allocate_surplus(remaining_w)

        # ── 10. Entladeplanung ──────────────────────────────────────────
        # MUSS nach der Verbraucher-Allokation und vor calculate_ramp laufen:
        # der Speicher löst dort seine Richtung auf (D-B07).
        entlade_abschlag_w = float(note(
            HA_AC_SPEICHER_ENTLADE_ABSCHLAG_W, "ac_speicher_entlade_abschlag_w",
            st.resolve_number(HA_AC_SPEICHER_ENTLADE_ABSCHLAG_W, internal=0.0)).value)
        self._allocate_discharge(batteries, hausdefizit_w, entlade_abschlag_w,
                                 verbraucherdefizit_w)

        # ── 11. Rampenbegrenzung ─────────────────────────────────────────
        # Ohne Defizit-Ausnahme (D-055): auch bei Netzbezug gelten Runter-
        # Regelzeit und Schrittbegrenzung.
        for device in self._devices:
            device.calculate_ramp()

        ranks = self.allocation_ranks(now_ts)
        self.record_energy_counters(now_ts)

        # ── 12. Debug-Logging ───────────────────────────────────────────
        if debug_output:
            self._log_cycle(binary_devices, pool_w, binary_immediate_off, now_ts)

        # ── 13. HA-Schreiboperationen sammeln ───────────────────────────
        write_ops: List[WriteOp] = [op for d in self._devices for op in d.get_write_ops()]

        # ── 14. Status-Snapshot für die Web-UI aufbauen ─────────────────
        status = {
            "ems_enabled":           ems_enabled,
            # Roher HA-State, damit sichtbar bleibt, was der Helfer meldet.
            "global_mode":           global_mode,
            "global_mode_configured": global_mode_configured,
            "available_modes":       list(self._available_modes),
            "protected_minimum_scope": self._protected_minimum_scope,
            "hard_lockout":          hard_lockout,
            "residual_sensor_valid": residual_sensor_valid,
            "residual_w":            residual_w,
            "residual_bereinigt_w":  residual_bereinigt_w,
            # "ha" oder "formula" (D-045) – welche Quelle den residual_w oben
            # gerade liefert. Direkte Antwort auf D-041: zwei Mechanismen für
            # denselben Wert bleiben nur nachvollziehbar, wenn sichtbar ist,
            # welcher gerade greift.
            "residual_source":       residual_source,
            "battery_residual_sensor_valid": battery_residual_sensor_valid,
            "battery_residual_w":    battery_residual_w,
            "battery_residual_bereinigt_w": battery_residual_bereinigt_w,
            "battery_residual_source": battery_residual_source,
            "netz_support_w":        netz_support_w,
            "hems_last_w":           hems_last_w,
            "hems_last_gemessen_w":  hems_last_gemessen_w,
            "pool_roh_w":            pool_roh_w,
            "pool_w":                pool_w,
            "schnell_reserviert_w":  schnell_reserviert_w,
            "entlade_basis_w":       entlade_basis_w,
            "hausdefizit_w":         hausdefizit_w,
            "speicher_deckbar_w":    speicher_deckbar_w,
            "verbraucherdefizit_w":  verbraucherdefizit_w,
            "current_deficit_w":     current_deficit_w,
            "binary_immediate_off":  binary_immediate_off,
            "binary_total_w":        binary_total_w,
            "devices":               [d.to_status_dict() for d in self._devices],
            # Beim Start übersprungene Einträge: sichtbar mit Feldfehlern, aber
            # ausdrücklich ohne erfundene Ist-, SoC- oder Schaltwerte.
            "inactive_devices":      self._inactive_devices,
            # Ein einzelnes Gerät mit kaputtem Schreibziel macht den Zyklus
            # nicht rot – die übrigen regeln weiter.
            "devices_inactive_runtime": [d.id for d in self._devices
                                         if not d.runtime_active],
            # Woher jeder globale Helferwert stammt (D-061) – Gegenstück zu
            # entity_diagnostics je Gerät.
            "global_entity_diagnostics": global_diagnostics,
            "timestamp":             now_dt,
            # Zuteilungsrang je Gerät (Vertrag HEMS–Data Insight 0.4).
            "zuteilungsrang":        ranks,
        }

        return {"status": status, "write_ops": write_ops}

    @staticmethod
    def _note_global(diagnostics: Dict[str, Dict]):
        """Merkt sich Ursache, Quelle und wirksamen Wert eines globalen Helfers."""
        def note(entity_id: str, role: str, resolved: Resolved, *, value=None) -> Resolved:
            diagnostics[entity_id] = {
                "role":   role,
                "state":  resolved.state,
                "source": resolved.source,
                "value":  resolved.value if value is None else value,
            }
            return resolved
        return note

    # ------------------------------------------------------------------
    # Entlade-Koordination (D-B15)
    # ------------------------------------------------------------------

    def _allocate_discharge(self, batteries: List[BatteryDevice],
                            hausdefizit_w: float, entlade_abschlag_w: float,
                            verbraucherdefizit_w: float = 0.0) -> None:
        """Verteilt den Fehlbetrag auf die entladebereiten Speicher.

        Rechnet jeder Speicher unabhängig "ich decke das Defizit", entladen bei
        drei Speichern und 2 kW Defizit alle drei mit 2 kW und 4 kW gehen ins
        Netz (H-3). Die Aufteilung gehört deshalb genau einmal hierher.

        hausdefizit_w enthält per Konstruktion KEINE HEMS-Gerätelast, auch keine
        fremdgesteuerte – die Abgrenzung "nicht für Überschussverbraucher" ist
        damit bereits erledigt. Eine Zwangslast (D-053) zählt dagegen als
        Hausverbrauch und steckt im Defizit. verbraucherdefizit_w ist der Teil,
        den freigegebene Überschussverbraucher verursachen (D-060): er geht erst
        nach dem Hausdefizit und nur an Speicher mit
        uberschussverbraucher_versorgen.
        """
        for battery in batteries:
            battery.set_discharge_target(0.0)

        if hausdefizit_w <= 0 and verbraucherdefizit_w <= 0:
            return

        kapazitaet = {id(b): b.entlade_kapazitaet_w() for b in batteries}
        kandidaten = [b for b in batteries if kapazitaet[id(b)] > 0]
        if not kandidaten:
            if hausdefizit_w + verbraucherdefizit_w > 100:
                log.info("EMS Speicher: %.0fW Hausdefizit, %.0fW Überbrückung, "
                         "kein Speicher entladebereit", hausdefizit_w, verbraucherdefizit_w)
            return

        # Der Abschlag ist eine Systemgrösse und wird EINMAL abgezogen, nicht je
        # Speicher. Er sorgt dafür, dass im eingeschwungenen Zustand ein kleiner
        # Restbezug bleibt statt eines Exports (H-5). Zuerst vom Hausdefizit,
        # ein Rest davon vom Verbraucheranteil.
        abschlag_w = max(entlade_abschlag_w, 0.0)
        haus_ziel_w = max(hausdefizit_w - abschlag_w, 0.0)
        verbraucher_ziel_w = max(
            verbraucherdefizit_w - max(abschlag_w - hausdefizit_w, 0.0), 0.0)
        if haus_ziel_w <= 0 and verbraucher_ziel_w <= 0:
            return

        reihenfolge = self._discharge_order(kandidaten)
        haus_anteil: Dict[int, float] = {}
        rest_w = haus_ziel_w
        for battery in reihenfolge:
            anteil_w = min(rest_w, kapazitaet[id(battery)])
            haus_anteil[id(battery)] = anteil_w
            rest_w -= anteil_w

        if rest_w > 100:
            log.info("EMS Speicher: %.0fW Hausdefizit ungedeckt (alle Speicher am Limit)",
                     rest_w)

        verbraucher_anteil: Dict[int, float] = {}
        rest_verbraucher_w = verbraucher_ziel_w
        for battery in reihenfolge:
            if not battery.uberschussverbraucher_versorgen:
                continue
            frei_w = kapazitaet[id(battery)] - haus_anteil.get(id(battery), 0.0)
            anteil_w = min(rest_verbraucher_w, max(frei_w, 0.0))
            verbraucher_anteil[id(battery)] = anteil_w
            rest_verbraucher_w -= anteil_w

        for battery in reihenfolge:
            battery.set_discharge_target(haus_anteil.get(id(battery), 0.0),
                                         verbraucher_anteil.get(id(battery), 0.0))

    @staticmethod
    def _discharge_order(kandidaten: List[BatteryDevice]) -> List[BatteryDevice]:
        """Strikt nach Entladepriorität (D-B17), klein = zuerst.

        sorted() ist stabil, damit entscheidet bei Gleichstand die Reihenfolge in
        der Add-on-Konfiguration. Der SoC spielt in der Reihenfolge bewusst keine
        Rolle – ein leerer Speicher fällt über entlade_kapazitaet_w() heraus.
        """
        return sorted(kandidaten, key=lambda b: b.entlade_priority)

    # ------------------------------------------------------------------
    # Prioritätskaskade
    # ------------------------------------------------------------------

    def _apply_priority_cascade(self, binary_devices: List[BinaryDevice]) -> None:
        sorted_b = sorted(binary_devices, key=lambda d: d.priority)

        # NB: Eine prioritätsbasierte Demotion (niedriger-priore Geräte sofort
        # abschalten, sobald ein höher-priores Gerät abschalten will) gibt es
        # bewusst NICHT mehr. Sie hätte ein niedriger-priores Gerät nur dann
        # zwangsweise ausgeschaltet, wenn es sich noch in seiner
        # Abschaltverzögerung befindet – und genau die soll IMMER gelten.
        # Das Abschalt-Timing wird daher ausschließlich von den Geräte-Guards
        # (Mindestlaufzeit + Abschaltverzögerung) in calculate_candidate
        # bestimmt.

        # Promotion: höher-priore Geräte dürfen nicht aus sein, während niedriger-priore an sind.
        # Zwangsgeräte (D-053) bleiben auf beiden Seiten außen vor: sie laufen
        # nicht wegen des Pools und brauchen selbst keine Promotion.
        for i, high in enumerate(sorted_b):
            if high.force_active:
                continue
            for low in sorted_b[i + 1:]:
                if low.final_on and not low.force_active:
                    if high.eligible and (high.actual_on or high.candidate_on):
                        high.final_on = True
                        high.reset_off_timer()

    # ------------------------------------------------------------------
    # One-Change-Limit
    # ------------------------------------------------------------------

    def _limit_one_change(self, binary_devices: List[BinaryDevice],
                          binary_immediate_off: bool) -> None:
        if binary_immediate_off:
            return

        # Zwangsgeräte zählen nicht gegen das Budget – sonst würde der
        # turn_offs-Zweig eine Zwangs-Einschaltung wieder zurücknehmen. Ein
        # Zwang-Ende ebenso wenig: sein Ausschalten wird nicht aufgeschoben.
        def regular(d: BinaryDevice) -> bool:
            return not d.force_active and not d.force_released

        turn_offs = [d for d in binary_devices if d.actual_on and not d.final_on and regular(d)]
        turn_ons  = [d for d in binary_devices if not d.actual_on and d.final_on and regular(d)]

        if len(turn_offs) + len(turn_ons) <= 1:
            return

        if turn_offs:
            # Unwichtigstes (höchste Prioritätszahl) schaltet zuerst ab
            for d in sorted(turn_offs, key=lambda d: d.priority, reverse=True)[1:]:
                d.final_on = True
            for d in turn_ons:
                d.final_on = False
        else:
            # Nur Einschaltungen: höchste Priorität (niedrigste Zahl) gewinnt
            for d in sorted(turn_ons, key=lambda d: d.priority)[1:]:
                d.final_on = False

    # ------------------------------------------------------------------
    # Debug-Logging
    # ------------------------------------------------------------------

    def _log_cycle(self, binary_devices: List[BinaryDevice],
                   pool_w: float, binary_immediate_off: bool, now_ts: float) -> None:
        for d in binary_devices:
            if d.actual_on != d.final_on:
                direction = "AUS→AN" if d.final_on else "AN→AUS"
                reason    = ("Zwang" if d.force_active
                             else "Zwang-Ende" if d.force_released
                             else "Mehrfachabschaltung" if binary_immediate_off and not d.final_on
                             else "desired" + ("=JA" if d.final_on else "=NEIN"))
                log.info("EMS [%s] %s  prio=%d  pool=%.0fW  %s",
                         d.id, direction, d.priority, pool_w, reason)
            elif d.actual_on and d.final_on and not d.desired_on:
                if d.in_min_runtime:
                    log.info("EMS [%s] BLEIBT AN  min_runtime schützt", d.id)
                elif d.candidate_on and d._off_since_ts > 0:
                    elapsed = now_ts - d._off_since_ts
                    log.info("EMS [%s] BLEIBT AN  off_delay läuft (%.0fs)", d.id, elapsed)
            elif (not d.actual_on and d.desired_on and not d.candidate_on
                  and d.on_delay_s > 0 and d._on_since_ts > 0):
                elapsed = now_ts - d._on_since_ts
                log.info("EMS [%s] BLEIBT AUS  on_delay läuft (%.0fs)", d.id, elapsed)

        for d in self._devices:
            if isinstance(d, BatteryDevice):
                netto_alt = d.lade_anforderung_w - d.entlade_anforderung_w
                netto_neu = d.new_lade_w - d.new_entlade_w
                if int(netto_neu) != int(netto_alt):
                    log.info("EMS [%s] %.0fW→%.0fW  soc=%.0f%%  betriebsart=%s  "
                             "ziel=%.0fW  pool=%.0fW",
                             d.id, netto_alt, netto_neu, d.soc_prozent,
                             d.new_betriebsart, d.entlade_ziel_w, pool_w)
            elif isinstance(d, ControllableDevice):
                if int(d.new_w) != int(d.anforderung_current_w):
                    log.info("EMS [%s] %.0fW→%.0fW  prio=%d  alloc=%.0fW  pool=%.0fW",
                             d.id, d.anforderung_current_w, d.new_w,
                             d.priority, d.alloc_w, pool_w)
