# Regelbares Gerät (`class: controllable`)

Ein regelbares Gerät nimmt eine stufenlos vorgebbare Leistung auf, zum Beispiel ein Heizstab. Das
HEMS liest die tatsächliche Leistung und schreibt einen Leistungssollwert in Watt. Wallboxen laufen
über die [Klasse `wallbox`](wallbox.md).

**Ampere-Modus entfallen (D-074, 07.12.2026):** `output_unit: ampere`, Phasenwahl und
Spannungssensoren gibt es nicht mehr. Ein solches Gerät wird beim Start mit dem Feldfehler
`output_unit` als ungültig gemeldet und nicht geregelt; der Betreiber löscht es und legt es in Watt
bzw. als Wallbox neu an. Es gibt keine automatische Umstellung.

Zusätzlich zu den hier beschriebenen Feldern und Entitäten gelten die
[gemeinsamen Gerätefelder und HA-Helfer](global.md#gemeinsame-felder-in-devices).

## Felder in der Add-on-Konfiguration

| Feld | Pflicht | Default | Funktion beziehungsweise zugehörige Entität |
|---|---:|---|---|
| `actual_power_entity` | ja | – | Vollständige Entity-ID des nur gelesenen Ist-Leistungssensors in Watt |
| `energy_entity` | nein | leer | Energiezähler in kWh oder Wh für die Grundlast (Bereich „Energie“, D-075) |
| `energy_in_house` | nein | `true` | Steckt das Gerät im Gesamtzähler des Hausverbrauchs? |
| `technical_minimum` | ja | Formular `0` | Fallback für `min_technisch_<u>`; endlich und `>= 0` |
| `technical_maximum` | ja | Formular `0` | Fallback für `max_technisch_<u>`; endlich, `> 0` und `>= technical_minimum` |
| `increase_delay_s` | ja | Formular `60` | Fallback für `hoch_regelzeit_s`; endlich und `>= 0` |
| `decrease_delay_s` | ja | Formular `60` | Fallback für `runter_regelzeit_s`; endlich und `>= 0` |
| `maximum_step_change` | ja | Formular `1000` | Fallback für `max_anderung_pro_schritt_<u>`; endlich und `> 0` |
| `minimum_step_change` | ja | Formular `0` | Fallback für `min_anderung_pro_schritt_<u>`; endlich, `>= 0`, nicht größer als das Maximum |

`<u>` ist immer `w`; alle Fallbackwerte sind Watt bzw. Sekunden.

Fehlt `actual_power_entity` oder eines der sechs Fallbackfelder, wird der Geräteeintrag beim Start
nicht instanziiert und erscheint mit seinem konkreten Feldfehler unter `inactive_devices` im
Status. Der Formular-Startwert `0` für `technical_maximum` ist absichtlich ungültig: die reale
Obergrenze muss eingetragen werden, bevor ein neu angelegtes Gerät gespeichert werden kann.

Liefert der konfigurierte Ist-Sensor später keinen numerischen Wert, verwendet der Zyklus `0 W`;
anders als beim globalen Überschuss-Sensor entsteht dadurch kein Hard-Lockout.

## Über Namenskonvention gelesene HA-Helfer

Alle Helfer sind optional. Ein **gültiger** HA-State hat immer Vorrang; fehlt er, ist er
`unknown`/`unavailable` oder unbrauchbar, greift zuerst ein im Steuerung-Tab eingegebener
HEMS-interner Wert (D-061), sonst der in der Tabelle genannte Ersatzwert. `force` und
`force_leistung_w` sind davon ausgenommen. Die Ursache steht je Entität in `entity_diagnostics`, siehe
[Doppelte Auflösung](global.md#doppelte-auflösung-von-ha-entitäten).

| Entität | Einheit | Ersatzwert bei fehlendem/ungültigem State | Funktion |
|---|---|---|---|
| `input_number.ems_<prefix>_min_technisch_<u>` | W | Add-on-Feld `technical_minimum` | Untere technische Grenze; Werte darunter rasten auf `0` oder auf das Minimum |
| `input_number.ems_<prefix>_max_technisch_<u>` | W | Add-on-Feld `technical_maximum` | Obere technische Grenze; mit `0` kann das Gerät keine Leistung erhalten |
| `input_number.ems_<prefix>_hoch_regelzeit_s` | s | Add-on-Feld `increase_delay_s` | Mindestabstand beim Erhöhen des Sollwerts |
| `input_number.ems_<prefix>_runter_regelzeit_s` | s | Add-on-Feld `decrease_delay_s` | Mindestabstand beim Absenken; gilt auch bei Netzbezug (D-055) |
| `input_number.ems_<prefix>_max_anderung_pro_schritt_<u>` | W | Add-on-Feld `maximum_step_change` | Maximale Sollwertänderung je Regelzyklus |
| `input_number.ems_<prefix>_min_anderung_pro_schritt_<u>` | W | Add-on-Feld `minimum_step_change` | Totband; kleinere Änderungen werden nicht geschrieben. Das Abschalten auf `0` geht immer durch; ein Start aus `0` erst ab dem Totband oder ab einem kleineren `min_technisch` |
| `input_number.ems_<prefix>_geschutzte_mindestleistung_<u>` | W | intern `0` | Reservierter Sockel gegenüber Binärverbrauchern; mit `protected_minimum_scope: binary_and_controllable` zusätzlich vor der Zusatzleistung höher priorisierter regelbarer Verbraucher |
| `input_number.ems_<prefix>_reserve_w` | W | intern `0` | Gerätespezifischer Zusatzpuffer |
| `input_number.ems_<prefix>_force_leistung_w` | W | intern `0` → Zwang unwirksam | Zwangsleistung (D-053), nur mit `ems_<prefix>_force: on` gelesen; geklemmt auf `[min_technisch, max_technisch]` |

Ein negativer Wert ist in allen Feldern oben ungültig und löst den Ersatzwert aus. Ein gültiger
Wert `0` ist dagegen ein Wert und wird nie ersetzt.

**Zwang** (`ems_<prefix>_force: on`): der Sollwert wird sofort geschrieben — ohne
`hoch_regelzeit_s`, ohne `max_anderung_pro_schritt` und ohne Totband — und bei Defizit nicht
abgeregelt. Fehlt `force_leistung_w`, ist der Wert ungültig oder `0`, bleibt das Gerät in der
Normalregelung und der Status nennt `force_blocked_reason: "keine_leistung"`; die Ursache steht in
`entity_diagnostics`. Endet der
Zwang, springt der Sollwert im selben Zyklus ohne Rampe und Totband auf die Pool-Zuteilung — ohne
Überschuss also sofort auf `0`. Ab dem Folgezyklus gilt die Rampe wieder. Einzelheiten:
[global.md](global.md#gemeinsame-ha-helfer).

Ob die geschützte Mindestleistung ausschließlich gegenüber Binärverbrauchern oder zusätzlich
innerhalb der regelbaren Prioritätskaskade wirkt, legt die globale Add-on-Option
[`protected_minimum_scope`](global.md#geltungsbereich-der-geschützten-mindestleistung) fest.
In der Kaskade zählt genau dieser Helferwert, an `max_technisch_<u>` geklemmt — `reserve_w` und
der globale Puffer erhöhen nur `schutz_w` und damit die Reservierung gegenüber Binärgeräten.
Auch im erweiterten Modus bleibt der Wert ein Schutz, keine zweite technische Untergrenze: Der
Start richtet sich weiterhin nach `min_technisch_<u>`.

Die vier [gemeinsamen HA-Helfer](global.md#gemeinsame-ha-helfer) werden ebenfalls gelesen.

## Externe, nur gelesene Entitäten

| Add-on-Feld | Pflicht | Erwarteter Wert | Funktion |
|---|---:|---|---|
| `actual_power_entity` | ja | Leistung in W, negativ wird auf `0` geklemmt | Tatsächliche Leistungsaufnahme und Pool-Rückrechnung |

## Gelesene und geschriebene HA-Helfer

| Entität | Wann erforderlich | Richtung | Funktion |
|---|---|---|---|
| `input_number.ems_<prefix>_anforderung_leistung_w` | immer | lesen und schreiben | Aktueller und neuer Sollwert in Watt; `last_changed` steuert das Rampen-Timing |

Dieses Schreibziel hat **keinen** Fallback — ein Sollwert lässt sich nicht erfinden. Fehlt einer,
ist er `unavailable` oder hat er die falsche Domain, wird das Gerät als
[zur Laufzeit inaktiv](global.md#schreibziele-und-inaktive-geräte) gekennzeichnet.

Das HEMS schreibt den Leistungssollwert nur bei einer wirksamen Änderung. Dadurch bleibt
`last_changed` als Zeitbasis der Rampe nutzbar. Eine HA-Automation oder Geräteintegration muss den
Helferwert auf das reale Gerät übertragen.

## Energy-Pilot-Vorschläge

Zusätzlich zu `<prefix>_freigabe` und `<prefix>_prio` liest ein Watt-Gerät aus
`sensor.energy_pilot_schnittstelle`:

```text
<prefix>_geschutzte_mindestleistung_w
```

Für alle Vorschläge gelten die
Gültigkeitsprüfung und der [Fallback auf die HA-Helfer](global.md#energy-pilot-vertrag).

## Pflicht für eine funktionsfähige Instanz

- Add-on-Felder `name`, `class: controllable`, `actual_power_entity` und die sechs Fallbackfelder
- alle [gemeinsamen HA-Helfer](global.md#gemeinsame-ha-helfer)
- der Helfer `anforderung_leistung_w`
- eine Automation oder Integration, die den Anforderungshelfer auf das reale Gerät überträgt

Die klassenspezifischen Eingangshelfer sind dagegen optional: ohne sie regelt das Gerät mit den
Add-on-Werten weiter, statt still auf `0` zu fallen. Auch `force` und `force_leistung_w` sind
optional — ohne sie gibt es keinen Zwang, und im Steuerung-Tab ist „Helfer nicht gefunden" dann
kein Fehler.

## Beispiel

```yaml
devices:
  - name: heizstab
    label: "Heizstab"
    class: controllable
    allowed_modes: "manuell,nur_heizen"
    actual_power_entity: sensor.elwa_modbus_istleistung
    technical_minimum: 500
    technical_maximum: 3000
    increase_delay_s: 60
    decrease_delay_s: 60
    maximum_step_change: 1000
    minimum_step_change: 50
```

Die Freigabe des Wallbox-Providers (früher D-070) liest seit D-074 nur noch die
[Klasse `wallbox`](wallbox.md) über das Watt-Ladeprotokoll.
