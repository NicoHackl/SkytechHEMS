"""Add-on-Optionen: Normalisierung, Validierung, Revision und Diff.

Einziger Ort, an dem entschieden wird, ob eine gespeicherte Konfiguration gültig
ist. Der Controller instanziiert nur, was hier durchgekommen ist; die Oberfläche
zeigt genau dieselben Feldfehler an. Zwei Quellen für „welche Felder hat ein
Gerät" würden sonst auseinanderlaufen.

Das Supervisor-Schema kann das nicht übernehmen: eine gemischte Objektliste
kennt keine bedingten Pflichtfelder, und eine Pflichtmarkierung für ein
klassenspezifisches Feld machte alle anderen Klassen ungültig. Die Anwendung ist
deshalb die autoritative Validierung.
"""

import hashlib
import json
import keyword
import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from emergency_rules import condition_error, target_error
from formula import FUNCTION_WHITELIST, RESERVED_OUTPUT_NAMES, validate_formula_source

# ---------------------------------------------------------------------------
# Feste Wertebereiche
# ---------------------------------------------------------------------------

# Normale Regelmodi, für die es Regellogik gibt. Frei erfundene Namen sind
# unzulässig – ohne Fachlogik wäre ein Modus nur ein Etikett.
NORMAL_MODES: Tuple[str, ...] = ("manuell", "nur_heizen", "nur_laden")
# Sondermodi von input_select.ems_regelmodus. Sie gehören weder in
# available_modes noch in allowed_modes und sind immer unterstützt.
SPECIAL_MODES: Tuple[str, ...] = ("auto", "aus")
# Alt-Wert aus Konfigurationen vor der Modus-Trennung.
LEGACY_MODE = "auto"

DEVICE_CLASSES: Tuple[str, ...] = ("controllable", "binary", "battery", "wallbox")
LOG_LEVELS: Tuple[str, ...] = ("debug", "info", "warning", "error")
OUTPUT_UNITS: Tuple[str, ...] = ("watt", "ampere")
CHARGING_BACKENDS = ("", "evms", "wallbox_provider", "automation")
# Anbindungen der Klasse wallbox – dort ist eine Anbindung Pflicht.
WALLBOX_BACKENDS: Tuple[str, ...] = ("evms", "wallbox_provider", "automation")
PHASE_VALUES: Tuple[str, ...] = ("1", "3", "1,3")
POWER_SIGNS: Tuple[str, ...] = ("positiv_laden", "positiv_entladen")
# Geltungsbereich der geschützten Mindestleistung. Der Standard ist bewusst der
# bisherige Pfad: Bestandsanlagen dürfen ihr Regelverhalten nicht ändern.
PROTECTED_MINIMUM_SCOPE_BINARY_ONLY = "binary_only"
PROTECTED_MINIMUM_SCOPE_BINARY_AND_CONTROLLABLE = "binary_and_controllable"
PROTECTED_MINIMUM_SCOPES: Tuple[str, ...] = (
    PROTECTED_MINIMUM_SCOPE_BINARY_ONLY,
    PROTECTED_MINIMUM_SCOPE_BINARY_AND_CONTROLLABLE,
)
# Vorzeichenkonvention des Netzsensors der Flow Card. Absichtlich eigene Werte:
# ein Netzsensor kennt Bezug und Einspeisung, kein Laden und Entladen.
GRID_POWER_SIGNS: Tuple[str, ...] = ("positiv_bezug", "positiv_einspeisung")
# Optionen, die der Betriebsart-Helfer eines Speichers tragen muss.
BATTERY_MODE_OPTIONS: Tuple[str, ...] = ("laden", "entladen", "standby")

# Home Assistant slugifiziert Umlaute (ü→u, ö→o, ä→a, ß→ss), daher dieser ASCII-Name.
DEFAULT_RESIDUAL_ENTITY = "sensor.verfugbare_leistung_fur_uberschussverbraucher"

INTERVAL_MIN_S = 1
INTERVAL_MAX_S = 300

_NAME_RE = re.compile(r"^[a-z0-9_]+$")
_ENTITY_RE = re.compile(r"^[a-z][a-z0-9_]*\.[a-z0-9_]+$")
_TIME_OF_DAY_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_ATTRIBUTE_RE = re.compile(r"^[a-z_][a-z0-9_]*$")
_HOSTNAME_RE = re.compile(r"^[a-zA-Z0-9]([a-zA-Z0-9.-]{0,251}[a-zA-Z0-9])?$")
# Strenger als _NAME_RE: ein Formel-Zeilenname (D-045) landet als Python-Bezeichner
# im Namespace einer Formel, _NAME_RE erlaubt aber z. B. führende Ziffern ("123"),
# was kein gültiger Bezeichner ist.
_FORMULA_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")
# HA-Icon-Name der Form "satz:name". Bewusst nicht auf "mdi:" festgelegt: eigene
# Icon-Sets (z. B. "cli:", "phu:") sind gleichwertig; nur ein fehlendes Präfix
# ist ein Tippfehler, den die Karte stumm mit einem leeren Symbol quittierte.
_ICON_RE = re.compile(r"^[a-z0-9_-]+:[a-z0-9_-]+$")

# ---------------------------------------------------------------------------
# Formular-Startwerte der verpflichtenden Add-on-Fallbacks
# ---------------------------------------------------------------------------

# `technical_maximum: 0` ist absichtlich ungültig: ein neu angelegtes Gerät ist
# damit noch nicht speicherfähig, die reale Obergrenze muss eingetragen werden.
CONTROLLABLE_FALLBACK_DEFAULTS: Dict[str, float] = {
    "technical_minimum":   0.0,
    "technical_maximum":   0.0,
    "increase_delay_s":   60.0,
    "decrease_delay_s":   60.0,
    "maximum_step_change": 1000.0,
    "minimum_step_change": 0.0,
}

BINARY_FALLBACK_DEFAULTS: Dict[str, float] = {
    "power_w":       0.0,
    "on_reserve_w":  0.0,
    "min_runtime_s": 0.0,
    "min_offtime_s": 0.0,
    "off_delay_s":   0.0,
}

# Optionale Add-on-Fallbacks eines Binärgeräts (D-054). Fehlen sie in einer
# Bestandskonfiguration, greift der Default – das Gerät wird davon nicht
# inaktiv. 0 s Einschaltverzögerung ist das Verhalten vor D-054.
BINARY_STATIC_DEFAULTS: Dict[str, float] = {
    "on_delay_s": 0.0,
}

# Zeitschutz einer Wallbox (Ersatzwerte der Helfer mindestlaufzeit_s und
# mindestauszeit_s). Fehlen sie, greift 0 s – wie beim Binärgerät mit on_delay_s.
WALLBOX_STATIC_DEFAULTS: Dict[str, float] = {
    "charging_feedback_timeout_s": 90.0,
    "min_runtime_s": 0.0,
    "min_offtime_s": 0.0,
}

# Ersetzen die entfallenen HA-Helfer soc_max_hysterese_prozent und
# min_umschaltzeit_s des Speichers. Fehlen sie in einer Bestandskonfiguration,
# greift der Default – anders als bei den Feldern oben wird der Speicher davon
# nicht inaktiv.
BATTERY_STATIC_DEFAULTS: Dict[str, float] = {
    "soc_max_hysteresis_percent": 2.0,
    "direction_switch_delay_s":   5.0,
}

# Verpflichtende statische Leistungsgrenzen ohne Default oder Fallback. Neue
# Formulare lassen beide Felder leer, damit die reale Gerätegrenze ausdrücklich
# gepflegt werden muss. Eine bewusst eingetragene 0 bleibt gültig und sperrt nur
# die betreffende Richtung.
BATTERY_POWER_FIELDS: Tuple[str, ...] = (
    "available_charge_power_w",
    "available_discharge_power_w",
)

GLOBAL_DEFAULTS: Dict[str, Any] = {
    "interval_s": 30,
    "log_level": "info",
    "post_cycle_script": "",
    "residual_power_entity": DEFAULT_RESIDUAL_ENTITY,
    # Nur für AC-Speicher: Die Hausleistungsbilanz ist absichtlich nicht
    # derselbe Wert wie der konservativ geglättete Überschuss-Sensor.
    "battery_residual_power_entity": "",
    "speicher_in_residual_enthalten": True,
    # Bestandsverhalten: Der Schutz gilt nur gegenüber binären Verbrauchern.
    "protected_minimum_scope": PROTECTED_MINIMUM_SCOPE_BINARY_ONLY,
    # Formel-basierte Sensorwerte (D-045): liefert der Code einen gültigen Wert,
    # ersetzt er die jeweilige Entität oben vollständig. Leer = keine Formel,
    # Verhalten bleibt exakt das der beiden Felder oben.
    "residual_formula_variables": [],
    "residual_formula_code": "",
    "battery_residual_formula_variables": [],
    "battery_residual_formula_code": "",
    # Notabschaltung (D-059). Leere Entität = aus. Die Zielzeilen setzen
    # Geräte beim Auslösen zurück in ihre eigene Automatik.
    "emergency_condition_entity": "",
    "emergency_condition_operator": "==",
    "emergency_condition_value": "",
    "emergency_targets": [],
    # Flow Card (D-046/D-047): reine Anzeigedaten. Sie beeinflussen die Regelung
    # nicht und stehen deshalb bewusst nicht in GLOBAL_KEYS_FORCING_SHUTDOWN.
    "flow_publish": False,
    "flow_title": "Leistungsfluss",
    "flow_watt_threshold": 1000,
    "flow_animation": True,
    "flow_house_node": True,
    # CSS-Farbe des Rings um ein freigegebenes Geraet. Leer = weisser
    # Standardwert der Karte (D-052).
    "flow_freigabe_ring_farbe": "",
    "flow_pv_power_entities": [],
    "flow_pv_label": "Photovoltaik",
    "flow_grid_power_entity": "",
    "flow_grid_power_sign": "positiv_bezug",
    "flow_grid_import_entity": "",
    "flow_grid_export_entity": "",
    "flow_grid_label": "Netz",
    "flow_house_power_entity": "",
    "flow_house_label": "Haus",
    "flow_battery_label": "",
    "flow_battery_soc_entity": "",
    "flow_battery_power_entity": "",
    "flow_battery_power_sign": "positiv_laden",
    "flow_battery_charge_power_entity": "",
    "flow_battery_discharge_power_entity": "",
    # Navigationsziele je Knoten (D-049). Leer = More-Info-Dialog wie bisher.
    "flow_nav_pv": "",
    "flow_nav_grid": "",
    "flow_nav_house": "",
    "flow_nav_battery": "",
    "flow_nav_rest": "",
    # Dynamischer Strompreis (D-065): reine Datenerhebung und Anzeige, kein
    # Regelpfad – deshalb nicht in GLOBAL_KEYS_FORCING_SHUTDOWN.
    "tariff_enabled": False,
    "tariff_price_entity": "",
    "tariff_price_interval": "auto",
    "tariff_tomorrow_warning_time": "15:00",
    "pv_today_entity": "",
    "pv_tomorrow_entity": "",
    "pv_today_remaining_entity": "",
    "pv_curve_entity": "",
    "pv_curve_attribute": "forecast",
    # Grundlast und Speicherung in Skytech Data Insight (D-065, Phase P4).
    "tariff_house_load_entity": "",
    "pv_actual_entity": "",
    # Netzanschluss und Energiezähler für Data Insight (Vertrag 0.3): nur Datenerhebung.
    "tariff_grid_power_entity": "",
    "tariff_grid_import_energy_entity": "",
    "tariff_grid_export_energy_entity": "",
    "pv_actual_energy_entity": "",
    "tariff_house_load_energy_entity": "",
    # Data Insight: `auto` sucht das Add-on über den Supervisor. Leeres
    # Passwort = Anbindung aus. Das Passwort ist ein Secret (SECRET_OPTION_KEYS).
    "insight_host": "auto",
    "insight_port": 5432,
    "insight_password": "",
}

# Optionen, die nie an die Oberfläche gehen: gelesen werden sie leer, ein leer
# zurückgeschickter Wert heißt „unverändert", `null` heißt „entfernen".
SECRET_OPTION_KEYS: Tuple[str, ...] = ("insight_password",)

# Textfelder des dynamischen Strompreises (D-065). Sie werden beim Normalisieren getrimmt.
TARIFF_TEXT_KEYS: Tuple[str, ...] = (
    "tariff_price_entity", "tariff_price_interval", "tariff_tomorrow_warning_time",
    "pv_today_entity", "pv_tomorrow_entity", "pv_today_remaining_entity",
    "pv_curve_entity", "pv_curve_attribute",
    "tariff_house_load_entity", "pv_actual_entity", "insight_host", "insight_password",
    "tariff_grid_power_entity", "tariff_grid_import_energy_entity", "tariff_grid_export_energy_entity",
    "pv_actual_energy_entity", "tariff_house_load_energy_entity",
)
TARIFF_ENTITY_KEYS: Tuple[str, ...] = (
    "tariff_price_entity", "pv_today_entity", "pv_tomorrow_entity",
    "pv_today_remaining_entity", "pv_curve_entity", "tariff_house_load_entity", "pv_actual_entity",
    "tariff_grid_power_entity", "tariff_grid_import_energy_entity", "tariff_grid_export_energy_entity",
    "pv_actual_energy_entity", "tariff_house_load_energy_entity",
)
TARIFF_INTERVALS: Tuple[str, ...] = ("auto", "15", "60")

# Obergrenze der Umschaltschwelle W/kW. Darüber wäre die Karte nie in kW.
FLOW_WATT_THRESHOLD_MAX = 100000

# Reine Textfelder der Flow Card. Sie werden beim Normalisieren getrimmt.
FLOW_TEXT_KEYS: Tuple[str, ...] = (
    "flow_title", "flow_pv_label", "flow_grid_label", "flow_house_label",
    "flow_battery_label", "flow_grid_power_sign", "flow_battery_power_sign",
    "flow_grid_power_entity", "flow_grid_import_entity", "flow_grid_export_entity",
    "flow_house_power_entity", "flow_battery_soc_entity",
    "flow_battery_power_entity", "flow_battery_charge_power_entity",
    "flow_battery_discharge_power_entity",
    "flow_nav_pv", "flow_nav_grid", "flow_nav_house", "flow_nav_battery", "flow_nav_rest",
    "flow_freigabe_ring_farbe",
)

# Textfelder der Notabschaltung (D-059). Sie werden beim Normalisieren getrimmt.
EMERGENCY_TEXT_KEYS: Tuple[str, ...] = (
    "emergency_condition_entity", "emergency_condition_operator", "emergency_condition_value",
)
EMERGENCY_KEYS: Tuple[str, ...] = EMERGENCY_TEXT_KEYS + ("emergency_targets",)

# Navigationsziele. Geprüft wird die Form, nicht die Existenz: eine gelöschte
# Ansicht darf die Konfiguration nicht ungültig machen.
FLOW_NAV_KEYS: Tuple[str, ...] = (
    "flow_nav_pv", "flow_nav_grid", "flow_nav_house", "flow_nav_battery", "flow_nav_rest",
)

# Entity-Verweise der Flow Card, die auf ihre Form geprüft werden.
FLOW_ENTITY_KEYS: Tuple[str, ...] = (
    "flow_grid_power_entity", "flow_grid_import_entity", "flow_grid_export_entity",
    "flow_house_power_entity", "flow_battery_soc_entity",
    "flow_battery_power_entity", "flow_battery_charge_power_entity",
    "flow_battery_discharge_power_entity",
)

# Ändert sich einer dieser globalen Werte, werden vor einem Neustart vorsorglich
# ALLE alten Geräte sicher deaktiviert – ihre Zuteilung hing daran.
GLOBAL_KEYS_FORCING_SHUTDOWN: Tuple[str, ...] = (
    "residual_power_entity",
    "battery_residual_power_entity",
    "speicher_in_residual_enthalten",
    "protected_minimum_scope",
    "available_modes",
    "residual_formula_variables",
    "residual_formula_code",
    "battery_residual_formula_variables",
    "battery_residual_formula_code",
)

# Gerätefelder, die ausschließlich die Flow Card zeichnen. Sie sind vom
# Abschaltvergleich ausgenommen: ein geändertes Icon darf keinen Heizstab
# abschalten (D-048).
DEVICE_KEYS_DISPLAY_ONLY: Tuple[str, ...] = (
    "flow_show", "flow_icon", "flow_color", "flow_navigation",
    # Grundlast des dynamischen Strompreises (D-065): ändert die Regelung nicht.
    "tariff_in_house_load", "tariff_efficiency_charge", "tariff_efficiency_discharge",
    "tariff_charge_energy_entity", "tariff_discharge_energy_entity",
)


# ---------------------------------------------------------------------------
# Ergebnistypen
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DeviceIssue:
    """Ein Geräteeintrag, der nicht instanziiert werden konnte."""

    index: int
    name: str
    device_class: str
    label: str
    errors: Dict[str, str]


@dataclass
class ValidationResult:
    """Ergebnis einer vollständigen Prüfung der Add-on-Optionen.

    `devices` enthält nur die gültigen Einträge in unveränderter Reihenfolge –
    die Reihenfolge entscheidet bei gleicher Priorität. `inactive_devices`
    behält die ungültigen mit konkreten Feldfehlern, statt sie im Log
    verschwinden zu lassen.
    """

    options: Dict[str, Any]
    devices: List[Dict[str, Any]] = field(default_factory=list)
    inactive_devices: List[DeviceIssue] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    field_errors: Dict[str, str] = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        return not self.errors and not self.field_errors


# ---------------------------------------------------------------------------
# Modus-Listen
# ---------------------------------------------------------------------------

def parse_modes(raw: Any) -> List[str]:
    """Kommagetrennte Modusliste in eine stabile, doppelfreie Liste wandeln.

    Der Alt-Wert `auto` wird auf `manuell` abgebildet. Unbekannte Tokens bleiben
    erhalten, damit die Validierung sie benennen kann – stillschweigendes
    Wegwerfen versteckt einen Tippfehler.
    """
    tokens = [token.strip() for token in str(raw or "").split(",")]
    result: List[str] = []
    for token in tokens:
        if not token:
            continue
        mode = "manuell" if token == LEGACY_MODE else token
        if mode not in result:
            result.append(mode)
    return result


def serialize_modes(modes: List[str]) -> str:
    """Stabile Reihenfolge, keine Duplikate – damit der Revisions-Hash ruhig bleibt."""
    known = [mode for mode in NORMAL_MODES if mode in modes]
    unknown = [mode for mode in modes if mode not in NORMAL_MODES and mode not in known]
    return ",".join(known + unknown)


# ---------------------------------------------------------------------------
# Normalisierung
# ---------------------------------------------------------------------------

def normalize_options(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Abwärtskompatibles Lesen: Defaults setzen, Alt-Werte migrieren.

    Bewusst ohne Prüfung – Normalisieren und Validieren sind zwei Schritte.
    Bestandsoptionen ohne `available_modes` verhalten sich unverändert, weil
    sie auf alle drei normalen Modi abgebildet werden.
    """
    raw = raw or {}
    options: Dict[str, Any] = dict(GLOBAL_DEFAULTS)
    for key, default in GLOBAL_DEFAULTS.items():
        if key in raw:
            options[key] = raw[key]
        else:
            options[key] = default

    options["available_modes"] = serialize_modes(
        parse_modes(raw["available_modes"]) if "available_modes" in raw else list(NORMAL_MODES)
    )
    options["protected_minimum_scope"] = _as_text(options.get("protected_minimum_scope"))
    options["devices"] = [
        _normalize_device(entry) for entry in (raw.get("devices") or [])
        if isinstance(entry, dict)
    ]
    options["residual_formula_variables"] = _normalize_formula_variables(
        raw.get("residual_formula_variables"))
    options["battery_residual_formula_variables"] = _normalize_formula_variables(
        raw.get("battery_residual_formula_variables"))
    options["residual_formula_code"] = _as_text(options.get("residual_formula_code"))
    options["battery_residual_formula_code"] = _as_text(options.get("battery_residual_formula_code"))
    for key in EMERGENCY_TEXT_KEYS:
        options[key] = _as_text(options.get(key))
    options["emergency_targets"] = _normalize_emergency_targets(raw.get("emergency_targets"))

    for key in FLOW_TEXT_KEYS:
        options[key] = _as_text(options.get(key))
    for key in TARIFF_TEXT_KEYS:
        options[key] = _as_text(options.get(key))
    options["flow_pv_power_entities"] = _normalize_flow_entities(
        raw.get("flow_pv_power_entities"))
    return options


def _normalize_flow_entities(raw: Any) -> List[Dict[str, Any]]:
    """PV-Zeilen der Flow Card.

    Objektliste, weil das Add-on-Schema keine einfache Stringliste mit
    Formularunterstützung ausdrücken kann — und weil jede Zeile seit der
    Aufteilung in Summe und Aufschlüsselung ein zweites Feld trägt.

    `in_summe` fehlt in Bestandskonfigurationen und gilt dann als `True`: dort
    wurde jede Zeile summiert, und genau so verhält sie sich weiter.
    """
    zeilen: List[Dict[str, Any]] = []
    for entry in (raw or []):
        if not isinstance(entry, dict):
            continue
        zeilen.append({
            "entity": _as_text(entry.get("entity")),
            "in_summe": bool(entry["in_summe"]) if "in_summe" in entry else True,
        })
    return zeilen


def _normalize_formula_variables(raw: Any) -> List[Dict[str, str]]:
    """Formel-Zeilen (D-045) mit aufgelösten Feldern, ohne Prüfung."""
    return [
        {"name": _as_text(entry.get("name")), "entity": _as_text(entry.get("entity"))}
        for entry in (raw or []) if isinstance(entry, dict)
    ]


def _normalize_emergency_targets(raw: Any) -> List[Dict[str, str]]:
    """Zielzeilen der Notabschaltung (D-059), ohne Prüfung. Der Wert ist immer
    Text: Zahl, Option oder on/off – was er bedeutet, entscheidet die Domain."""
    return [
        {"entity": _as_text(entry.get("entity")), "value": _as_text(entry.get("value"))}
        for entry in (raw or []) if isinstance(entry, dict)
    ]


def _normalize_device(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Ein Geräteeintrag mit aufgelösten Defaults, ohne Prüfung."""
    name = _as_text(raw.get("name"))
    device: Dict[str, Any] = {
        "name": name,
        "class": _as_text(raw.get("class")),
        # label bleibt leer, wenn nichts eingetragen ist: Statusanzeige und
        # Steuerschema haben verschiedene Anzeige-Fallbacks (name bzw. Titelform).
        "label": _as_text(raw.get("label")),
        "entity_prefix": _as_text(raw.get("entity_prefix")) or name,
    }

    # Fehlendes Feld heißt „Bestandskonfiguration" und wird auf `manuell`
    # migriert. Ein ausdrücklich gespeicherter leerer String bleibt leer: das
    # ist ein gültiges Nur-Energy-Pilot-Gerät und darf nicht überschrieben werden.
    if "allowed_modes" in raw:
        device["allowed_modes"] = serialize_modes(parse_modes(raw["allowed_modes"]))
    else:
        device["allowed_modes"] = "manuell"

    # Anzeigefelder der Flow Card, für alle Geräteklassen gleich. Sie gehören
    # zum Gerät, damit sie ein Umsortieren der Liste überleben (D-047).
    device["flow_show"] = bool(raw["flow_show"]) if "flow_show" in raw else True
    device["flow_icon"] = _as_text(raw.get("flow_icon"))
    device["flow_color"] = _as_text(raw.get("flow_color"))
    device["flow_navigation"] = _as_text(raw.get("flow_navigation"))

    cls = device["class"]
    # Bereich „Energie“ (D-075): je Verbraucher ein optionaler HA-Energiezähler und das
    # Kennzeichen, ob er im Gesamtzähler des Hausverbrauchs steckt. Voreinstellung:
    # enthalten – so hat die bisherige Grundlast alle HEMS-Verbraucher abgezogen.
    if cls in ("controllable", "binary", "wallbox"):
        device["energy_entity"] = _as_text(raw.get("energy_entity"))
        device["energy_in_house"] = bool(raw["energy_in_house"]) if "energy_in_house" in raw else True
    # Wallbox-Klasse: Ein Watt-Ladeziel mit Anbindung war bisher `controllable`
    # mit `charging_backend`. Es wird beim Lesen als `wallbox` geführt und beim
    # nächsten Speichern so geschrieben. Ampere-Geräte bleiben unberührt.
    if (cls == "controllable" and _as_text(raw.get("charging_backend"))
            and (_as_text(raw.get("output_unit")) or "watt") == "watt"):
        cls = device["class"] = "wallbox"
    if cls == "wallbox":
        device["charging_backend"] = _as_text(raw.get("charging_backend"))
        for key in CONTROLLABLE_FALLBACK_DEFAULTS:
            device[key] = _as_float(raw.get(key), None) if key in raw else None
        # Fehlt ein Feld, gilt der Default. Ein vorhandener, unbrauchbarer Wert
        # bleibt None und fällt in der Prüfung auf, statt still ersetzt zu werden.
        for key, default in WALLBOX_STATIC_DEFAULTS.items():
            device[key] = _as_float(raw[key], None) if key in raw else default
    elif cls == "controllable":
        device.update({
            "actual_power_entity": _as_text(raw.get("actual_power_entity")),
            "output_unit": _as_text(raw.get("output_unit")) or "watt",
            "charging_backend": _as_text(raw.get("charging_backend")),
            "charging_feedback_timeout_s": (
                _as_float(raw["charging_feedback_timeout_s"], None)
                if "charging_feedback_timeout_s" in raw else 90.0),
            "phases": _as_text(raw.get("phases")) or "1",
            "phase_switch_delay_s": _as_float(raw.get("phase_switch_delay_s"), 300.0),
            "voltage_l1_entity": _as_text(raw.get("voltage_l1_entity")),
            "voltage_l2_entity": _as_text(raw.get("voltage_l2_entity")),
            "voltage_l3_entity": _as_text(raw.get("voltage_l3_entity")),
        })
        for key in CONTROLLABLE_FALLBACK_DEFAULTS:
            device[key] = _as_float(raw.get(key), None) if key in raw else None
    elif cls == "binary":
        device["switch_entity"] = _as_text(raw.get("switch_entity"))
        device["power_actual_entity"] = _as_text(raw.get("power_actual_entity"))
        for key in BINARY_FALLBACK_DEFAULTS:
            device[key] = _as_float(raw.get(key), None) if key in raw else None
        for key, default in BINARY_STATIC_DEFAULTS.items():
            value = _as_float(raw.get(key), None) if key in raw else None
            device[key] = default if value is None else value
    elif cls == "battery":
        device.update({
            "soc_entity": _as_text(raw.get("soc_entity")),
            "charge_power_entity": _as_text(raw.get("charge_power_entity")),
            "discharge_power_entity": _as_text(raw.get("discharge_power_entity")),
            "power_entity": _as_text(raw.get("power_entity")),
            "power_sign": _as_text(raw.get("power_sign")) or "positiv_laden",
            "capacity_kwh": _as_float(raw.get("capacity_kwh"), 0.0),
            # Steckt die Leistung dieses Speichers im Hausverbrauch-Sensor? Nur für
            # die Grundlast des dynamischen Strompreises (D-065), kein Regelpfad.
            "tariff_in_house_load": bool(raw.get("tariff_in_house_load", False)),
            # Wirkungsgrade für die Reichweite des dynamischen Strompreises (D-065).
            "tariff_efficiency_charge": _as_float(raw.get("tariff_efficiency_charge"), 0.92),
            "tariff_efficiency_discharge": _as_float(raw.get("tariff_efficiency_discharge"), 0.92),
            # Lade-/Entladezähler für Data Insight (Vertrag 0.3), reine Datenerhebung.
            "tariff_charge_energy_entity": _as_text(raw.get("tariff_charge_energy_entity")),
            "tariff_discharge_energy_entity": _as_text(raw.get("tariff_discharge_energy_entity")),
        })
        for key in BATTERY_POWER_FIELDS:
            device[key] = _as_float(raw.get(key), None) if key in raw else None
        for key, default in BATTERY_STATIC_DEFAULTS.items():
            value = _as_float(raw.get(key), None) if key in raw else None
            device[key] = default if value is None else value

    return device


# ---------------------------------------------------------------------------
# Validierung
# ---------------------------------------------------------------------------

def validate_options(raw: Optional[Dict[str, Any]]) -> ValidationResult:
    """Prüft globale Felder und jeden Geräteeintrag einzeln.

    Ein ungültiges Gerät macht die übrigen nicht ungültig: es landet in
    `inactive_devices` und wird beim Start nicht instanziiert.
    """
    options = normalize_options(raw)
    result = ValidationResult(options=options)

    _validate_global(options, result)

    available = parse_modes(options["available_modes"])
    seen_names: Dict[str, int] = {}
    seen_prefixes: Dict[str, int] = {}

    for index, device in enumerate(options["devices"]):
        errors = _validate_device(device, index, available, seen_names, seen_prefixes)
        if errors:
            result.field_errors.update(errors)
            result.inactive_devices.append(DeviceIssue(
                index=index,
                name=device["name"],
                device_class=device["class"],
                label=device["label"] or device["name"],
                errors={_short_path(path): text for path, text in errors.items()},
            ))
        else:
            result.devices.append(device)

    return result


def _validate_global(options: Dict[str, Any], result: ValidationResult) -> None:
    interval = _as_float(options.get("interval_s"), None)
    if interval is None or interval != int(interval):
        result.field_errors["interval_s"] = "Ganze Zahl von 1 bis 300 erwartet."
    elif not INTERVAL_MIN_S <= int(interval) <= INTERVAL_MAX_S:
        result.field_errors["interval_s"] = "Zulässig ist ein Wert von 1 bis 300 Sekunden."
    else:
        options["interval_s"] = int(interval)

    if options.get("log_level") not in LOG_LEVELS:
        result.field_errors["log_level"] = (
            "Zulässig sind debug, info, warning oder error."
        )

    script = _as_text(options.get("post_cycle_script"))
    if script and not (script.startswith("script.") and _ENTITY_RE.match(script)):
        result.field_errors["post_cycle_script"] = (
            "Leer lassen oder eine Entity-ID der Form script.<name> eintragen."
        )
    options["post_cycle_script"] = script

    residual = _as_text(options.get("residual_power_entity"))
    if not residual:
        result.field_errors["residual_power_entity"] = "Überschuss-Sensor ist ein Pflichtfeld."
    elif not _ENTITY_RE.match(residual):
        result.field_errors["residual_power_entity"] = "Vollständige Entity-ID erwartet, z. B. sensor.ueberschuss."
    options["residual_power_entity"] = residual

    battery_residual = _as_text(options.get("battery_residual_power_entity"))
    has_battery = any(device.get("class") == "battery" for device in options["devices"])
    if not battery_residual and has_battery:
        result.field_errors["battery_residual_power_entity"] = (
            "Bei einem AC-Speicher ist die Hausleistungsbilanz ein Pflichtfeld."
        )
    elif battery_residual and (
        not battery_residual.startswith("sensor.")
        or not _ENTITY_RE.match(battery_residual)
    ):
        result.field_errors["battery_residual_power_entity"] = (
            "Vollständige Sensor-Entity-ID erwartet, z. B. sensor.hausleistungsbilanz."
        )
    options["battery_residual_power_entity"] = battery_residual

    options["speicher_in_residual_enthalten"] = bool(options.get("speicher_in_residual_enthalten"))

    protected_minimum_scope = options["protected_minimum_scope"]
    if protected_minimum_scope not in PROTECTED_MINIMUM_SCOPES:
        result.field_errors["protected_minimum_scope"] = (
            "Zulässig sind binary_only oder binary_and_controllable."
        )

    _validate_formula(options, result, output_name="ueberschuss",
                      variables_key="residual_formula_variables",
                      code_key="residual_formula_code")
    _validate_formula(options, result, output_name="hausbilanz",
                      variables_key="battery_residual_formula_variables",
                      code_key="battery_residual_formula_code")

    _validate_emergency(options, result)

    unknown = [mode for mode in parse_modes(options["available_modes"])
               if mode not in NORMAL_MODES]
    if unknown:
        result.field_errors["available_modes"] = (
            f"Unbekannte Regelmodi: {', '.join(unknown)}. "
            f"Zulässig sind {', '.join(NORMAL_MODES)}."
        )

    _validate_flow(options, result)
    _validate_tariff(options, result)


def _validate_tariff(options: Dict[str, Any], result: ValidationResult) -> None:
    """Prüft die Quellen des dynamischen Strompreises (D-065).

    Ist das Modul aus, bleiben eingetragene Werte erhalten und werden nur auf
    ihre Form geprüft – so lässt es sich vorbereiten und später einschalten.
    """
    options["tariff_enabled"] = bool(options.get("tariff_enabled"))
    for key in TARIFF_ENTITY_KEYS:
        value = options.get(key) or ""
        if value and not (value.startswith("sensor.") and _ENTITY_RE.match(value)):
            result.field_errors[key] = "Vollständige Sensor-Entity-ID erwartet, z. B. sensor.strompreis."
    if options["tariff_enabled"] and not options.get("tariff_price_entity"):
        result.field_errors["tariff_price_entity"] = "Bei eingeschaltetem dynamischem Strompreis ein Pflichtfeld."
    if options.get("tariff_price_interval") not in TARIFF_INTERVALS:
        result.field_errors["tariff_price_interval"] = "Zulässig sind auto, 15 oder 60."
    if not _TIME_OF_DAY_RE.match(options.get("tariff_tomorrow_warning_time") or ""):
        result.field_errors["tariff_tomorrow_warning_time"] = "Uhrzeit im Format hh:mm erwartet, z. B. 15:00."
    if not _ATTRIBUTE_RE.match(options.get("pv_curve_attribute") or ""):
        result.field_errors["pv_curve_attribute"] = "Attributname erwartet, z. B. forecast."
    host = options.get("insight_host") or ""
    if not (host == "auto" or _HOSTNAME_RE.match(host)):
        result.field_errors["insight_host"] = "auto oder ein Hostname, z. B. e778e1d3-skytech-data-insight."
    port = _as_float(options.get("insight_port"), None)
    if port is None or port != int(port) or not 1 <= int(port) <= 65535:
        result.field_errors["insight_port"] = "Port von 1 bis 65535 erwartet."
    else:
        options["insight_port"] = int(port)


def _validate_flow(options: Dict[str, Any], result: ValidationResult) -> None:
    """Prüft die Anzeigeoptionen der Flow Card (D-046).

    Leere Werte sind überall gültig: die Karte kommt mit fehlenden Knoten
    zurecht und zeichnet dann einfach weniger.
    """
    for key in ("flow_publish", "flow_animation", "flow_house_node"):
        options[key] = bool(options.get(key))

    threshold = _as_float(options.get("flow_watt_threshold"), None)
    if (threshold is None or threshold != int(threshold)
            or not 0 <= int(threshold) <= FLOW_WATT_THRESHOLD_MAX):
        result.field_errors["flow_watt_threshold"] = (
            f"Ganze Zahl von 0 bis {FLOW_WATT_THRESHOLD_MAX} erwartet."
        )
    else:
        options["flow_watt_threshold"] = int(threshold)

    for key in FLOW_NAV_KEYS:
        if not ist_navigationsziel(options.get(key) or ""):
            result.field_errors[key] = NAVIGATION_FEHLER

    for key in FLOW_ENTITY_KEYS:
        value = options.get(key) or ""
        if value and not _ENTITY_RE.match(value):
            result.field_errors[key] = (
                "Vollständige Entity-ID erwartet, z. B. sensor.beispiel."
            )

    # PV-Zeilen: jede braucht eine Entität, Duplikate sind ein Feldfehler —
    # über beide Gruppen hinweg, sonst stünde dieselbe Leistung einmal in der
    # Summe und einmal in der Aufschlüsselung.
    netz_entitaeten = {
        _as_text(options.get(key))
        for key in ("flow_grid_power_entity", "flow_grid_import_entity",
                    "flow_grid_export_entity")
        if _as_text(options.get(key))
    }
    seen: Dict[str, int] = {}
    for index, row in enumerate(options.get("flow_pv_power_entities") or []):
        entity = row.get("entity", "")
        path = f"flow_pv_power_entities[{index}].entity"
        if not entity:
            result.field_errors[path] = "Entität ist ein Pflichtfeld."
        elif not _ENTITY_RE.match(entity):
            result.field_errors[path] = (
                "Vollständige Entity-ID erwartet, z. B. sensor.beispiel."
            )
        elif entity in seen:
            result.field_errors[path] = (
                f"Diese Entität steht bereits in Zeile {seen[entity] + 1}."
            )
        elif entity in netz_entitaeten:
            # Der Netzsensor als Erzeugung verdreht die gesamte Bilanz: die
            # Karte rechnet die Hausleistung daraus und kommt auf Unsinn.
            result.field_errors[path] = (
                "Diese Entität ist bereits als Netzsensor eingetragen. "
                "Netzleistung ist keine Erzeugung."
            )
        else:
            seen[entity] = index

    # Netz: genau ein Weg. Beide zugleich ergäben zwei Wahrheiten am selben Knoten.
    grid_signed = options["flow_grid_power_entity"]
    grid_split = (options["flow_grid_import_entity"], options["flow_grid_export_entity"])
    if grid_signed and any(grid_split):
        result.field_errors["flow_grid_power_entity"] = (
            "Entweder ein signierter Netzsensor oder getrennte Sensoren für "
            "Bezug und Einspeisung – nicht beides."
        )
    if grid_signed and options["flow_grid_power_sign"] not in GRID_POWER_SIGNS:
        result.field_errors["flow_grid_power_sign"] = (
            "Zulässig sind positiv_bezug oder positiv_einspeisung."
        )

    # Batterie: sobald sie überhaupt gezeichnet werden soll, braucht sie genau
    # eine Leistungsvariante – dieselbe Regel wie bei der Geräteklasse battery.
    battery_wanted = bool(options["flow_battery_label"] or options["flow_battery_soc_entity"])
    battery_signed = options["flow_battery_power_entity"]
    battery_split = (options["flow_battery_charge_power_entity"],
                     options["flow_battery_discharge_power_entity"])
    if battery_signed and any(battery_split):
        result.field_errors["flow_battery_power_entity"] = (
            "Entweder ein signierter Sensor oder das Paar aus Lade- und "
            "Entladeleistung – nicht beides."
        )
    elif battery_wanted and not battery_signed and not all(battery_split):
        result.field_errors["flow_battery_power_entity"] = (
            "Pflicht, sobald die Batterie gezeichnet wird: entweder ein "
            "signierter Sensor oder Lade- und Entladeleistung zusammen."
        )
    if battery_signed and options["flow_battery_power_sign"] not in POWER_SIGNS:
        result.field_errors["flow_battery_power_sign"] = (
            "Zulässig sind positiv_laden oder positiv_entladen."
        )

    # Ohne einen einzigen Standardwert hätte die Karte nichts zu zeichnen.
    has_any = bool(
        (options.get("flow_pv_power_entities") or [])
        or grid_signed or any(grid_split)
        or options["flow_house_power_entity"]
        or battery_wanted
    )
    if options["flow_publish"] and not has_any:
        result.field_errors["flow_publish"] = (
            "Für die Veröffentlichung wird mindestens ein Standardwert benötigt."
        )


def _validate_device(device: Dict[str, Any], index: int, available: List[str],
                     seen_names: Dict[str, int],
                     seen_prefixes: Dict[str, int]) -> Dict[str, str]:
    """Feldfehler eines Geräts als {„devices[i].feld": deutsche Meldung}."""
    errors: Dict[str, str] = {}

    def fail(field_name: str, text: str) -> None:
        errors[f"devices[{index}].{field_name}"] = text

    name = device["name"]
    if not name:
        fail("name", "Name ist ein Pflichtfeld.")
    elif not _NAME_RE.match(name):
        fail("name", "Nur Kleinbuchstaben, Ziffern und Unterstriche erlaubt.")
    elif name in seen_names:
        fail("name", f"Name ist bereits an Position {seen_names[name] + 1} vergeben.")
    else:
        seen_names[name] = index

    prefix = device["entity_prefix"]
    if prefix and not _NAME_RE.match(prefix):
        fail("entity_prefix", "Nur Kleinbuchstaben, Ziffern und Unterstriche erlaubt.")
    elif prefix and prefix in seen_prefixes:
        fail("entity_prefix",
             f"Präfix ist bereits an Position {seen_prefixes[prefix] + 1} vergeben.")
    elif prefix:
        seen_prefixes[prefix] = index

    icon = device.get("flow_icon") or ""
    if icon and not _ICON_RE.match(icon):
        fail("flow_icon", "Leer lassen oder einen Namen der Form satz:beispiel eintragen, "
             "z. B. mdi:radiator oder cli:beispiel.")

    if not ist_navigationsziel(device.get("flow_navigation") or ""):
        fail("flow_navigation", NAVIGATION_FEHLER)

    cls = device["class"]
    if cls not in DEVICE_CLASSES:
        fail("class", f"Zulässig sind {', '.join(DEVICE_CLASSES)}.")
        return errors

    # Leere Auswahl ist gültig: Nur-Energy-Pilot-Gerät.
    for mode in parse_modes(device["allowed_modes"]):
        if mode not in NORMAL_MODES:
            fail("allowed_modes", f"Unbekannter Regelmodus '{mode}'.")
            break
        if mode not in available:
            fail("allowed_modes",
                 f"Regelmodus '{mode}' ist global nicht aktiviert.")
            break

    if cls == "controllable":
        _validate_controllable(device, fail)
    elif cls == "wallbox":
        _validate_wallbox(device, fail)
    elif cls == "binary":
        _validate_binary(device, fail)
    else:
        _validate_battery(device, fail)

    return errors


def _validate_formula(options: Dict[str, Any], result: ValidationResult, *,
                      output_name: str, variables_key: str, code_key: str) -> None:
    """Prüft eine Formel-Zeilenliste plus zugehörigen Code (D-045).

    Feldfehler folgen demselben Pfadmuster wie Geräte: `<variables_key>[i].name`
    bzw. `.entity`, der Code-Fehler landet unter `<code_key>`.
    """
    variables = options.get(variables_key) or []
    seen: Dict[str, int] = {}
    names: List[str] = []

    for index, row in enumerate(variables):
        name = row.get("name", "")
        entity = row.get("entity", "")
        prefix = f"{variables_key}[{index}]"

        if not name:
            result.field_errors[f"{prefix}.name"] = "Name ist ein Pflichtfeld."
        elif not _FORMULA_NAME_RE.match(name):
            result.field_errors[f"{prefix}.name"] = (
                "Muss mit einem Kleinbuchstaben beginnen, danach nur Kleinbuchstaben, "
                "Ziffern und Unterstriche."
            )
        elif keyword.iskeyword(name):
            result.field_errors[f"{prefix}.name"] = f"'{name}' ist ein Python-Schlüsselwort."
        elif name in RESERVED_OUTPUT_NAMES:
            result.field_errors[f"{prefix}.name"] = (
                f"'{name}' ist die Ausgabevariable und als Zeilenname nicht zulässig."
            )
        elif name in FUNCTION_WHITELIST:
            result.field_errors[f"{prefix}.name"] = f"'{name}' ist eine reservierte Funktion."
        elif name in seen:
            result.field_errors[f"{prefix}.name"] = (
                f"Name ist bereits in Zeile {seen[name] + 1} vergeben."
            )
        else:
            seen[name] = index
            names.append(name)

        if not entity:
            result.field_errors[f"{prefix}.entity"] = "Entität ist ein Pflichtfeld."
        elif not _ENTITY_RE.match(entity):
            result.field_errors[f"{prefix}.entity"] = "Vollständige Entity-ID erwartet, z. B. sensor.beispiel."

    code = options.get(code_key) or ""
    if code.strip():
        variable_names = names + [f"{name}_valid" for name in names]
        error = validate_formula_source(code, variable_names, output_name)
        if error:
            result.field_errors[code_key] = error


def _validate_emergency(options: Dict[str, Any], result: ValidationResult) -> None:
    """Prüft Bedingung und Zielzeilen der Notabschaltung (D-059).

    Die fachlichen Regeln liegen in `emergency.py`, damit Validierung und
    Ausführung nicht auseinanderlaufen; hier kommt nur das Entitätsformat dazu.
    """
    entity = options["emergency_condition_entity"]
    if entity and not _ENTITY_RE.match(entity):
        result.field_errors["emergency_condition_entity"] = (
            "Vollständige Entity-ID erwartet, z. B. binary_sensor.netz."
        )
    for key, text in condition_error(entity, options["emergency_condition_operator"],
                                     options["emergency_condition_value"]).items():
        result.field_errors[f"emergency_condition_{key}"] = text

    for index, row in enumerate(options["emergency_targets"]):
        prefix = f"emergency_targets[{index}]"
        if row["entity"] and not _ENTITY_RE.match(row["entity"]):
            result.field_errors[f"{prefix}.entity"] = (
                "Vollständige Entity-ID erwartet, z. B. select.e3dc_betriebsart."
            )
            continue
        for key, text in target_error(row["entity"], row["value"]).items():
            result.field_errors[f"{prefix}.{key}"] = text


def _validate_controllable(device: Dict[str, Any], fail) -> None:
    _optional_entity(device, "energy_entity", fail)
    if not device["charging_backend"]:
        _require_entity(device, "actual_power_entity", fail)
    elif device["actual_power_entity"]:
        fail("actual_power_entity", "Bei einer Wallbox-Anbindung kommt die Istleistung aus der Schnittstelle; leer lassen.")

    if device["charging_backend"] not in CHARGING_BACKENDS:
        fail("charging_backend", "Zulässig sind leer, evms, wallbox_provider oder automation.")
    if device["charging_backend"]:
        if device["output_unit"] != "watt":
            fail("output_unit", "Die Wallbox-Anbindung erwartet Watt.")
        _number(device, "charging_feedback_timeout_s", fail, exclusive_minimum=0.0,
                text="Endliche Zeit über 0 Sekunden für die Rückmeldung erforderlich.")

    if device["output_unit"] not in OUTPUT_UNITS:
        fail("output_unit", "Zulässig sind watt oder ampere.")
    if device["phases"] not in PHASE_VALUES:
        fail("phases", "Zulässig sind \"1\", \"3\" oder \"1,3\".")
    _optional_entity(device, "voltage_l1_entity", fail)
    _optional_entity(device, "voltage_l2_entity", fail)
    _optional_entity(device, "voltage_l3_entity", fail)

    unit = "A" if device["output_unit"] == "ampere" else "W"
    minimum = _number(device, "technical_minimum", fail, minimum=0.0,
                      text=f"Pflichtfeld: endliche Zahl ab 0 {unit}.")
    maximum = _number(device, "technical_maximum", fail, exclusive_minimum=0.0,
                      text=f"Pflichtfeld: endliche Zahl über 0 {unit}.")
    if minimum is not None and maximum is not None and maximum < minimum:
        fail("technical_maximum", "Muss mindestens so groß sein wie das technische Minimum.")

    _number(device, "increase_delay_s", fail, minimum=0.0,
            text="Pflichtfeld: endliche Zahl ab 0 Sekunden.")
    _number(device, "decrease_delay_s", fail, minimum=0.0,
            text="Pflichtfeld: endliche Zahl ab 0 Sekunden.")
    step_max = _number(device, "maximum_step_change", fail, exclusive_minimum=0.0,
                       text=f"Pflichtfeld: endliche Zahl über 0 {unit}.")
    step_min = _number(device, "minimum_step_change", fail, minimum=0.0,
                       text=f"Pflichtfeld: endliche Zahl ab 0 {unit}.")
    if step_min is not None and step_max is not None and step_min > step_max:
        fail("minimum_step_change", "Darf die maximale Änderung pro Schritt nicht übersteigen.")


def _validate_wallbox(device: Dict[str, Any], fail) -> None:
    """Watt-Ladeziel mit Pflicht-Anbindung; Strom und Phasen wählt der Empfänger."""
    if device["charging_backend"] not in WALLBOX_BACKENDS:
        fail("charging_backend", "Pflichtfeld: evms, wallbox_provider oder automation.")
    _number(device, "charging_feedback_timeout_s", fail, exclusive_minimum=0.0,
            text="Endliche Zeit über 0 Sekunden für die Rückmeldung erforderlich.")
    minimum = _number(device, "technical_minimum", fail, minimum=0.0,
                      text="Pflichtfeld: endliche Zahl ab 0 W.")
    maximum = _number(device, "technical_maximum", fail, exclusive_minimum=0.0,
                      text="Pflichtfeld: endliche Zahl über 0 W.")
    if minimum is not None and maximum is not None and maximum < minimum:
        fail("technical_maximum", "Muss mindestens so groß sein wie das technische Minimum.")
    _number(device, "increase_delay_s", fail, minimum=0.0,
            text="Pflichtfeld: endliche Zahl ab 0 Sekunden.")
    _number(device, "decrease_delay_s", fail, minimum=0.0,
            text="Pflichtfeld: endliche Zahl ab 0 Sekunden.")
    step_max = _number(device, "maximum_step_change", fail, exclusive_minimum=0.0,
                       text="Pflichtfeld: endliche Zahl über 0 W.")
    step_min = _number(device, "minimum_step_change", fail, minimum=0.0,
                       text="Pflichtfeld: endliche Zahl ab 0 W.")
    if step_min is not None and step_max is not None and step_min > step_max:
        fail("minimum_step_change", "Darf die maximale Änderung pro Schritt nicht übersteigen.")
    for key in ("min_runtime_s", "min_offtime_s"):
        _number(device, key, fail, minimum=0.0, text="Endliche Zahl ab 0 Sekunden.")


def _validate_binary(device: Dict[str, Any], fail) -> None:
    _optional_entity(device, "energy_entity", fail)
    _require_entity(device, "switch_entity", fail)
    _optional_entity(device, "power_actual_entity", fail)
    _number(device, "power_w", fail, exclusive_minimum=0.0,
            text="Pflichtfeld: endliche Zahl über 0 W.")
    for key in ("on_reserve_w", "min_runtime_s", "min_offtime_s", "off_delay_s"):
        unit = "W" if key.endswith("_w") else "Sekunden"
        _number(device, key, fail, minimum=0.0,
                text=f"Pflichtfeld: endliche Zahl ab 0 {unit}.")
    _number(device, "on_delay_s", fail, minimum=0.0,
            text="Endliche Zahl ab 0 Sekunden.")


def _validate_battery_sensors(device: Dict[str, Any], fail) -> None:
    """Ohne Schnittstellen-Sensor: SoC-Sensor und genau eine Leistungsvariante."""
    _require_entity(device, "soc_entity", fail)
    signed = device["power_entity"]
    pair = (device["charge_power_entity"], device["discharge_power_entity"])
    if signed and any(pair):
        fail("power_entity",
             "Entweder ein signierter Sensor oder das Paar aus Lade- und "
             "Entladeleistung – nicht beides.")
    elif signed:
        _optional_entity(device, "power_entity", fail)
        if device["power_sign"] not in POWER_SIGNS:
            fail("power_sign", "Zulässig sind positiv_laden oder positiv_entladen.")
    elif all(pair):
        _optional_entity(device, "charge_power_entity", fail)
        _optional_entity(device, "discharge_power_entity", fail)
    else:
        fail("power_entity",
             "Pflicht: entweder power_entity oder charge_power_entity zusammen "
             "mit discharge_power_entity.")


def _validate_battery(device: Dict[str, Any], fail) -> None:
    for key in BATTERY_POWER_FIELDS:
        _number(device, key, fail, minimum=0.0,
                text="Pflichtfeld: endliche Zahl ab 0 W.")

    _validate_battery_sensors(device, fail)

    capacity = _as_float(device.get("capacity_kwh"), None)
    if capacity is None or not math.isfinite(capacity) or capacity < 0:
        fail("capacity_kwh", "Endliche Zahl ab 0 kWh erwartet.")
    for key in ("tariff_efficiency_charge", "tariff_efficiency_discharge"):
        _number(device, key, fail, minimum=0.5, maximum=1.0, text="Wirkungsgrad von 0,5 bis 1,0 erwartet.")
    for key in ("tariff_charge_energy_entity", "tariff_discharge_energy_entity"):
        _optional_entity(device, key, fail)

    _number(device, "soc_max_hysteresis_percent", fail, minimum=0.0, maximum=100.0,
            text="Endliche Zahl von 0 bis 100 Prozent erwartet.")
    _number(device, "direction_switch_delay_s", fail, minimum=0.0,
            text="Endliche Zahl ab 0 Sekunden erwartet.")


# ---------------------------------------------------------------------------
# Revision und Diff
# ---------------------------------------------------------------------------

def revision(raw_options: Optional[Dict[str, Any]]) -> str:
    """Kanonischer Hash über die ROHEN gespeicherten Optionen.

    Roh und nicht normalisiert: nur so fällt auch eine Änderung auf, die über
    die native Add-on-Seite an einem Feld vorgenommen wurde, das diese
    Oberfläche gar nicht anzeigt.
    """
    canonical = json.dumps(raw_options or {}, sort_keys=True,
                           separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def devices_needing_shutdown(old_raw: Optional[Dict[str, Any]],
                             new_raw: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Alte Geräte, deren Ausgänge vor einem Neustart sicher zu setzen sind.

    Maßgeblich ist die ALTE, laufende Konfiguration: nur deren Schreibziele
    existieren gerade. Reine Änderungen an Log-Level, Intervall oder
    Post-Cycle-Skript brauchen keine Ausgangsänderung.
    """
    old = normalize_options(old_raw)
    new = normalize_options(new_raw)

    if any(old.get(key) != new.get(key) for key in GLOBAL_KEYS_FORCING_SHUTDOWN):
        return list(old["devices"])

    # Anzeigefelder bleiben außen vor: ein neues Icon ist kein Grund, einen
    # laufenden Heizstab abzuschalten (D-048).
    new_by_name = {device["name"]: _without_display_keys(device)
                   for device in new["devices"]}
    return [device for device in old["devices"]
            if new_by_name.get(device["name"]) != _without_display_keys(device)]


def _without_display_keys(device: Dict[str, Any]) -> Dict[str, Any]:
    return {key: value for key, value in device.items()
            if key not in DEVICE_KEYS_DISPLAY_ONLY}


def merge_known_fields(stored_raw: Optional[Dict[str, Any]],
                       draft: Dict[str, Any]) -> Dict[str, Any]:
    """Bekannte UI-Felder in die frisch gelesenen rohen Optionen mischen.

    Unbekannte künftige Top-Level-Felder bleiben dadurch erhalten – ein
    vollständiges Überschreiben würde sie stillschweigend löschen.
    """
    merged = dict(stored_raw or {})
    normalized = normalize_options(draft)
    for key in list(GLOBAL_DEFAULTS) + ["available_modes", "devices"]:
        merged[key] = normalized[key]
    return merged


# ---------------------------------------------------------------------------
# Kleine Helfer
# ---------------------------------------------------------------------------

NAVIGATION_FEHLER = (
    "Leer lassen oder einen Pfad innerhalb dieser Home-Assistant-Instanz "
    "eintragen, z. B. /dashboard-pv/pv."
)


def ist_navigationsziel(pfad: str) -> bool:
    """Ist das ein Pfad innerhalb dieser HA-Instanz?

    Geprüft wird die Form, nicht die Existenz — eine gelöschte Ansicht darf die
    Konfiguration nicht ungültig machen. Ausgeschlossen sind fremde Ziele:
    `//host/…` wäre protokollrelativ, und ein Doppelpunkt ließe `http://…`
    ebenso durch wie `javascript:…`.
    """
    if not pfad:
        return True
    if not pfad.startswith("/") or pfad.startswith("//"):
        return False
    if ":" in pfad:
        return False
    return not any(zeichen.isspace() for zeichen in pfad)


def _as_text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _as_float(value: Any, default: Optional[float]) -> Optional[float]:
    if isinstance(value, bool) or value is None or value == "":
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def _number(device: Dict[str, Any], key: str, fail, *, text: str,
            minimum: Optional[float] = None,
            exclusive_minimum: Optional[float] = None,
            maximum: Optional[float] = None) -> Optional[float]:
    value = device.get(key)
    if value is None or not isinstance(value, (int, float)) or not math.isfinite(value):
        fail(key, text)
        return None
    if minimum is not None and value < minimum:
        fail(key, text)
        return None
    if exclusive_minimum is not None and value <= exclusive_minimum:
        fail(key, text)
        return None
    if maximum is not None and value > maximum:
        fail(key, text)
        return None
    return float(value)


def _require_entity(device: Dict[str, Any], key: str, fail) -> None:
    value = device.get(key) or ""
    if not value:
        fail(key, "Pflichtfeld: vollständige Entity-ID einer vorhandenen Entität.")
    elif not _ENTITY_RE.match(value):
        fail(key, "Vollständige Entity-ID erwartet, z. B. sensor.beispiel.")


def _optional_entity(device: Dict[str, Any], key: str, fail) -> None:
    value = device.get(key) or ""
    if value and not _ENTITY_RE.match(value):
        fail(key, "Vollständige Entity-ID erwartet, z. B. sensor.beispiel.")


def _short_path(path: str) -> str:
    """„devices[2].technical_maximum" → „technical_maximum" für die Gerätekarte."""
    return path.split(".", 1)[1] if "." in path else path


def mask_secrets(options: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, bool]]:
    """Secrets für die Oberfläche leeren; zurück kommt zusätzlich, welche gesetzt sind."""
    masked = dict(options)
    is_set = {key: bool(_as_text(options.get(key))) for key in SECRET_OPTION_KEYS}
    for key in SECRET_OPTION_KEYS:
        masked[key] = ""
    return masked, is_set


def restore_secrets(draft: Dict[str, Any], stored_raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Leerer Wert = unverändert (gespeicherten nehmen), `None` = entfernen, sonst neu."""
    restored = dict(draft)
    for key in SECRET_OPTION_KEYS:
        value = draft.get(key, "")
        if value is None:
            restored[key] = ""
        elif _as_text(value) == "":
            restored[key] = _as_text((stored_raw or {}).get(key))
    return restored
