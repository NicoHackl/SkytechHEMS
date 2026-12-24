"""Abgleich mit Skytech Data Insight (D-065, Phasen P4 und P5; Vertrag 0.3).

Was hier entschieden wird – die Datenbank selbst spricht nur `insight_client`:

1. **Rollen:** welche HA-Sensoren das HEMS in Data Insight braucht, unter
   welcher Rolle. Fehlende werden angelegt, vorhandene übernommen, nicht mehr
   gebrauchte stillgelegt (Vertrag 0.3, „Verwaltete Sensoren“, „Rollen“).
   Leistungsrollen nur mit W, Zählerrollen nur mit kWh/Wh – sonst ein Hinweis.
2. **Preis- und PV-Läufe:** ein Preislauf, wenn sich die Kurve geändert hat; ein
   PV-Lauf stündlich oder bei geänderter Kurve, höchstens alle 15 min.
3. **Grundlast (D-075, Vertrag 0.6):** `hems.grundlast_w` je abgeschlossenem
   15-min-Slot aus Energie, geschrieben als gleicher Wert in jede der 15 Minuten.
   Dieselbe Rechnung füllt Lücken nach einem Ausfall (höchstens 10 Tage zurück).

Grundlast = (Zuwachs Gesamtzähler Hausverbrauch
             − Σ Energie der Geräte mit `energy_in_house`
             − Σ Ladeenergie + Σ Entladeenergie der Speicher mit `tariff_in_house_load`) / 15 min.
Nur echte Zähler zählen: ein als enthalten markiertes Gerät ohne Energiezähler macht die
Grundlast unbestimmbar. Wallboxen liefern ihre Energie über `hems.energie_<geraet>`.

Ein Fehler hier betrifft nur die Speicherung, nie den Regelzyklus und nie die
Anzeige des Preis- und Prognosemoduls.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from insight_client import InsightClient, InsightError, InsightSettings
from tariff import load_forecast
from tariff.analysis import FREIGABE_ENTITY, MANUELL_ENTITY, battery_switch_entity
from tariff.load_forecast import LoadForecast
from tariff.price_source import BERLIN, PriceCurve, format_berlin
from tariff.pv_source import PvCurve

log = logging.getLogger(__name__)

SLOT = timedelta(minutes=15)
MINUTE = timedelta(minutes=1)
# Grundlast je Minute (Vertrag 0.3). Erst so lange nach Minutenende rechnen:
# Data Insight braucht die Minutenwerte der Einzelsensoren.
MINUTE_DELAY = timedelta(minutes=2)
MAX_BACKFILL = timedelta(days=10)
# Je Takt höchstens so viel nachrechnen; je Schreibaufruf ein Tag (Grenze 10 000 Werte).
BACKFILL_PER_TICK = timedelta(days=2)
WRITE_CHUNK = timedelta(days=1)
MIN_COVERAGE = 0.8 * MINUTE.total_seconds()
# Selbstheilung: so weit zurück nach fehlenden Grundlast-Minuten suchen, so oft.
HEAL_WINDOW = timedelta(hours=24)
HEAL_INTERVAL_S = 15 * 60
MIN_SLOT_COVERAGE = 0.8 * SLOT.total_seconds()
POWER_UNITS = ("W",)
ENERGY_UNITS = ("kWh", "Wh")
RECONCILE_INTERVAL_S = 15 * 60
PV_RUN_INTERVAL_S = 60 * 60
PV_RUN_MIN_GAP_S = 15 * 60
PV_HORIZON = timedelta(hours=48)
GRUNDLAST_ROLE = "grundlast"
GRUNDLAST_ENTITY = "hems.grundlast_w"
LOAD_RUN_INTERVAL_S = 60 * 60
ANALYSIS_RUN_INTERVAL_S = 60 * 60
_ROLE_SUFFIX_RE = re.compile(r"^[a-z0-9_]+$")


@dataclass(frozen=True)
class RoleSpec:
    role: str
    entity_id: str
    name: str
    category: str
    quantity: str
    unit: Optional[str]
    source: str = "ha"
    counter: bool = False


@dataclass
class GrundlastTerm:
    """Ein Summand der Grundlast in Energie: Rolle, Vorzeichen und Art der Quelle.

    `counter` = HA-Zähler (Zuwachs je Minute in Wh oder kWh), `series` = HEMS-Reihe mit
    der Energie je Minute in Wh (`hems.energie_<geraet>`).
    """

    role: str
    sign: float
    kind: str = "counter"


@dataclass
class SyncStatus:
    konfiguriert: bool = False
    verbunden: bool = False
    host: Optional[str] = None
    grund: Optional[str] = None
    letzter_abgleich: Optional[str] = None
    rollen: List[Dict[str, Any]] = field(default_factory=list)
    hinweise: List[str] = field(default_factory=list)
    letzter_preislauf: Optional[str] = None
    letzter_pv_lauf: Optional[str] = None
    letzter_verbrauchslauf: Optional[str] = None
    letzte_auswertung: Optional[str] = None
    grundlast_bis: Optional[str] = None
    grundlast_grund: Optional[str] = None

    def as_dict(self) -> Dict[str, Any]:
        return {key: getattr(self, key) for key in self.__dataclass_fields__}


def _floor_minute(moment: datetime) -> datetime:
    return moment.astimezone(timezone.utc).replace(second=0, microsecond=0)


def _floor_slot(moment: datetime) -> datetime:
    moment = moment.astimezone(timezone.utc)
    return moment.replace(minute=moment.minute - moment.minute % 15, second=0, microsecond=0)


def _unit(states: Dict[str, Any], entity_id: str) -> Optional[str]:
    unit = ((states.get(entity_id) or {}).get("attributes") or {}).get("unit_of_measurement")
    return str(unit) if unit else None


def build_roles(options: Dict[str, Any], devices: List[Dict[str, Any]], states: Dict[str, Any]
                ) -> Tuple[List[RoleSpec], List[GrundlastTerm], List[str]]:
    """Rollen, Summanden der Grundlast und Hinweise aus Optionen und Geräten."""
    specs: List[RoleSpec] = []
    terms: List[GrundlastTerm] = []
    notes: List[str] = []

    def add(role: str, entity: str, name: str, category: str, quantity: str,
            units: Tuple[str, ...] = (), counter: bool = False) -> bool:
        """Rolle aufnehmen; mit `units` nur bei passender Einheit (unbekannte Einheit wird nicht geprüft)."""
        if not entity:
            return False
        unit = _unit(states, entity)
        if units and unit is not None and unit not in units:
            notes.append(f"{role}: {entity} hat die Einheit {unit}, erwartet {' oder '.join(units)} – "
                         "Rolle nicht zugeordnet")
            return False
        specs.append(RoleSpec(role, entity, name, category, quantity, unit, counter=counter))
        return True

    house = options.get("tariff_house_load_entity") or ""
    add("hausverbrauch", house, "HEMS Hausverbrauch", "verbraucher", "leistung", POWER_UNITS)
    add("pv_ist", options.get("pv_actual_entity") or "", "HEMS PV-Leistung", "pv", "leistung", POWER_UNITS)
    # Netzanschluss und Energiezähler (Vertrag 0.3): nur Datenerhebung.
    add("netz_leistung", options.get("tariff_grid_power_entity") or "", "HEMS Netzleistung", "netz", "leistung",
        POWER_UNITS)
    for role, key, name, category in (
            ("netz_bezug_energie", "tariff_grid_import_energy_entity", "HEMS Netzbezug Energie", "netz"),
            ("netz_einspeisung_energie", "tariff_grid_export_energy_entity", "HEMS Netzeinspeisung Energie", "netz"),
            ("pv_ist_energie", "pv_actual_energy_entity", "HEMS PV-Ertrag Energie", "pv"),
            ("hausverbrauch_energie", "tariff_house_load_energy_entity", "HEMS Hausverbrauch Energie",
             "verbraucher")):
        add(role, options.get(key) or "", name, category, "energie", ENERGY_UNITS, counter=True)
    add("preis", options.get("tariff_price_entity") or "", "HEMS Strompreis", "netz", "preis")
    add("pv_prognose_heute", options.get("pv_today_entity") or "", "HEMS PV-Prognose heute", "pv", "energie")
    add("pv_prognose_morgen", options.get("pv_tomorrow_entity") or "", "HEMS PV-Prognose morgen", "pv", "energie")
    add("pv_prognose_rest_heute", options.get("pv_today_remaining_entity") or "",
        "HEMS PV-Prognose Rest heute", "pv", "energie")

    house_energy = options.get("tariff_house_load_energy_entity") or ""
    grundlast_ok = bool(house_energy) and any(spec.role == "hausverbrauch_energie" for spec in specs)
    if not house_energy:
        notes.append("Ohne Gesamtzähler Hausverbrauch keine Grundlast")
    for device in devices:
        name = device.get("name") or ""
        label = device.get("label") or name
        if not _ROLE_SUFFIX_RE.match(name):
            notes.append(f"Gerät {name!r}: Name taugt nicht als Rollenbezeichner, übersprungen")
            grundlast_ok = False
            continue
        cls = device.get("class")
        in_house = device.get("energy_in_house", True) is not False
        # Leistungsrollen bleiben reine Datenerhebung; die Grundlast rechnet mit Energie.
        if cls == "controllable" and device.get("actual_power_entity"):
            add(f"verbraucher_ist:{name}", device["actual_power_entity"], f"HEMS {label} Istleistung",
                "verbraucher", "leistung", POWER_UNITS)
        elif cls == "binary":
            if device.get("power_actual_entity"):
                add(f"verbraucher_ist:{name}", device["power_actual_entity"], f"HEMS {label} Istleistung",
                    "verbraucher", "leistung", POWER_UNITS)
            else:
                add(f"verbraucher_schaltzustand:{name}", device.get("switch_entity") or "",
                    f"HEMS {label} Schaltzustand", "verbraucher", "zustand")
        if cls in ("controllable", "binary"):
            energy = device.get("energy_entity") or ""
            has_energy = bool(energy) and add(f"geraet_energie:{name}", energy, f"HEMS {label} Energie",
                                              "verbraucher", "energie", ENERGY_UNITS, counter=True)
            if in_house and has_energy:
                terms.append(GrundlastTerm(f"geraet_energie:{name}", -1.0))
            elif in_house:
                notes.append(f"Gerät {name!r} steckt im Gesamtzähler, hat aber keinen Energiezähler – "
                             "keine Grundlast")
                grundlast_ok = False
        elif cls == "wallbox" and in_house:
            terms.append(GrundlastTerm(f"energie:{name}", -1.0, kind="series"))
        elif cls == "battery":
            add(f"speicher_soc:{name}", device.get("soc_entity") or "", f"HEMS {label} Ladezustand",
                "speicher", "ladezustand")
            if device.get("power_entity"):
                add(f"speicher_leistung:{name}", device["power_entity"], f"HEMS {label} Leistung",
                    "speicher", "leistung", POWER_UNITS)
            charge = add(f"speicher_laden_energie:{name}", device.get("tariff_charge_energy_entity") or "",
                         f"HEMS {label} Laden Energie", "speicher", "energie", ENERGY_UNITS, counter=True)
            discharge = add(f"speicher_entladen_energie:{name}", device.get("tariff_discharge_energy_entity") or "",
                            f"HEMS {label} Entladen Energie", "speicher", "energie", ENERGY_UNITS, counter=True)
            if device.get("tariff_in_house_load"):
                if charge and discharge:
                    # Laden erhöht den Hausverbrauch, Entladen senkt ihn.
                    terms.append(GrundlastTerm(f"speicher_laden_energie:{name}", -1.0))
                    terms.append(GrundlastTerm(f"speicher_entladen_energie:{name}", 1.0))
                else:
                    notes.append(f"Speicher {name} steckt im Gesamtzähler, hat aber keine Lade- und "
                                 "Entladezähler – keine Grundlast")
                    grundlast_ok = False

    # Schalter des Netzladens (Phase P5): nur, wenn es die Helfer in HA gibt.
    for role, entity, name in (("schalter_netzladen_freigabe", FREIGABE_ENTITY, "HEMS Netzladen Freigabe"),
                               ("schalter_netzladen_manuell", MANUELL_ENTITY, "HEMS Netzladen manuell")):
        if entity in states:
            specs.append(RoleSpec(role, entity, name, "sonstiges", "zustand", None))
    batteries = [device for device in devices if device.get("class") == "battery"
                 and _ROLE_SUFFIX_RE.match(device.get("name") or "")]
    for device in batteries:
        entity = battery_switch_entity(device.get("entity_prefix") or device["name"])
        if entity in states:
            specs.append(RoleSpec(f"schalter_netzladen_erlaubt:{device['name']}", entity,
                                  f"HEMS {device.get('label') or device['name']} Netzladen erlaubt",
                                  "sonstiges", "zustand", None))

    # Eigene Reihen des HEMS (Vertrag „HEMS-eigene Messreihen“).
    if grundlast_ok:
        specs.append(RoleSpec(GRUNDLAST_ROLE, GRUNDLAST_ENTITY, "HEMS Grundlast", "verbraucher", "leistung",
                              "W", source="hems"))
    else:
        terms = []
    specs.append(RoleSpec("nutzbar", "hems.nutzbar_kwh", "HEMS Speicher nutzbar", "speicher", "energie",
                          "kWh", source="hems"))
    specs.append(RoleSpec("reichweite", "hems.reichweite_h", "HEMS Speicher Reichweite", "speicher", "sonstiges",
                          "h", source="hems"))
    specs.append(RoleSpec("netzladen_zulaessig", "hems.netzladen_zulaessig", "HEMS Netzladen zulässig",
                          "sonstiges", "zustand", None, source="hems"))
    # Zuteilungsrang je Gerät (seit 0.4) und Ladeenergie je Wallbox (seit 0.5) –
    # für die Herkunftssicht der Ladeenergie.
    for device in devices:
        name = device.get("name") or ""
        if not _ROLE_SUFFIX_RE.match(name):
            continue
        label = device.get("label") or name
        specs.append(RoleSpec(f"rang:{name}", f"hems.rang_{name}", f"HEMS {label} Zuteilungsrang",
                              "sonstiges", "sonstiges", None, source="hems"))
        if device.get("class") == "wallbox":
            specs.append(RoleSpec(f"energie:{name}", f"hems.energie_{name}", f"HEMS {label} Ladeenergie",
                                  "verbraucher", "energie", "Wh", source="hems"))
        # Steckt das Gerät im Gesamtzähler? (seit 0.6, für Grundlast und Herkunftssicht)
        if device.get("class") in ("controllable", "binary", "wallbox"):
            specs.append(RoleSpec(f"im_haus:{name}", f"hems.im_haus_{name}", f"HEMS {label} im Gesamtzähler",
                                  "sonstiges", "zustand", None, source="hems"))
    for device in batteries:
        specs.append(RoleSpec(f"netzladen_zulaessig:{device['name']}", f"hems.netzladen_zulaessig_{device['name']}",
                              f"HEMS {device.get('label') or device['name']} Netzladen zulässig",
                              "sonstiges", "zustand", None, source="hems"))
    return specs, terms, notes


def series_samples(analysis: Dict[str, Any]) -> Dict[str, Optional[float]]:
    """Momentanwerte der eigenen Reihen aus der Auswertung; None = kein Wert."""
    speicher = analysis.get("speicher") or {}
    kennzahlen = analysis.get("kennzahlen") or {}
    netz = analysis.get("netzladen") or {}
    samples: Dict[str, Optional[float]] = {
        "nutzbar": speicher.get("nutzbar_kwh"),
        "reichweite": kennzahlen.get("reichweite_h"),
        "netzladen_zulaessig": 1.0 if netz.get("zulaessig") else 0.0,
    }
    for entry in netz.get("je_speicher") or []:
        samples[f"netzladen_zulaessig:{entry['name']}"] = 1.0 if entry.get("zulaessig") else 0.0
    return samples


def _energy_wh(rows: Dict[datetime, Any], minutes: List[datetime], kind: str) -> Optional[float]:
    """Energie in Wh über die Minuten; None, wenn eine Minute fehlt oder unbrauchbar ist."""
    total = 0.0
    for minute in minutes:
        value = rows.get(minute)
        if value is None:
            return None
        if kind == "series":
            if value.mean is None:
                return None
            total += value.mean
        else:
            if value.growth is None or value.unit not in ENERGY_UNITS:
                return None
            total += value.growth * (1000.0 if value.unit == "kWh" else 1.0)
    return total


def compute_grundlast(values: Dict[str, Dict[datetime, Any]], terms: List[GrundlastTerm],
                      slots: List[datetime]) -> Tuple[List[datetime], List[float], Optional[str]]:
    """Grundlast je 15-min-Slot in W aus Energie (D-075).

    Ein Slot entfällt, wenn für eine seiner 15 Minuten der Gesamtzähler oder ein Summand
    fehlt. Rückgabe: Slot-Beginne und mittlere Leistung in W.
    """
    times: List[datetime] = []
    results: List[float] = []
    for slot in slots:
        minutes = [slot + MINUTE * index for index in range(15)]
        total = _energy_wh(values.get("hausverbrauch_energie", {}), minutes, "counter")
        if total is None:
            continue
        for term in terms:
            energy = _energy_wh(values.get(term.role, {}), minutes, term.kind)
            if energy is None:
                total = None
                break
            total += term.sign * energy
        if total is not None:
            times.append(slot)
            results.append(round(total * 4.0, 1))  # Wh je 15 min → mittlere Leistung in W
    return times, results, None


def _slot_minutes(times: List[datetime], results: List[float]) -> Tuple[List[datetime], List[float]]:
    """Jeder Slotwert in jede seiner 15 Minuten – Data Insight führt hems.* nicht fort."""
    minutes: List[datetime] = []
    values: List[float] = []
    for slot, value in zip(times, results):
        for index in range(15):
            minutes.append(slot + MINUTE * index)
            values.append(value)
    return minutes, values


class InsightSync:
    """Zustand des Abgleichs. `tick` wird im Takt des Preis- und Prognosemoduls gerufen."""

    def __init__(self, options: Dict[str, Any], devices: List[Dict[str, Any]],
                 resolve_host: Callable[[], Any], clock: Callable[[], float] = time.monotonic,
                 database: str = "skytech") -> None:
        self.options = options
        self._database = database
        self.devices = devices
        self._resolve_host = resolve_host
        self._clock = clock
        self.client: Optional[InsightClient] = None
        self.status = SyncStatus(konfiguriert=bool(options.get("insight_password")))
        if not self.status.konfiguriert:
            self.status.grund = "Kein Passwort für Data Insight eingetragen"
        self._role_ids: Dict[str, int] = {}
        self._terms: List[GrundlastTerm] = []
        self._last_reconcile: Optional[float] = None
        self._price_signature: Optional[Tuple] = None
        self._pv_signature: Optional[Tuple] = None
        self._last_pv_run: Optional[float] = None
        self.load_forecast: Optional[LoadForecast] = None
        self.load_reason: Optional[str] = ("Ohne Data Insight keine Verbrauchsprognose"
                                           if not self.status.konfiguriert else "Noch keine Prognose")
        self._last_load_run: Optional[float] = None
        self._last_load_day: Optional[date] = None
        self._last_analysis_run: Optional[float] = None
        self._runs_this_tick = False
        self._last_series_minute: Optional[datetime] = None
        self._grundlast_from: Optional[datetime] = None
        self._last_heal: Optional[float] = None

    async def close(self) -> None:
        if self.client is not None:
            await self.client.close()

    async def tick(self, now: datetime, states: Dict[str, Any],
                   price: Optional[PriceCurve], pv_curve: Optional[PvCurve],
                   pv_details: Dict[str, Optional[float]]) -> Dict[str, Any]:
        if not self.status.konfiguriert:
            return self.status.as_dict()
        try:
            await self._ensure_client()
            assert self.client is not None
            await self.client.connect()
            self.status.verbunden, self.status.grund = True, None
            if self._last_reconcile is None or self._clock() - self._last_reconcile >= RECONCILE_INTERVAL_S:
                await self._reconcile(states, now)
            self._runs_this_tick = False
            await self._write_price_run(price, now)
            await self._write_pv_run(pv_curve, pv_details, now)
            await self._write_grundlast(now)
            await self._heal_grundlast(now)
            await self._refresh_load_forecast(now)
        except InsightError as exc:
            self.status.verbunden, self.status.grund = False, str(exc)
            if self.load_forecast is None:
                self.load_reason = f"Data Insight nicht verbunden: {exc}"
            log.warning("Data Insight: %s", exc)
        return self.status.as_dict()

    async def record(self, now: datetime, analysis: Dict[str, Any],
                     ranks_before: Optional[Callable[[float], Optional[Dict[str, int]]]] = None,
                     energy_between: Optional[Callable[[float, float], Dict[str, float]]] = None
                     ) -> Dict[str, Any]:
        """Eigene Reihen je Minute und Auswertungslauf schreiben. Wirft nie.

        `ranks_before(ts)` liefert den Zuteilungsrang des letzten Regelzyklus vor
        `ts` (Vertrag 0.4); ohne ihn entfällt die Rangreihe.
        """
        if not self.status.konfiguriert or not self.status.verbunden or self.client is None:
            return self.status.as_dict()
        try:
            await self._record_series(now, analysis, ranks_before, energy_between)
            await self._write_analysis_run(now, analysis)
        except InsightError as exc:
            self.status.verbunden, self.status.grund = False, str(exc)
            log.warning("Data Insight: %s", exc)
        return self.status.as_dict()

    # ------------------------------------------------------------------

    async def _ensure_client(self) -> None:
        if self.client is not None:
            return
        host = self.options.get("insight_host") or "auto"
        if host == "auto":
            host = await self._resolve_host()
            if not host:
                raise InsightError("Skytech Data Insight ist nicht installiert oder nicht gefunden")
        self.status.host = host
        self.client = InsightClient(InsightSettings(
            host=host, port=int(self.options.get("insight_port") or 5432),
            password=str(self.options.get("insight_password") or ""), database=self._database))

    async def _reconcile(self, states: Dict[str, Any], now: datetime) -> None:
        assert self.client is not None
        specs, terms, notes = build_roles(self.options, self.devices, states)
        current = await self.client.current_assignments()
        managed = await self.client.managed_sensor_ids()
        role_ids: Dict[str, int] = {}
        for spec in specs:
            sensor_id = await self.client.ensure_sensor(spec.entity_id, None, spec.name, spec.category,
                                                        spec.quantity, spec.unit, spec.source, spec.counter)
            if current.get(spec.role, (None, None))[0] != sensor_id:
                await self.client.assign(spec.role, sensor_id)
            role_ids[spec.role] = sensor_id
        used = set(role_ids.values())
        for sensor_id, active in managed.items():
            if active and sensor_id not in used:
                await self.client.deactivate_sensor(sensor_id)
        self._role_ids, self._terms = role_ids, terms
        self._last_reconcile = self._clock()
        self.status.rollen = [{"rolle": spec.role, "entity": spec.entity_id, "sensor_id": role_ids[spec.role]}
                              for spec in specs]
        self.status.hinweise = notes
        self.status.letzter_abgleich = format_berlin(now, with_seconds=True)

    async def _write_price_run(self, price: Optional[PriceCurve], now: datetime) -> None:
        if price is None or not price.valid or not price.slots:
            return
        signature = tuple((slot.start, slot.price) for slot in price.slots)
        if signature == self._price_signature:
            return
        assert self.client is not None
        if self._price_signature is None:
            # Nach einem Neustart: steht genau diese Kurve schon in Data Insight, kein zweiter Lauf.
            stored = await self.client.price_values(price.slots[0].start, price.slots[-1].end)
            if all(abs(stored.get(slot.start, float("nan")) - slot.price) < 1e-9 for slot in price.slots):
                self._price_signature = signature
                return
        entity = self.options.get("tariff_price_entity") or ""
        await self.client.write_run(
            kind="preis", source=entity, created=now, raster_min=int(price.raster_min or 15),
            valid_from=price.slots[0].start, valid_until=price.slots[-1].end, unit="€/kWh", method=None,
            details={"entity": entity}, times=[slot.start for slot in price.slots],
            values=[slot.price for slot in price.slots])
        self._price_signature = signature
        self._runs_this_tick = True
        self.status.letzter_preislauf = format_berlin(now, with_seconds=True)

    async def _write_pv_run(self, curve: Optional[PvCurve], details: Dict[str, Optional[float]],
                            now: datetime) -> None:
        if curve is None or not curve.valid or curve.raster_min != 15:
            return
        start = _floor_slot(now)
        slots = [slot for slot in curve.slots if start <= slot.start < start + PV_HORIZON]
        if not slots:
            return
        signature = tuple((slot.start, slot.watts, slot.p10, slot.p90) for slot in slots)
        since = None if self._last_pv_run is None else self._clock() - self._last_pv_run
        changed = signature != self._pv_signature
        if since is not None and (since < PV_RUN_MIN_GAP_S or (not changed and since < PV_RUN_INTERVAL_S)):
            return
        assert self.client is not None
        entity = self.options.get("pv_curve_entity") or ""
        await self.client.write_run(
            kind="pv", source=entity, created=now, raster_min=15, valid_from=slots[0].start,
            valid_until=slots[-1].start + SLOT, unit="W", method=None,
            details={"entity": entity, "ist_rolle": "pv_ist", "heute_kwh": details.get("heute"),
                     "morgen_kwh": details.get("morgen"), "rest_heute_kwh": details.get("rest_heute")},
            times=[slot.start for slot in slots], values=[slot.watts for slot in slots],
            p10=[slot.p10 for slot in slots], p90=[slot.p90 for slot in slots])
        self._pv_signature, self._last_pv_run = signature, self._clock()
        self._runs_this_tick = True
        self.status.letzter_pv_lauf = format_berlin(now, with_seconds=True)

    async def _write_grundlast(self, now: datetime) -> None:
        sensor_id = self._role_ids.get(GRUNDLAST_ROLE)
        if sensor_id is None:
            self.status.grundlast_grund = "Grundlast nicht konfiguriert"
            return
        assert self.client is not None
        # Letzter vollständiger Slot: sein Ende liegt mindestens MINUTE_DELAY zurück.
        stop = _floor_slot(now - MINUTE_DELAY)
        if self._grundlast_from is None:
            last = await self.client.last_minute(GRUNDLAST_ROLE)
            if last is not None:
                self.status.grundlast_bis = format_berlin(_floor_slot(last) + SLOT)
            self._grundlast_from = (_floor_slot(last) + SLOT) if last is not None else _floor_slot(now - MAX_BACKFILL)
        start = max(self._grundlast_from, _floor_slot(now - MAX_BACKFILL))
        stop = min(stop, start + BACKFILL_PER_TICK)
        roles = ["hausverbrauch_energie"] + [term.role for term in self._terms]
        chunk = start
        while chunk < stop:
            chunk_end = min(chunk + WRITE_CHUNK, stop)
            values = await self.client.role_values(roles, chunk, chunk_end, minutes=True)
            slots = []
            moment = chunk
            while moment < chunk_end:
                slots.append(moment)
                moment += SLOT
            times, results, reason = compute_grundlast(values, self._terms, slots)
            self.status.grundlast_grund = reason
            if times:
                await self.client.write_values(sensor_id, *_slot_minutes(times, results))
                self.status.grundlast_bis = format_berlin(times[-1] + SLOT)
            chunk = chunk_end
        # Auch Slots ohne Ergebnis gelten als bearbeitet; der jüngste bleibt offen, weil
        # Zähler noch nachgeliefert werden können. Lücken füllt `_heal_grundlast`.
        self._grundlast_from = max(start, stop - SLOT)

    async def _heal_grundlast(self, now: datetime) -> None:
        """Fehlende Grundlast-Slots der letzten 24 h nachrechnen (z. B. nach nachgeladener Lücke)."""
        sensor_id = self._role_ids.get(GRUNDLAST_ROLE)
        if sensor_id is None or self._grundlast_from is None:
            return
        if self._last_heal is not None and self._clock() - self._last_heal < HEAL_INTERVAL_S:
            return
        self._last_heal = self._clock()
        assert self.client is not None
        end = self._grundlast_from
        start = max(_floor_slot(now - HEAL_WINDOW), end - HEAL_WINDOW)
        if start >= end:
            return
        roles = [GRUNDLAST_ROLE, "hausverbrauch_energie"] + [term.role for term in self._terms]
        values = await self.client.role_values(roles, start, end, minutes=True)
        present = {moment for moment, value in values.get(GRUNDLAST_ROLE, {}).items()
                   if value.count is None or value.count > 0}
        missing = []
        moment = start
        while moment < end:
            if moment not in present:
                missing.append(moment)
            moment += SLOT
        times, results, _ = compute_grundlast(values, self._terms, missing)
        if times:
            written = await self.client.write_values(sensor_id, *_slot_minutes(times, results))
            if written:
                log.info("Grundlast: %d fehlende Slots nachgerechnet.", len(times))

    # ------------------------------------------------------------------
    # Phase P5: Verbrauchsprognose, eigene Reihen, Auswertungslauf
    # ------------------------------------------------------------------

    async def _refresh_load_forecast(self, now: datetime) -> None:
        # Stündlich und zusätzlich zum Berliner Tageswechsel, damit „morgen“ sofort voll im Horizont liegt.
        day = now.astimezone(BERLIN).date()
        if (self._last_load_run is not None and self._clock() - self._last_load_run < LOAD_RUN_INTERVAL_S
                and day == self._last_load_day):
            return
        assert self.client is not None
        values = await self.client.role_values([GRUNDLAST_ROLE], now - load_forecast.HISTORY, now)
        history = {slot: value.mean for slot, value in values.get(GRUNDLAST_ROLE, {}).items()
                   if value.mean is not None and value.coverage_s >= MIN_SLOT_COVERAGE}
        result = load_forecast.forecast(history, now)
        self.load_forecast, self.load_reason = result, result.reason
        self._last_load_run, self._last_load_day = self._clock(), day
        if not result.valid:
            return
        await self.client.write_run(
            kind="verbrauch", source=f"hems:{load_forecast.METHOD}", created=now, raster_min=15,
            valid_from=result.slots[0].start, valid_until=result.slots[-1].start + SLOT, unit="W",
            method=load_forecast.METHOD,
            details={"ist_rolle": GRUNDLAST_ROLE, "historie_tage": result.history_days,
                     "parameter": load_forecast.PARAMETERS},
            times=[slot.start for slot in result.slots], values=[slot.p50 for slot in result.slots],
            p10=[slot.p10 for slot in result.slots], p90=[slot.p90 for slot in result.slots])
        self._runs_this_tick = True
        self.status.letzter_verbrauchslauf = format_berlin(now, with_seconds=True)

    async def _record_series(self, now: datetime, analysis: Dict[str, Any],
                             ranks_before: Optional[Callable[[float], Optional[Dict[str, int]]]] = None,
                             energy_between: Optional[Callable[[float, float], Dict[str, float]]] = None
                             ) -> None:
        """Momentanwert je Takt (60 s) zum Minutenbeginn (Vertrag 0.4); fehlende Takte bleiben Lücken."""
        minute = _floor_minute(now)
        if minute == self._last_series_minute:
            return
        assert self.client is not None
        samples = series_samples(analysis)
        ranks = ranks_before(minute.timestamp()) if ranks_before is not None else None
        for rank_device, rank in (ranks or {}).items():
            samples[f"rang:{rank_device}"] = float(rank)
        for device in self.devices:
            if device.get("class") in ("controllable", "binary", "wallbox"):
                samples[f"im_haus:{device.get('name')}"] = 0.0 if device.get("energy_in_house") is False else 1.0
        # Energie der gerade abgeschlossenen Minute (Vertrag 0.5), datiert auf ihren Beginn.
        if energy_between is not None:
            previous = minute - timedelta(minutes=1)
            for device_id, wh in energy_between(previous.timestamp(), minute.timestamp()).items():
                sensor_id = self._role_ids.get(f"energie:{device_id}")
                if sensor_id is not None:
                    await self.client.write_values(sensor_id, [previous], [round(float(wh), 3)])
        for role, value in samples.items():
            sensor_id = self._role_ids.get(role)
            if sensor_id is not None and value is not None:
                await self.client.write_values(sensor_id, [minute], [round(float(value), 3)])
        self._last_series_minute = minute

    async def _write_analysis_run(self, now: datetime, analysis: Dict[str, Any]) -> None:
        figures = analysis.get("kennzahlen") or {}
        speicher = analysis.get("speicher") or {}
        if not figures:
            return
        due = (self._last_analysis_run is None or self._runs_this_tick
               or self._clock() - self._last_analysis_run >= ANALYSIS_RUN_INTERVAL_S)
        if not due:
            return
        assert self.client is not None
        median = speicher.get("median") or {}
        details = {
            **figures,
            "nutzbar_kwh": speicher.get("nutzbar_kwh"),
            "reichweite_bis": {key: (speicher.get(key) or {}).get("bis_iso")
                               for key in ("median", "vorsichtig", "zuversichtlich")},
            "netzladen_zulaessig": (analysis.get("netzladen") or {}).get("zulaessig"),
        }
        start = _floor_slot(now)
        horizon = median.get("horizont_bis_iso")
        end = datetime.fromisoformat(horizon) if horizon else start + timedelta(hours=48)
        await self.client.write_run(
            kind="auswertung", source="hems:kennzahlen", created=now, raster_min=15,
            valid_from=start, valid_until=max(end, start + SLOT), unit="kWh", method="kennzahlen_v1",
            details=details, times=[], values=[])
        self._last_analysis_run = self._clock()
        self.status.letzte_auswertung = format_berlin(now, with_seconds=True)
