"""Aufzeichnung der Anzeige-Sensoren des dynamischen Strompreises (D-065).

Nachgestellt aus dem Betrieb (24.12.2026):

* `sensor.ems_dyn_verbrauch_prognose` schrieb jede Minute einen neuen Zustand
  (rund 7 100 Einträge je Woche), weil „bis Ende morgen“ ab `now` gerechnet wurde.
* `sensor.ems_dyn_speicher_reichweite` lief bei leerem Speicher alle 15 min mit der
  Uhr mit und zappelte an der Rundungsgrenze.
* `sensor.ems_dyn_preisfenster` war bei leerem Speicher dauerhaft `unavailable`,
  weil das Fenster vor dem Leerlaufen liegen musste – also vor „jetzt“.
"""

import asyncio
import copy
from datetime import datetime, timedelta, timezone

import pytest

from tariff.analysis import analyse, block_slots
from tariff.load_forecast import LoadForecast, LoadSlot, floor_slot
from tariff.price_source import parse_price_curve
from tariff.pv_source import parse_pv_curve
from tariff_publisher import LOAD_ENTITY_ID, REACH_ENTITY_ID, WINDOW_ENTITY_ID, TariffPublisher, build_states

from test_insight import DEVICES
from test_tariff import NOW, price_state, pv_curve_state
from test_tariff_p5 import CYCLE, SWITCHES

UTC = timezone.utc
SLOT = timedelta(minutes=15)


def _load(created, watts=1000.0, hours=48):
    first = floor_slot(created)
    return LoadForecast(True, created=created, history_days=14,
                        slots=[LoadSlot(first + SLOT * i, watts, watts * 0.8, watts * 1.2) for i in range(hours * 4)])


def _cycle(soc):
    cycle = copy.deepcopy(CYCLE)
    cycle["devices"][0]["soc_prozent"] = soc
    return cycle


def _status(now, load, cycle=CYCLE, previous_block_h=None):
    price = parse_price_curve(price_state(), "auto", NOW)
    pv = parse_pv_curve(pv_curve_state(), "forecast", NOW)
    return {"aktiv": True, "preis": {}, "pv": {},
            **analyse(now, cycle_status=cycle, devices=DEVICES, states=SWITCHES, price=price, pv=pv,
                      load=load, load_reason=None, previous_block_h=previous_block_h)}


def _sensors(status, previous_reach=None):
    return {entity: (state, attrs) for entity, state, attrs in build_states(status, previous_reach)}


class _Ha:
    def __init__(self):
        self.writes = []

    async def set_state(self, entity_id, state, attributes):
        self.writes.append((entity_id, state))
        return True


# ---------------------------------------------------------------------------
# Verbrauchsprognose
# ---------------------------------------------------------------------------

def test_load_sensor_does_not_change_every_minute():
    load = _load(NOW)
    first = _sensors(_status(NOW, load))[LOAD_ENTITY_ID]
    for minutes in (1, 7, 30):
        assert _sensors(_status(NOW + timedelta(minutes=minutes), load))[LOAD_ENTITY_ID] == first


def test_load_sensor_changes_with_new_forecast_and_after_midnight():
    later = NOW + timedelta(hours=1)
    assert _sensors(_status(later, _load(later)))[LOAD_ENTITY_ID][0] == "2.92"     # 21:05 bis 24:00
    # 00:10 mit der Prognose von 23:50: Rest heute ab Mitternacht, „morgen“ noch nicht ganz im Horizont.
    created = datetime(2026, 10, 12, 21, 50, tzinfo=UTC)
    state, attrs = _sensors(_status(datetime(2026, 10, 12, 22, 10, tzinfo=UTC), _load(created)))[LOAD_ENTITY_ID]
    assert state == "24.0" and attrs["morgen_kwh"] is None


# ---------------------------------------------------------------------------
# Reichweite
# ---------------------------------------------------------------------------

def test_reach_sensor_is_numeric_and_damped():
    load, publisher, ha = _load(NOW), TariffPublisher(), _Ha()
    for minutes in range(0, 31):
        now = NOW + timedelta(minutes=minutes)
        # 1 kW Last leert den Speicher: 1/60 kWh je Minute bei 0,092 kWh je Prozent.
        soc = 50.0 - minutes * (1 / 60) / 0.092
        states = {entity: {} for entity, _ in ha.writes}
        asyncio.run(publisher.publish(ha, _status(now, load, _cycle(soc)), states))
    written = [state for entity, state in ha.writes if entity == REACH_ENTITY_ID]
    # Neu geschrieben wird auch bei geändertem `nutzbar_kwh` (0,1-kWh-Stufen) – der Zustand selbst:
    reach = [state for index, state in enumerate(written) if index == 0 or written[index - 1] != state]
    # 3,68 h um 20:05 → 3,75; je volle Viertelstunde eine Stufe weniger, kein Zappeln dazwischen.
    assert reach == ["3.75", "3.5", "3.25"]


def test_reach_sensor_empty_storage_stays_at_zero():
    load, publisher, ha = _load(NOW), TariffPublisher(), _Ha()
    for minutes in range(0, 61, 5):
        states = {entity: {} for entity, _ in ha.writes}
        asyncio.run(publisher.publish(ha, _status(NOW + timedelta(minutes=minutes), load, _cycle(10.0)), states))
    assert [state for entity, state in ha.writes if entity == REACH_ENTITY_ID] == ["0.0"]


# ---------------------------------------------------------------------------
# Ladefenster
# ---------------------------------------------------------------------------

def test_window_with_empty_storage_runs_until_pv_surplus():
    status = _status(NOW, _load(NOW), _cycle(10.0))
    figures = status["kennzahlen"]
    window = figures["guenstigstes_fenster_reichweite"]
    assert window is not None
    assert figures["fenster_frist"] == "pv_ueberschuss"
    assert figures["fenster_frist_bis"] == "13.10.2026 10:00"
    assert window["bis_iso"] <= figures["fenster_frist_bis_iso"]
    # Leer: 8,28 kWh frei; 5 kW mit je 92 % Lade- und Entladewirkungsgrad → 1,96 h → 8 Viertelstunden.
    assert figures["ladeblock_slots"] == 8
    state, attrs = _sensors(status)[WINDOW_ENTITY_ID]
    assert state != "unavailable" and attrs["gueltig"] and attrs["frist"] == "pv_ueberschuss"


def test_block_length_is_damped():
    assert block_slots(None, 0.25, None) == 1
    assert block_slots(2.0, 0.25, None) == 8
    assert block_slots(2.01, 0.25, None) == 9
    # Vorher 9 Slots (2,25 h). Steigt der Bedarf über 9 Slots, gilt sofort die längere Länge.
    assert block_slots(2.01, 0.25, 2.25) == 9
    assert block_slots(2.26, 0.25, 2.25) == 10
    # Sinkt er, bleibt die vorige Länge, bis er anderthalb Slots darunter liegt.
    assert block_slots(2.0, 0.25, 2.25) == 9
    assert block_slots(1.9, 0.25, 2.25) == 9
    assert block_slots(1.875, 0.25, 2.25) == 8
    # Kein Hin und Her an der Rundungsgrenze: 8,99 ↔ 9,01 Slots bleibt nach dem ersten Sprung bei 10.
    assert block_slots(9.01 * 0.25, 0.25, 2.25) == 10
    assert block_slots(8.99 * 0.25, 0.25, 2.5) == 10
    # Neues Raster: die vorige Länge passt nicht in ganze Slots und zählt nicht.
    assert block_slots(2.01, 1.0, 2.25) == 3


def test_window_sensor_attributes_do_not_change_every_minute():
    load = _load(NOW)
    first = _sensors(_status(NOW, load, _cycle(10.0)))[WINDOW_ENTITY_ID]
    block_h = _status(NOW, load, _cycle(10.0))["kennzahlen"]["ladeblock_h"]
    for minutes in (1, 7):
        later = _status(NOW + timedelta(minutes=minutes), load, _cycle(10.0), previous_block_h=block_h)
        assert _sensors(later)[WINDOW_ENTITY_ID] == first


@pytest.mark.parametrize("soc", [10.0, 50.0])
def test_load_attributes_do_not_carry_minute_values(soc):
    attrs = _sensors(_status(NOW, _load(NOW), _cycle(soc)))[LOAD_ENTITY_ID][1]
    assert "naechste_24h_kwh" not in attrs and "p10_kwh" not in attrs


def test_charge_block_covers_need_after_losses():
    """Der Block muss den nutzbaren Bedarf trotz Lade- und Entladeverlusten decken."""
    for soc in (10.0, 50.0):
        figures = _status(NOW, _load(NOW), _cycle(soc))["kennzahlen"]
        usable_per_input = 0.92 * 0.92
        assert figures["ladeblock_h"] * 5.0 * usable_per_input >= figures["ladebedarf_kwh"] - 1e-9


def test_damping_never_keeps_a_block_that_is_too_short():
    # Vorher 9 Slots, der Bedarf steigt auf 9,9 Slots: sofort 10, nie zu kurz.
    assert block_slots(9.9 * 0.25, 0.25, 9 * 0.25) == 10


@pytest.mark.parametrize("soc", [10.0, 50.0])
def test_charge_window_counts_only_remaining_time(soc):
    """Ein angebrochener Preisslot zählt nicht voll: Um 20:05 bleiben vom Slot 20:00–20:15 nur 10 min."""
    figures = _status(NOW, _load(NOW), _cycle(soc))["kennzahlen"]
    usable_per_input = 0.92 * 0.92
    for key in ("guenstigstes_fenster_reichweite", "guenstigstes_fenster_gesamt"):
        window = figures[key]
        start = max(datetime.fromisoformat(window["von_iso"]), NOW)
        hours = (datetime.fromisoformat(window["bis_iso"]) - start).total_seconds() / 3600
        assert hours * 5.0 * usable_per_input >= figures["ladebedarf_kwh"] - 1e-9, (key, window["von"])


def test_damped_block_falls_back_to_minimal_length():
    """09:35, 2 kW Last, leerer Speicher: bis zum PV-Überschuss um 10:00 passt nur der Slot 09:45–10:00.
    Er genügt (1,06 kWh nutzbar für 0,83 kWh Bedarf) – die gedämpften 2 Slots dürfen ihn nicht verhindern."""
    now = datetime(2026, 10, 13, 7, 35, tzinfo=UTC)
    status = _status(now, _load(now, 2000.0), _cycle(10.0), previous_block_h=0.5)
    figures = status["kennzahlen"]
    window = figures["guenstigstes_fenster_reichweite"]
    assert window is not None and (window["von"], window["bis"]) == ("13.10.2026 09:45", "13.10.2026 10:00")
    assert figures["ladeblock_slots"] == 1 and figures["ladeblock_h"] == 0.25
    assert 0.25 * 5.0 * 0.92 * 0.92 >= figures["ladebedarf_kwh"]
    assert _sensors(status)[WINDOW_ENTITY_ID][0] != "unavailable"


def test_no_charge_window_without_charge_power():
    """0 W Ladeleistung ist eine zulässige Ladesperre: dann gibt es kein realisierbares Ladefenster."""
    cycle = _cycle(10.0)
    cycle["devices"][0]["max_ladeleistung_w"] = 0
    status = _status(NOW, _load(NOW), cycle)
    figures = status["kennzahlen"]
    assert figures["guenstigstes_fenster_reichweite"] is None
    assert figures["guenstigstes_fenster_gesamt"] is None
    assert figures["fenster_grund"] == "Keine Ladeleistung verfügbar"
    state, attrs = _sensors(status)[WINDOW_ENTITY_ID]
    assert state == "unavailable" and attrs["gueltig"] is False and attrs["gesamt_preis"] is None
    assert attrs["grund"] == "Keine Ladeleistung verfügbar"


def test_charge_block_refills_reserve_below_floor():
    """0 % SoC bei 10 % Entladeboden: erst 1 kWh Reserve auffüllen, dann den nutzbaren Bedarf laden."""
    status = _status(NOW, _load(NOW), _cycle(0.0))
    figures = status["kennzahlen"]
    stored = figures["ladeblock_h"] * 5.0 * 0.92                 # in den Speicher geladen
    usable = (stored - 1.0) * 0.92                                # über dem Boden, nach Entladeverlust
    assert usable >= figures["ladebedarf_kwh"] - 1e-9
    assert figures["ladeblock_slots"] == 9
    assert figures["ladeenergie_netz_kwh"] == pytest.approx(8.28 / 0.8464 + 1.0 / 0.92, abs=0.01)


def test_charge_block_uses_unrounded_deficit():
    """1,057 kWh Bedarf: eine Viertelstunde liefert 1,058 kWh. Gerundet (1,06) wären es zwei Slots,
    und vor dem PV-Überschuss um 10:00 passt nur einer."""
    now = datetime(2026, 10, 13, 7, 35, tzinfo=UTC)
    watts = 1.057 / (25 / 60) * 1000                              # 25 min bis 10:00, nachts keine PV
    figures = _status(now, _load(now, watts), _cycle(10.0))["kennzahlen"]
    window = figures["guenstigstes_fenster_reichweite"]
    assert window is not None and (window["von"], window["bis"]) == ("13.10.2026 09:45", "13.10.2026 10:00")
    assert figures["ladeblock_slots"] == 1


def _mixed_cycle(ac_soc, e3dc_soc):
    """AC-Speicher ladbar (5 kW), E3DC 10 kWh mit 0 W Ladeleistung (Ladesperre)."""
    cycle = _cycle(ac_soc)
    cycle["devices"][1].update({"capacity_kwh": 10.0, "soc_prozent": e3dc_soc, "soc_min_prozent": 10.0,
                                "soc_max_prozent": 100.0, "max_ladeleistung_w": 0})
    return cycle


def test_locked_battery_does_not_count_for_charging():
    """Voller ladbarer und leerer gesperrter Speicher: niemand kann Energie aufnehmen, also kein Fenster."""
    status = _status(NOW, _load(NOW), _mixed_cycle(100.0, 0.0))
    assert [b["gueltig"] for b in status["speicher"]["je_speicher"]] == [True, True]
    figures = status["kennzahlen"]
    assert figures["guenstigstes_fenster_reichweite"] is None
    assert figures["guenstigstes_fenster_gesamt"] is None
    assert figures["ladebedarf_kwh"] == 0.0 and figures["ladeenergie_netz_kwh"] == 0.0
    assert figures["fenster_grund"] == "Kein ladbarer Speicher kann Energie aufnehmen"
    assert _sensors(status)[WINDOW_ENTITY_ID][0] == "unavailable"


def test_mixed_batteries_charge_only_the_chargeable_one():
    """Leerer ladbarer (10 % = Boden) und leerer gesperrter Speicher: Bedarf höchstens 8,28 kWh, nicht 16,56."""
    figures = _status(NOW, _load(NOW), _mixed_cycle(10.0, 0.0))["kennzahlen"]
    assert figures["ladebedarf_kwh"] == pytest.approx(8.28)
    # Keine Reserve des gesperrten Speichers: nur der Bedarf durch beide Verluste des AC-Speichers.
    assert figures["ladeenergie_netz_kwh"] == pytest.approx(8.28 / 0.8464, abs=0.01)
    assert figures["ladeblock_slots"] == 8


# ---------------------------------------------------------------------------
# Mehrere Speicher: jeder lädt mit seiner eigenen Leistung bis zu seiner eigenen Grenze
# ---------------------------------------------------------------------------

def _two(ac, e3dc):
    """AC-Speicher und E3DC, je 10 kWh, Boden 10 %, Wirkungsgrade 92 %; Felder wie im Zyklusstatus."""
    cycle = copy.deepcopy(CYCLE)
    base = {"soc_min_prozent": 10.0, "soc_max_prozent": 100.0, "capacity_kwh": 10.0, "sensoren_gueltig": True,
            "lade_blockiert_grund": None, "ladestufen": []}
    cycle["devices"][0].update({**base, **ac})
    cycle["devices"][1].update({**base, **e3dc})
    return cycle


def _usable_gain(soc, kw, hours, soc_min=10.0, soc_max=100.0, capacity=10.0, stages=()):
    """Unabhängige Nachrechnung: nutzbare Energie nach `hours` Laden, Stufen als (Schwelle, max_kW)."""
    gained_soc, t = soc, 0.0
    step = 1e-4
    while t < hours and gained_soc < soc_max:
        limit = min([kw] + [max_kw for threshold, max_kw in stages if gained_soc >= threshold])
        if limit <= 0:
            break
        gained_soc += limit * 0.92 * step / capacity * 100
        t += step
    gained_soc = min(gained_soc, soc_max)
    return (max(gained_soc - soc_min, 0) - max(soc - soc_min, 0)) / 100 * capacity * 0.92


def test_two_batteries_each_charge_with_own_power():
    """5 kW und 1 kW, beide am Boden, 2 kW Last: Bedarf 16,56 kWh. Der langsame braucht allein 9,78 h."""
    cycle = _two({"soc_prozent": 10.0, "max_ladeleistung_w": 5000, "lade_limit_w": 5000},
                 {"soc_prozent": 10.0, "max_ladeleistung_w": 1000, "lade_limit_w": 1000})
    figures = _status(NOW, _load(NOW, 2000.0), cycle)["kennzahlen"]
    assert figures["ladebedarf_kwh"] == pytest.approx(16.56)
    hours = figures["ladeblock_h"]
    assert hours >= 8.28 / (1.0 * 0.92 * 0.92)
    assert _usable_gain(10.0, 5.0, hours) + _usable_gain(10.0, 1.0, hours) >= 16.56 - 1e-6


def test_full_battery_does_not_shorten_the_block():
    """Voller Speicher mit 5 kW konfiguriert, leerer mit 1 kW: nur der leere lädt."""
    cycle = _two({"soc_prozent": 100.0, "max_ladeleistung_w": 5000, "lade_limit_w": 0,
                  "lade_blockiert_grund": "soc_max"},
                 {"soc_prozent": 10.0, "max_ladeleistung_w": 1000, "lade_limit_w": 1000})
    figures = _status(NOW, _load(NOW, 2000.0), cycle)["kennzahlen"]
    assert figures["ladebedarf_kwh"] == pytest.approx(8.28)
    assert figures["ladeblock_h"] * 1.0 * 0.92 * 0.92 >= 8.28 - 1e-6


@pytest.mark.parametrize("grund", ["laden_gesperrt", "soc_max", "ladestufe", "geraet_laden_gesperrt"])
def test_effective_charge_lock_blocks_window(grund):
    """Statische Leistung positiv, aber Ladefreigabe aus, SoC-Sperre oder Ladestufe 0 W: kein Fenster."""
    cycle = _two({"soc_prozent": 10.0, "max_ladeleistung_w": 5000, "lade_limit_w": 0, "lade_blockiert_grund": grund},
                 {"soc_prozent": 100.0, "max_ladeleistung_w": 5000, "lade_limit_w": 0,
                  "lade_blockiert_grund": "soc_max"})
    figures = _status(NOW, _load(NOW), cycle)["kennzahlen"]
    assert figures["guenstigstes_fenster_reichweite"] is None and figures["guenstigstes_fenster_gesamt"] is None
    assert figures["fenster_grund"] == "Keine Ladeleistung verfügbar"


def test_charge_stages_limit_power_and_ceiling():
    """Ladestufen ab 50 % auf 1 kW und ab 80 % auf 0 W: Bedarf höchstens bis 80 %, ab 50 % langsamer."""
    stages = [{"n": 1, "aktiv": True, "soc_prozent": 50.0, "max_w": 1000.0},
              {"n": 2, "aktiv": True, "soc_prozent": 80.0, "max_w": 0.0}]
    cycle = _two({"soc_prozent": 10.0, "max_ladeleistung_w": 5000, "lade_limit_w": 5000, "ladestufen": stages},
                 {"soc_prozent": 100.0, "max_ladeleistung_w": 5000, "lade_limit_w": 0,
                  "lade_blockiert_grund": "soc_max"})
    figures = _status(NOW, _load(NOW, 2000.0), cycle)["kennzahlen"]
    assert figures["ladebedarf_kwh"] == pytest.approx(0.7 * 10 * 0.92)
    hours = figures["ladeblock_h"]
    assert _usable_gain(10.0, 5.0, hours, stages=((50.0, 1.0), (80.0, 0.0))) >= figures["ladebedarf_kwh"] - 1e-6
