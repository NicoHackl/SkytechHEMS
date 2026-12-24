# Datenmodell

Das Add-on hat **keine eigene Persistenz** bis auf drei Dateien unter `/data`: den Merker der
Notabschaltung (D-059), die HEMS-internen Ersatzwerte (D-061) und die Sperre der Speicher am
SoC-Maximum (D-066). Zustand lebt sonst an zwei Orten: in den HA-Helfer-Entitäten (überlebt
Neustarts) und im Speicher der Geräteobjekte (Timer, überlebt keinen Neustart). Dieses
Dokument beschreibt Identität und Statusverträge. Die vollständigen Pflichtfelder, Leserichtungen,
Schreibrichtungen und Fallbacks der HA-Entitäten stehen in [device_classes/](device_classes/global.md).

## Identitäten

| Bezeichner | Bedeutung | Vergeben von | Unveränderlich |
|---|---|---|---|
| `name` | Technische Geräte-ID aus den Add-on-Optionen; erscheint als `id` in `/api/status` und als `name` im Steuerschema | User (Konfiguration) | ja — ein Rename ist eine Neuanlage |
| `entity_prefix` | Präfix der HA-Helfer, per Default `name` | User (Konfiguration) | ja |
| `label` | Reiner Anzeigename | User (Konfiguration) | nein — darf sich jederzeit ändern |

Grundsatz: Konsumenten machen die Identität am `name` fest und zeigen nur das `label` an. Ein
umbenanntes Label darf keine Zuordnung brechen.

Erlaubte Zeichen in `name` und `entity_prefix`: Kleinbuchstaben, Ziffern, Unterstrich — sie fließen
unverändert in Entitätsnamen ein. Beide müssen je Anlage **eindeutig** sein; zwei Geräte mit
demselben effektiven Präfix schrieben sonst auf dieselben Helfer.

## HA-Helfer — Namenskonvention

```text
<domain>.ems_<prefix>_<suffix>
```

`<domain>` ist `input_boolean`, `input_select` oder `input_number`. Das Add-on legt die Helfer
nicht an.

Für die **Eingangswerte** von `controllable` und `binary` gibt es je ein verpflichtendes Feld in
der Add-on-Konfiguration, das bei fehlender, nicht verfügbarer oder unbrauchbarer Entität greift —
siehe [Add-on-Fallbacks](device_classes/global.md#add-on-fallbacks-für-ha-entitäten). Davor steht
seit D-061 der **HEMS-interne Wert**, der im Steuerung-Tab eingegeben wird, sobald der Helfer
fehlt, ausgefallen oder ungültig ist:

```text
gültiger HA-Helfer → HEMS-interner Wert → Add-on-Feld → interner Default
```

Nie intern einstellbar sind `ems_pv_regelung_aktiv`, `freigabe`, `technische_freigabe`, `force`
und `force_leistung_w` — siehe [Doppelte Auflösung](device_classes/global.md#doppelte-auflösung-von-ha-entitäten).
Die **Ausgabe**-Helfer (`anforderung_*`) haben keinen Fallback: ein Sollwert lässt
sich nicht erfinden.

Die Tabellen in diesem Abschnitt sind eine Übersicht. Kanonische Detailreferenz sind die Seiten
für [globale Werte](device_classes/global.md), [regelbare Geräte](device_classes/controllable.md),
[binäre Geräte](device_classes/binary.md) und [AC-Speicher](device_classes/battery.md).

### Global

| Entität | Domain | Werte | Pflicht | Funktion |
|---|---|---|---|---|
| `input_boolean.ems_pv_regelung_aktiv` | `input_boolean` | `on` / `off` | ja | Globaler Schalter der gesamten Regelung |
| `input_select.ems_regelmodus` | `input_select` | `auto`, `manuell`, `nur_heizen`, `nur_laden`, `aus` | ja | Globaler Regelmodus. `auto` = KI-Übernahme, `manuell` = normale Regeln, `aus` = aus |
| `input_number.ems_globaler_puffer_w` | `input_number` | Watt | ja | Zusätzlich reservierte Leistung je regelbarem Gerät |
| `input_number.ems_einschaltreserve_global_w` | `input_number` | Watt | ja | Hysterese-Aufschlag für alle binären Geräte |
| `input_number.ems_ac_speicher_entlade_abschlag_w` | `input_number` | Watt | nur mit Speicher | Bewusster Unterschuss der Speicherentladung, **einmal systemweit** angewandt (nicht je Speicher). Empfehlung bei `interval_s = 3`: 20 W |
| `input_boolean.ems_pyems_debug_output` | `input_boolean` | `on` / `off` | nein | Ausführliches Zyklus-Logging zur Laufzeit |

### Je Gerät, beide Klassen

| Entität | Domain | Funktion |
|---|---|---|
| `input_boolean.ems_<prefix>_freigabe` | `input_boolean` | Bedien-Freigabe |
| `input_boolean.ems_<prefix>_technische_freigabe` | `input_boolean` | Technische Freigabe. Nur wenn **beide** Freigaben `on` sind, wirkt das Gerät mit — hartes Gate in jedem Modus |
| `input_select.ems_<prefix>_modus` | `input_select` | `auto` = EP-Vorschlag für dieses Gerät, `manuell` = normale Regeln, `aus` = Kill-Switch |
| `input_number.ems_<prefix>_prioritat` | `input_number` | Kleinere Zahl = höhere Priorität |
| `input_boolean.ems_<prefix>_aus_speicher_decken` | `input_boolean` | Überbrückung (D-060), optional, nur Verbraucher. `on` = ein freigegebener Speicher darf die vom HEMS angeforderte Last decken, bis das Gerät abgeregelt hat. Fehlt oder ausgefallen = `off` |
| `input_boolean.ems_<prefix>_force` | `input_boolean` | Zwang (D-053), optional. `on` = Gerät läuft unabhängig von Pool, Bedien-Freigabe, Modus, globalen Sperren und Mehrfachabschaltung; nie ohne technische Freigabe, mit kaputtem Schreibziel oder während der Notabschaltung (D-059). Nicht beim Speicher |

### Regelbare Geräte

Alle Werte in Watt (Suffix `_w`); die früheren `_a`-Helfer und `anzahl_phase` gibt es seit D-074
nicht mehr.

| Suffix | Einheit | Funktion |
|---|---|---|
| `min_technisch_w` | W | Untere technische Grenze; Sollwerte dazwischen rasten auf `0` oder das Minimum |
| `max_technisch_w` | W | Obere technische Grenze |
| `geschutzte_mindestleistung_w` | W | Garantiert reservierter Sockel dieses Geräts |
| `reserve_w` | W | Zusätzlicher Puffer des Geräts |
| `hoch_regelzeit_s`, `runter_regelzeit_s` | s | Mindestabstand zwischen Regelschritten; gilt auch bei Netzbezug (D-055) |
| `max_anderung_pro_schritt_w` | W | Maximale Änderung je Zyklus |
| `min_anderung_pro_schritt_w` | W | Totband — kleinere Änderungen werden nicht geschrieben; Abschalten auf `0` geht immer durch, ein Start aus `0` erst ab dem Totband |
| `force_leistung_w` | W | Zwangsleistung (D-053), nur mit `force: on` wirksam; geklemmt auf `[min_technisch, max_technisch]`, sofort ohne Rampe und Totband geschrieben; das Zwang-Ende springt ebenso sofort auf die Pool-Zuteilung. Fehlend, ungültig oder `0` → Zwang unwirksam |
| `anforderung_leistung_w` **(Ausgabe)** | W | Vom EMS geschriebener Sollwert |

Dazu je Gerät ein externer Ist-Leistungs-Sensor (`actual_power_entity`) und optional die
Spannungssensoren L1/L2/L3.

### Binäre Geräte

| Suffix | Einheit | Funktion |
|---|---|---|
| `leistung_w` | W | Angenommene Leistung im EIN-Zustand |
| `einschaltreserve_w` | W | Hysterese dieses Geräts, zusätzlich zur globalen |
| `mindestlaufzeit_s` | s | Schutz gegen zu frühes Abschalten — gilt **auch** bei erlaubter Mehrfachabschaltung |
| `mindestauszeit_s` | s | Schutz gegen zu frühes Wiedereinschalten |
| `abschaltverzogerung_s` | s | Verzögert den Aus-Befehl; gilt **immer**, auch bei erlaubter Mehrfachabschaltung |
| `einschaltverzogerung_s` | s | So lange muss die Einschaltbedingung ununterbrochen erfüllt sein, bevor eingeschaltet wird; die Bedienfreigabe zählt nicht dazu (D-054) |
| `anforderung_an` **(Ausgabe, `input_boolean`)** | `on`/`off` | Anforderung des EMS. Eine HA-Automation übersetzt sie in echtes Schalten |

Der reale Schalter (`switch_entity`) wird nur gelesen — daraus stammen `actual_on` und die
Schaltdauer.

### AC-Speicher (`class: battery`)

Ein Speicher ist das einzige Gerät, das Leistung auch **abgeben** kann. Er nutzt die gemeinsamen
Helfer (Freigabe, technische Freigabe, Modus, Priorität) und die geerbten Regelparameter der
regelbaren Geräte (`hoch_regelzeit_s`, `runter_regelzeit_s`, `max_anderung_pro_schritt_w`,
`min_anderung_pro_schritt_w`, `geschutzte_mindestleistung_w`, `reserve_w`) — dazu diese eigenen:

| Suffix | Einheit | Ersatzwert | Funktion |
|---|---|---|---|
| `entlade_prioritat` | – | 50 | **Reihenfolge beim Entladen, unabhängig von `prioritat`.** Kleiner = zuerst; bei Gleichstand entscheidet die Reihenfolge in der Add-on-Konfiguration |
| `min_ladeleistung_w`, `min_entladeleistung_w` | W | 0 | Untere Grenzen. Darunter wird auf 0 gerastet, nicht überschossen |
| `soc_min_prozent` | % | 10 | Entladeschluss und **einziger** Entladeboden |
| `soc_max_prozent` | % | 100 | Ladeschluss |
| `umschalt_totzone_w` | W | 100 | Totzone um 0; ein Netto-Wunsch darunter führt aus `standby` oder bei Gegenrichtung zu `standby`, ein laufender Speicher darf in derselben Richtung darunter absenken (D-058) |
| `ladestufe_<n>_aktiv` (`input_boolean`), `ladestufe_<n>_soc_prozent`, `ladestufe_<n>_max_ladeleistung_w` | –, %, W | keiner | **Optionale Ladestufen (D-056).** Begrenzen die Ladeleistung ab einer SoC-Schwelle; gelesen ab `n = 1` bis zur ersten Lücke. Details: [device_classes/battery.md](device_classes/battery.md#ladestufen-optional-d-056) |
| `anforderung_leistung_w` **(Ausgabe)** | W | – | **Ein signierter Sollwert: + laden / − entladen.** Der Helfer braucht ein **negatives Minimum** |
| `anforderung_betriebsart` **(Ausgabe, `input_select`)** | – | – | `laden` / `entladen` / `standby`; genau diese drei Optionen sind erforderlich |

Beim Speicher weichen drei Ersatzwerte von der sonstigen Regel ab:

- `reserve_w` fällt auf **50 W**, nicht auf 0. Eine vorhandene Entität mit gültiger `0` setzt den
  Puffer bewusst ab.
- `max_anderung_pro_schritt_w` hat **keinen** Ersatzwert: ohne gültigen Wert gibt es keine
  Schrittbegrenzung, das Ziel wird unmittelbar erreicht. Im Status erscheint dafür kein
  magischer Großwert und kein `Infinity`.
- `laden_erlaubt` und `entladen_erlaubt` trennen fehlend von ausgefallen: eine **nicht angelegte**
  Entität heißt „erlaubt", eine vorhandene mit `unknown`/`unavailable`/ungültigem State heißt
  „gesperrt".

Dazu drei Schalter und eine Auswahlliste:

| Entität | Werte | Funktion |
|---|---|---|
| `input_boolean.ems_<prefix>_laden_erlaubt` | `on`/`off` | Ladepfad freigeben |
| `input_boolean.ems_<prefix>_entladen_erlaubt` | `on`/`off` | Entladepfad freigeben |
| `input_boolean.ems_<prefix>_uberschussverbraucher_versorgen` | `on`/`off` | Überbrückung von Überschussverbrauchern mit `aus_speicher_decken` (D-060). Fehlt oder ausgefallen = `off` |
| `input_select.ems_<prefix>_betriebsart` | `auto`, `nur_laden`, `nur_entladen`, `standby` | Was das HEMS überhaupt darf |

Externe Sensoren je Speicher: `soc_entity` (Pflicht) und genau eine Ist-Leistungsvariante —
entweder `charge_power_entity` **und**
`discharge_power_entity` (beide ≥ 0) oder ein signierter `power_entity` mit `power_sign`. Beide
Varianten gleichzeitig sind ungültig.

`available_charge_power_w` und `available_discharge_power_w` sind verpflichtende, direkt in den
Add-on-Optionen gepflegte Wattwerte und die **alleinigen physischen Maximalgrenzen**. Ein Wert `0`
sperrt nur die jeweilige Richtung bewusst. Dafür werden keine HA-Entitäten gelesen.

**Entfallen** sind `max_ladeleistung_w`, `max_entladeleistung_w`, `soc_reserve_prozent`,
`soc_taper_band_prozent`, `soc_max_hysterese_prozent`, `entlade_sofort_schwelle_w` und
`min_umschaltzeit_s`. Hysterese und Umschaltsperre stehen jetzt als
`soc_max_hysteresis_percent` (Default 2) und `direction_switch_delay_s` (Default 5) in der
Add-on-Konfiguration; Notstromreserve, Drosselband und Sofort-Schwelle entfallen ersatzlos.

Fehlt einer der Messwerte (`unavailable`), fällt genau dieser Speicher aus der Regelung und geht
auf `standby`; die übrigen laufen weiter. Ohne Ist-Leistung wäre die Pool-Bereinigung blind.

> **Namensraum:** In dieser Anlage ist `ems_speicher_*` bereits von der früheren
> HA-Automation für den E3DC belegt. Die HEMS-Speicher benutzen deshalb die Präfixe
> `acspeicher1` (Marstek) und `e3dc_speicher` (E3DC, seit D-063 HEMS-Gerät).

### Externe, nur gelesene Entitäten

| Entität | Funktion |
|---|---|
| Überschuss-Sensor (`residual_power_entity`) | **Pflicht.** PV-Überschuss in Watt; `unavailable`/`unknown` oder ≤ −50 000 W löst Hard-Lockout aus. Semantik: [konfiguration.md](konfiguration.md) |
| Hausleistungsbilanz (`battery_residual_power_entity`) | **Pflicht bei `class: battery`.** Signiert: negativ = Unterdeckung, positiv = Einspeisung. Steuert ausschließlich die AC-Speicher-Entladung; ein ungültiger Wert schickt diese Speicher auf `standby`, ohne den übrigen Zyklus zu sperren. |
| Formel-Zeilen (`residual_formula_variables`/`battery_residual_formula_variables`) | **Optional (D-045).** Beliebig viele benannte HA-Entitäten, die der zugehörige Formel-Code kombiniert. Liefert der Code einen gültigen Wert, ersetzt er die beiden Entitäten oben vollständig — siehe [konfiguration.md](konfiguration.md#formel-statt-einzel-entität) |
| `actual_power_entity` je regelbarem Gerät | Ist-Leistung in Watt |
| `switch_entity` je binärem Gerät | Tatsächlicher Schaltzustand |
| `power_actual_entity` je binärem Gerät (optional) | Ist-Leistung in Watt, reine Datenquelle ohne Regelwirkung |
| `soc_entity` je Speicher | Ladezustand in Prozent |
| `charge_power_entity` / `discharge_power_entity` je Speicher | Ist-Leistung in Watt, beide ≥ 0 |
| `power_entity` + `power_sign` je Speicher | Alternative: eine signierte Entität für beide Richtungen |

## Statusvertrag `/api/status`

Erzeuger ist `EMSController.run_cycle()`, Verbraucher sind die eigene Oberfläche **und** der
Energy Pilot. Feldnamen sind damit ein öffentlicher Vertrag.

Global:

| Feld | Typ | Bedeutung |
|---|---|---|
| `ems_enabled` | bool | Globale Freigabe |
| `global_mode` | string | Regelmodus |
| `hard_lockout` | bool | Sperre wegen ungültigem Überschuss-Sensor |
| `global_mode_configured` | bool | `false`, wenn `global_mode` ein normaler, aber global nicht aktivierter Modus ist — der Zyklus bleibt dann sicher inaktiv |
| `available_modes` | Liste | Die aktivierten normalen Regelmodi |
| `protected_minimum_scope` | string | Wirksamer Geltungsbereich der geschützten Mindestleistung: `binary_only` oder `binary_and_controllable` |
| `residual_sensor_valid` | bool | Sensor lieferte einen brauchbaren Wert |
| `residual_source` | string | `"ha"` oder `"formula"` (D-045) — welche Quelle `residual_w` gerade liefert |
| `residual_w`, `pool_w`, `current_deficit_w` | float | Leistungen in Watt |
| `residual_bereinigt_w` | float | `residual_w` abzüglich der gemessenen Speicherentladung. Grundlage für Pool und Verbraucher-Defizit, nicht für die AC-Entladeplanung |
| `battery_residual_sensor_valid` | bool | Separate Hausleistungsbilanz lieferte einen brauchbaren Wert; ohne `battery` nur Diagnose und nicht regelrelevant |
| `battery_residual_source` | string | `"ha"`, `"addon"`, `"internal"` oder `"formula"` (D-045) — welche Quelle `battery_residual_w` gerade liefert |
| `battery_residual_w` | float | Rohe Hausleistungsbilanz: negativ = Unterdeckung, positiv = Einspeisung |
| `battery_residual_bereinigt_w` | float | `battery_residual_w` abzüglich der gemessenen AC-Entladung (`netz_support_w`) |
| `netz_support_w` | float | Σ gemessene Entladeleistung aller Speicher |
| `hems_last_w` | float | Σ `current_w` — nur aus dem Pool angeforderte Last; Fremdsteuerung und Zwang gefiltert |
| `hems_last_gemessen_w` | float | Σ `gemessene_last_w` — roher Messwert, Fremdsteuerung enthalten, Zwangslast gefiltert (D-053) |
| `pool_roh_w` | float | Ungeklemmter Pool aus dem Überschuss-Sensor. Positiv = verteilter Überschuss, negativ = kein verteilter Überschuss |
| `entlade_basis_w` | float | Basis der Entladeplanung aus der separaten Hausleistungsbilanz; enthält die gemessenen HEMS-Lasten zurückgerechnet |
| `hausdefizit_w` | float | Hausverbrauchs-Fehlbetrag, den die Speicher decken sollen. **Enthält keine HEMS-Gerätelast**, auch keine fremdgesteuerte — wohl aber eine Zwangslast (D-053); bei ungültiger Hausleistungsbilanz `0` |
| `speicher_deckbar_w` | float | Σ `current_w` der Verbraucher mit `aus_speicher_decken` (D-060) |
| `verbraucherdefizit_w` | float | Fehlbetrag, den diese Verbraucher zusätzlich zum Hausdefizit verursachen; decken nur Speicher mit `uberschussverbraucher_versorgen`. Ohne Speicher oder bei ungültiger Hausleistungsbilanz `0` |
| `binary_immediate_off` | bool | Mehrfachabschaltung erlaubt: das Defizit übersteigt, was regelbare Geräte und Speicher sofort abregeln können; das One-Change-Limit für Binärgeräte entfällt in diesem Zyklus. Schaltet selbst nichts ab; ein Zwangsgerät bleibt davon unberührt |
| `binary_total_w` | float | Σ `power_w` der final eingeschalteten Binärgeräte **ohne** Zwangsgeräte — deren Last steckt bereits im Residual |
| `timestamp` | string | **Maschinenformat** `JJJJ-MM-TT hh:mm:ss`, nicht zur Anzeige gedacht |
| `devices` | Liste | siehe unten |
| `devices_inactive_runtime` | Liste | Geräte-IDs, die diesen Zyklus technisch nicht regelbar waren (Schreibziel fehlt oder Schreiben schlug fehl) |
| `global_entity_diagnostics` | Objekt | D-061: `{entity_id: {role, state, source, value}}` der globalen Helfer — Gegenstück zu `entity_diagnostics` je Gerät |
| `inactive_devices` | Liste | Beim Start übersprungene Geräteeinträge: `index`, `name`, `device_class`, `label`, `errors` (Feldname → deutsche Meldung). Ausdrücklich **ohne** erfundene Ist-, SoC- oder Schaltwerte |

Jedes Gerät trägt zusätzlich:

| Feld | Typ | Bedeutung |
|---|---|---|
| `entity_diagnostics` | Objekt | `{entity_id: {role, state, source, value}}`; `value` (D-061) ist der wirksame Wert und fehlt bei Schreibzielen |
| `runtime_active` | bool | `false`, wenn ein Schreibziel fehlt, unbrauchbar ist oder der letzte Schreibversuch fehlschlug |
| `inactive_reasons` | Liste | `schreibziel_fehlt`, `schreibziel_nicht_verfuegbar`, `schreibziel_ungueltig`, `schreiben_fehlgeschlagen`, `istleistung_ungueltig` (nur Ladeziel-Geräte) |
| `write_error` | string oder `null` | Bereinigte Fehlermeldung des letzten Schreibversuchs |

Regelbare und binäre Geräte tragen außerdem die Zwangsfelder (D-053):

| Feld | Typ | Bedeutung |
|---|---|---|
| `force_requested` | bool | Roher Zustand des Helfers `ems_<prefix>_force` |
| `force_active` | bool | Wirksame Entscheidung: angefordert und kein Sperrgrund. `true` bei `eligible: false` ist kein Widerspruch — Zwang ist eine eigene Achse |
| `force_blocked_reason` | string oder `null` | `technische_freigabe`, `runtime` oder `keine_leistung` (nur regelbar); `null`, wenn der Zwang wirkt oder nicht angefordert ist |
| `force_w` | float oder `null` | Nur regelbar: effektive, geklemmte Zwangsleistung in Watt; `null`, solange kein Zwang wirkt |
| `aus_speicher_decken` | bool | Wirksamer Zustand des Helfers `ems_<prefix>_aus_speicher_decken` (D-060) |

`state` ist `valid`, `missing`, `unavailable` oder `invalid`; bei Schreibzielen zusätzlich
`write_failed`. `source` ist `ha`, `hems` (im HEMS eingegeben, D-061), `addon` oder `internal`
(Sicherheitsdefault). Bei `hems` behält `state` die Ursache, warum der Helfer nicht wirkt.
Damit ist beantwortbar, welcher Wert gerade wirkt und warum nicht der aus Home Assistant — siehe
[Doppelte Auflösung](device_classes/global.md#doppelte-auflösung-von-ha-entitäten).

Regelbares Gerät: `type`, `id`, `label`, `priority`, `eligible`, `source`, `actual_w`,
`anforderung_current_w`, `alloc_w`, `new_w`, `schutz_w`, `geschuetzte_mindestleistung_w`,
`geraet_sperrgrund` (Sperrgrund eines Ladeziels, sonst `null`). `output_unit` und die
Ampere-Felder (`current_phases`, `new_a`, `schutz_a` …) sind mit D-074 entfallen.

Binäres Gerät: `type`, `id`, `label`, `priority`, `eligible`, `source`, `power_w`, `actual_on`,
`anforderung_an`, `desired_on`, `candidate_on`, `final_on`, `in_min_runtime`, `switch_age_s`,
`min_runtime_s`, `min_offtime_s`, `off_delay_remaining_s`, `on_delay_s`, `on_delay_remaining_s`. Dazu `power_actual_w`, sofern
`power_actual_entity` konfiguriert ist und der Sensor einen gültigen Wert liefert.

Speicher (`type: "battery"`): `id`, `entity_prefix` (D-057), `label`, `priority` (Laden), `entlade_prioritat`, `eligible`,
`source`, `ep_proposal_status`, `sensoren_gueltig`, `battery_residual_sensor_valid`, `soc_prozent`, `capacity_kwh`, `betriebsart`,
`betriebsart_effektiv`, `lade_ist_w`, `entlade_ist_w`, `lade_anforderung_w`,
`entlade_anforderung_w`, `new_lade_w`, `new_entlade_w`, `netto_w`, `max_ladeleistung_w`,
`max_entladeleistung_w`, `lade_limit_w`, `entlade_limit_w`, `hausdefizit_anteil_w` (seit D-060
nur der Hausanteil), `verbraucher_anteil_w` (Überbrückung, D-060), `schutz_w`,
`geschuetzte_mindestleistung_w`, `laden_erlaubt`, `entladen_erlaubt`,
`uberschussverbraucher_versorgen`,
`soc_min_prozent`, `soc_max_prozent`, `soc_max_hysteresis_percent`, `direction_switch_delay_s`,
`lade_limit_gueltig`, `entlade_limit_gueltig`, `umschaltsperre_rest_s`, `lade_blockiert_grund`,
`entlade_blockiert_grund`, `blockiert_grund`, `ladestufen` (Liste `{n, aktiv, soc_prozent, max_w,
greift}`), `ladestufe_aktiv`, `ladestufe_max_w`, `ladestufen_abbruch` (`{stufe, entity, state}` oder
`null`), `geraet_laden_freigegeben`, `geraet_entladen_freigegeben`, `geraet_sperrgruende`
(Freigaben aus `sensor.battery_provider_schnittstelle`, D-069; ohne Provider `true`/`true`/`[]`). Dazu `energie_kwh`, sofern `capacity_kwh > 0`
konfiguriert ist. `soc_reserve_prozent` ist **entfallen**.

Fallstricke, die schon Fehler verursacht haben:

- **`schutz_w` ist nicht die geschützte Mindestleistung.** `schutz_w` ist der effektive Schutz
  (`Sockel + reserve_w + globaler Puffer`, geklemmt). Der rohe Nutzerwert steht in
  `geschuetzte_mindestleistung_w` bzw. `_a`. Vergleiche gehören gegen den Rohwert.
- **`source`** sagt, woher die wirksamen Werte stammen: `aus`, `user` oder `ep`.
- **`max_ladeleistung_w` ist nicht `lade_limit_w`.** Beide Schlüssel bleiben aus
  Kompatibilitätsgründen erhalten: `max_ladeleistung_w` und `max_entladeleistung_w` spiegeln die
  beiden statischen `available_*_w`-Werte, `lade_limit_w` und `entlade_limit_w` denselben Wert
  **nach** Freigaben und SoC-Grenzen. `lade_limit_gueltig` und `entlade_limit_gueltig` bleiben
  kompatibel erhalten und sind für eine validierte Konfiguration immer `true`.
- **`lade_limit_w` enthält die Ladestufe, `max_ladeleistung_w` nicht.** Greift eine Ladestufe,
  steht ihre Nummer in `ladestufe_aktiv`. `ladestufen` endet an der ersten Lücke: eine Stufe, die
  dort nicht auftaucht, wirkt nicht — der Grund steht in `ladestufen_abbruch`.
- **`netto_w` ist signiert:** positiv = laden, negativ = entladen. Genauso der geschriebene
  Sollwert `anforderung_leistung_w`.
- **Die Hausleistungsbilanz ersetzt den Überschuss-Sensor nicht.** `battery_residual_w` ist nur
  die Entladegröße der AC-Speicher. `pool_w` und `current_deficit_w` bleiben am
  `residual_power_entity`; eine ungültige Bilanz sperrt daher nur die Speicher.
- **Gerätesperre ist kein Konfigurationsfehler.** `geraet_entladen_gesperrt` und
  `geraet_laden_gesperrt` in den Sperrgrund-Feldern heißen: der Speicher selbst meldet die Sperre
  über den Schnittstellen-Sensor (D-068). `geraet_*_freigegeben` ist ohne Schnittstelle immer
  `true`.
- **Drei Sperrgrund-Felder statt einem.** `lade_blockiert_grund` und `entlade_blockiert_grund`
  beantworten je Pfad „warum passiert gerade nichts", `blockiert_grund` trägt nur die Gründe der
  Richtungsauflösung (`umschaltsperre`, `totzone`). Ein Speicher in `nur_entladen` hat einen
  gesperrten Ladepfad und trotzdem keinen Fehler.
- **`off_delay_remaining_s` ist `null`**, wenn keine Abschaltverzögerung läuft — `0` bedeutet
  „läuft ab", nicht „nicht vorhanden". Dasselbe gilt für **`on_delay_remaining_s`**: `null`, solange
  die Einschaltbedingung nicht erfüllt ist oder keine Einschaltverzögerung konfiguriert ist; `0`
  bei Freigabe AUS heißt „schaltet ein, sobald die Freigabe kommt".
- **Drei verschiedene „inaktiv".** `eligible: false` ist die Freigabeentscheidung dieses Zyklus
  (Schalter, Modus, Lockout). `runtime_active: false` heißt „technisch nicht regelbar" — ein
  Schreibziel fehlt oder das Schreiben schlug fehl; das Gerät steht weiterhin in `devices`. Ein
  Eintrag, der wegen fehlender Pflichtfelder gar nicht erst registriert wurde, steht in
  `inactive_devices` und taucht in `devices` überhaupt nicht auf.
- **Und ein „aktiv" quer dazu.** `force_active: true` bei `eligible: false` ist der Normalfall
  eines Zwangsgeräts mit gesperrter Freigabe: es läuft, aber nicht aus dem Pool. Wer „regelt
  gerade mit" wissen will, prüft `runtime_active and (eligible or force_active)`.
- Restzeiten sind zum Zyklus-Zeitpunkt gültig. Die Oberfläche zählt zwischen den Zyklen selbst
  herunter, statt eingefrorene Werte zu zeigen.

Zeitangaben für Menschen liefert das Add-on zusätzlich als `last_cycle_at` im Format
`TT.MM.JJJJ hh:mm:ss` (Berliner Zeit, eiserne Regel 9). Das unverändert gebliebene
Maschinenformat steht in `last_cycle_at_iso` und `status.timestamp`.

### Notabschaltung (`emergency`, D-059)

Neben `status` liefert `/api/status` das Objekt `emergency`. Es liegt nicht in `status`, weil bei
aktiver Notabschaltung kein Regelzyklus läuft und `status` der letzte Stand davor bleibt.

| Feld | Typ | Bedeutung |
|---|---|---|
| `configured` | bool | Eine gültige Bedingung ist konfiguriert und wird überwacht |
| `config_error` | string | Leer, sonst der Grund, warum die Überwachung aus ist oder Zielzeilen übersprungen werden |
| `condition_entity`, `condition_operator`, `condition_operator_label`, `condition_value` | string | Die wirksame Bedingung; `condition_operator_label` ist die Anzeigeform (`≥` statt `>=`) |
| `active` | bool | Der Merker ist gesetzt — das HEMS regelt nicht |
| `since` | string | Auslösezeit als `TT.MM.JJJJ hh:mm:ss` (Berliner Zeit); `since_iso` im Maschinenformat |
| `trigger` | object \| null | `entity`, `operator`, `operator_label`, `value`, `measured` zum Auslösezeitpunkt |
| `condition` | object \| null | Letzte Prüfung: `state` (`met`, `not_met`, `invalid`), `current` (roher State), `reason` |
| `can_acknowledge` | bool | Quittieren ist laut letzter Prüfung erlaubt |
| `ack_block_reason` | string | Warum nicht quittiert werden kann; leer = erlaubt |
| `pending_ops` | Liste | Fehlgeschlagene Befehle der Abschaltfolge, z. B. `select.select_option select.e3dc_modus` |
| `file_error` | string | Leer, sonst ein Problem mit der Merkerdatei |
| `sensor_entity` | string | `sensor.ems_notabschaltung_aktiv` |

### Merkerdatei `/data/notabschaltung.json` (D-059)

Eigene Persistenz des Add-ons, neben den internen Ersatzwerten unten. Atomar geschrieben
(temporäre Datei, dann Umbenennen):

```json
{"active": true, "since": "2026-10-01T14:30:05+02:00",
 "trigger": {"entity": "binary_sensor.netz", "operator": "==", "value": "off", "measured": "off"}}
```

Fehlt die Datei, ist die Notabschaltung nicht aktiv. Ist sie unlesbar oder fehlt `active` als
Wahrheitswert, gilt sie als **aktiv**.

### Interne Ersatzwerte `/data/interne_werte.json` (D-061)

Im Steuerung-Tab eingegebene Werte für Helfer, die fehlen, ausgefallen oder ungültig sind.
Schlüssel ist die `entity_id`, Werte sind Zahl, Wahrheitswert oder Auswahl-Text:

```json
{"values": {"input_number.ems_luft_leistung_w": 2200.0, "input_select.ems_luft_modus": "manuell"}}
```

Fehlt die Datei, gibt es keine internen Werte. Ist sie unlesbar, wirken keine internen Werte, der
Grund steht als `file_error` in `GET /api/internal_values`, und Schreiben ist gesperrt, bis die
Datei repariert oder gelöscht ist. Einträge für Freigaben und Zwang werden beim Laden verworfen.
Einträge eines nicht mehr konfigurierten Geräts wirken nicht und erscheinen im Tab „Steuerung
Info“ als verwaist.

### Speicher-Sperre `/data/speicher_sperre.json` (D-066)

Sperre am Ladedeckel je Speicher (`class: battery`): `true` ab Erreichen von `soc_max`, `false`
ab `soc_max − soc_max_hysteresis_percent`. Schlüssel ist die Geräte-ID (`name`):

```json
{"latches": {"e3dc_speicher": true}}
```

Gelesen beim Start und vor dem ersten Zyklus übernommen, auch nach dem Quittieren der
Notabschaltung. Geschrieben nur, wenn sich eine Sperre ändert. Fehlt die Datei oder ist sie
unlesbar, startet das HEMS ohne Sperre (Verhalten vor D-066), eine unlesbare Datei wird beim
nächsten Wechsel überschrieben. Ein Schreibfehler wird geloggt und hält die Regelung nicht an.
Einträge umbenannter oder gelöschter Speicher wirken nicht und fallen beim nächsten Schreiben weg.

## Vertrag zum Energy Pilot

Der gemeinsame [HEMS–Energy-Pilot-Vertrag](../contract/contract_hems_energy_pilot/contract_hems_energy_pilot.md)
beschreibt den aktuellen Austausch und seine Kompatibilitätsgrenzen. EP liest Geräte-Schema und
Regelstatus direkt über die HEMS-HTTP-API. Die Vorschläge laufen dagegen über HA-Entitäten:

| Entität | Richtung | Inhalt |
|---|---|---|
| `sensor.ep_plan_status` | EP → HEMS | Gesamtstatus des Plans, Attribute `label`, `valid_until`, `in_window`, `abweichungen` |
| `sensor.ep_hems_verbindung` | EP → HEMS | `online`/`offline`, Attribute `last_cycle_at`, `cycle_count`, `global_mode`, `error` |
| `sensor.energy_pilot_schnittstelle` | EP → HEMS | Vorschläge aller Geräte (D-070): State = Präfixe; Attribute `plan_id`, `valid_from`, `valid_until`, `schnittstelle_version`, je Gerät `<prefix>_label` und `<prefix>_<feld>` |
| `sensor.ep_<obj>_vorschlag` | EP → Anzeige | Zusatz-Vorschläge für frei konfigurierte Nutzer-Entitäten; vom HEMS nicht gelesen |
| `sensor.wallbox_provider_schnittstelle` | Wallbox-Provider → HEMS | Freigabe und Sperrgrund je Wallbox (`<prefix>_freigabe`, `<prefix>_sperrgrund`, D-070) |

Übernommen werden **Priorität**, **Freigabe** und die **geschützte Mindestleistung** (nur
Watt-Geräte), abhängig vom Regelmodus: `auto` → alle Geräte folgen dem Vorschlag; `manuell`,
`nur_heizen`, `nur_laden` → normale Regeln, je Gerät über `input_select.ems_<prefix>_modus`
verfeinerbar. Die technische Freigabe bleibt in jedem Modus hartes Gate, harte Grenzen (min/max,
Lockout) gelten weiter. Fehlt oder stört ein Vorschlag, greift der Nutzerwert — ein KI-Ausfall
blockiert die Anlage nie.

**Verwaiste Vorschläge.** HEMS spiegelt nur und löscht keine HA-Entitäten. Tauscht man im EP einen
Quellsensor, entsteht eine neue `entity_id`, während die alte mit eingefrorenem Wert stehen bleibt.
Die Oberfläche filtert deshalb zweifach: abgelaufene Vorschläge (`valid_until` in der
Vergangenheit) werden ausgeblendet, und bei doppeltem Feld je Gerät bleibt nur der frischere
(späteres `valid_until`).

## Veröffentlichte Kartendaten

Für die **Skytech Power Flow Card** schreibt das Add-on zwei eigene Anzeige-Entitäten über
`POST /api/states` (D-046). Sie sind ein Datenvertrag zu einem zweiten Repository; autoritativ
für jedes Feld ist
[`contract/contract_powerflow_card_hems/kontrakt.md`](../contract/contract_powerflow_card_hems/kontrakt.md).

| Entität | State | Inhalt | Schreibtakt |
|---|---|---|---|
| `sensor.skytech_hems_flow_config` | Revisions-Kurzhash, 12 Hex-Zeichen | Layout, Anlagenwerte, Geräteliste — ausschließlich **Verweise** auf HA-Entitäten, keine Messwerte | nur bei geänderter Revision oder fehlender Entität |
| `sensor.skytech_hems_flow_status` | `pool_w`, gerundet | Kennzahlen des letzten Zyklus, Rückfallwert je Gerät | jeder Zyklus |

Drei Zusagen dieses Vertrags:

1. **Verweise, keine Messwerte.** Die Karte löst die Entity-IDs selbst gegen `hass.states` auf.
   Dadurch aktualisiert sie im Takt von Home Assistant statt im Regelintervall und bleibt lesbar,
   wenn das Add-on gerade steht.
2. **Entity-IDs stehen ausgeschrieben.** Die Karte setzt keinen Namen aus einem Präfix zusammen.
   Quelle ist dieselbe wie beim Steuerung-Tab: `_build_device_controls_schema()`.
3. **`schema_version` ist additiv.** Neue optionale Felder erhöhen sie nicht; erhöht wird nur,
   wenn ein Feld entfällt, umbenannt wird oder seine Bedeutung ändert (D-047). So ergänzt:
   `hems.interval_s` — der Vertrag verlangte von der Karte die Regel „Statusdaten älter als
   5 × Regelintervall", lieferte das Regelintervall aber nicht mit — und
   `standard.pv_detail_entities`, die Erzeugungszeilen, die **nicht** summiert werden.

Zwei Abbildungen weichen bewusst von den internen Namen ab, weil der Vertrag eine andere Frage
beantwortet als der Status:

| Vertragsfeld | Quelle im Status | Warum |
|---|---|---|
| `devices[id].runtime_active` | `eligible and runtime_active` | Der Vertrag fragt „regelt gerade mit". Intern meldet `runtime_active` nur die Schreibziel-Gesundheit, die Freigabeentscheidung steht in `eligible` |
| `devices[id].inactive_reasons` | Tokens aus `mark_inactive()`, sonst aus `entity_diagnostics` und `source` | Der Vertrag verlangt deutschen Klartext; intern sind es bewusst stabile Tokens. Ein unbekannter Token wird unverändert durchgereicht statt verschluckt |

Beide Entitäten gehören in die `recorder`-Ausschlussliste, solange keine Historie gewünscht ist —
die Statusentität ändert sich jeden Zyklus. Per `POST /api/states` erzeugte Entitäten überleben
keinen HA-Neustart; der Publisher erkennt das am fehlenden Eintrag im Zustandsabbild und schreibt
die Konfiguration spätestens nach einem Regelintervall neu.

## Veröffentlichte Speicher-Sensoren

Je AC-Speicher (`class: battery`) schreibt das Add-on nach jedem Zyklus einen Anzeige-Sensor über
`POST /api/states` (D-057). Er ist immer aktiv und unabhängig von `flow_publish`.

| Entität | State | Attribute | Schreibtakt |
|---|---|---|---|
| `sensor.ems_<prefix>_lade_limit_w` | Statusfeld `lade_limit_w`, gerundet, in W | `ladestufe_aktiv`, `ladestufe_max_w`, `wr_max_ladeleistung_w`, `blockiert_grund`, `soc_prozent` | jeder Zyklus |

Quelle ist ausschließlich der Status des Zyklus; der Sensor rechnet nichts selbst. Dafür trägt
der Speicherstatus seit D-057 zusätzlich `entity_prefix`. Details:
[device_classes/battery.md](device_classes/battery.md#ladelimit-sensor-d-057).

Bei aktiver Notabschaltung (D-059) steht der State auf `0` und `blockiert_grund` auf
„Notabschaltung aktiv“; die übrigen Attribute bleiben der letzte Stand davor.

## Veröffentlichter Notabschaltungs-Sensor

| Entität | State | Attribute | Schreibtakt |
|---|---|---|---|
| `sensor.ems_notabschaltung_aktiv` | `on` / `off` | `seit`, `ausloeser_entity`, `operator`, `sollwert`, `gemessener_wert`, `offene_befehle` | jeder Zyklus und bei jeder Zustandsänderung |

Reine Anzeige, Quelle der Wahrheit ist die Merkerdatei. HA-Automationen können darauf reagieren —
insbesondere sollten Automationen, die HEMS-Helfer an echte Geräte weiterreichen, ihn als
Bedingung prüfen.

## Veröffentlichte Sensoren des dynamischen Strompreises (D-065)

Nur bei `tariff_enabled`. Geschrieben vom Preis- und Prognosemodul im eigenen Takt (60 s), aber nur
bei geändertem Inhalt oder wenn die Entität nach einem HA-Neustart fehlt. Reine Anzeige.

| Entität | State | Attribute |
|---|---|---|
| `sensor.ems_dyn_preis` | aktueller Endpreis in €/kWh, `unavailable` bei ungültiger Kurve | `gueltig`, `grund`, `quelle`, `raster_min`, `horizont_bis` (ISO), `morgen_vorhanden`, `guenstigster_slot` und `teuerster_slot` (je `von`, `bis` ISO, `preis`) |
| `sensor.ems_dyn_pv_prognose` | PV-Prognose Rest heute in kWh, sonst `unavailable` | `gueltig`, `grund`, `heute_kwh`, `morgen_kwh`, `kurve_gueltig`, `kurve_bis` (ISO), `kurve_grund` (Grund einer ungültigen Kurve, sonst leer) |
| `sensor.ems_dyn_verbrauch_prognose` (P5) | Verbrauchsprognose Rest heute in kWh, gerechnet ab der Erstellung der Prognose (ändert sich nur stündlich mit einer neuen Prognose und zum Tageswechsel), sonst `unavailable` | `gueltig`, `grund`, `methode`, `historie_tage`, `morgen_kwh`, `morgen_p10_kwh`, `morgen_p90_kwh` (ganzer morgiger Tag; leer, solange er nicht ganz im Horizont liegt) |
| `sensor.ems_dyn_speicher_reichweite` (P5) | Reichweite in Stunden (`h`, `state_class: measurement`), auf die Viertelstunde gerundet; ein neuer Wert erst, wenn die Rechnung um eine ganze Viertelstunde abweicht. Leerer Speicher: `0`. Reicht er über den Horizont: Stunden bis zum Horizontende (Mindestwert). Sonst `unavailable` | `gueltig`, `grund`, `nutzbar_kwh`, `vorsichtig_h`, `zuversichtlich_h` (gleich gedämpft), `ueber_horizont` |
| `sensor.ems_dyn_preisfenster` (P5) | mittlerer Preis des günstigsten Ladeblocks vor dem Leerlaufen in €/kWh; reicht der Speicher nicht bis zu einem Block (leer), bis zum nächsten PV-Überschuss bzw. Horizontende; ohne Ladeleistung (0 W oder wirksame Ladesperre), wenn kein ladbarer Speicher etwas aufnehmen kann, oder ohne passenden Block `unavailable` | `gueltig`, `grund` („Keine Ladeleistung verfügbar“, „Kein ladbarer Speicher kann Energie aufnehmen“), `von`, `bis`, `gesamt_preis`, `gesamt_von`, `gesamt_bis` (ISO), `frist` (`reichweite`, `pv_ueberschuss`, `horizont`), `horizont_reicht` |
| `sensor.ems_dyn_netzladen` (P5) | `zulaessig` / `gesperrt` | `grund`, `freigabe`, `manuell`, `pv_zu_wenig`, `je_speicher` (Name → zulässig) |

Gelesen, nie geschrieben (P5, vom Nutzer anzulegen): `input_boolean.ems_netzladen_freigabe`,
`input_boolean.ems_netzladen_manuell`, je Speicher `input_boolean.ems_<prefix>_netzladen_erlaubt`.
Fehlt ein Helfer, gilt er als aus.

Die Kurven selbst stehen nicht in den Attributen; sie gehören nach Skytech Data Insight
([Vertrag](../contract/contract_hems_data_insight/contract_hems_data_insight.md), ab Phase P4).

## Migrationen

Es gibt kein Schema, das migriert werden müsste. Ändert sich der Statusvertrag, müssen im
**selben** Arbeitspaket geändert werden:

1. `to_status_dict()` bzw. der Statusaufbau in `controller.py`
2. die Typen in `web/src/types.ts` und die auswertenden Seiten
3. diese Datei und [api-referenz.md](api-referenz.md)
4. die betroffenen Tests

Feldnamen werden **erweitert, nicht umbenannt** (D-034): Ein Rename bräche jede bestehende Anlage
und den Energy Pilot.

## Wallbox-Ladeziele und EVMS (D-071)

Ladeziele sind seit 06.12.2026 Geräte der Klasse `wallbox` (D-073); die Helfer der Klasse
stehen in [device_classes/wallbox.md](device_classes/wallbox.md). Die Zusatzfelder in
`ladeziele` (Profil, Plan, Grund, Quelle) definiert ebenfalls das Watt-Protokoll.
Istleistung, Freigabe, Grenzen, Prozess-/Zuordnungskennung und Zähler kommen als ein
Schnappschuss aus der gewählten Gegenstelle. Nach der Ausgabe bestätigt HEMS unter
`ladeziele` seiner Schnittstellen-Entität Budget, Anbindung und Zuordnung.
Das [Watt-Protokoll](../contract/contract_hems_evms/charging_protocol.md) definiert die Felder.
Fahrzeuge und Ladevorgänge werden im HEMS nicht dauerhaft gespeichert.
