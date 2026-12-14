"""Geräteklasse Wallbox (V1): Ladepläne, Profile, Zeitschutz und Schnittstellenfelder.

Pflicht-Testfälle aus erweiterungen/wallbox_klasse/plan.md.
"""

import pytest

from configuration import merge_known_fields, normalize_options, validate_options
from ems.charging import CHARGING_INTERFACES
from ems.controller import EMSController
from conftest import make_states
from test_run_cycle import CTRL_FALLBACKS, _battery, _battery_cfg, _controllable_w, _global

P = 'wb'
TARGET = f'input_number.ems_{P}_anforderung_leistung_w'


def wb_config(name=P, backend='evms', **overrides):
    return {'name': name, 'class': 'wallbox', 'allowed_modes': 'manuell',
            'charging_backend': backend, **CTRL_FALLBACKS, **overrides}


def wb_helpers(prefix=P, *, prio=1, min_w=1400, max_w=11000, plan='Überschuss',
               setpoint=0, **extra):
    states = _controllable_w(prefix, prio=prio, min_w=min_w, max_w=max_w, setpoint=setpoint)
    states.update({
        f'input_select.ems_{prefix}_modus': 'manuell',
        f'input_select.ems_{prefix}_ladeplan': plan,
        f'input_number.ems_{prefix}_mindestlaufzeit_s': 0,
        f'input_number.ems_{prefix}_mindestauszeit_s': 0,
    })
    states.update(extra)
    return states


class Run:
    """Fährt Zyklen mit frischer Rückmeldung und kontrollierter Uhr."""

    def __init__(self, monkeypatch, configs, backend='evms', **ctrl_kwargs):
        self.now = [1000.0]
        monkeypatch.setattr('ems.controller.time.time', lambda: self.now[0])
        monkeypatch.setattr('ems.charging.time.monotonic', lambda: self.now[0])
        self.ctrl = EMSController(configs, residual_power_entity='sensor.s', **ctrl_kwargs)
        self.backend = backend
        self.counter = 0

    def cycle(self, states, *, feedback=None, at=None, interface_extra=None):
        if at is not None:
            self.now[0] = at
        self.counter += 1
        interface = CHARGING_INTERFACES[self.backend]
        attrs = {'ladevertrag_version': 1, 'instanz_id': 'prozess-a'}
        for prefix, values in (feedback or {P: {}}).items():
            attrs.update({
                f'{prefix}_zuordnung_id': 'sitzung-a', f'{prefix}_rueckmeldung_zaehler': self.counter,
                f'{prefix}_freigabe': True, f'{prefix}_istleistung_w': 0,
                f'{prefix}_minimum_w': 1380, f'{prefix}_maximum_w': 11000,
            })
            attrs.update({f'{prefix}_{key}': value for key, value in values.items()})
        attrs.update(interface_extra or {})
        snapshot = make_states({**_global(**{'input_select.ems_regelmodus': 'manuell'}),
                                **states, interface: ','.join(feedback or {P: {}})},
                               attributes={interface: attrs})
        return self.ctrl.run_cycle(snapshot)


def written(result, entity=TARGET):
    return next((op.data['value'] for op in result['write_ops']
                 if op.data.get('entity_id') == entity), None)


def status(result, name=P):
    return next(d for d in result['status']['devices'] if d['id'] == name)


# ---------------------------------------------------------------------------
# Konfiguration und Migration
# ---------------------------------------------------------------------------

def test_controllable_mit_anbindung_wird_als_wallbox_gelesen_und_so_gespeichert():
    alt = {'name': 'auto', 'class': 'controllable', 'allowed_modes': 'manuell',
           'charging_backend': 'evms', 'output_unit': 'watt', 'actual_power_entity': '',
           **CTRL_FALLBACKS}
    device = normalize_options({'devices': [alt]})['devices'][0]
    assert device['class'] == 'wallbox'
    assert 'actual_power_entity' not in device and 'phases' not in device
    assert device['min_runtime_s'] == 0 and device['min_offtime_s'] == 0
    assert merge_known_fields({'devices': [alt]}, {'devices': [alt]})['devices'][0]['class'] == 'wallbox'
    assert validate_options({'devices': [alt]}).devices[0]['class'] == 'wallbox'


def test_ampere_wallbox_bleibt_controllable():
    ampere = {'name': 'wallbox_1', 'class': 'controllable', 'allowed_modes': 'manuell',
              'output_unit': 'ampere', 'actual_power_entity': 'sensor.wb', 'phases': '1,3',
              **CTRL_FALLBACKS}
    assert normalize_options({'devices': [ampere]})['devices'][0]['class'] == 'controllable'


def test_ampere_geraet_ist_ungueltig_d074():
    ampere = {'name': 'wallbox_1', 'class': 'controllable', 'allowed_modes': 'manuell',
              'output_unit': 'ampere', 'actual_power_entity': 'sensor.wb', **CTRL_FALLBACKS}
    result = validate_options({'devices': [ampere]})
    assert [issue.name for issue in result.inactive_devices] == ['wallbox_1']
    assert 'Ampere-Modus entfällt' in result.field_errors['devices[0].output_unit']


def test_wallbox_braucht_anbindung():
    result = validate_options({'devices': [wb_config(backend='')]})
    assert 'devices[0].charging_backend' in result.field_errors


def test_steuerschema_ohne_zwang_und_phasen():
    from main import _build_device_controls_schema
    schema = _build_device_controls_schema(validate_options({'devices': [wb_config()]}).devices,
                                           residual_power_entity='sensor.s', interval_s=30)
    keys = {item['key'] for item in schema[1]['items']}
    assert {'ladeplan', 'profil', 'zugang', 'mindestlaufzeit_s', 'mindestauszeit_s',
            'schnell_aus_speicher_decken'} <= keys
    assert not keys & {'force', 'force_leistung_w', 'min_umschaltzeit_s'}
    ohne_evms = _build_device_controls_schema(
        validate_options({'devices': [wb_config(backend='automation')]}).devices,
        residual_power_entity='sensor.s', interval_s=30)
    assert 'zugang' not in {item['key'] for item in ohne_evms[1]['items']}


# ---------------------------------------------------------------------------
# Ladepläne und Planwechsel
# ---------------------------------------------------------------------------

def test_wechsel_auf_schnell_springt_im_naechsten_zyklus_aufs_maximum(monkeypatch):
    run = Run(monkeypatch, [wb_config()])
    run.cycle({**wb_helpers(max_w=8000), 'sensor.s': 3000})
    assert written(run.cycle({**wb_helpers(max_w=8000), 'sensor.s': 3000})) == 3000
    result = run.cycle({**wb_helpers(max_w=8000, plan='Schnell', setpoint=3000),
                        'sensor.s': 0}, feedback={P: {'istleistung_w': 3000}})
    assert written(result) == 8000
    assert result['status']['schnell_reserviert_w'] == 8000


@pytest.mark.parametrize('start_w,expected', [(1400, 2000), (2300, 0)])
def test_rueckwechsel_springt_ohne_mindestlaufzeit(monkeypatch, start_w, expected):
    run = Run(monkeypatch, [wb_config()])
    helpers = dict(min_w=start_w, max_w=8000)
    extra = {f'input_number.ems_{P}_mindestlaufzeit_s': 600,
             f'input_number.ems_{P}_mindestauszeit_s': 600}
    run.cycle({**wb_helpers(plan='Schnell', **helpers, **extra), 'sensor.s': 0})
    assert written(run.cycle({**wb_helpers(plan='Schnell', **helpers, **extra),
                              'sensor.s': 0}, at=1010)) == 8000
    # 2 kW Überschuss bei laufender Ladung mit 8 kW, Mindestlaufzeit läuft noch.
    result = run.cycle({**wb_helpers(setpoint=8000, **helpers, **extra), 'sensor.s': -6000},
                       feedback={P: {'istleistung_w': 8000}}, at=1100)
    assert written(result) == expected
    if expected == 0:
        # Die Mindestauszeit beginnt: trotz Überschuss kein Neustart im Plan „Überschuss“.
        result = run.cycle({**wb_helpers(**helpers, **extra), 'sensor.s': 5000}, at=1200)
        assert written(result) is None
        assert status(result)['new_w'] == 0
        assert run.ctrl.charging_interface_values()[P]['grund'] == 'mindestauszeit'
        # Wechsel auf „Schnell“ startet sofort, auch während der Mindestauszeit.
        result = run.cycle({**wb_helpers(plan='Schnell', **helpers, **extra),
                            'sensor.s': 5000}, at=1300)
        assert written(result) == 8000


def test_mindestlaufzeit_haelt_das_technische_minimum(monkeypatch):
    run = Run(monkeypatch, [wb_config()])
    extra = {f'input_number.ems_{P}_mindestlaufzeit_s': 600}
    run.cycle({**wb_helpers(**extra), 'sensor.s': 3000})
    assert written(run.cycle({**wb_helpers(**extra), 'sensor.s': 3000}, at=1010)) == 3000
    # Kein Überschuss mehr: abregeln nur bis zum technischen Minimum.
    result = run.cycle({**wb_helpers(setpoint=3000, **extra), 'sensor.s': -3000},
                       feedback={P: {'istleistung_w': 3000}}, at=1100)
    assert written(result) == 1400
    result = run.cycle({**wb_helpers(setpoint=1400, **extra), 'sensor.s': -1400},
                       feedback={P: {'istleistung_w': 1400}}, at=1700)
    assert written(result) == 0


def test_schnell_reserviert_soll_statt_istleistung(monkeypatch):
    heizstab = {'name': 'heizstab', 'class': 'controllable', 'allowed_modes': 'manuell',
                'actual_power_entity': 'sensor.heizstab_ist', **CTRL_FALLBACKS}
    run = Run(monkeypatch, [wb_config(), heizstab])
    states = {**wb_helpers(plan='Schnell', setpoint=11000),
              **_controllable_w('heizstab', prio=2, min_w=0, max_w=5000),
              'input_select.ems_heizstab_modus': 'manuell', 'sensor.heizstab_ist': 0,
              # 13 kW Überschuss vor der Wallbox, die bei 11 kW Soll nur 7 kW zieht.
              'sensor.s': 6000}
    feedback = {P: {'istleistung_w': 7000}}
    run.cycle(states, feedback=feedback)
    result = run.cycle(states, feedback=feedback)
    assert written(result) is None  # Soll steht bereits auf 11 kW
    assert written(result, 'input_number.ems_heizstab_anforderung_leistung_w') == 2000


@pytest.mark.parametrize('schalter,entladung', [(False, 0), (True, -5000)])
def test_speicher_deckt_schnell_nur_mit_beiden_schaltern(monkeypatch, schalter, entladung):
    run = Run(monkeypatch, [_battery_cfg('speicher'), wb_config()])
    states = {**_battery('speicher', soc=60),
              **wb_helpers(plan='Schnell', setpoint=8000, max_w=8000),
              'input_number.ems_ac_speicher_entlade_abschlag_w': 0,
              'input_boolean.ems_speicher_uberschussverbraucher_versorgen': 'on',
              f'input_boolean.ems_{P}_schnell_aus_speicher_decken': 'on' if schalter else 'off',
              # 3 kW PV, Wallbox zieht 8 kW: 5 kW Fehlbetrag.
              'sensor.s': -5000}
    feedback = {P: {'istleistung_w': 8000}}
    run.cycle(states, feedback=feedback)
    result = run.cycle(states, feedback=feedback)
    value = written(result, 'input_number.ems_speicher_anforderung_leistung_w')
    assert (value or 0) == pytest.approx(entladung)


def test_regelmodus_aus_hat_vorrang_vor_schnell(monkeypatch):
    run = Run(monkeypatch, [wb_config()])
    states = {**wb_helpers(plan='Schnell', **{f'input_select.ems_{P}_modus': 'aus'}),
              'sensor.s': 0}
    run.cycle(states)
    result = run.cycle(states)
    assert status(result)['new_w'] == 0
    assert run.ctrl.charging_interface_values()[P]['grund'] == 'modus_aus'


def test_kein_zwang(monkeypatch):
    run = Run(monkeypatch, [wb_config()])
    states = {**wb_helpers(), 'sensor.s': 0, f'input_boolean.ems_{P}_force': 'on',
              f'input_number.ems_{P}_force_leistung_w': 7000}
    run.cycle(states)
    result = run.cycle(states)
    assert status(result)['force_active'] is False
    assert status(result)['new_w'] == 0


def test_gleiche_prioritaet_folgt_der_geraeteliste(monkeypatch):
    run = Run(monkeypatch, [wb_config('wb'), wb_config('wb2')])
    states = {**wb_helpers('wb', max_w=4000), **wb_helpers('wb2', max_w=4000), 'sensor.s': 3000}
    feedback = {'wb': {}, 'wb2': {}}
    run.cycle(states, feedback=feedback)
    result = run.cycle(states, feedback=feedback)
    assert written(result) == 1600
    assert written(result, 'input_number.ems_wb2_anforderung_leistung_w') == 1400


def test_zuordnungswechsel_waehrend_schnell_stoppt_sofort(monkeypatch):
    run = Run(monkeypatch, [wb_config()])
    states = {**wb_helpers(plan='Schnell'), 'sensor.s': 0}
    run.cycle(states)
    assert written(run.cycle(states)) == 11000
    result = run.cycle({**wb_helpers(plan='Schnell', setpoint=11000), 'sensor.s': 0},
                       feedback={P: {'zuordnung_id': 'sitzung-b'}})
    assert written(result) == 0


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------

def test_fahrzeugprofil_ohne_evms_nutzt_ladepunkt(monkeypatch):
    run = Run(monkeypatch, [wb_config(backend='wallbox_provider')], backend='wallbox_provider')
    states = {**wb_helpers(**{f'input_select.ems_{P}_profil': 'Fahrzeug'}), 'sensor.s': 3000}
    run.cycle(states)
    result = run.cycle(states)
    assert written(result) == 3000
    values = run.ctrl.charging_interface_values()[P]
    assert values['profil'] == 'ladepunkt' and values['profil_gewaehlt'] == 'fahrzeug'
    assert values['zugang'] is None


def test_fahrzeugprofil_uebernimmt_plan_und_prioritaet_vom_evms(monkeypatch):
    run = Run(monkeypatch, [wb_config()])
    states = {**wb_helpers(**{f'input_select.ems_{P}_profil': 'Fahrzeug'}), 'sensor.s': 0}
    vehicle = {'zuordnung_art': 'fahrzeug', 'fahrzeugplatz': 'fahrzeug1',
               'fahrzeug_name': 'Kombi', 'fahrzeug_ladeplan': 'schnell',
               'fahrzeug_prioritat': 3}
    run.cycle(states, feedback={P: vehicle})
    result = run.cycle(states, feedback={P: vehicle})
    assert written(result) == 11000
    values = run.ctrl.charging_interface_values()[P]
    assert values['profil'] == 'fahrzeug' and values['ladeplan'] == 'schnell'
    assert values['prioritat'] == 3
    assert values['quelle']['ladeplan'] == 'evms' and values['quelle']['prioritat'] == 'evms'
    assert status(result)['fahrzeug_name'] == 'Kombi'


def test_fahrzeugprofil_mit_ungueltiger_prioritaet_gibt_null(monkeypatch):
    run = Run(monkeypatch, [wb_config()])
    states = {**wb_helpers(**{f'input_select.ems_{P}_profil': 'Fahrzeug'}), 'sensor.s': 5000}
    vehicle = {'zuordnung_art': 'fahrzeug', 'fahrzeugplatz': 'fahrzeug1',
               'fahrzeug_ladeplan': 'ueberschuss', 'fahrzeug_prioritat': None}
    run.cycle(states, feedback={P: vehicle})
    result = run.cycle(states, feedback={P: vehicle})
    assert status(result)['new_w'] == 0
    assert run.ctrl.charging_interface_values()[P]['grund'] == 'fahrzeugprofil_ungueltig'


def test_gast_nutzt_ladepunktprofil(monkeypatch):
    run = Run(monkeypatch, [wb_config()])
    states = {**wb_helpers(**{f'input_select.ems_{P}_profil': 'Fahrzeug'}), 'sensor.s': 3000}
    gast = {'zuordnung_art': 'gast', 'fahrzeugplatz': None, 'fahrzeug_ladeplan': None,
            'fahrzeug_prioritat': None}
    run.cycle(states, feedback={P: gast})
    assert written(run.cycle(states, feedback={P: gast})) == 3000
    assert run.ctrl.charging_interface_values()[P]['profil'] == 'ladepunkt'


# ---------------------------------------------------------------------------
# Schnittstellenfelder
# ---------------------------------------------------------------------------

def test_zusatzfelder_in_ladeziele(monkeypatch):
    run = Run(monkeypatch, [wb_config()])
    states = {**wb_helpers(max_w=8000), 'sensor.s': 0}
    run.cycle(states)
    run.cycle(states)
    values = run.ctrl.charging_interface_values()[P]
    assert values == {
        'anbindung': 'evms', 'zuordnung_id': 'sitzung-a', 'leistung_w': 0.0,
        'profil': 'ladepunkt', 'profil_gewaehlt': 'ladepunkt',
        'zugang': 'nur_bekannte', 'ladeplan': 'ueberschuss', 'prioritat': 1,
        'minimum_w': 1400.0, 'maximum_w': 8000.0, 'freigabe': True,
        'grund': 'kein_ueberschuss',
        'quelle': {'profil': 'intern', 'zugang': 'intern', 'ladeplan': 'helfer',
                   'prioritat': 'helfer', 'minimum_w': 'helfer', 'maximum_w': 'helfer'},
    }
    assert run.ctrl.charging_interface_values(active=False)[P]['grund'] == 'notabschaltung'


# ---------------------------------------------------------------------------
# Zeitschutz nach Neustart (wie Binärgerät: last_changed aus Home Assistant)
# ---------------------------------------------------------------------------

def _restart_snapshot(run, states, last_changed):
    interface = CHARGING_INTERFACES['evms']
    run.counter += 1
    attrs = {'ladevertrag_version': 1, 'instanz_id': 'prozess-a',
             f'{P}_zuordnung_id': 'sitzung-a', f'{P}_rueckmeldung_zaehler': run.counter,
             f'{P}_freigabe': True, f'{P}_istleistung_w': states.get('_ist', 0),
             f'{P}_minimum_w': 1380, f'{P}_maximum_w': 11000}
    states = {k: v for k, v in states.items() if k != '_ist'}
    return make_states({**_global(**{'input_select.ems_regelmodus': 'manuell'}), **states,
                        interface: P}, last_changed=last_changed,
                       attributes={interface: attrs})


def test_mindestauszeit_ueberdauert_neustart(monkeypatch):
    run = Run(monkeypatch, [wb_config()])
    run.now[0] = 1_765_000_100.0  # 100 s nach dem Stopp
    states = {**wb_helpers(**{f'input_number.ems_{P}_mindestauszeit_s': 600}), 'sensor.s': 5000}
    stopp = '2025-12-06T05:46:40+00:00'  # = 1_765_000_000
    run.ctrl.run_cycle(_restart_snapshot(run, states, stopp))
    result = run.ctrl.run_cycle(_restart_snapshot(run, states, stopp))
    assert written(result) is None
    assert run.ctrl.charging_interface_values()[P]['grund'] == 'mindestauszeit'
    run.now[0] = 1_765_000_700.0
    assert written(run.ctrl.run_cycle(_restart_snapshot(run, states, stopp))) == 5000


def test_neustart_bei_laufender_ladung_stoppt_und_startet_mindestauszeit(monkeypatch):
    """Nach einem Neustart ist die erste Rückmeldung kein Lebenszeichen (Protokoll):
    das HEMS gibt 0 W vor. Das ist ein Stopp, danach gilt die Mindestauszeit."""
    run = Run(monkeypatch, [wb_config()])
    run.now[0] = 1_765_000_100.0
    extra = {f'input_number.ems_{P}_mindestlaufzeit_s': 600,
             f'input_number.ems_{P}_mindestauszeit_s': 300}
    start = '2025-12-06T05:46:40+00:00'
    laeuft = {**wb_helpers(setpoint=3000, **extra), 'sensor.s': 0, '_ist': 3000}
    assert written(run.ctrl.run_cycle(_restart_snapshot(run, laeuft, start))) == 0
    steht = {**wb_helpers(**extra), 'sensor.s': 3000}
    run.ctrl.run_cycle(_restart_snapshot(run, steht, start))
    assert run.ctrl.charging_interface_values()[P]['grund'] == 'mindestauszeit'


# ---------------------------------------------------------------------------
# Zuteilungsrang (Vertrag HEMS–Data Insight 0.4)
# ---------------------------------------------------------------------------

def test_rang_schnell_zuerst_dann_prioritaet_und_liste(monkeypatch):
    heizstab = {'name': 'heizstab', 'class': 'controllable', 'allowed_modes': 'manuell',
                'actual_power_entity': 'sensor.heizstab_ist', **CTRL_FALLBACKS}
    run = Run(monkeypatch, [heizstab, wb_config('wb'), wb_config('wb2')])
    states = {**wb_helpers('wb', prio=5, plan='Schnell'), **wb_helpers('wb2', prio=1),
              **_controllable_w('heizstab', prio=1, min_w=0, max_w=3000),
              'input_select.ems_heizstab_modus': 'manuell', 'sensor.heizstab_ist': 0,
              'sensor.s': 2000}
    feedback = {'wb': {}, 'wb2': {}}
    run.cycle(states, feedback=feedback)
    result = run.cycle(states, feedback=feedback, at=1060)
    # Schnell trotz Prio 5 zuerst; heizstab und wb2 gleich priorisiert → Geräteliste.
    assert result['status']['zuteilungsrang'] == {'wb': 1, 'heizstab': 2, 'wb2': 3}
    assert run.ctrl.ranks_before(1060.5) == {'wb': 1, 'heizstab': 2, 'wb2': 3}
    assert run.ctrl.ranks_before(1060.0) != result['status']['zuteilungsrang']


def test_rang_ohne_freigabe_und_bei_notabschaltung_leer(monkeypatch):
    run = Run(monkeypatch, [wb_config()])
    states = {**wb_helpers(**{f'input_boolean.ems_{P}_freigabe': 'off'}), 'sensor.s': 3000}
    run.cycle(states)
    assert run.cycle(states, at=1010)['status']['zuteilungsrang'] == {}
    run.ctrl.note_no_allocation(1020)
    assert run.ctrl.ranks_before(1030) == {}
    assert run.ctrl.ranks_before(0) is None


# ---------------------------------------------------------------------------
# Energie je Minute aus dem Zählerstand (Vertrag HEMS–Data Insight 0.5)
# ---------------------------------------------------------------------------

def _zaehler_lauf(monkeypatch, staende, instanzen=None):
    run = Run(monkeypatch, [wb_config()])
    states = {**wb_helpers(), 'sensor.s': 0}
    for index, (ts, wh) in enumerate(staende):
        extra = {} if wh is None else {'energie_wh': wh}
        instance = (instanzen or {}).get(index, 'prozess-a')
        run.cycle(states, feedback={P: extra}, at=ts, interface_extra={'instanz_id': instance})
    return run


def test_energie_je_minute_aus_zaehlerdifferenz(monkeypatch):
    run = _zaehler_lauf(monkeypatch, [(1150, 1000.0), (1170, 1050.0), (1230, 1180.0)])
    # Minute 1140–1200: Stand vor 1200 (1170: 1050) minus Stand vor 1140 – den gibt es nicht.
    assert run.ctrl.energy_between(1140, 1200) == {}
    assert run.ctrl.energy_between(1160, 1220) == {P: 50.0}
    assert run.ctrl.energy_between(1200, 1260) == {P: 130.0}


@pytest.mark.parametrize('staende,instanzen', [
    ([(1150, 1000.0), (1170, 900.0)], None),           # Rücksprung
    ([(1150, 1000.0), (1170, 3000.0)], None),          # über 1000 Wh je Minute
    ([(1150, 1000.0), (1170, 1050.0)], {1: 'prozess-b'}),  # neuer Prozess
    ([(1150, 1000.0), (1170, None)], None),            # Zählerstand fehlt
])
def test_energie_luecke_statt_schaetzung(monkeypatch, staende, instanzen):
    run = _zaehler_lauf(monkeypatch, staende, instanzen)
    assert run.ctrl.energy_between(1160, 1180) == {}


def test_energie_veralteter_stand_ergibt_luecke(monkeypatch):
    run = _zaehler_lauf(monkeypatch, [(1000, 1000.0), (1300, 1100.0)])
    assert run.ctrl.energy_between(1200, 1310) == {}
