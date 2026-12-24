"""Reichweite, Kennzahlen und Netzlade-Freigabe (D-065, Phase P5) – reine Anzeige.

Alles hier ist Datenerhebung für die spätere Steuerung (Plan §12). Es schaltet
nichts und fließt in keine Regelentscheidung ein.

* **Speicher:** SoC, Grenzen und Ladeleistung kommen aus dem Status des letzten
  Regelzyklus, Kapazität und Wirkungsgrade aus der Gerätekonfiguration.
* **Reichweite:** Vorausrechnung je 15-min-Slot: Defizit (Grundlast − PV)
  entlädt, Überschuss lädt (bis voll). Dreimal gerechnet: Median, vorsichtig
  (Verbrauch p90, PV p10) und zuversichtlich (Verbrauch p10, PV p90). Alle
  Speicher zählen als ein Gesamtspeicher; Laden höchstens mit der Summe ihrer
  Ladeleistungen.
* **Ladefenster:** günstigster zusammenhängender Block aus noch nicht begonnenen Slots vor
  dem Leerlaufen. Reicht der
  Speicher nicht bis zu einem Block (leer oder fast leer), gilt als Frist der nächste
  PV-Überschuss bzw. das Horizontende. Die Blocklänge deckt den Netzbezug bis zum
  PV-Überschuss, höchstens die freie Kapazität, samt Lade- und Entladeverlust und der
  Reserve bis zum Entladeboden, falls der SoC darunter liegt. Sie wird nie
  kürzer als der Bedarf; sinkt er, bleibt sie, bis er anderthalb Slots darunter liegt –
  sonst springt das Fenster im Minutentakt. Passt die gedämpfte Länge nicht mehr vor die
  Frist, zählt die tatsächlich nötige. Es laden nur Speicher mit Ladeleistung und ohne wirksame
  Sperre laut Zyklusstatus, jeder mit eigener Leistung samt Ladestufen bis zu seiner Grenze; die
  Blocklänge ist die kürzeste Zeit, in der sie zusammen den Bedarf liefern. Kann keiner etwas
  aufnehmen, gibt es kein Fenster.
* **Netzladen zulässig** = Freigabe UND (Manuell ODER PV zu wenig); je Speicher
  zusätzlich dessen Schalter. „PV zu wenig“ ist bis zur Entscheidung über die
  Steuerungslogik immer unbekannt und damit falsch (Plan E-18).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from tariff.load_forecast import SLOT, LoadForecast
from tariff.price_source import BERLIN, PriceCurve, PriceSlot, end_of_tomorrow, format_berlin, upcoming
from tariff.pv_source import PvCurve

FREIGABE_ENTITY = "input_boolean.ems_netzladen_freigabe"
MANUELL_ENTITY = "input_boolean.ems_netzladen_manuell"
DEFAULT_EFFICIENCY = 0.92


def battery_switch_entity(prefix: str) -> str:
    return f"input_boolean.ems_{prefix}_netzladen_erlaubt"


def start_of_day(now: datetime) -> datetime:
    """Beginn des Berliner Kalendertags von `now`."""
    day = now.astimezone(BERLIN).date()
    return datetime(day.year, day.month, day.day, tzinfo=BERLIN)


def end_of_today(now: datetime) -> datetime:
    return start_of_day(start_of_day(now) + timedelta(hours=36))


def block_slots(hours_needed: Optional[float], raster_h: float, previous_h: Optional[float]) -> int:
    """Blocklänge in Slots, nie kürzer als der Bedarf.

    Steigt der Bedarf, gilt sofort die längere Länge. Sinkt er, bleibt die vorige Länge, bis der
    Bedarf anderthalb Slots darunter liegt – so springt der Block nicht an der Rundungsgrenze hin
    und her.
    """
    if not hours_needed or raster_h <= 0:
        return 1
    raw = hours_needed / raster_h
    needed = max(1, math.ceil(raw - 1e-9))
    if previous_h:
        previous = previous_h / raster_h
        whole = round(previous)
        if abs(previous - whole) < 1e-9 and whole >= needed and whole - raw < 1.5:
            return int(whole)
    return needed


@dataclass(frozen=True)
class BatteryInfo:
    name: str
    label: str
    prefix: str
    valid: bool
    reason: Optional[str]
    soc: float = 0.0
    soc_min: float = 0.0
    soc_max: float = 100.0
    capacity_kwh: float = 0.0
    charge_kw: float = 0.0
    eta_charge: float = DEFAULT_EFFICIENCY
    eta_discharge: float = DEFAULT_EFFICIENCY
    # Wirksame Ladesperre laut Zyklusstatus (Freigabe, SoC-Sperre, Ladestufe 0 W …).
    charge_locked: bool = False
    # Aktive Ladestufen als (SoC-Schwelle %, Grenze kW); es gilt die strengste erreichte (D-056).
    stages: Tuple[Tuple[float, float], ...] = ()

    @property
    def usable_kwh(self) -> float:
        return max(self.soc - self.soc_min, 0.0) / 100 * self.capacity_kwh * self.eta_discharge

    @property
    def usable_max_kwh(self) -> float:
        return max(self.soc_max - self.soc_min, 0.0) / 100 * self.capacity_kwh * self.eta_discharge


def batteries_from(cycle_status: Dict[str, Any], devices: List[Dict[str, Any]]) -> List[BatteryInfo]:
    """Speicher aus dem Zyklusstatus und der Gerätekonfiguration."""
    config = {device.get("name"): device for device in devices if device.get("class") == "battery"}
    result: List[BatteryInfo] = []
    for entry in (cycle_status or {}).get("devices") or []:
        if entry.get("type") != "battery":
            continue
        name = entry.get("id") or ""
        device = config.get(name, {})
        label = entry.get("label") or name
        prefix = entry.get("entity_prefix") or name
        capacity = float(device.get("capacity_kwh") or entry.get("capacity_kwh") or 0.0)
        if capacity <= 0:
            result.append(BatteryInfo(name, label, prefix, False, "Kapazität nicht konfiguriert (capacity_kwh)"))
            continue
        if not entry.get("sensoren_gueltig", True):
            result.append(BatteryInfo(name, label, prefix, False, "SoC oder Leistung ungültig"))
            continue
        result.append(BatteryInfo(
            name, label, prefix, True, None,
            soc=float(entry.get("soc_prozent") or 0.0),
            soc_min=float(entry.get("soc_min_prozent") or 0.0),
            soc_max=float(entry.get("soc_max_prozent") or 100.0),
            capacity_kwh=capacity,
            charge_kw=float(entry.get("max_ladeleistung_w") or 0.0) / 1000,
            eta_charge=float(device.get("tariff_efficiency_charge") or DEFAULT_EFFICIENCY),
            eta_discharge=float(device.get("tariff_efficiency_discharge") or DEFAULT_EFFICIENCY),
            charge_locked=_charge_locked(entry),
            stages=tuple((float(stage.get("soc_prozent") or 0.0), float(stage.get("max_w") or 0.0) / 1000)
                         for stage in entry.get("ladestufen") or [] if stage.get("aktiv")),
        ))
    return result


# Sperrgründe des Ladepfads (`lade_blockiert_grund`), die das Laden wirklich verhindern. Nicht dabei:
# ein ungültiger Sensor (dann ist der Speicher ohnehin ungültig) und die Hausleistungsbilanz, ein
# kurzzeitiger Messfehler der Überschussregelung.
CHARGE_LOCKS = frozenset({"nicht_freigegeben", "geraet_laden_gesperrt", "betriebsart", "laden_gesperrt",
                          "wr_derating", "soc_max", "ladestufe"})


def _charge_locked(entry: Dict[str, Any]) -> bool:
    """Wirksame Ladesperre: zulässige Ladeleistung 0 W oder ein sperrender Grund im Zyklusstatus."""
    limit = entry.get("lade_limit_w")
    return (limit is not None and float(limit) <= 0) or entry.get("lade_blockiert_grund") in CHARGE_LOCKS


# ---------------------------------------------------------------------------
# Laden je Speicher: eigene Leistung, Ladestufen, Grenze
# ---------------------------------------------------------------------------

def _charge_power_kw(battery: BatteryInfo, soc: float) -> float:
    return min([battery.charge_kw] + [limit for threshold, limit in battery.stages if soc >= threshold])


def _usable_at(battery: BatteryInfo, soc: float) -> float:
    return max(soc - battery.soc_min, 0.0) / 100 * battery.capacity_kwh * battery.eta_discharge


def charge_after(battery: BatteryInfo, hours: float) -> Tuple[float, float]:
    """(SoC, Netzenergie kWh) nach `hours` Laden mit voller zulässiger Leistung, stückweise über die
    Ladestufen bis `soc_max` oder bis zu einer Stufe mit 0 W."""
    soc, left, grid = battery.soc, max(hours, 0.0), 0.0
    bounds = sorted({threshold for threshold, _ in battery.stages if battery.soc < threshold < battery.soc_max}
                    | {battery.soc_max})
    for bound in bounds:
        if soc >= bound:
            continue
        power = _charge_power_kw(battery, soc)
        if power <= 0 or left <= 0:
            break
        segment_h = (bound - soc) / 100 * battery.capacity_kwh / (power * battery.eta_charge)
        if left <= segment_h:
            soc += left * power * battery.eta_charge / battery.capacity_kwh * 100
            grid += left * power
            left = 0.0
            break
        soc, grid, left = bound, grid + segment_h * power, left - segment_h
    return soc, grid


def charge_gain_kwh(battery: BatteryInfo, hours: float) -> float:
    """Nutzbare Energie, die `hours` Laden dazubringt; unter dem Boden zählt erst das Auffüllen."""
    return _usable_at(battery, charge_after(battery, hours)[0]) - battery.usable_kwh


def charge_free_kwh(battery: BatteryInfo) -> float:
    """Nutzbare Energie, die der Speicher noch aufnehmen kann (bis soc_max oder Stufe mit 0 W)."""
    return charge_gain_kwh(battery, math.inf)


def charge_hours(batteries: List[BatteryInfo], needed_kwh: float) -> Optional[float]:
    """Kürzeste Ladezeit, in der alle Speicher gleichzeitig, jeder mit eigener Kurve, `needed_kwh`
    nutzbar liefern. Die Suche endet am ausreichenden Rand, nie darunter."""
    if needed_kwh <= 0:
        return 0.0

    def enough(hours: float) -> bool:
        return sum(charge_gain_kwh(battery, hours) for battery in batteries) >= needed_kwh - 1e-9

    high = 1.0
    while not enough(high):
        high *= 2
        if high > 10_000:
            return None
    low = 0.0
    for _ in range(60):
        middle = (low + high) / 2
        if enough(middle):
            high = middle
        else:
            low = middle
    return high


def _switch(states: Dict[str, Any], entity: str) -> Tuple[bool, bool]:
    """(an, vorhanden). Fehlt der Helfer oder ist er nicht auswertbar: aus."""
    state = states.get(entity)
    if state is None:
        return False, False
    return str(state.get("state")) == "on", True


# ---------------------------------------------------------------------------
# Reichweite
# ---------------------------------------------------------------------------

def _pv_watts(curve: Optional[PvCurve], moment: datetime, attr: str) -> Optional[float]:
    if curve is None or not curve.valid or curve.raster_min is None:
        return None
    step = timedelta(minutes=curve.raster_min)
    for slot in curve.slots:
        if slot.start <= moment < slot.start + step:
            value = getattr(slot, attr) if attr != "watts" else slot.watts
            return slot.watts if value is None else value
    return None


@dataclass
class Reach:
    until: Optional[datetime]      # None = reicht über den Horizont
    horizon_end: datetime
    pv_kwh: float                  # PV-Prognose von jetzt bis `until` bzw. Horizontende
    deficit_after_kwh: float       # Netzbezug nach dem Leerlaufen bis zum nächsten Überschuss
    next_surplus: Optional[datetime]


def simulate(now: datetime, start_kwh: float, max_kwh: float, eta_in: float, load: LoadForecast,
             pv: Optional[PvCurve], load_attr: str = "p50", pv_attr: str = "watts",
             charge_kw: Optional[float] = None) -> Optional[Reach]:
    """Vorausrechnung des Gesamtspeichers; None, wenn keine Prognose vorliegt."""
    if not load.valid or not load.slots:
        return None
    energy = start_kwh
    until: Optional[datetime] = None
    pv_kwh = 0.0
    deficit_after = 0.0
    next_surplus: Optional[datetime] = None
    horizon_end = load.slots[-1].start + SLOT
    simulated = False
    for slot in load.slots:
        begin = max(slot.start, now)
        hours = (slot.start + SLOT - begin).total_seconds() / 3600
        if hours <= 0:
            continue
        pv_w = _pv_watts(pv, slot.start, pv_attr)
        if pv_w is None:
            horizon_end = slot.start
            break
        simulated = True
        load_w = getattr(slot, load_attr)
        net_kwh = (load_w - pv_w) * hours / 1000
        if until is None:
            pv_kwh += pv_w * hours / 1000
            if net_kwh > 0:
                if energy - net_kwh < 0:
                    until = begin + timedelta(hours=hours * energy / net_kwh) if net_kwh else begin
                    deficit_after += net_kwh - energy
                    energy = 0.0
                else:
                    energy -= net_kwh
            else:
                surplus_kwh = -net_kwh if charge_kw is None else min(-net_kwh, charge_kw * hours)
                energy = min(max_kwh, energy + surplus_kwh * eta_in)
        else:
            if net_kwh < 0:
                next_surplus = slot.start
                break
            deficit_after += net_kwh
    if not simulated:
        return None
    # Ungerundet: die Blocklänge rechnet damit weiter, gerundet wird erst für die Anzeige.
    return Reach(until, horizon_end, pv_kwh, deficit_after, next_surplus)


def first_surplus(now: datetime, load: LoadForecast, pv: Optional[PvCurve]) -> Optional[datetime]:
    for slot in load.slots:
        if slot.start + SLOT <= now:
            continue
        pv_w = _pv_watts(pv, slot.start, "watts")
        if pv_w is not None and pv_w > slot.p50:
            return slot.start
    return None


# ---------------------------------------------------------------------------
# Preisfenster
# ---------------------------------------------------------------------------

def cheapest_block(slots: List[PriceSlot], count: int, until: Optional[datetime]) -> Optional[Dict[str, Any]]:
    """Günstigster zusammenhängender Block aus `count` Slots, der vor `until` endet."""
    candidates = [slot for slot in slots if until is None or slot.end <= until]
    if count <= 0 or len(candidates) < count:
        return None
    best: Optional[Tuple[float, int]] = None
    for index in range(len(candidates) - count + 1):
        block = candidates[index:index + count]
        if any(block[i].end != block[i + 1].start for i in range(count - 1)):
            continue
        mean = sum(slot.price for slot in block) / count
        if best is None or mean < best[0]:
            best = (mean, index)
    if best is None:
        return None
    block = candidates[best[1]:best[1] + count]
    return {"von": format_berlin(block[0].start), "bis": format_berlin(block[-1].end),
            "von_iso": block[0].start.isoformat(), "bis_iso": block[-1].end.isoformat(),
            "slots": count, "preis_mittel": round(best[0], 5)}


# ---------------------------------------------------------------------------
# Gesamtauswertung
# ---------------------------------------------------------------------------

def _iso(moment: Optional[datetime]) -> Optional[str]:
    return moment.isoformat() if moment else None


def _text(moment: Optional[datetime]) -> Optional[str]:
    return format_berlin(moment) if moment else None


def analyse(now: datetime, *, cycle_status: Dict[str, Any], devices: List[Dict[str, Any]],
            states: Dict[str, Any], price: Optional[PriceCurve], pv: Optional[PvCurve],
            load: Optional[LoadForecast], load_reason: Optional[str],
            previous_block_h: Optional[float] = None) -> Dict[str, Any]:
    """Alle Anzeigen von Phase P5 als ein Objekt (Teil von `api/tariff/status`)."""
    batteries = batteries_from(cycle_status, devices)
    valid_batteries = [battery for battery in batteries if battery.valid]
    usable = sum(battery.usable_kwh for battery in valid_batteries)
    usable_max = sum(battery.usable_max_kwh for battery in valid_batteries)
    capacity = sum(battery.capacity_kwh for battery in valid_batteries)
    eta_in = (sum(battery.eta_charge * battery.eta_discharge * battery.capacity_kwh for battery in valid_batteries)
              / capacity) if capacity else DEFAULT_EFFICIENCY ** 2
    charge_kw = sum(battery.charge_kw for battery in valid_batteries)

    # Verbrauchsprognose
    load_view: Dict[str, Any] = {"gueltig": bool(load and load.valid), "grund": load_reason}
    if load is not None:
        load_view.update({"methode": "profil_v1", "historie_tage": load.history_days,
                          "erstellt": _text(load.created)})
        if load.valid:
            until_tomorrow = end_of_tomorrow(now)
            load_view.update({
                "bis_ende_morgen_kwh": round(load.energy_kwh(now, until_tomorrow), 2),
                "naechste_24h_kwh": round(load.energy_kwh(now, now + timedelta(hours=24)), 2),
                "naechste_24h_p10_kwh": round(load.energy_kwh(now, now + timedelta(hours=24), "p10"), 2),
                "naechste_24h_p90_kwh": round(load.energy_kwh(now, now + timedelta(hours=24), "p90"), 2),
                "aktuell_w": (current.p50 if (current := load.slot_at(now)) else None),
            })
            # Für den HA-Sensor: ändert sich nur mit einer neuen Prognose (stündlich) oder zum Tageswechsel,
            # nicht jede Minute – Bezugspunkt ist die Erstellung, nicht `now`.
            today_start = start_of_day(now)
            reference = max(load.created or now, today_start)
            horizon_end = load.slots[-1].start + SLOT
            tomorrow_start, tomorrow_end = end_of_today(now), end_of_tomorrow(now)
            tomorrow_ok = horizon_end >= tomorrow_end
            load_view.update({
                "rest_heute_kwh": round(load.energy_kwh(reference, end_of_today(now)), 2),
                "morgen_kwh": round(load.energy_kwh(tomorrow_start, tomorrow_end), 2) if tomorrow_ok else None,
                "morgen_p10_kwh": (round(load.energy_kwh(tomorrow_start, tomorrow_end, "p10"), 2)
                                   if tomorrow_ok else None),
                "morgen_p90_kwh": (round(load.energy_kwh(tomorrow_start, tomorrow_end, "p90"), 2)
                                   if tomorrow_ok else None),
            })
            load_view["grund"] = None

    # Reichweite
    reach_view: Dict[str, Any] = {
        "nutzbar_kwh": round(usable, 2), "nutzbar_max_kwh": round(usable_max, 2),
        "je_speicher": [{"name": b.name, "label": b.label, "gueltig": b.valid, "grund": b.reason,
                         "soc_prozent": b.soc if b.valid else None,
                         "nutzbar_kwh": round(b.usable_kwh, 2) if b.valid else None,
                         "ladeleistung_kw": round(b.charge_kw, 2) if b.valid else None}
                        for b in batteries],
    }
    reaches: Dict[str, Optional[Reach]] = {}
    if load is not None and load.valid and pv is not None and pv.valid and valid_batteries:
        reaches = {
            "median": simulate(now, usable, usable_max, eta_in, load, pv, "p50", "watts", charge_kw),
            "vorsichtig": simulate(now, usable, usable_max, eta_in, load, pv, "p90", "p10", charge_kw),
            "zuversichtlich": simulate(now, usable, usable_max, eta_in, load, pv, "p10", "p90", charge_kw),
        }
    for key, reach in reaches.items():
        reach_view[key] = None if reach is None else {
            "bis": _text(reach.until), "bis_iso": _iso(reach.until),
            "ueber_horizont": reach.until is None, "horizont_bis": _text(reach.horizon_end),
            "horizont_bis_iso": _iso(reach.horizon_end),
            # Stunden ab jetzt; über den Horizont hinaus die Stunden bis zum Horizontende (Mindestwert).
            "stunden": round(max(((reach.until or reach.horizon_end) - now).total_seconds() / 3600, 0.0), 2),
        }
    median = reaches.get("median")
    if not valid_batteries:
        reach_view["grund"] = "Kein Speicher mit Kapazität und gültigen Messwerten"
    elif load is None or not load.valid:
        reach_view["grund"] = "Ohne Verbrauchsprognose keine Reichweite"
    elif pv is None or not pv.valid:
        reach_view["grund"] = "Ohne PV-Prognose keine Reichweite"
    elif median is None:
        reach_view["grund"] = "Keine Vorausrechnung möglich"
    else:
        reach_view["grund"] = None

    # Kennzahlen (Plan 5.7)
    figures: Dict[str, Any] = {}
    coming = upcoming(price, now) if price is not None and price.valid else []
    if median is not None:
        limit = median.until or median.horizon_end
        surplus = first_surplus(now, load, pv) if load is not None else None
        # Bedarf: Netzbezug bis zum PV-Überschuss, höchstens was in den Speicher passt – beides als
        # nutzbare Energie. Die Ladeleistung wirkt am Eingang: je kWh aus dem Netz kommen nach Lade-
        # und Entladeverlust nur `eta_in` kWh nutzbar wieder heraus.
        # Laden können nur Speicher mit Ladeleistung und ohne wirksame Sperre (0 W, Freigabe aus,
        # SoC-Sperre, Ladestufe 0 W). Jeder lädt mit seiner eigenen Kurve bis zu seiner Grenze; ein voller
        # Speicher trägt nichts bei.
        chargers = [b for b in valid_batteries
                    if b.charge_kw > 0 and not b.charge_locked and b.eta_charge > 0 and b.eta_discharge > 0]
        chargeable = bool(chargers)
        free_kwh = sum(charge_free_kwh(b) for b in chargers)
        needed_kwh = min(median.deficit_after_kwh, free_kwh)
        raster_h = (price.raster_min / 60) if price is not None and price.valid and price.raster_min else 0.25
        hours_needed = charge_hours(chargers, needed_kwh) if chargeable and needed_kwh > 1e-9 else None
        # Nichts aufzunehmen (ladbare Speicher voll): kein Fenster für Energie, die niemand speichern kann.
        can_charge = hours_needed is not None
        grid_kwh: Optional[float] = (sum(charge_after(b, hours_needed)[1] for b in chargers)
                                     if hours_needed is not None else (0.0 if chargeable else None))
        # Ein Fenster beginnt erst mit einem vollen Slot: vom laufenden ist ein Teil schon vorbei,
        # der Block lieferte sonst weniger als den Bedarf.
        ahead = [slot for slot in coming if slot.start >= now] if can_charge else []
        # Zuerst die gedämpfte Länge; passt sie nicht, die tatsächlich nötige (kürzere) Länge.
        damped = block_slots(hours_needed, raster_h, previous_block_h)
        lengths = list(dict.fromkeys((damped, block_slots(hours_needed, raster_h, None))))

        def search(until: Optional[datetime]) -> Tuple[Optional[Dict[str, Any]], int]:
            for count in lengths:
                found = cheapest_block(ahead, count, until) if ahead else None
                if found is not None:
                    return found, count
            return None, damped

        window, block = search(limit)
        deadline, basis = limit, ("reichweite" if median.until else "horizont")
        if window is None and ahead and median.until is not None:
            # Speicher leer oder reicht nicht bis zu einem Block: Frist bis zum PV-Überschuss.
            deadline = median.next_surplus or median.horizon_end
            basis = "pv_ueberschuss" if median.next_surplus else "horizont"
            window, block = search(deadline)
        figures = {
            "reichweite_h": (round((median.until - now).total_seconds() / 3600, 2) if median.until else None),
            "pv_im_fenster_kwh": round(median.pv_kwh, 2),
            "defizit_bis_pv_kwh": round(median.deficit_after_kwh, 2),
            "naechster_ueberschuss_ab": _text(surplus), "naechster_ueberschuss_ab_iso": _iso(surplus),
            "ladebedarf_kwh": round(needed_kwh, 2),
            "ladeenergie_netz_kwh": round(grid_kwh, 2) if grid_kwh is not None else None,
            "ladeblock_slots": block if can_charge else None,
            "ladeblock_h": round(block * raster_h, 4) if can_charge else None,
            "guenstigstes_fenster_reichweite": window,
            "guenstigstes_fenster_gesamt": cheapest_block(ahead, block, None) if ahead else None,
            # Ohne Ladeleistung (0 W ist eine zulässige Ladesperre) gibt es kein realisierbares Fenster.
            "fenster_grund": (None if can_charge else "Keine Ladeleistung verfügbar" if not chargeable
                              else "Kein ladbarer Speicher kann Energie aufnehmen"),
            "fenster_frist": basis if can_charge else None,
            "fenster_frist_bis": _text(deadline) if can_charge else None,
            "fenster_frist_bis_iso": _iso(deadline) if can_charge else None,
            "horizont_reicht": bool(coming and coming[-1].end >= deadline),
        }
    if coming and price is not None and price.current is not None:
        cheaper = sum(1 for slot in coming if slot.price < price.current.price)
        figures["preis_rang_jetzt_prozent"] = round(100 * cheaper / max(len(coming) - 1, 1), 1)

    # Netzlade-Freigabe
    freigabe, freigabe_da = _switch(states, FREIGABE_ENTITY)
    manuell, manuell_da = _switch(states, MANUELL_ENTITY)
    pv_too_low: Optional[bool] = None
    allowed = freigabe and (manuell or bool(pv_too_low))
    if not freigabe:
        reason = "Netzladesystem nicht freigegeben" + ("" if freigabe_da else " (Helfer fehlt)")
    elif not allowed:
        reason = "Weder manuell angefordert noch PV-Kriterium erfüllt (Kriterium noch offen)"
    else:
        reason = "Manuell angefordert"
    per_battery = []
    for battery in batteries:
        entity = battery_switch_entity(battery.prefix)
        erlaubt, vorhanden = _switch(states, entity)
        per_battery.append({"name": battery.name, "label": battery.label, "entity": entity,
                            "erlaubt": erlaubt, "vorhanden": vorhanden, "zulaessig": allowed and erlaubt})
    grid_view = {
        "zulaessig": allowed, "grund": reason,
        "freigabe": freigabe, "freigabe_vorhanden": freigabe_da, "freigabe_entity": FREIGABE_ENTITY,
        "manuell": manuell, "manuell_vorhanden": manuell_da, "manuell_entity": MANUELL_ENTITY,
        "pv_zu_wenig": pv_too_low, "je_speicher": per_battery,
    }
    return {"verbrauch": load_view, "speicher": reach_view, "kennzahlen": figures, "netzladen": grid_view}
