# API-Referenz

Gemeinsamer Schnittstellenstand: [Energy-Pilot-Vertrag](../contract/contract_hems_energy_pilot/contract_hems_energy_pilot.md), [Battery-Provider-Vertrag](../contract/contract_hems_battery_provider/contract_hems_battery_provider.md).

> Die HTTP-Schnittstelle des Add-ons bedient die eigene Oberfläche und die lesende
> Energy-Pilot-Anbindung. Die Oberfläche verwendet HA-Ingress; EP verwendet die konfigurierte,
> intern erreichbare HEMS-Basisadresse. Sie ist keine öffentlich freizugebende API.

## Grundsätzliches

- Basis-Pfad: die Wurzel des Add-ons, im Ingress-Betrieb also
  `/api/hassio_ingress/<token>/`. Alle Pfade unten sind **relativ** dazu zu verstehen; die
  Oberfläche ruft sie ohne führenden Schrägstrich auf (D-036, siehe
  [frontend.md](frontend.md)).
- Keine Versionierung im Pfad: Server und Oberfläche werden gemeinsam ausgeliefert.
- Authentifizierung: durch den Ingress von Home Assistant. Das Add-on prüft selbst nicht.
- Format: JSON. Zeitangaben, die ein Mensch zu sehen bekommt, liefert der Server bereits als
  `TT.MM.JJJJ hh:mm:ss` in Berliner Zeit (eiserne Regel 9 in [`AGENTS.md`](../AGENTS.md));
  Zeitstempel aus fremden Quellen (`valid_until` des Energy Pilot) bleiben ISO 8601 und werden
  erst in der Oberfläche umgesetzt.

## Endpunkte

### `GET /`

Liefert die Oberfläche (`app/static/index.html`). Die Assets darunter kommen aus
`app/static/assets/` und werden unter `/assets/` ausgeliefert.

### `GET /api/status`

Schnappschuss des zuletzt gelaufenen Zyklus. Rechnet nichts neu — der Wert stammt aus dem
Scheduler.

**Antwort `200`**

```json
{
  "status": {
    "timestamp": "13.08.2026 20:14:03",
    "ems_enabled": true,
    "global_mode": "manuell",
    "hard_lockout": false,
    "residual_sensor_valid": true,
    "residual_source": "ha",
    "residual_w": 1840.0,
    "residual_bereinigt_w": 1840.0,
    "battery_residual_sensor_valid": true,
    "battery_residual_source": "formula",
    "battery_residual_w": -700.0,
    "battery_residual_bereinigt_w": -700.0,
    "netz_support_w": 0.0,
    "hems_last_w": 1400.0,
    "hems_last_gemessen_w": 1400.0,
    "pool_roh_w": 3240.0,
    "pool_w": 3240.0,
    "entlade_basis_w": 3240.0,
    "hausdefizit_w": 0.0,
    "speicher_deckbar_w": 0.0,
    "verbraucherdefizit_w": 0.0,
    "current_deficit_w": 0.0,
    "binary_immediate_off": false,
    "binary_total_w": 2000.0,
    "global_mode_configured": true,
    "available_modes": ["manuell", "nur_heizen", "nur_laden"],
    "protected_minimum_scope": "binary_only",
    "devices": [ { "id": "heizstab", "type": "controllable" } ],
    "inactive_devices": []
  },
  "last_cycle_at": "13.08.2026 20:14:03",
  "last_cycle_at_iso": "2026-08-13T20:14:03+02:00",
  "cycle_count": 412,
  "error": "",
  "interval_s": 30
}
```

Die Felder je Gerät sind in [datenmodell.md](datenmodell.md) beschrieben — sie sind Datenvertrag
zum Energy Pilot und werden nicht beiläufig umbenannt.

`type` ist `controllable`, `binary` oder `battery`. Die Speicherfelder kamen additiv dazu; ohne
konfigurierten Speicher ist `netz_support_w` immer `0`, `residual_bereinigt_w` gleich
`residual_w`, `pool_roh_w` gleich dem alten ungeklemmten Pool und `hausdefizit_w` immer `0`.

**Für Planer wichtig:** Pool und Verbraucher-Defizit beziehen sich auf `residual_bereinigt_w`,
nicht auf `residual_w`. Die AC-Entladeplanung verwendet dagegen ausschließlich die separate
`battery_residual_w` beziehungsweise `battery_residual_bereinigt_w`. `hausdefizit_w` ist bewusst
kleiner als `current_deficit_w`, sobald HEMS-Geräte laufen — die Differenz ist deren gemessene
Last, die ein Speicher ausdrücklich **nicht** decken soll. Ausnahme ist eine Zwangslast (D-053):
sie zählt als Hausverbrauch und bleibt in `hausdefizit_w`. Die Überbrückung freigegebener
Überschussverbraucher (D-060) steht getrennt davon in `verbraucherdefizit_w`; ohne Speicher ist
sie immer `0`. Ist die Hausleistungsbilanz ungültig,
ist `battery_residual_sensor_valid: false`, `hausdefizit_w: 0` und jeder AC-Speicher fährt auf
`standby`; andere Verbraucher regeln weiter.

`error` ist ein leerer String, solange der letzte Zyklus durchlief; andernfalls die Fehlermeldung.
Ein einzelnes Gerät mit kaputtem Schreibziel macht den Zyklus **nicht** fehlerhaft — es steht in
`devices_inactive_runtime` und trägt selbst `runtime_active: false` samt `inactive_reasons` und
`write_error`.

Je Gerät stehen außerdem `freigabe` und `technische_freigabe` im Status: die beiden Freigaben
dieses Zyklus als **wirksame** Entscheidung — unter Energy Pilot schlägt der Vorschlag den
Nutzerschalter. `null` heißt „in diesem Zyklus nicht gefragt": bei `source: "aus"` läuft die
Freigabeprüfung gar nicht. Aus diesen beiden Feldern bildet der Kartenvertrag seine
`inactive_reasons` (D-050). Sie sind **nicht** aus `entity_diagnostics` ableitbar — dort steht der
Auflösungszustand einer Entität (`valid`, `missing`, …), nicht ihr HA-State.

Einzige Ausnahme von „nicht gefragt": ist ein **Zwang** angefordert (`force_requested: true`),
wird die technische Freigabe auch bei `source: "aus"` gelesen und steht dann als `true`/`false`
im Status — sie ist das eine Gate, das der Zwang nie überstimmt. Regelbare und binäre Geräte
tragen dafür additiv `force_requested`, `force_active`, `force_blocked_reason` und (nur regelbar)
`force_w`; Feldbedeutung in [datenmodell.md](datenmodell.md#statusvertrag-apistatus). Ein
Zwangsgerät hat im Kartenvertrag keine `inactive_reasons` und `zwang: true`.

Additiv neben `status` steht das Objekt **`emergency`** (D-059) mit dem Zustand der
Notabschaltung: `configured`, `active`, `since`, `trigger`, `condition`, `can_acknowledge`,
`ack_block_reason`, `pending_ops` u. a. Felder in
[datenmodell.md](datenmodell.md#notabschaltung-emergency-d-059). Bei `active: true` ist `status`
der letzte Zyklus vor der Notabschaltung, `cycle_count` steht still.

### `GET /api/addon`

Name und Konfigurationsseite des Add-ons in Home Assistant für den Sidebar-Fuß (D-067). Antwortet
immer mit 200.

```json
{ "name": "Skytech HEMS", "config_path": "/config/app/58c515f2_skytech_hems/config" }
```

`name` und Slug kommen aus `GET /addons/self/info` des Supervisors; der Slug trägt das Präfix des
Add-on-Repositorys und ist deshalb nicht fest verdrahtet. Ohne Supervisor oder bei einem Fehler:
`name` = „Skytech HEMS“, `config_path` = `null`. Ein Erfolg wird bis zum Neustart gemerkt.

### `POST /api/emergency/acknowledge`

Quittiert die Notabschaltung (D-059). Kein Rumpf. Die Bedingung wird dafür **frisch** über
`GET /api/states/<entity_id>` geprüft, nicht aus dem letzten Zyklus übernommen.

- `200` `{"ok": true, "emergency": { … }}` — Merker gelöscht, Controller neu aufgebaut, das HEMS
  regelt ab dem nächsten Zyklus wieder.
- `409` `{"error": "…", "emergency": { … }}` — keine Notabschaltung aktiv, die Bedingung trifft
  noch zu, sie ist nicht prüfbar (z. B. `unavailable` oder HA nicht erreichbar), oder die
  Merkerdatei lässt sich nicht löschen. `error` nennt den Grund auf Deutsch.

Ist keine Bedingung mehr konfiguriert, ist Quittieren immer erlaubt.

### `POST /api/emergency/test`

Live-Prüfung einer noch **ungespeicherten** Bedingung für das Panel.
**Rumpf** `{"entity": "binary_sensor.netz", "operator": "==", "value": "off"}`.
**Antwort `200`** — immer 200, ein Diagnosewerkzeug wie `/api/config/sensors/test`:
`{"state": "met" | "not_met" | "invalid", "current": "off", "reason": "…"}`. Eine leere Entität,
ein ungültiger Operator oder Sollwert und ein nicht erreichbares HA ergeben `state: "invalid"`
mit Begründung. `400` nur bei kaputtem Anfragerumpf.

### `GET /api/controls`

Liefert die frischen Zustände aller EMS-Helfer, gefiltert auf die Präfixe
`input_boolean.ems_`, `input_select.ems_` und `input_number.ems_`. Struktur je Entität:
`{ "state": …, "attributes": { … }, "last_changed": … }` — die Attribute (`min`, `max`, `step`,
`options`, `unit_of_measurement`) steuern die Darstellung der Bedienelemente.

**Fehler `500`** `{"error": "<Meldung>"}` — Home Assistant nicht erreichbar.

### `GET /api/device_controls_schema`

Das Steuerschema der Oberfläche, abgeleitet aus der aktuellen Gerätekonfiguration. Eine Liste von
Gruppen: zuerst `{"name": "global", "label": "Global", "schema_version": 2, "items": […]}`,
danach je Gerät `{"name": "<technische ID>", "label": "<Anzeigename>", "items": […]}`.
Die bisherige Form bleibt additiv kompatibel. Geräte ergänzen `class`, `entity_prefix`,
`output_unit` (seit D-074 immer `watt`), `allowed_modes`, `control_policy`, `request_entity` sowie je nach Klasse
`actual_power_entity` oder `switch_entity`. Jedes Item trägt weiterhin `entity` und `label` und
zusätzlich `key`, `kind`, `unit` (falls vorhanden), `role` und `planning_relevant`.
Seit D-061 additiv: `internal_editable` (ohne HA-Helfer im HEMS einstellbar; `false` genau für
`pv_regelung_aktiv`, `freigabe`, `technische_freigabe`, `force`, `force_leistung_w`), für Zahlen
`min`, `max` (nur Prozent), `step` und `integer`, für Auswahllisten `options`. Die Optionen des
globalen Regelmodus sind `auto`, die aktivierten `available_modes` und `aus`.

Die globale Gruppe enthält außerdem `residual_power_entity` und
`battery_residual_power_entity`. Letztere Entity wird nur für die Entladeplanung von
AC-Speichern verwendet.

Ein Speicher (`class: "battery"`) ergänzt `soc_entity`, `charge_power_entity`,
`discharge_power_entity`, `power_entity`, `power_sign`, `available_charge_power_w`,
`available_discharge_power_w`, `capacity_kwh`, `mode_entity` und `request_sign`. Die beiden
`available_*_w`-Felder sind direkt konfigurierte Zahlenwerte in Watt, keine Entity-IDs.
`request_entity` trägt beim Speicher **einen signierten Wert**: positiv = laden,
negativ = entladen. `request_sign: "positiv_laden"` sagt das ausdrücklich, damit niemand raten
muss.

`name` und `label` sind bewusst getrennt: Konsumenten machen die Identität am `name` fest, `label`
ist nur Anzeige. Ein Umbenennen des Labels bricht damit keine Zuordnung.

`control_policy = "pv_surplus_only"` bedeutet: HEMS begrenzt die tatsächliche Verbraucherleistung
bereits auf verfügbaren PV-Überschuss. Ein Planer darf Netzbezug deshalb nicht als kausalen
Abschaltgrund für diese Verbraucher verwenden.

### EP-Vorschläge (D-070)

Vorschläge stehen als Attribute `<gerät>_<feld>` in `sensor.energy_pilot_schnittstelle`, mit
globalem `valid_from`/`valid_until`. Fehlt die Entität, ist das Zeitfenster ungültig oder
abgelaufen oder fehlt das Feld, nutzt HEMS für das betreffende Feld den Nutzerwert.
`ep_proposal_status` im Gerätestatus nennt die Ursache (`missing_commit`, `invalid_commit`,
`expired_commit`, `missing_value`). Vertrag:
[contract_hems_energy_pilot.md](../contract/contract_hems_energy_pilot/contract_hems_energy_pilot.md).

### `GET /api/ep`

Spiegelt die vom **Energy Pilot** veröffentlichten Entitäten, gefiltert aus dem HA-State:
`sensor.energy_pilot_schnittstelle` und alle `sensor.ep_*`. Reine Anzeige — es gibt keinen
direkten Add-on-zu-Add-on-Aufruf.

Relevant sind `sensor.energy_pilot_schnittstelle` (Vorschläge je Gerät), `sensor.ep_plan_status`,
`sensor.ep_hems_verbindung` und die Zusatz-Vorschläge `sensor.ep_<obj>_vorschlag`. Zum Umgang mit verwaisten Vorschlägen siehe
[datenmodell.md](datenmodell.md).

**Fehler `500`** `{"error": "<Meldung>"}`.

### `POST /api/set`

Schreibt einen Wert in eine HA-`input_*`-Entität.

**Rumpf**

```json
{ "entity_id": "input_number.ems_heizstab_prioritat", "value": 10 }
```

| Domain | Ausgeführter Service | Wertbehandlung |
|---|---|---|
| `input_boolean` | `turn_on` / `turn_off` | wahr sind `true`, `"on"`, `"true"`, `1`, `"1"` |
| `input_number` | `set_value` | `float(value)` |
| `input_select` | `select_option` | `str(value)` |

**Antwort `200`** `{"ok": true}`

| Code | Wann | Rumpf |
|---|---|---|
| `400` | Domain wird nicht unterstützt | `{"error": "Unsupported domain: <domain>"}` |
| `500` | Schreiben fehlgeschlagen | `{"error": "<Meldung>"}` |

### `GET /api/internal_values`

HEMS-interne Ersatzwerte (D-061), Schlüssel ist die `entity_id`.

**Antwort `200`** `{"values": {"input_number.ems_luft_leistung_w": 2200.0}, "file_error": ""}` —
`file_error` ist leer oder nennt, warum `/data/interne_werte.json` unlesbar ist; dann wirken keine
internen Werte.

### `POST /api/internal_values`

Speichert einen internen Wert. Wirkt ab dem nächsten Zyklus, aber nur, solange der HA-Helfer
fehlt, ausgefallen oder ungültig ist.

**Rumpf** `{"entity_id": "input_number.ems_luft_leistung_w", "value": 2200}` — Zahl, Wahrheitswert
(`true`/`false`, `"on"`/`"off"`) oder Auswahl-Text, je nach `kind` im Steuerschema.

**Antwort `200`** `{"ok": true, "value": 2200.0}`

| Code | Wann | Rumpf |
|---|---|---|
| `400` | Nicht intern einstellbar (Freigabe, Zwang), falscher Typ, außerhalb `min`/`max`, keine ganze Zahl, unbekannte Option, Datei unlesbar oder nicht schreibbar | `{"error": "<deutsche Meldung>"}` |
| `404` | Die Entität steht nicht im Steuerschema | `{"error": "<entity_id> ist kein Helfer dieses HEMS."}` |

### `POST /api/internal_values/reset`

Löscht einen internen Wert — danach greifen wieder Add-on-Feld bzw. Default. Funktioniert auch für
verwaiste Einträge eines nicht mehr konfigurierten Geräts. **Rumpf** `{"entity_id": "…"}`.
**Antwort `200`** `{"ok": true}`, auch wenn kein Wert gespeichert war; `400` bei unlesbarer Datei.

### `GET /api/tariff/status`

Letzte Auswertung des Preis- und Prognosemoduls (D-065), Takt 60 s. Reine Anzeige.

```json
{
  "aktiv": true, "stand": "13.10.2026 06:15:14", "grund": null,
  "preis": {
    "entity": "sensor.epex_spot_data_total_price_2", "raster_einstellung": "auto",
    "raster_erkannt_min": 15, "gueltig": true, "grund": null, "einheit": "€/kWh", "raster_min": 15,
    "aktuell": {"tag": "13.10.2026", "von": "06:15", "bis": "06:30",
                "von_iso": "2026-10-13T06:15:00+02:00", "bis_iso": "2026-10-13T06:30:00+02:00", "preis": 0.38458},
    "horizont_bis": "14.10.2026 00:00", "horizont_bis_iso": "2026-10-14T00:00:00+02:00",
    "stunden_voraus": 17.8, "morgen_vorhanden": false, "warnung": null,
    "guenstigster": {"…": "Slot wie aktuell"}, "teuerster": {"…": "Slot wie aktuell"},
    "kommend": ["höchstens 96 Slots wie aktuell"], "kommend_gesamt": 71
  },
  "pv": {
    "heute": {"entity": "sensor.helios_hausdach_energy_day_1", "gueltig": true, "wert_kwh": 33.412, "grund": null},
    "morgen": {"…": "wie heute"}, "rest_heute": {"…": "wie heute"},
    "kurve": {"entity": "sensor.helios_hausdach_power_now", "attribut": "forecast", "gueltig": true, "grund": null,
              "raster_min": 15, "bis": "20.10.2026 00:00", "bis_iso": "2026-10-20T00:00:00+02:00",
              "tage": [{"tag": "13.10.2026", "kwh": 33.41}]}
  }
}
```

- `aktiv: false`: Modul ausgeschaltet; `preis` und `pv` sind dann `null`.
- `grund` oben: Schnappschuss fehlt oder ist älter als 5 min; dann sind alle Werte ungültig.
- Bei `preis.gueltig: false` fehlen alle Felder ab `raster_min`; `grund` nennt die verletzte Regel.
- `warnung`: ab `tariff_tomorrow_warning_time`, solange die Kurve nicht bis Ende morgen reicht.
- Zeiten mit `_iso` sind Maschinenformat; alle übrigen Zeitangaben sind Berliner Zeit (TT.MM.JJJJ, hh:mm).
- `insight` (ab P4, nach der ersten Auswertung): Abgleich mit Data Insight –
  `{konfiguriert, verbunden, host, grund, letzter_abgleich, rollen: [{rolle, entity, sensor_id}],
  hinweise, letzter_preislauf, letzter_pv_lauf, letzter_verbrauchslauf, letzte_auswertung,
  grundlast_bis, grundlast_grund}`. Das Passwort steht nie darin.
- Ab P5, reine Anzeige:
  - `verbrauch`: `{gueltig, grund, methode, historie_tage, erstellt, bis_ende_morgen_kwh,
    naechste_24h_kwh, naechste_24h_p10_kwh, naechste_24h_p90_kwh, aktuell_w, rest_heute_kwh,
    morgen_kwh, morgen_p10_kwh, morgen_p90_kwh}`. `rest_heute_kwh` und `morgen_*` rechnen ab der
    Erstellung der Prognose statt ab jetzt; `morgen_*` ist `null`, solange der morgige Tag nicht
    ganz im Horizont liegt.
  - `speicher`: `{grund, nutzbar_kwh, nutzbar_max_kwh, je_speicher: [{name, label, gueltig, grund,
    soc_prozent, nutzbar_kwh, ladeleistung_kw}], median, vorsichtig, zuversichtlich}`; jede Reichweite
    als `{bis, bis_iso, ueber_horizont, horizont_bis, horizont_bis_iso, stunden}` (`stunden` ab jetzt,
    über den Horizont hinaus bis zum Horizontende).
  - `kennzahlen`: `{reichweite_h, pv_im_fenster_kwh, defizit_bis_pv_kwh, naechster_ueberschuss_ab(_iso),
    ladebedarf_kwh, ladeenergie_netz_kwh, ladeblock_slots, ladeblock_h, guenstigstes_fenster_reichweite, guenstigstes_fenster_gesamt,
    fenster_grund, fenster_frist, fenster_frist_bis(_iso), horizont_reicht, preis_rang_jetzt_prozent}`; ein Fenster ist
    `{von, bis, von_iso, bis_iso, slots, preis_mittel}` und beginnt mit einem noch nicht angefangenen Slot. Geladen wird nur
    von Speichern mit statischer Ladeleistung über 0 W und ohne wirksame Sperre laut Zyklusstatus
    (`lade_limit_w` 0 oder `lade_blockiert_grund` Freigabe, Laden gesperrt, Gerätesperre, Betriebsart,
    WR-Grenze, SoC-Sperre, Ladestufe). Jeder lädt mit seiner eigenen Leistung, gesenkt durch die aktiven
    Ladestufen ab ihrer SoC-Schwelle, bis `soc_max` oder bis zu einer Stufe mit 0 W; unter dem
    Entladeboden entsteht erst ab dem Boden nutzbare Energie. `ladebedarf_kwh` = Netzbezug bis zum
    PV-Überschuss, höchstens was diese Speicher nutzbar aufnehmen können. Die Blocklänge ist die kürzeste
    Zeit, in der alle gleichzeitig zusammen diesen Bedarf liefern (aus ungerundeten Werten, nach oben auf
    Slots); `ladeenergie_netz_kwh` ist die Netzenergie dafür. Sinkt der Bedarf, bleibt die Länge, bis er
    anderthalb Slots darunter liegt; passt die gedämpfte Länge nicht mehr vor die Frist, wird die
    tatsächlich nötige gesucht. Hat keiner Ladeleistung oder kann keiner etwas aufnehmen, gibt es keine
    Fenster: `fenster_grund` nennt den Grund, `ladeblock_*` und
    `fenster_frist*` sind `null`. `fenster_frist`: `reichweite` (Block vor dem Leerlaufen),
    `pv_ueberschuss` (Speicher leer oder reicht nicht bis zu einem Block: Frist bis zum nächsten
    PV-Überschuss) oder `horizont` (bis zum Ende der Prognose). `horizont_reicht` bezieht sich auf
    diese Frist.
  - `netzladen`: `{zulaessig, grund, freigabe, freigabe_vorhanden, freigabe_entity, manuell,
    manuell_vorhanden, manuell_entity, pv_zu_wenig, je_speicher: [{name, label, entity, erlaubt,
    vorhanden, zulaessig}]}`. `pv_zu_wenig` bleibt `null`, bis die Steuerungslogik feststeht.

## Konfigurations-Endpunkte

Sie bedienen den Bereich **Konfiguration** der Oberfläche. Geschrieben wird ausschließlich über die
Supervisor-API — es gibt keine zweite Konfigurationsdatei und kein direktes Schreiben nach
`/data/options.json`.

Fehlercodes durchgehend: `400` unlesbarer Request, `403` fehlende Supervisor-Schreibberechtigung,
`409` Revisionskonflikt, `422` Feldvalidierung, `502` Supervisor nicht erreichbar, `503` kein
Supervisor-Zugang oder Neustart nicht auslösbar. Fehlertexte für den User sind deutsch; technische
Details stehen bereinigt im Log.

### `GET /api/config`

Alles, was die Konfigurationsseite zum Anzeigen braucht.

| Feld | Bedeutung |
|---|---|
| `options` | Die **normalisierten, bekannten** Optionsfelder. Unbekannte künftige Top-Level-Felder werden ausdrücklich nicht an den Browser gegeben |
| `valid`, `errors`, `field_errors` | Serverseitige Prüfung der gespeicherten Konfiguration; Feldpfade wie `devices[2].technical_maximum` |
| `inactive_devices` | Einträge, die beim Start nicht instanziiert würden, samt Feldfehlern |
| `stored_revision` | Hash der aktuell beim Supervisor gespeicherten **rohen** Optionen |
| `loaded_revision` | Stand, mit dem der laufende Controller instanziiert wurde |
| `restart_required` | `true`, wenn beide abweichen |
| `can_save`, `can_restart` | Fähigkeiten dieser Instanz — ohne Supervisor beide `false` |
| `supervisor_available`, `supervisor_error` | Warum gegebenenfalls nicht |
| `instance_id` | Kennung dieses Prozessstarts |
| `secrets_set` | Welche Secrets gespeichert sind (`{"insight_password": true}`); in `options` stehen sie immer leer. Beim Speichern: leer = unverändert, `null` = entfernen (D-065) |
| `supported` | Wertebereiche und Formular-Startwerte: Modi, Klassen, Log-Level, Einheiten, Phasen, Vorzeichen, Defaults je Klasse, dazu `emergency_operators` (`[{value, label}]`) und `emergency_target_kinds` (Domain → `on_off`, `option`, `number`, `press`, `run`) für die Notabschaltung |

Außerhalb des Add-on-Containers fällt der Endpunkt auf die lokal gelesene Konfiguration zurück.
Speichern und Neustarten sind dann deaktiviert — es wird niemals vorgetäuscht, ein
Supervisor-Schreibvorgang sei erfolgreich gewesen.

### `GET /api/config/entities`

Reduzierte Entitätsliste aus dem letzten HA-Schnappschuss für die Suchauswahl:
`{entity_id, domain, state, friendly_name}`. Ohne Parameter `sensor`, `switch` und `script`;
`?domains=input_number,input_boolean` fragt andere Domains ab. Bewusst ohne die vollständigen
Attribute. Additiv (D-059) und nur, wenn die Entität sie trägt: `options` (Liste), `min`, `max`,
`step` und `unit` — was die Zielzeilen der Notabschaltung für ihre Eingabefelder brauchen.

### `POST /api/config/validate`

Prüft einen Entwurf, ohne zu speichern. **Rumpf** `{"options": { … }}`.
**Antwort `200`** `{"valid": …, "errors": [ … ], "field_errors": { … }, "inactive_devices": [ … ]}`.
Prüft dabei auch die vier Formel-Felder (D-045): ungültiger Zeilenname, doppelter Name, ungültige
Entity-ID oder ungültiger Code landen als `field_errors["residual_formula_code"]` bzw. unter
`residual_formula_variables[i].name`/`.entity` (analog für `battery_residual_*`).

### `POST /api/config/sensors/test`

Formel-basierte Sensorwerte (D-045): führt einen Formel-**Entwurf** live gegen den aktuellen
HA-Schnappschuss aus, ohne zu speichern — der „Testen"-Knopf im Sensoren-Formular. Bewusst kein
`{"options": {…}}`-Rumpf wie bei `/validate`: geprüft wird eine einzelne Zeilenliste plus Code, noch
bevor sie Teil des Konfigurationsentwurfs sind.

**Rumpf**

```json
{
  "kind": "residual",
  "variables": [{"name": "pv", "entity": "sensor.pv_leistung"}],
  "code": "ueberschuss = pv if pv_valid else 0"
}
```

`kind` ist `"residual"` oder `"battery_residual"` und legt nur fest, welche Ausgabevariable erwartet
wird (`ueberschuss` bzw. `hausbilanz`).

**Antwort `200`** — immer 200, ein Diagnosewerkzeug wie `/api/config/validate`; eine ungültige
Formel ist kein HTTP-Fehler:

```json
{
  "valid": true,
  "value": 1500.0,
  "error": null,
  "error_line": null,
  "variables": [
    {"name": "pv", "entity": "sensor.pv_leistung", "value": 1500.0,
     "valid": true, "state": "valid", "source": "ha"}
  ]
}
```

Bei ungültigem Code: `"valid": false`, `"value": null`, `"error"` als deutsche Meldung, `"error_line"`
sofern zutreffend. `400` nur bei kaputtem Anfragerumpf (kein JSON, `kind` fehlt/unbekannt,
`variables` keine Liste) — nicht bei einer inhaltlich ungültigen Formel.

### `GET api/flow/preview`

Vorschau der Kartendaten der Power Flow Card (D-046). Zeigt, was die Karte gerade bekäme und
welcher Verweis dabei trägt — die Seite „Flow Card" im Panel rendert daraus ihre Tabelle.

Gearbeitet wird auf dem Zustandsabbild des letzten Zyklus; es wird **keine** zusätzliche
HA-Abfrage ausgelöst, dieselbe Regel wie bei `GET /api/config/entities`.

**Antwort `200`** — immer 200, ein Diagnosewerkzeug wie `/api/config/validate`; eine
unvollständige Flow-Konfiguration ist kein HTTP-Fehler:

```json
{
  "publish_enabled": true,
  "config_entity": "sensor.skytech_hems_flow_config",
  "status_entity": "sensor.skytech_hems_flow_status",
  "revision": "a3f19c02b7d4",
  "zuletzt_geschrieben": "23.08.2026 18:04:12",
  "config_payload": { },
  "status_payload": { },
  "aufgeloest": [
    {"pfad": "standard.pv_power_entities[0]", "entity": "sensor.ertrag_hausdach",
     "state": "3120.0", "value": 3120.0, "valid": true},
    {"pfad": "devices[heizstab].power_entity", "entity": "sensor.elwa_modbus_istleistung",
     "state": "unavailable", "value": null, "valid": false}
  ],
  "warnungen": []
}
```

`zuletzt_geschrieben` ist leer, solange noch nie veröffentlicht wurde. `value` bleibt bei einem
unbrauchbaren Zustand `null` und wird nie zu `0` — eine fehlende Messung sieht sonst aus wie ein
ausgeschaltetes Gerät. Aufbau beider Nutzlasten:
[`contract/contract_powerflow_card_hems/kontrakt.md`](../contract/contract_powerflow_card_hems/kontrakt.md).

### `GET api/flow/dashboards`

Dashboards und ihre Ansichten, für die Zielauswahl der Flow Card (D-049).

**Antwort `200`** — immer 200, wie `api/flow/preview`. Die Auswahl ist Bequemlichkeit; fällt sie
aus, fällt die Seite auf ein Textfeld zurück:

```json
{
  "dashboards": [
    { "url_path": "lovelace", "title": "Übersicht", "views": [] },
    { "url_path": "dashboard-pv", "title": "PV",
      "views": [{ "path": "ems", "title": "EMS" }, { "path": "pv", "title": "PV" }] }
  ],
  "warnungen": ["„Übersicht“ ist ein Strategie-Dashboard und hat keine einzelnen Ansichten."]
}
```

Eine Ansicht ohne eigenen Pfad erscheint mit ihrer Position (`"path": "0"`) — so ist sie
adressierbar. Das Standard-Dashboard trägt `lovelace`; in der Liste von Home Assistant taucht es
nicht auf und wird separat abgefragt.

**Einzige WebSocket-Stelle des Add-ons.** Die Lovelace-Konfiguration gibt Home Assistant nur über
`lovelace/dashboards/list` und `lovelace/config` heraus; einen REST-Endpunkt dafür gibt es nicht.

### `PUT /api/config`

**Rumpf** `{"options": { … }, "stored_revision": "…"}`. Ablauf in genau dieser Reihenfolge:

1. eigene fachliche Validierung → `422` mit `field_errors`;
2. frisch gelesene gespeicherte Optionen holen und die Revision vergleichen → `409`;
3. bekannte Felder in diese rohen Optionen mischen, damit unbekannte künftige Felder erhalten
   bleiben;
4. Validierung durch den Supervisor → `422`;
5. speichern.

**Antwort `200`** `{"stored_revision": "…", "loaded_revision": "…", "restart_required": true}`.
Der Endpunkt startet ausdrücklich **nicht** neu.

### `POST /api/config/restart`

Startet mit der **bereits gespeicherten** Konfiguration neu; ein Browser-Entwurf wird nie still
verworfen. Zuerst werden die Ausgänge betroffener Altgeräte sicher gesetzt (`controllable` → `0`,
`binary` → `off`, `battery` → erst `0 W`, dann `standby`). Schlägt das fehl, wird **nicht** neu
gestartet: `503` mit `deactivation_failed`.

**Antwort `202`** `{"restarting": true, "instance_id": "…", "stored_revision": "…"}` — sie geht
raus, bevor der Prozess endet.

### `POST /api/config/save-and-restart`

Rumpf wie `PUT /api/config`. Reihenfolge: speichern → sicher deaktivieren → neu starten.
Schlägt die Deaktivierung fehl, **bleibt die Konfiguration gespeichert** und der Neustart
unterbleibt; die Antwort benennt diesen Teilstatus:

- `202` `{"restarting": true, …}` — gespeichert und Neustart läuft;
- `200` `{"restarting": false, "deactivation_failed": [ … ], "message": "…"}` — gespeichert, aber
  nicht neu gestartet.

### Neustart erkennen

`GET /api/status` liefert `instance_id`, eine je Prozessstart neue Kennung. Die Oberfläche pollt
nach einem ausgelösten Neustart den relativen API-Pfad und wertet erst eine **andere**
`instance_id` als abgeschlossenen Neustart — eine sehr kurze Unterbrechung sähe sonst wie ein
erfolgreicher Neustart aus.

## Fremde Schnittstellen

Vom Add-on genutzte Endpunkte von Home Assistant:

| Dienst | Endpunkt | Wofür | Verhalten bei Ausfall |
|---|---|---|---|
| Skytech Data Insight | PostgreSQL im Add-on-Netz, Rolle `skytech_hems`, nur Funktionen `hems_*` und Sichten laut [Vertrag](../contract/contract_hems_data_insight/contract_hems_data_insight.md) | Speicherung von Preisen, Prognosen und Grundlast (D-065) | Status `insight.verbunden: false` mit Grund; neuer Versuch im nächsten Takt, Regelung unberührt |
| Supervisor | `GET /addons` | Hostname von Data Insight bei `insight_host: auto` | Grund „nicht installiert oder nicht gefunden“ |
| Home Assistant | `GET /api/states` | Kompletter State-Schnappschuss je Zyklus, Timeout 10 s | Zyklus wird abgebrochen und in `/api/status.error` gemeldet; die zuletzt geschriebenen Sollwerte bleiben stehen |
| Home Assistant | `GET /api/states/<entity_id>` | Wächter der Notabschaltung (D-059) jede Sekunde, Quittieren und Live-Prüfung, Timeout 5 s | `404` heißt „Entität fehlt“, ein Verbindungsfehler „nicht erreichbar“ — beides löst nicht aus und sperrt das Quittieren; der Wächter loggt jede neue Fehlermeldung einmal |
| Supervisor | `GET /addons/self/info` | Gespeicherte Add-on-Optionen lesen, Timeout 10 s | `GET /api/config` fällt auf die lokal gelesene Konfiguration zurück, Speichern und Neustarten sind gesperrt |
| Supervisor | `POST /addons/self/options/validate` | Optionen gegen das Manifest-Schema prüfen, Timeout 10 s | Fachliche Ablehnung wird als `422` mit der Supervisor-Meldung durchgereicht; fehlende Manager-Rolle als erklärendes `403` |
| Supervisor | `POST /addons/self/options` | Optionen speichern, Timeout 10 s | Fehlende Manager-Rolle als erklärendes `403`, Verbindungsfehler als `502`; es wird nie vorgetäuscht, das Speichern sei gelungen |
| Supervisor | `POST /addons/self/restart` | Eigenes Add-on neu starten, Timeout 30 s | Wird erst nach der ausgelieferten `202`-Antwort angestoßen |
| Home Assistant | `POST /api/services/<domain>/<service>` | Sollwerte, Schaltanforderungen, Post-Cycle-Skript, Timeout 5 s | Eine fehlgeschlagene Write-Op wird ihrem Gerät zugeordnet, geloggt und im Status sichtbar gemacht; das Gerät fährt im nächsten Zyklus nur noch seinen sicheren Zustand, die übrigen regeln weiter. Das Post-Cycle-Skript wirft und wird als Warnung gemeldet |
| Home Assistant | `POST /api/states/<entity_id>` | Anzeigedaten der Power Flow Card (D-046), `sensor.ems_<prefix>_lade_limit_w` je Speicher (D-057) `sensor.ems_notabschaltung_aktiv` (D-059) und die Schnittstellen-Entität `sensor.hems_schnittstelle` (Lebenszeichen und Speicher-Istwerte, D-062/D-069, Felder siehe [Battery-Vertrag](../contract/contract_hems_battery_provider/contract_hems_battery_provider.md#hems--provider-sensorhems_schnittstelle) und [Wallbox-Vertrag](../contract/contract_hems_wallbox_provider/contract_hems_wallbox_provider.md#hems-lebenszeichen)), Timeout 5 s | Wird protokolliert und verschluckt: ein misslungener Anzeigeschrieb darf keinen Regelzyklus kosten. Die Karte zeichnet in der Lücke aus den HA-Entitäten weiter; der Ladelimit-Sensor behält seinen letzten Wert |
| Home Assistant | `WS /api/websocket` — `lovelace/dashboards/list`, `lovelace/config` | Dashboards und Ansichten für die Zielauswahl (D-049), Timeout 10 s je Nachricht | Wird protokolliert und verschluckt; die Seite fällt auf ein Textfeld zurück. Strategie- und YAML-Dashboards erscheinen ohne Ansichten mit einer Warnung |

## Wallbox-Ladeziele und EVMS (D-071)

`GET /api/config` ergänzt `supported.charging_backends`; Gerätekonfiguration enthält
`charging_backend` und `charging_feedback_timeout_s`. Speichern/Validieren verwendet die
bestehenden Endpunkte. Das Steuerschema bleibt Version 2, Klasse `controllable`, und
nennt additiv `charging_backend`; beim neuen Weg ist `actual_power_entity` leer.
Der Gerätestatus ergänzt `charging_backend`, `charging_assignment_id` , `charging_interface` und `charging_measurement_valid`.
[Konfiguration](device_classes/charging.md) · [Protokoll](../contract/contract_hems_evms/charging_protocol.md).
