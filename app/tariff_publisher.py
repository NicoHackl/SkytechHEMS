"""Anzeige-Sensoren des dynamischen Strompreises (D-065, Phase P3).

`sensor.ems_dyn_preis` und `sensor.ems_dyn_pv_prognose` entstehen aus dem
Statusobjekt des Preis- und Prognosemoduls. Grenzen wie bei den übrigen
Publishern (D-046, D-057, D-062):

* Es schaltet nichts. Die Sensoren sind reine Anzeige und haben keinen Regelpfad.
* Es wirft nie. Ein misslungener Schreibvorgang kostet höchstens die Anzeige.
* Geschrieben wird nur bei geändertem Inhalt oder wenn die Entität im
  Schnappschuss fehlt (nach einem HA-Neustart sind per `POST /api/states`
  erzeugte Entitäten weg). Die Attribute tragen deshalb nichts, was sich jede
  Minute ändert – sonst zeichnete der Recorder jede Minute einen neuen Zustand auf.
* Die Kurven gehen nicht in Attribute; sie gehören in Data Insight.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

log = logging.getLogger(__name__)

PRICE_ENTITY_ID = "sensor.ems_dyn_preis"
PV_ENTITY_ID = "sensor.ems_dyn_pv_prognose"
LOAD_ENTITY_ID = "sensor.ems_dyn_verbrauch_prognose"
REACH_ENTITY_ID = "sensor.ems_dyn_speicher_reichweite"
WINDOW_ENTITY_ID = "sensor.ems_dyn_preisfenster"
GRID_ENTITY_ID = "sensor.ems_dyn_netzladen"
UNAVAILABLE = "unavailable"
REACH_KEYS = ("median", "vorsichtig", "zuversichtlich")
# Reichweite in Viertelstunden; ein neuer Wert erst bei einer Abweichung um eine ganze Stufe.
REACH_STEP_H = 0.25


def _slot(slot: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not slot:
        return None
    return {"von": slot["von_iso"], "bis": slot["bis_iso"], "preis": slot["preis"]}


def build_states(status: Dict[str, Any], previous_reach: Optional[Dict[str, Optional[float]]] = None
                 ) -> List[Tuple[str, str, Dict[str, Any]]]:
    """Tripel (entity_id, state, attributes); leer, wenn das Modul aus ist.

    `previous_reach`: zuletzt veröffentlichte Reichweiten in Stunden je Szenario (Dämpfung).
    """
    if not status.get("aktiv"):
        return []
    result: List[Tuple[str, str, Dict[str, Any]]] = []

    price = status.get("preis") or {}
    valid = bool(price.get("gueltig"))
    result.append((PRICE_ENTITY_ID, f"{price['aktuell']['preis']}" if valid else UNAVAILABLE, {
        "friendly_name":       "EMS Dynamischer Strompreis",
        "icon":                "mdi:currency-eur",
        "unit_of_measurement": "€/kWh",
        "state_class":         "measurement",
        "gueltig":             valid,
        "grund":               price.get("grund"),
        "quelle":              price.get("entity"),
        "raster_min":          price.get("raster_min"),
        "horizont_bis":        price.get("horizont_bis_iso"),
        "morgen_vorhanden":    price.get("morgen_vorhanden"),
        "guenstigster_slot":   _slot(price.get("guenstigster")),
        "teuerster_slot":      _slot(price.get("teuerster")),
    }))

    pv = status.get("pv") or {}
    rest = pv.get("rest_heute") or {}
    curve = pv.get("kurve") or {}
    result.append((PV_ENTITY_ID, f"{rest['wert_kwh']}" if rest.get("gueltig") else UNAVAILABLE, {
        "friendly_name":       "EMS PV-Prognose Rest heute",
        "icon":                "mdi:solar-power-variant",
        "unit_of_measurement": "kWh",
        "device_class":        "energy",
        "gueltig":             bool(rest.get("gueltig")),
        "grund":               rest.get("grund"),
        "heute_kwh":           (pv.get("heute") or {}).get("wert_kwh"),
        "morgen_kwh":          (pv.get("morgen") or {}).get("wert_kwh"),
        "kurve_gueltig":       bool(curve.get("gueltig")),
        "kurve_bis":           curve.get("bis_iso"),
        "kurve_grund":         None if curve.get("gueltig") else curve.get("grund"),
    }))

    # Phase P5 – nur vorhanden, wenn die Auswertung gelaufen ist.
    if "verbrauch" not in status:
        return result
    load = status.get("verbrauch") or {}
    load_ok = bool(load.get("gueltig")) and load.get("rest_heute_kwh") is not None
    result.append((LOAD_ENTITY_ID, f"{load['rest_heute_kwh']}" if load_ok else UNAVAILABLE, {
        "friendly_name":       "EMS Verbrauchsprognose Rest heute",
        "icon":                "mdi:home-lightning-bolt-outline",
        "unit_of_measurement": "kWh",
        "device_class":        "energy",
        "gueltig":             load_ok,
        "grund":               load.get("grund"),
        "methode":             load.get("methode"),
        "historie_tage":       load.get("historie_tage"),
        "morgen_kwh":          load.get("morgen_kwh"),
        "morgen_p10_kwh":      load.get("morgen_p10_kwh"),
        "morgen_p90_kwh":      load.get("morgen_p90_kwh"),
    }))

    storage = status.get("speicher") or {}
    previous = previous_reach or {}
    hours = {key: _steady_hours((storage.get(key) or {}).get("stunden"), previous.get(key))
             for key in REACH_KEYS}
    reach_ok = storage.get("grund") is None and hours["median"] is not None
    result.append((REACH_ENTITY_ID, f"{hours['median']}" if reach_ok else UNAVAILABLE, {
        "friendly_name":       "EMS Speicher-Reichweite",
        "icon":                "mdi:battery-clock-outline",
        "unit_of_measurement": "h",
        "device_class":        "duration",
        "state_class":         "measurement",
        "gueltig":             reach_ok,
        "grund":               storage.get("grund"),
        "nutzbar_kwh":         _round(storage.get("nutzbar_kwh"), 1),
        "vorsichtig_h":        hours["vorsichtig"] if reach_ok else None,
        "zuversichtlich_h":    hours["zuversichtlich"] if reach_ok else None,
        "ueber_horizont":      (storage.get("median") or {}).get("ueber_horizont"),
    }))

    figures = status.get("kennzahlen") or {}
    window = figures.get("guenstigstes_fenster_reichweite") or {}
    overall = figures.get("guenstigstes_fenster_gesamt") or {}
    result.append((WINDOW_ENTITY_ID, f"{window['preis_mittel']}" if window else UNAVAILABLE, {
        "friendly_name":       "EMS Günstigstes Ladefenster",
        "icon":                "mdi:clock-check-outline",
        "unit_of_measurement": "€/kWh",
        "gueltig":             bool(window),
        "grund":               figures.get("fenster_grund"),
        "von":                 window.get("von_iso"),
        "bis":                 window.get("bis_iso"),
        "gesamt_preis":        overall.get("preis_mittel"),
        "gesamt_von":          overall.get("von_iso"),
        "gesamt_bis":          overall.get("bis_iso"),
        "frist":               figures.get("fenster_frist"),
        "horizont_reicht":     figures.get("horizont_reicht"),
    }))

    grid = status.get("netzladen") or {}
    result.append((GRID_ENTITY_ID, "zulaessig" if grid.get("zulaessig") else "gesperrt", {
        "friendly_name":       "EMS Netzladen",
        "icon":                "mdi:transmission-tower-import",
        "grund":               grid.get("grund"),
        "freigabe":            grid.get("freigabe"),
        "manuell":             grid.get("manuell"),
        "pv_zu_wenig":         grid.get("pv_zu_wenig"),
        "je_speicher":         {entry["name"]: entry["zulaessig"] for entry in grid.get("je_speicher") or []},
    }))
    return result


def _round(value: Optional[float], digits: int) -> Optional[float]:
    return None if value is None else round(value, digits)


def _steady_hours(raw: Optional[float], previous: Optional[float]) -> Optional[float]:
    """Auf die Viertelstunde gerundet; der vorige Wert bleibt, solange `raw` weniger als eine Stufe abweicht.

    So läuft der Sensor nicht jede Minute mit und zappelt nicht an der Rundungsgrenze.
    """
    if raw is None:
        return None
    if previous is not None and abs(raw - previous) < REACH_STEP_H:
        return previous
    return round(round(raw / REACH_STEP_H) * REACH_STEP_H, 2)


class TariffPublisher:
    """Merkt sich den zuletzt geschriebenen Inhalt je Sensor."""

    def __init__(self) -> None:
        self._last: Dict[str, Tuple[str, Dict[str, Any]]] = {}
        self._reach: Dict[str, Optional[float]] = {}

    async def publish(self, ha_client, status: Dict[str, Any], states: Dict[str, Any]) -> int:
        """Schreibt geänderte oder fehlende Sensoren. Liefert die Anzahl Schreibvorgänge. Wirft nie."""
        written = 0
        try:
            for entity_id, state, attributes in build_states(status, self._reach):
                if entity_id == REACH_ENTITY_ID:
                    self._reach = _reach_hours(state, attributes)
                content = (state, attributes)
                if self._last.get(entity_id) == content and entity_id in states:
                    continue
                if await ha_client.set_state(entity_id, state, attributes):
                    self._last[entity_id] = content
                    written += 1
        except Exception as exc:
            log.warning("Anzeige-Sensoren des dynamischen Strompreises nicht veröffentlicht: %s", exc)
        return written


def _reach_hours(state: str, attributes: Dict[str, Any]) -> Dict[str, Optional[float]]:
    """Die veröffentlichten Stundenwerte als Ausgangspunkt der nächsten Dämpfung."""
    if not attributes.get("gueltig"):
        return {}
    return {"median": float(state), "vorsichtig": attributes.get("vorsichtig_h"),
            "zuversichtlich": attributes.get("zuversichtlich_h")}
