"""
Skytech HEMS – Haupteinstiegspunkt.
Führt einen asynchronen Regel-Loop (EMS-Zyklus) aus und stellt die Monitoring-Web-UI bereit.
"""

import asyncio
import datetime
import json
import logging
import os
import signal
import time
import uuid
from pathlib import Path
from zoneinfo import ZoneInfo

from aiohttp import web

from config_service import ConfigProblem, ConfigService
from configuration import DEVICE_CLASSES, GLOBAL_DEFAULTS, NORMAL_MODES, parse_modes, validate_options
from emergency import (
    CONDITION_INVALID,
    CONDITION_MET,
    LATCH_FILENAME,
    EmergencyConfig,
    EmergencyStop,
    LatchStore,
    evaluate,
)
from emergency_rules import condition_error
from ha_client import HAClient
from ems import EMSController, StateProxy
from ems.devices import EP_INTERFACE_ENTITY, BatteryDevice, Device
from ems.wallbox import PLAN_OPTIONS, PROFIL_OPTIONS, ZUGANG_OPTIONS
from ems.state import is_gate_entity
from internal_values import (
    INTERNAL_VALUES_FILENAME,
    InternalValueError,
    InternalValueStore,
    validate_value,
)
import battery_publisher
import flow_publisher
from battery_latch import BATTERY_LATCH_FILENAME, BatteryLatchStore
from flow_publisher import FlowPublisher
from status_publisher import BatteryInterfaceValue, StatusPublisher
from supervisor_client import SupervisorClient
from tariff.analysis import analyse
from tariff.insight_sync import InsightSync
from tariff.service import TARIFF_INTERVAL_S, TariffConfig, TariffService
from tariff_publisher import TariffPublisher

# Alle für Menschen lesbaren Zeitangaben laufen über diese Zone und dieses
# Format – Datum TT.MM.JJJJ, Uhrzeit Berliner Zeit ohne Offset oder Kürzel.
BERLIN = ZoneInfo("Europe/Berlin")
DISPLAY_TIME_FORMAT = "%d.%m.%Y %H:%M:%S"

# Gebaute Oberfläche. Die Quellen liegen in web/ und werden mit `npm run build`
# hierher geschrieben; das Ergebnis ist eingecheckt (D-035).
_STATIC_DIR = Path(__file__).parent / "static"

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Konfiguration
# ---------------------------------------------------------------------------

# Vom Supervisor erzeugte Laufzeitkonfiguration. Sie wird nur GELESEN – geschrieben
# werden Add-on-Optionen ausschließlich über die Supervisor-API. Der Pfad ist für
# die lokale Entwicklung außerhalb des Containers überschreibbar.
OPTIONS_PATH = Path(os.environ.get("HEMS_OPTIONS_PATH", "/data/options.json"))
# Persistentes Add-on-Verzeichnis. Eigener Inhalt: der Merker der Notabschaltung
# (D-059) und die internen Ersatzwerte (D-061). Für die lokale Entwicklung überschreibbar.
DATA_DIR = Path(os.environ.get("HEMS_DATA_DIR", "/data"))

# Optionen, die der Abgleich mit Data Insight braucht (D-065, P4).
INSIGHT_OPTION_KEYS = (
    "tariff_price_entity", "pv_today_entity", "pv_tomorrow_entity", "pv_today_remaining_entity",
    "pv_curve_entity", "tariff_house_load_entity", "pv_actual_entity",
    "tariff_grid_power_entity", "tariff_grid_import_energy_entity", "tariff_grid_export_energy_entity",
    "pv_actual_energy_entity", "tariff_house_load_energy_entity",
    "insight_host", "insight_port", "insight_password",
)

# Der Wächter der Notabschaltung fragt die Bedingungs-Entität in diesem Takt
# ab – unabhängig vom Regelzyklus, damit „sofort“ nicht bis zu interval_s heißt.
EMERGENCY_WATCH_INTERVAL_S = 1.0


def _load_raw_options() -> dict:
    """Liest die rohen Add-on-Optionen. Fehlt die Datei, gilt die leere Konfiguration."""
    if OPTIONS_PATH.exists():
        try:
            with open(OPTIONS_PATH) as f:
                return json.load(f)
        except Exception as exc:
            log.warning("Add-on-Optionen konnten nicht gelesen werden: %s", exc)
    return {}


# ---------------------------------------------------------------------------
# Steuerung-Tab: Kontroll-Schema aus Geräte-Konfiguration erzeugen
# ---------------------------------------------------------------------------

# Ganzzahlige Helfer – Prioritäten sind Ränge, keine Messwerte.
_INTEGER_KEYS = ("prioritat", "entlade_prioritat")


def _control_item(
    entity: str,
    label: str,
    key: str,
    role: str,
    *,
    unit: str = "",
    planning_relevant: bool = True,
    options: tuple = (),
) -> dict:
    """Beschreibt einen HEMS-Helfer stabil und ohne Suffix-Raten für API-Konsumenten.

    Additiv seit D-061: `internal_editable` sagt, ob der Wert ohne HA-Helfer im
    HEMS selbst eingegeben werden darf; Freigaben und Zwang nie. Weil ohne Helfer
    dessen Attribute fehlen, trägt der Eintrag die Eingabegrenzen selbst: `min`,
    `max`, `step` und `integer` für Zahlen, `options` für Auswahllisten.
    """
    domain = entity.split(".", 1)[0]
    kind = {
        "input_boolean": "bool",
        "input_number": "number",
        "input_select": "select",
    }.get(domain, "auto")
    item = {
        "entity": entity,
        "label": label,
        "key": key,
        "kind": kind,
        "role": role,
        "planning_relevant": planning_relevant,
        "internal_editable": kind in ("bool", "number", "select") and not is_gate_entity(entity),
    }
    if unit:
        item["unit"] = unit
    if kind == "number":
        item["min"] = 0
        if unit == "%":
            item["max"] = 100
        item["integer"] = key in _INTEGER_KEYS
        item["step"] = 0.1 if unit == "A" else 1
    if kind == "select":
        item["options"] = list(options)
    return item


def _global_ctrl_items(available_modes: list) -> list:
    """Globale Helfer. Die Regelmodi hängen von `available_modes` ab: ein
    normaler Modus, der global nicht aktiviert ist, wäre intern nicht wählbar."""
    modes = ["auto", *[mode for mode in NORMAL_MODES if mode in available_modes], "aus"]
    return [
        _control_item(
            "input_boolean.ems_pv_regelung_aktiv", "EMS aktiv", "pv_regelung_aktiv",
            "user_control",
        ),
        _control_item(
            "input_select.ems_regelmodus", "Regelmodus", "regelmodus", "user_control",
            options=tuple(modes),
        ),
        *_GLOBAL_CTRL_ITEMS_REST,
    ]


_GLOBAL_CTRL_ITEMS_REST = [
    _control_item(
        "input_number.ems_globaler_puffer_w", "Globaler Puffer", "globaler_puffer_w",
        "user_preference", unit="W",
    ),
    _control_item(
        "input_number.ems_einschaltreserve_global_w", "Einschaltreserve global",
        "einschaltreserve_global_w", "user_preference", unit="W",
    ),
    _control_item(
        "input_number.ems_ac_speicher_entlade_abschlag_w", "Entlade-Abschlag Speicher",
        "ac_speicher_entlade_abschlag_w", "control_tuning", unit="W",
    ),
    _control_item(
        "input_boolean.ems_pyems_debug_output", "Debug-Ausgabe", "debug_output",
        "diagnostic_control", planning_relevant=False,
    ),
]


def _ctrl_items_controllable(p: str, output_unit: str = 'watt') -> list:
    suf = 'a' if output_unit == 'ampere' else 'w'
    unit = 'A' if output_unit == 'ampere' else 'W'
    items = [
        _control_item(f"input_boolean.ems_{p}_freigabe", "Freigabe", "freigabe", "user_control"),
        _control_item(
            f"input_boolean.ems_{p}_technische_freigabe", "Technische Freigabe",
            "technische_freigabe", "technical_gate",
        ),
        _control_item(f"input_select.ems_{p}_modus", "Modus", "modus", "user_control",
                      options=Device.DEVICE_MODES),
        # Zwang (D-053): Leistung bewusst immer in Watt, auch im Ampere-Modus
        # – wie reserve_w. Beide Helfer sind optional.
        _control_item(f"input_boolean.ems_{p}_force", "Zwang", "force", "user_control"),
        _control_item(
            f"input_number.ems_{p}_force_leistung_w", "Zwangsleistung", "force_leistung_w",
            "user_control", unit="W",
        ),
        # D-060: optional, fehlt er, deckt kein Speicher diesen Verbraucher.
        _control_item(
            f"input_boolean.ems_{p}_aus_speicher_decken", "Aus Speicher decken",
            "aus_speicher_decken", "user_preference",
        ),
        _control_item(
            f"input_number.ems_{p}_prioritat", "Priorität", "prioritat", "user_preference"
        ),
        _control_item(
            f"input_number.ems_{p}_geschutzte_mindestleistung_{suf}",
            "Geschützte Mindestleistung", "geschutzte_mindestleistung", "user_preference",
            unit=unit,
        ),
        _control_item(
            f"input_number.ems_{p}_min_technisch_{suf}", "Min. Leistung technisch",
            "min_technisch", "technical_constraint", unit=unit,
        ),
        _control_item(
            f"input_number.ems_{p}_max_technisch_{suf}", "Max. Leistung",
            "max_technisch", "technical_constraint", unit=unit,
        ),
        _control_item(
            f"input_number.ems_{p}_reserve_w", "Reserve", "reserve_w", "user_preference",
            unit="W",
        ),
        _control_item(
            f"input_number.ems_{p}_hoch_regelzeit_s", "Hoch-Regelzeit", "hoch_regelzeit_s",
            "control_tuning", unit="s", planning_relevant=False,
        ),
        _control_item(
            f"input_number.ems_{p}_runter_regelzeit_s", "Runter-Regelzeit",
            "runter_regelzeit_s", "control_tuning", unit="s", planning_relevant=False,
        ),
        _control_item(
            f"input_number.ems_{p}_max_anderung_pro_schritt_{suf}", "Max. Änderung/Schritt",
            "max_anderung_pro_schritt", "control_tuning", unit=unit,
            planning_relevant=False,
        ),
        _control_item(
            f"input_number.ems_{p}_min_anderung_pro_schritt_{suf}", "Totband (Deadband)",
            "min_anderung_pro_schritt", "control_tuning", unit=unit,
            planning_relevant=False,
        ),
    ]
    if output_unit == 'ampere':
        items.append(_control_item(
            f"input_number.ems_{p}_min_umschaltzeit_s", "Phasenwechsel-Mindestzeit",
            "min_umschaltzeit_s", "control_tuning", unit="s", planning_relevant=False,
        ))
    return items


def _ctrl_items_wallbox(p: str, backend: str) -> list:
    """Helfer einer Wallbox (Klasse wallbox). Ohne Zwang und ohne Phasenhelfer:
    Strom und Phasen wählt der Empfänger des Wattbudgets."""
    items = [
        _control_item(f"input_boolean.ems_{p}_freigabe", "Freigabe", "freigabe", "user_control"),
        _control_item(
            f"input_boolean.ems_{p}_technische_freigabe", "Technische Freigabe",
            "technische_freigabe", "technical_gate",
        ),
        _control_item(f"input_select.ems_{p}_modus", "Modus", "modus", "user_control",
                      options=Device.DEVICE_MODES),
        _control_item(f"input_select.ems_{p}_ladeplan", "Ladeplan", "ladeplan", "user_control",
                      options=tuple(PLAN_OPTIONS)),
        _control_item(f"input_select.ems_{p}_profil", "Profil", "profil", "user_preference",
                      options=tuple(PROFIL_OPTIONS)),
    ]
    if backend == "evms":
        items.append(_control_item(
            f"input_select.ems_{p}_zugang", "Zugang", "zugang", "user_preference",
            options=tuple(ZUGANG_OPTIONS)))
    items += [
        _control_item(
            f"input_number.ems_{p}_prioritat", "Priorität", "prioritat", "user_preference"
        ),
        _control_item(
            f"input_boolean.ems_{p}_aus_speicher_decken", "Aus Speicher decken (Überschuss)",
            "aus_speicher_decken", "user_preference",
        ),
        _control_item(
            f"input_boolean.ems_{p}_schnell_aus_speicher_decken",
            "Aus Speicher decken (Schnell)", "schnell_aus_speicher_decken", "user_preference",
        ),
        _control_item(
            f"input_number.ems_{p}_geschutzte_mindestleistung_w", "Geschützte Mindestleistung",
            "geschutzte_mindestleistung", "user_preference", unit="W",
        ),
        _control_item(
            f"input_number.ems_{p}_min_technisch_w", "Min. Leistung technisch",
            "min_technisch", "technical_constraint", unit="W",
        ),
        _control_item(
            f"input_number.ems_{p}_max_technisch_w", "Max. Leistung technisch",
            "max_technisch", "technical_constraint", unit="W",
        ),
        _control_item(
            f"input_number.ems_{p}_reserve_w", "Reserve", "reserve_w", "user_preference",
            unit="W",
        ),
        _control_item(
            f"input_number.ems_{p}_mindestlaufzeit_s", "Mindestlaufzeit",
            "mindestlaufzeit_s", "timing_guard", unit="s",
        ),
        _control_item(
            f"input_number.ems_{p}_mindestauszeit_s", "Mindestauszeit",
            "mindestauszeit_s", "timing_guard", unit="s",
        ),
        _control_item(
            f"input_number.ems_{p}_hoch_regelzeit_s", "Hoch-Regelzeit", "hoch_regelzeit_s",
            "control_tuning", unit="s", planning_relevant=False,
        ),
        _control_item(
            f"input_number.ems_{p}_runter_regelzeit_s", "Runter-Regelzeit",
            "runter_regelzeit_s", "control_tuning", unit="s", planning_relevant=False,
        ),
        _control_item(
            f"input_number.ems_{p}_max_anderung_pro_schritt_w", "Max. Änderung/Schritt",
            "max_anderung_pro_schritt", "control_tuning", unit="W", planning_relevant=False,
        ),
        _control_item(
            f"input_number.ems_{p}_min_anderung_pro_schritt_w", "Totband (Deadband)",
            "min_anderung_pro_schritt", "control_tuning", unit="W", planning_relevant=False,
        ),
    ]
    return items


def _ctrl_items_binary(p: str) -> list:
    return [
        _control_item(f"input_boolean.ems_{p}_freigabe", "Freigabe", "freigabe", "user_control"),
        _control_item(
            f"input_boolean.ems_{p}_technische_freigabe", "Technische Freigabe",
            "technische_freigabe", "technical_gate",
        ),
        _control_item(f"input_select.ems_{p}_modus", "Modus", "modus", "user_control",
                      options=Device.DEVICE_MODES),
        _control_item(f"input_boolean.ems_{p}_force", "Zwang", "force", "user_control"),
        _control_item(
            f"input_boolean.ems_{p}_aus_speicher_decken", "Aus Speicher decken",
            "aus_speicher_decken", "user_preference",
        ),
        _control_item(
            f"input_number.ems_{p}_prioritat", "Priorität", "prioritat", "user_preference"
        ),
        _control_item(
            f"input_number.ems_{p}_leistung_w", "Leistung", "leistung_w",
            "technical_constraint", unit="W",
        ),
        _control_item(
            f"input_number.ems_{p}_einschaltreserve_w", "Einschaltreserve",
            "einschaltreserve_w", "user_preference", unit="W",
        ),
        _control_item(
            f"input_number.ems_{p}_mindestlaufzeit_s", "Mindestlaufzeit",
            "mindestlaufzeit_s", "timing_guard", unit="s",
        ),
        _control_item(
            f"input_number.ems_{p}_mindestauszeit_s", "Mindestauszeit",
            "mindestauszeit_s", "timing_guard", unit="s",
        ),
        _control_item(
            f"input_number.ems_{p}_abschaltverzogerung_s", "Abschaltverzögerung",
            "abschaltverzogerung_s", "timing_guard", unit="s",
        ),
        _control_item(
            f"input_number.ems_{p}_einschaltverzogerung_s", "Einschaltverzögerung",
            "einschaltverzogerung_s", "timing_guard", unit="s",
        ),
    ]


def _ctrl_items_battery(p: str) -> list:
    """Helfer eines AC-Speichers. Reihenfolge: Freigaben, Prioritäten,
    Leistungsgrenzen, SoC, Regelverhalten – so wird die Karte lesbar.

    Nicht mehr enthalten: max_lade-/max_entladeleistung_w (ersetzt durch die
    beiden statischen available_*_w-Felder), soc_reserve_prozent und soc_taper_band_prozent
    (Funktion entfällt), soc_max_hysterese_prozent und min_umschaltzeit_s
    (jetzt statische Add-on-Felder) sowie entlade_sofort_schwelle_w."""
    return [
        _control_item(f"input_boolean.ems_{p}_freigabe", "Freigabe", "freigabe", "user_control"),
        _control_item(
            f"input_boolean.ems_{p}_technische_freigabe", "Technische Freigabe",
            "technische_freigabe", "technical_gate",
        ),
        _control_item(f"input_select.ems_{p}_modus", "Modus", "modus", "user_control",
                      options=Device.DEVICE_MODES),
        _control_item(
            f"input_select.ems_{p}_betriebsart", "Betriebsart", "betriebsart", "user_control",
            options=BatteryDevice.BETRIEBSARTEN,
        ),
        _control_item(
            f"input_boolean.ems_{p}_laden_erlaubt", "Laden erlaubt", "laden_erlaubt",
            "user_control",
        ),
        _control_item(
            f"input_boolean.ems_{p}_entladen_erlaubt", "Entladen erlaubt", "entladen_erlaubt",
            "user_control",
        ),
        # D-060: optional, fehlt er, deckt der Speicher nur den Hausverbrauch.
        _control_item(
            f"input_boolean.ems_{p}_uberschussverbraucher_versorgen",
            "Überschussverbraucher versorgen", "uberschussverbraucher_versorgen",
            "user_preference",
        ),
        _control_item(
            f"input_number.ems_{p}_prioritat", "Priorität Laden", "prioritat", "user_preference"
        ),
        _control_item(
            f"input_number.ems_{p}_entlade_prioritat", "Priorität Entladen",
            "entlade_prioritat", "user_preference",
        ),
        _control_item(
            f"input_number.ems_{p}_min_ladeleistung_w", "Min. Ladeleistung",
            "min_ladeleistung_w", "technical_constraint", unit="W",
        ),
        _control_item(
            f"input_number.ems_{p}_min_entladeleistung_w", "Min. Entladeleistung",
            "min_entladeleistung_w", "technical_constraint", unit="W",
        ),
        _control_item(
            f"input_number.ems_{p}_soc_min_prozent", "SoC Minimum", "soc_min_prozent",
            "user_preference", unit="%",
        ),
        _control_item(
            f"input_number.ems_{p}_soc_max_prozent", "SoC Maximum", "soc_max_prozent",
            "user_preference", unit="%",
        ),
        _control_item(
            f"input_number.ems_{p}_geschutzte_mindestleistung_w",
            "Geschützte Mindestleistung", "geschutzte_mindestleistung", "user_preference",
            unit="W",
        ),
        _control_item(
            f"input_number.ems_{p}_reserve_w", "Reserve", "reserve_w", "user_preference",
            unit="W",
        ),
        _control_item(
            f"input_number.ems_{p}_umschalt_totzone_w", "Totzone um Null",
            "umschalt_totzone_w", "control_tuning", unit="W", planning_relevant=False,
        ),
        _control_item(
            f"input_number.ems_{p}_hoch_regelzeit_s", "Hoch-Regelzeit", "hoch_regelzeit_s",
            "control_tuning", unit="s", planning_relevant=False,
        ),
        _control_item(
            f"input_number.ems_{p}_runter_regelzeit_s", "Runter-Regelzeit",
            "runter_regelzeit_s", "control_tuning", unit="s", planning_relevant=False,
        ),
        _control_item(
            f"input_number.ems_{p}_max_anderung_pro_schritt_w", "Max. Änderung/Schritt",
            "max_anderung_pro_schritt", "control_tuning", unit="W", planning_relevant=False,
        ),
        _control_item(
            f"input_number.ems_{p}_min_anderung_pro_schritt_w", "Totband (Deadband)",
            "min_anderung_pro_schritt", "control_tuning", unit="W", planning_relevant=False,
        ),
    ]


def _build_device_controls_schema(
    device_configs: list,
    *,
    residual_power_entity: str,
    interval_s: int,
    battery_residual_power_entity: str = "",
    available_modes: list | None = None,
) -> list[dict]:
    """Baut den abwärtskompatiblen HEMS-Vertrag für UI und Energy Pilot."""
    schema: list[dict] = [{
        "name": "global",
        "label": "Global",
        "schema_version": 2,
        "control_policy": "pv_surplus_only",
        "residual_power_entity": residual_power_entity,
        "battery_residual_power_entity": battery_residual_power_entity,
        "interval_s": interval_s,
        "items": _global_ctrl_items(list(NORMAL_MODES) if available_modes is None
                                    else available_modes),
    }]
    for cfg in device_configs:
        name = cfg["name"]
        cls = cfg["class"]
        prefix = cfg["entity_prefix"]
        label = cfg["label"] or name.replace("_", " ").title()
        base = {
            "name": name,
            "label": label,
            "class": cls,
            "entity_prefix": prefix,
            "allowed_modes": parse_modes(cfg.get("allowed_modes")),
            "control_policy": "pv_surplus_only",
        }
        if cls == "controllable":
            output_unit = cfg["output_unit"]
            suffix = "a" if output_unit == "ampere" else "w"
            allowed_phases = [int(value) for value in cfg["phases"].split(",")]
            # Additiv ergaenzt (D-046): der Phasenhelfer existiert genau dann,
            # wenn das Geraet ihn auch beschreibt - siehe write_targets().
            phase_entity = (f"input_number.ems_{prefix}_anzahl_phase"
                            if output_unit == "ampere" and len(allowed_phases) > 1 else "")
            base.update({
                "output_unit": output_unit,
                "charging_backend": cfg["charging_backend"],
                "actual_power_entity": cfg["actual_power_entity"],
                "request_entity": f"input_number.ems_{prefix}_anforderung_leistung_{suffix}",
                "phase_entity": phase_entity,
                "allowed_phases": allowed_phases,
                "voltage_entities": [
                    value for key in ("voltage_l1_entity", "voltage_l2_entity", "voltage_l3_entity")
                    if (value := cfg[key])
                ],
                "items": _ctrl_items_controllable(prefix, output_unit),
            })
            schema.append(base)
        elif cls == "wallbox":
            base.update({
                "output_unit": "watt",
                "charging_backend": cfg["charging_backend"],
                "actual_power_entity": "",
                "request_entity": f"input_number.ems_{prefix}_anforderung_leistung_w",
                "phase_entity": "",
                "allowed_phases": [],
                "voltage_entities": [],
                "items": _ctrl_items_wallbox(prefix, cfg["charging_backend"]),
            })
            schema.append(base)
        elif cls == "binary":
            base.update({
                "output_unit": "watt",
                "switch_entity": cfg["switch_entity"],
                "request_entity": f"input_boolean.ems_{prefix}_anforderung_an",
                "items": _ctrl_items_binary(prefix),
            })
            schema.append(base)
        elif cls == "battery":
            # request_entity trägt EINEN signierten Wert: + laden, - entladen.
            # Der HA-Helfer braucht deshalb ein negatives Minimum, sonst kommt
            # nie eine Entladeanforderung an.
            base.update({
                "output_unit": "watt",
                "soc_entity": cfg["soc_entity"],
                "charge_power_entity": cfg["charge_power_entity"],
                "discharge_power_entity": cfg["discharge_power_entity"],
                "power_entity": cfg["power_entity"],
                "power_sign": cfg["power_sign"],
                "available_charge_power_w": cfg["available_charge_power_w"],
                "available_discharge_power_w": cfg["available_discharge_power_w"],
                "capacity_kwh": cfg["capacity_kwh"],
                "request_entity": f"input_number.ems_{prefix}_anforderung_leistung_w",
                "request_sign": "positiv_laden",
                "mode_entity": f"input_select.ems_{prefix}_anforderung_betriebsart",
                "items": _ctrl_items_battery(prefix),
            })
            schema.append(base)
    return schema


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

class HEMSApp:
    def __init__(self):
        # Eine je Prozessstart neue Kennung. Die Oberfläche erkennt daran, dass
        # nach einem Neustart wirklich eine NEUE Instanz antwortet – eine sehr
        # kurze Unterbrechung sähe sonst wie ein abgeschlossener Neustart aus.
        self.instance_id: str = uuid.uuid4().hex
        self._raw_options = _load_raw_options()
        for raw_device in self._raw_options.get("devices") or []:
            if isinstance(raw_device, dict) and raw_device.get("provider_entity"):
                # D-069: Variante C entfällt; das Feld bleibt nur im Schema, damit
                # eine gespeicherte Bestandsoption den Start nicht verhindert.
                log.warning("Gerät '%s': provider_entity wird nicht mehr ausgewertet – "
                            "Freigaben kommen aus sensor.battery_provider_schnittstelle, "
                            "SoC und Leistung aus soc_entity und den Leistungssensoren.",
                            raw_device.get("name", "?"))
        validated = validate_options(self._raw_options)
        options = validated.options
        self._options = options
        self._option_errors = validated.field_errors
        option = self._option

        self.interval_s: int = int(option("interval_s"))
        self.post_cycle_script: str = str(option("post_cycle_script"))

        logging.getLogger().setLevel(
            getattr(logging, str(option("log_level")).upper(), logging.INFO))

        self.ha  = HAClient()
        self.supervisor = SupervisorClient()
        self.ems = self._build_controller()
        # Helfer-Karten im Steuerung-Tab nur für tatsächlich registrierte Geräte.
        self._device_configs: list = self.ems.device_configs

        # Notabschaltung (D-059). Der Merker wird vor dem ersten Zyklus gelesen:
        # ist er gesetzt, regelt das HEMS nach einem Neustart gar nicht erst.
        self.emergency = EmergencyStop(
            ha=self.ha,
            store=LatchStore(DATA_DIR / LATCH_FILENAME),
            config=self._emergency_config(),
            device_configs=self._emergency_devices(),
            post_cycle_script=self.post_cycle_script,
            config_error=self._emergency_config_error(),
        )
        self.emergency.load()

        # HEMS-interne Ersatzwerte für fehlende HA-Helfer (D-061).
        self.internal_values = InternalValueStore(DATA_DIR / INTERNAL_VALUES_FILENAME)
        self.internal_values.load()

        # Sperre am Ladedeckel der Speicher über den Neustart halten (D-066).
        self.battery_latch = BatteryLatchStore(DATA_DIR / BATTERY_LATCH_FILENAME)
        self.ems.restore_battery_latches(self.battery_latch.load())

        self.config = ConfigService(
            supervisor=self.supervisor,
            write_ops=self.ha.execute_write_ops,
            local_options=self._raw_options,
            loaded_options=self._raw_options,
            instance_id=self.instance_id,
            entity_snapshot=lambda: self._last_states,
        )

        # Gemeinsamer Zustand – vom Scheduler geschrieben, vom Web-Handler gelesen
        self._last_states: dict = {}
        self._last_status: dict = {}
        self._last_cycle_at: str = ""      # Anzeigeformat: TT.MM.JJJJ hh:mm:ss (Berliner Zeit)
        self._last_cycle_at_iso: str = ""  # Maschinenformat, unverändert für Bestandskonsumenten
        self._last_error: str = ""
        self._cycle_count: int = 0

        # Kartendaten der Flow Card (D-046). Reine Anzeige: der Publisher
        # schaltet nichts und läuft nach dem Zyklus, nicht darin.
        self._flow = FlowPublisher(self.ha)
        # HEMS-Lebenszeichen für Wallbox- und Battery-Provider (D-062).
        self._heartbeat = StatusPublisher()
        self._flow_options: dict = options
        self._addon_version: str = ""

        # Dynamischer Strompreis (D-065): eigener Takt, liest nur den
        # Schnappschuss des Regelzyklus und schaltet nichts.
        self.tariff = TariffService(TariffConfig.from_options(
            {key: option(key) for key in TariffConfig.option_keys()}))
        self._tariff_publisher = TariffPublisher()
        # Speicherung in Skytech Data Insight (D-065, P4). Ohne Passwort aus.
        self._tariff_devices: list = validated.devices
        self.insight = InsightSync(
            {key: option(key) for key in INSIGHT_OPTION_KEYS},
            validated.devices,
            resolve_host=self._resolve_insight_host,
        )
        self._last_states_at: float | None = None   # time.monotonic() des Schnappschusses

    # ------------------------------------------------------------------
    # Aufbau
    # ------------------------------------------------------------------

    def _option(self, key: str):
        """Ein ungültiger globaler Wert darf den Start nicht verhindern: er fällt
        auf den dokumentierten Default zurück und bleibt als Feldfehler sichtbar."""
        return (GLOBAL_DEFAULTS[key] if key in self._option_errors
                else self._options[key])

    def _build_controller(self) -> EMSController:
        """Ein frischer Controller aus der geladenen Konfiguration.

        Beim Start und nach dem Quittieren einer Notabschaltung (D-059): so
        bleibt kein Rampen-, Timer- oder Zwangsspeicher aus der Zeit davor.
        """
        option = self._option
        # Die VOLLSTÄNDIGE Geräteliste, auch die ungültigen Einträge: der
        # Controller ist die eine autoritative Validierung und macht daraus
        # sowohl die Registry als auch die inactive_devices im Status. Filterte
        # main.py hier vor, bliebe die Liste im Status immer leer.
        return EMSController(
            self._options["devices"],
            residual_power_entity=str(option("residual_power_entity")),
            battery_residual_power_entity=str(option("battery_residual_power_entity")),
            speicher_in_residual_enthalten=bool(self._options["speicher_in_residual_enthalten"]),
            protected_minimum_scope=str(option("protected_minimum_scope")),
            available_modes=self._options["available_modes"],
            residual_formula_variables=option("residual_formula_variables"),
            residual_formula_code=str(option("residual_formula_code")),
            battery_residual_formula_variables=option("battery_residual_formula_variables"),
            battery_residual_formula_code=str(option("battery_residual_formula_code")),
        )

    def _emergency_config(self) -> EmergencyConfig:
        """Eine ungültige Bedingung schaltet die Überwachung ab – laut, nicht still:
        der Grund steht im Status (`config_error`) und im Log."""
        if any(key.startswith("emergency_condition_") for key in self._option_errors):
            return EmergencyConfig(targets=self._options["emergency_targets"])
        return EmergencyConfig.from_options(self._options)

    def _emergency_config_error(self) -> str:
        teile = []
        if any(key.startswith("emergency_condition_") for key in self._option_errors):
            teile.append("Die Auslösebedingung ist ungültig – die Überwachung ist aus.")
        if any(key.startswith("emergency_targets[") for key in self._option_errors):
            teile.append("Ungültige Zielzeilen werden beim Auslösen übersprungen.")
        text = " ".join(teile)
        if text:
            log.error("Notabschaltung: %s Bitte im Tab „Notabschaltung“ korrigieren.", text)
        return text

    def _emergency_devices(self) -> list:
        """Ohne Ausnahme: auch Geräte, die der Controller wegen eines Feldfehlers
        nicht registriert hat, haben womöglich laufende Helfer. Nur Einträge ohne
        jeden Präfix oder ohne bekannte Klasse ergeben keine Schreibziele."""
        return [device for device in self._options["devices"]
                if (device.get("entity_prefix") or device.get("name"))
                and device.get("class") in DEVICE_CLASSES]

    # ------------------------------------------------------------------
    # Regelzyklus
    # ------------------------------------------------------------------

    async def _emergency_cycle(self, states: dict) -> bool:
        """Notabschaltung im Zyklus. True = das HEMS regelt in diesem Zyklus nicht.

        Prüft die Bedingung zusätzlich zum Wächter auf dem Sammelabbild – fällt
        der Wächter aus, löst der Zyklus spätestens nach interval_s aus.
        """
        em = self.emergency
        if em.config.configured:
            result = em.check(states.get(em.config.condition_entity))
            if result.state == CONDITION_MET and not em.active:
                await em.trigger_now(result)
        if not em.active:
            # Jeden Zyklus: HA vergisst per POST /api/states gesetzte Zustände
            # beim eigenen Neustart.
            await em.publish_sensor()
            return False

        await em.run_due_sequence()
        await em.retry_pending()
        await em.publish_sensor()
        await battery_publisher.publish_battery_limits(self.ha, self._last_status, emergency=True)
        self._last_error = ""
        return True

    async def _run_cycle(self) -> None:
        try:
            states = await self.ha.fetch_all_states()
            # Für die Entitätsauswahl der Konfigurationsseite vorhalten: sie
            # braucht denselben Schnappschuss, nicht einen eigenen HA-Abruf.
            # Das Preis- und Prognosemodul (D-065) liest ihn ebenfalls.
            self._last_states = states
            self._last_states_at = time.monotonic()
            if await self._emergency_cycle(states):
                self.ems.note_no_allocation(time.time())
                # Auch während der Notabschaltung lebt das HEMS: die Provider
                # setzen dann die vom HEMS genullten Helfer um. Gemessen wurde in
                # diesem Zyklus nicht – deshalb ohne Istwerte.
                await self._publish_heartbeat(with_actuals=False)
                return
            st     = StateProxy(states, internal=self.internal_values.snapshot())
            result = self.ems.run_cycle(st)
            self.battery_latch.save(self.ems.battery_latches())
            # Der Schreib-Lock gehört auch der Notabschaltung: löst sie während
            # dieser Charge aus, bricht `abort` die restlichen Befehle ab, und
            # ihre Abschaltfolge läuft erst danach – nie ein Sollwert hinterher.
            async with self.emergency.write_lock:
                if self.emergency.active:
                    return
                write_results = await self.ha.execute_write_ops(
                    result["write_ops"], abort=self.emergency.is_active)
                # Ergebnis zurückmelden: der Controller ordnet einen Fehlschlag dem
                # verursachenden Gerät zu und macht ihn im Status sichtbar (B-2).
                self.ems.report_write_results(write_results)
                if self.post_cycle_script and not self.emergency.active:
                    try:
                        await self.ha.call_service("script", "turn_on",
                                                   {"entity_id": self.post_cycle_script})
                    except Exception as exc:
                        log.warning("Post-cycle script '%s' failed: %s", self.post_cycle_script, exc)
            if self.emergency.active:
                return
            now = datetime.datetime.now(BERLIN)
            self._last_status       = result["status"]
            self._last_error        = ""
            self._cycle_count      += 1
            self._last_cycle_at     = now.strftime(DISPLAY_TIME_FORMAT)
            await self._flow.publish(
                options=self._flow_options,
                controls_schema=self._controls_schema(),
                status=result["status"],
                states=states,
                cycle_count=self._cycle_count,
                addon_version=self._addon_version,
                now=self._last_cycle_at,
                interval_s=self.interval_s,
            )
            # Wirksames Ladelimit je Speicher als Anzeige-Sensor (D-057).
            await battery_publisher.publish_battery_limits(self.ha, result["status"])
            self._last_cycle_at_iso = now.replace(microsecond=0).isoformat()
            await self._publish_heartbeat()
            log.debug("Cycle %d completed.", self._cycle_count)
        except Exception as exc:
            self._last_error = str(exc)
            log.error("EMS cycle error: %s", exc, exc_info=True)

    async def _publish_heartbeat(self, with_actuals: bool = True) -> None:
        """sensor.hems_schnittstelle nur nach einem durchlaufenen Zyklus (D-062, D-069).

        Ein Zyklus, der mit einer Ausnahme endet, veröffentlicht nichts – die
        Provider stoppen dann nach ihrer Frist.
        """
        batteries = [BatteryInterfaceValue(prefix, lade, entlade)
                     for prefix, lade, entlade
                     in self.ems.battery_interface_values(with_actuals)]
        await self._heartbeat.publish(
            self.ha, self.interval_s,
            datetime.datetime.now(BERLIN).strftime(DISPLAY_TIME_FORMAT), batteries,
            self.ems.charging_interface_values(active=with_actuals))

    async def _scheduler(self) -> None:
        log.info("EMS scheduler started (interval=%ds).", self.interval_s)
        while True:
            await self._run_cycle()
            await asyncio.sleep(self.interval_s)

    async def _tariff_once(self) -> None:
        """Eine Auswertung des Preis- und Prognosemoduls (D-065). Wirft nie."""
        try:
            now = datetime.datetime.now(BERLIN)
            age = None if self._last_states_at is None else time.monotonic() - self._last_states_at
            status = self.tariff.evaluate(self._last_states, age, now)
            pv_details = {key: (value.value_kwh if value is not None and value.valid else None)
                          for key, value in self.tariff.pv_values.items()}
            status["insight"] = await self.insight.tick(
                now, self._last_states, self.tariff.price, self.tariff.pv_curve, pv_details)
            # Phase P5: Verbrauchsprognose, Reichweite, Kennzahlen, Netzlade-Freigabe – nur Anzeige.
            status.update(analyse(
                now, cycle_status=self._last_status, devices=self._tariff_devices, states=self._last_states,
                price=self.tariff.price, pv=self.tariff.pv_curve, load=self.insight.load_forecast,
                load_reason=self.insight.load_reason))
            status["insight"] = await self.insight.record(
                now, status, ranks_before=self.ems.ranks_before,
                energy_between=self.ems.energy_between)
            await self._tariff_publisher.publish(self.ha, status, self._last_states)
        except Exception as exc:
            log.error("Dynamischer Strompreis: Auswertung fehlgeschlagen: %s", exc, exc_info=True)

    async def _resolve_insight_host(self) -> str:
        """Hostname des installierten Add-ons Skytech Data Insight über den Supervisor."""
        try:
            addons = await self.supervisor.list_addons()
        except Exception as exc:
            log.warning("Data Insight: Add-on-Liste nicht abrufbar: %s", exc)
            return ""
        for addon in addons:
            slug = str(addon.get("slug") or "")
            if slug == "skytech_data_insight" or slug.endswith("_skytech_data_insight"):
                return slug.replace("_", "-")
        return ""

    async def _tariff_loop(self) -> None:
        """Eigener Takt, unabhängig vom Regelzyklus; nimmt nie dessen Schreib-Lock."""
        if not self.tariff.config.enabled:
            return
        log.info("Dynamischer Strompreis aktiv (Takt %d s).", TARIFF_INTERVAL_S)
        # Erst nach dem ersten Schnappschuss des Regelzyklus auswerten – sonst
        # stünden die Anzeige-Sensoren nach jedem Start kurz auf unavailable.
        # Kommt keiner, wird nach zwei Intervallen trotzdem ausgewertet.
        waited = 0.0
        while self._last_states_at is None and waited < 2 * self.interval_s + 5:
            await asyncio.sleep(1)
            waited += 1
        while True:
            await self._tariff_once()
            await asyncio.sleep(TARIFF_INTERVAL_S)

    async def _handle_tariff_status(self, request: web.Request) -> web.Response:
        return web.json_response(self.tariff.status)

    async def _handle_addon(self, request: web.Request) -> web.Response:
        """Name und HA-Konfigurationsseite des Add-ons für den Sidebar-Fuß (D-067).

        Antwortet immer mit 200: ohne Supervisor fehlt nur der Link.
        """
        return web.json_response(await self.config.addon_link())

    async def _emergency_watcher(self) -> None:
        """Fragt die Bedingungs-Entität jede Sekunde ab (D-059).

        Läuft auch bei aktiver Notabschaltung weiter: dann hält er nur die
        Prüfung frisch, an der das Quittieren hängt.
        """
        em = self.emergency
        if not em.config.configured:
            return
        log.info("Notabschaltung überwacht %s (%s %s).", em.config.condition_entity,
                 em.config.condition_operator, em.config.condition_value)
        letzter_fehler = ""
        letzter_zustand = ""
        while True:
            try:
                try:
                    entry = await self.ha.fetch_state(em.config.condition_entity)
                except RuntimeError as exc:
                    em.mark_unreachable(str(exc))
                    if str(exc) != letzter_fehler:
                        log.warning("Notabschaltung: Bedingung nicht abrufbar – %s", exc)
                    letzter_fehler = str(exc)
                else:
                    letzter_fehler = ""
                    result = em.check(entry)
                    if result.state == CONDITION_INVALID and letzter_zustand != CONDITION_INVALID:
                        log.warning("Notabschaltung: Überwachung blind – %s", result.reason)
                    letzter_zustand = result.state
                    if result.state == CONDITION_MET and not em.active:
                        await em.trigger_now(result)
            except Exception as exc:
                log.error("Notabschaltung: Wächter-Fehler: %s", exc, exc_info=True)
            await asyncio.sleep(EMERGENCY_WATCH_INTERVAL_S)

    # ------------------------------------------------------------------
    # Web-Handler
    # ------------------------------------------------------------------

    async def _handle_index(self, request: web.Request) -> web.Response:
        """Liefert die gebaute Oberfläche aus app/static (Quellen: web/, siehe D-035)."""
        return web.FileResponse(_STATIC_DIR / "index.html")

    async def _handle_status(self, request: web.Request) -> web.Response:
        return web.json_response({
            "status":            self._last_status,
            # Anzeigeformat nach eiserner Regel 9; das Maschinenformat bleibt
            # zusätzlich erhalten, damit Bestandskonsumenten weiterlesen können (D-037).
            "last_cycle_at":     self._last_cycle_at,
            "last_cycle_at_iso": self._last_cycle_at_iso,
            "cycle_count":       self._cycle_count,
            "error":             self._last_error,
            "interval_s":        self.interval_s,
            # Wechselt bei jedem Prozessstart – so erkennt die Oberfläche einen
            # abgeschlossenen Neustart zuverlässig.
            "instance_id":       self.instance_id,
            # Neben `status`, nicht darin: bei aktiver Notabschaltung läuft
            # kein Regelzyklus, und `status` bleibt der letzte Stand davor.
            "emergency":         self.emergency.to_status_dict(),
        })

    def _controls_schema(self) -> list:
        """Der veröffentlichte Helfer-Vertrag. Einzige Quelle der Entity-IDs für
        den Steuerung-Tab UND für die Kartendaten (D-046)."""
        return _build_device_controls_schema(
            self._device_configs,
            residual_power_entity=self.ems.residual_power_entity,
            interval_s=self.interval_s,
            battery_residual_power_entity=self.ems.battery_residual_power_entity,
            available_modes=parse_modes(self._options["available_modes"]),
        )

    async def _handle_device_controls_schema(self, request: web.Request) -> web.Response:
        """Liefert das Steuerung-Tab-Kontrollschema, abgeleitet aus den konfigurierten Geräten."""
        return web.json_response(self._controls_schema())

    async def _handle_controls(self, request: web.Request) -> web.Response:
        """Liefert frische Zustände aller EMS-input_*-Helfer-Entitäten."""
        try:
            states = await self.ha.fetch_all_states()
            ems = {
                eid: data for eid, data in states.items()
                if eid.startswith((
                    "input_boolean.ems_",
                    "input_select.ems_",
                    "input_number.ems_",
                ))
            }
            return web.json_response(ems)
        except Exception as exc:
            return web.json_response({"error": str(exc)}, status=500)

    async def _handle_ep(self, request: web.Request) -> web.Response:
        """Liefert die vom Energy Pilot veröffentlichten Entitäten.

        Reine Anzeige: EP schreibt seine Vorschläge für das HEMS in
        `sensor.energy_pilot_schnittstelle` (D-070), dazu Zusatz-Vorschläge
        (`sensor.ep_<obj>_vorschlag`) und Status-Sensoren (`sensor.ep_plan_status`,
        `sensor.ep_hems_verbindung`). HEMS liest sie – wie den Rest – über die
        HA-REST-API und spiegelt sie in der Weboberfläche. Kein direkter
        Add-on-zu-Add-on-Aufruf nötig.
        """
        try:
            states = await self.ha.fetch_all_states()
            ep = {
                eid: data for eid, data in states.items()
                if eid.startswith("sensor.ep_") or eid == EP_INTERFACE_ENTITY
            }
            return web.json_response(ep)
        except Exception as exc:
            return web.json_response({"error": str(exc)}, status=500)

    async def _handle_set(self, request: web.Request) -> web.Response:
        """Schreibt einen Wert in eine HA-input-Entität."""
        try:
            body       = await request.json()
            entity_id: str = body["entity_id"]
            value      = body["value"]
            domain     = entity_id.split(".")[0]

            if domain == "input_boolean":
                svc = "turn_on" if value in (True, "on", "true", 1, "1") else "turn_off"
                await self.ha.call_service("input_boolean", svc, {"entity_id": entity_id})
            elif domain == "input_number":
                await self.ha.call_service("input_number", "set_value",
                                           {"entity_id": entity_id, "value": float(value)})
            elif domain == "input_select":
                await self.ha.call_service("input_select", "select_option",
                                           {"entity_id": entity_id, "option": str(value)})
            else:
                return web.json_response({"error": f"Unsupported domain: {domain}"}, status=400)

            return web.json_response({"ok": True})
        except Exception as exc:
            log.error("Set entity failed: %s", exc)
            return web.json_response({"error": str(exc)}, status=500)

    # ------------------------------------------------------------------
    # HEMS-interne Ersatzwerte (D-061)
    # ------------------------------------------------------------------

    def _control_item_for(self, entity_id: str) -> dict | None:
        """Der Steuerschema-Eintrag zu einer Entität – nur was dort steht, ist einstellbar."""
        for group in self._controls_schema():
            for item in group["items"]:
                if item["entity"] == entity_id:
                    return item
        return None

    async def _handle_internal_values(self, request: web.Request) -> web.Response:
        return web.json_response({
            "values":     self.internal_values.snapshot(),
            "file_error": self.internal_values.file_error,
        })

    @staticmethod
    async def _entity_from_body(request: web.Request) -> tuple:
        try:
            body = await request.json()
            return str(body["entity_id"]), body
        except Exception:
            raise InternalValueError("Anfrage unlesbar: entity_id fehlt.") from None

    async def _handle_internal_value_set(self, request: web.Request) -> web.Response:
        """Speichert einen internen Ersatzwert. Wirkt ab dem nächsten Regelzyklus –
        aber nur, solange der HA-Helfer fehlt, ausgefallen oder ungültig ist."""
        try:
            entity_id, body = await self._entity_from_body(request)
            item = self._control_item_for(entity_id)
            if item is None:
                return web.json_response(
                    {"error": f"{entity_id} ist kein Helfer dieses HEMS."}, status=404)
            value = validate_value(item, body.get("value"))
            self.internal_values.set(entity_id, value)
        except InternalValueError as exc:
            return web.json_response({"error": str(exc)}, status=400)
        log.info("Interner Wert gesetzt: %s = %s", entity_id, value)
        return web.json_response({"ok": True, "value": value})

    async def _handle_internal_value_reset(self, request: web.Request) -> web.Response:
        """Löscht einen internen Wert – danach greifen wieder Add-on-Feld bzw. Default.
        Auch für verwaiste Einträge eines nicht mehr konfigurierten Geräts."""
        try:
            entity_id, _ = await self._entity_from_body(request)
            self.internal_values.reset(entity_id)
        except InternalValueError as exc:
            return web.json_response({"error": str(exc)}, status=400)
        log.info("Interner Wert zurückgesetzt: %s", entity_id)
        return web.json_response({"ok": True})

    # ------------------------------------------------------------------
    # Konfigurations-Handler – dünn: die Fachlogik liegt in ConfigService
    # ------------------------------------------------------------------

    @staticmethod
    def _problem(exc: ConfigProblem) -> web.Response:
        return web.json_response({"error": exc.message, **exc.payload}, status=exc.status)

    @staticmethod
    async def _draft(request: web.Request) -> tuple:
        """Liest Entwurf und Revision aus dem Rumpf. Wirft bei Unlesbarem."""
        try:
            body = await request.json()
        except Exception as exc:
            raise ConfigProblem("Der Anfragerumpf ist kein gültiges JSON.") from exc
        if not isinstance(body, dict):
            raise ConfigProblem("Erwartet wird ein JSON-Objekt.")
        options = body.get("options")
        if not isinstance(options, dict):
            raise ConfigProblem("Feld 'options' fehlt oder ist kein Objekt.")
        return options, str(body.get("stored_revision") or "")

    async def _handle_config_get(self, request: web.Request) -> web.Response:
        try:
            return web.json_response(await self.config.read())
        except ConfigProblem as exc:
            return self._problem(exc)

    async def _handle_config_entities(self, request: web.Request) -> web.Response:
        raw = request.query.get("domains", "")
        domains = [d.strip() for d in raw.split(",") if d.strip()] or None
        return web.json_response({"entities": self.config.entities(domains)})

    async def _handle_flow_dashboards(self, request: web.Request) -> web.Response:
        """Dashboards und Ansichten für die Zielauswahl im Panel (D-049).

        Antwortet immer mit 200: die Auswahl ist Bequemlichkeit. Fällt sie aus,
        fällt die Seite auf ein Textfeld zurück und sagt, warum.
        """
        dashboards, warnungen = await self.ha.list_dashboards()
        return web.json_response({"dashboards": dashboards, "warnungen": warnungen})

    async def _handle_flow_preview(self, request: web.Request) -> web.Response:
        """Zeigt, was die Karte gerade bekäme, und welcher Verweis gerade trägt.

        Antwortet immer mit 200 (Diagnosewerkzeug wie /api/config/validate):
        eine unvollständige Flow-Konfiguration ist kein HTTP-Fehler. Gearbeitet
        wird auf dem Zustandsabbild des letzten Zyklus – es wird keine
        zusätzliche HA-Abfrage ausgelöst.
        """
        options = self._flow_options
        config_payload = flow_publisher.build_config_payload(
            options, self._controls_schema(), self._addon_version, self._last_cycle_at,
            self.interval_s)
        status_payload = flow_publisher.build_status_payload(
            self._last_status, self._cycle_count, self._last_cycle_at)
        return web.json_response({
            "publish_enabled": bool(options.get("flow_publish")),
            "config_entity": flow_publisher.CONFIG_ENTITY_ID,
            "status_entity": flow_publisher.STATUS_ENTITY_ID,
            "revision": config_payload["revision"],
            "zuletzt_geschrieben": self._flow.last_written_at,
            "config_payload": config_payload,
            "status_payload": status_payload,
            "aufgeloest": flow_publisher.resolve_references(config_payload, self._last_states),
            "warnungen": flow_publisher.payload_warnings(config_payload),
        })

    async def _handle_config_validate(self, request: web.Request) -> web.Response:
        try:
            options, _ = await self._draft(request)
        except ConfigProblem as exc:
            return web.json_response({"error": exc.message}, status=400)
        return web.json_response(self.config.validate(options))

    async def _handle_sensors_test(self, request: web.Request) -> web.Response:
        """Führt einen Formel-Entwurf (D-045) live aus, ohne zu speichern.

        Bewusst kein _draft(): der Rumpf ist kein {"options": {...}}, sondern
        {"kind", "variables", "code"} – die Zeilenliste und der Code eines
        einzelnen Sensoren-Tabs, noch bevor sie Teil des Konfigurationsentwurfs
        sind. Antwortet immer mit 200 (Diagnosewerkzeug wie /api/config/validate):
        eine ungültige Formel ist kein HTTP-Fehler, sondern trägt valid: false.
        """
        try:
            body = await request.json()
        except Exception:
            return web.json_response(
                {"error": "Der Anfragerumpf ist kein gültiges JSON."}, status=400)
        if not isinstance(body, dict):
            return web.json_response({"error": "Erwartet wird ein JSON-Objekt."}, status=400)
        kind = body.get("kind")
        if kind not in ("residual", "battery_residual"):
            return web.json_response(
                {"error": "Feld 'kind' muss 'residual' oder 'battery_residual' sein."}, status=400)
        variables = body.get("variables")
        if not isinstance(variables, list):
            return web.json_response(
                {"error": "Feld 'variables' fehlt oder ist keine Liste."}, status=400)
        code = str(body.get("code") or "")
        return web.json_response(self.config.test_formula(kind, variables, code))

    # ------------------------------------------------------------------
    # Notabschaltung (D-059)
    # ------------------------------------------------------------------

    async def _handle_emergency_acknowledge(self, request: web.Request) -> web.Response:
        """Quittiert gegen einen FRISCHEN Zustand der Bedingungs-Entität.

        409, solange die Bedingung zutrifft oder nicht prüfbar ist. Danach regelt
        ein neu aufgebauter Controller – ohne Erinnerung an die Zeit davor.
        """
        em = self.emergency
        if not em.active:
            return web.json_response({"error": "Es ist keine Notabschaltung aktiv.",
                                      "emergency": em.to_status_dict()}, status=409)
        entry = None
        if em.config.configured:
            try:
                entry = await self.ha.fetch_state(em.config.condition_entity)
            except RuntimeError as exc:
                em.mark_unreachable(str(exc))
                return web.json_response({"error": em.ack_block_reason(),
                                          "emergency": em.to_status_dict()}, status=409)
        reason = await em.acknowledge(entry)
        if reason:
            return web.json_response({"error": reason, "emergency": em.to_status_dict()},
                                     status=409)
        # Ohne await zwischen Quittieren und Neuaufbau: kein Zyklus erwischt
        # den alten Controller. Die Speicher-Sperre (D-066) folgt dem SoC, nicht
        # dem Regelzustand – sie wird übernommen.
        latches = self.ems.battery_latches()
        self.ems = self._build_controller()
        self.ems.restore_battery_latches(latches)
        self._device_configs = self.ems.device_configs
        await em.publish_sensor()
        return web.json_response({"ok": True, "emergency": em.to_status_dict()})

    async def _handle_emergency_test(self, request: web.Request) -> web.Response:
        """Prüft eine noch ungespeicherte Bedingung live gegen Home Assistant.

        Antwortet immer mit 200 (Diagnosewerkzeug wie /api/config/sensors/test):
        eine nicht prüfbare Bedingung ist kein HTTP-Fehler.
        """
        try:
            body = await request.json()
        except Exception:
            return web.json_response(
                {"error": "Der Anfragerumpf ist kein gültiges JSON."}, status=400)
        if not isinstance(body, dict):
            return web.json_response({"error": "Erwartet wird ein JSON-Objekt."}, status=400)
        entity = str(body.get("entity") or "").strip()
        operator = str(body.get("operator") or "").strip()
        value = str(body.get("value") or "").strip()
        if not entity:
            return web.json_response({"state": CONDITION_INVALID, "current": None,
                                      "reason": "Keine Entität eingetragen – die Notabschaltung ist aus."})
        errors = condition_error(entity, operator, value)
        if errors:
            return web.json_response({"state": CONDITION_INVALID, "current": None,
                                      "reason": " ".join(errors.values())})
        try:
            entry = await self.ha.fetch_state(entity)
        except RuntimeError as exc:
            return web.json_response({"state": CONDITION_INVALID, "current": None,
                                      "reason": f"Home Assistant nicht erreichbar: {exc}"})
        return web.json_response(evaluate(entity, operator, value, entry).to_dict())

    async def _handle_config_put(self, request: web.Request) -> web.Response:
        try:
            options, stored_revision = await self._draft(request)
        except ConfigProblem as exc:
            return web.json_response({"error": exc.message}, status=400)
        try:
            return web.json_response(await self.config.save(options, stored_revision))
        except ConfigProblem as exc:
            return self._problem(exc)

    async def _handle_config_restart(self, request: web.Request) -> web.Response:
        try:
            # 202: angenommen, läuft. Der eigentliche Neustart folgt erst, wenn
            # diese Antwort den Browser erreicht hat.
            return web.json_response(await self.config.restart(), status=202)
        except ConfigProblem as exc:
            return self._problem(exc)

    async def _handle_config_save_and_restart(self, request: web.Request) -> web.Response:
        try:
            options, stored_revision = await self._draft(request)
        except ConfigProblem as exc:
            return web.json_response({"error": exc.message}, status=400)
        try:
            result = await self.config.save_and_restart(options, stored_revision)
        except ConfigProblem as exc:
            return self._problem(exc)
        # Gespeichert, aber ohne Neustart, ist kein Fehler – nur ein anderer
        # Zustand. Er bekommt deshalb 200 statt 202 und benennt sich selbst.
        return web.json_response(result, status=202 if result.get("restarting") else 200)

    # ------------------------------------------------------------------
    # Ausführung
    # ------------------------------------------------------------------

    async def run(self) -> None:
        app = web.Application()
        app.router.add_get("/",              self._handle_index)
        app.router.add_get("/index.html",    self._handle_index)
        app.router.add_get("/api/status",                  self._handle_status)
        app.router.add_get("/api/addon",                   self._handle_addon)
        app.router.add_get("/api/controls",               self._handle_controls)
        app.router.add_get("/api/ep",                      self._handle_ep)
        app.router.add_get("/api/device_controls_schema", self._handle_device_controls_schema)
        app.router.add_post("/api/set",                   self._handle_set)
        app.router.add_get("/api/internal_values",        self._handle_internal_values)
        app.router.add_post("/api/internal_values",       self._handle_internal_value_set)
        app.router.add_post("/api/internal_values/reset", self._handle_internal_value_reset)
        app.router.add_get("/api/config",                 self._handle_config_get)
        app.router.add_get("/api/config/entities",        self._handle_config_entities)
        app.router.add_post("/api/config/validate",       self._handle_config_validate)
        app.router.add_post("/api/config/sensors/test",   self._handle_sensors_test)
        app.router.add_get("/api/flow/preview",            self._handle_flow_preview)
        app.router.add_get("/api/flow/dashboards",         self._handle_flow_dashboards)
        app.router.add_put("/api/config",                 self._handle_config_put)
        app.router.add_post("/api/config/restart",        self._handle_config_restart)
        app.router.add_post("/api/config/save-and-restart",
                            self._handle_config_save_and_restart)
        app.router.add_post("/api/emergency/acknowledge", self._handle_emergency_acknowledge)
        app.router.add_post("/api/emergency/test",        self._handle_emergency_test)
        app.router.add_get("/api/tariff/status",           self._handle_tariff_status)

        # Gebündelte Assets der Oberfläche. Vite legt sie unter assets/ ab; die
        # Pfade in index.html sind relativ, damit sie auch unter dem
        # Ingress-Präfix auflösen (D-036).
        app.router.add_static("/assets/", _STATIC_DIR / "assets", name="assets")

        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "0.0.0.0", 8099)
        await site.start()
        log.info("Web UI available on port 8099.")

        # Scheduler als Task starten und auf ein Stopp-Signal warten
        stop_event = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            try:
                loop.add_signal_handler(sig, stop_event.set)
            except NotImplementedError:
                # Signal-Handler werden nicht auf allen Plattformen unterstützt
                pass

        # Einmal beim Start: die Add-on-Version steht nur beim Supervisor. Sie
        # geht in die Kartendaten ein und darf keinen Zyklus kosten (D-046).
        self._addon_version = await self.config.addon_version()

        scheduler_task = asyncio.create_task(self._scheduler())
        watcher_task = asyncio.create_task(self._emergency_watcher())
        tariff_task = asyncio.create_task(self._tariff_loop())
        try:
            await stop_event.wait()
        finally:
            log.info("Herunterfahren – Scheduler stoppen und Ressourcen freigeben.")
            for task in (scheduler_task, watcher_task, tariff_task):
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
            await self.insight.close()
            await self.ha.close()
            await self.supervisor.close()
            await runner.cleanup()


# ---------------------------------------------------------------------------
# Einstiegspunkt
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    asyncio.run(HEMSApp().run())
