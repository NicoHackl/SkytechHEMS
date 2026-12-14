# Umsetzungsplan: Geräteklasse Wallbox (V1)

**Stand: 06.12.2026. Status: 1a bis 1d implementiert und softwaregetestet (D-073); DB-Integrationstest für 1d offen.**
Referenz der umgesetzten Klasse: [docs/device_classes/wallbox.md](../../docs/device_classes/wallbox.md).

## Zweck und Arbeitsauftrag

Dieser Plan beschreibt die Umsetzung der Geräteklasse `wallbox` im HEMS als ausführbaren
Arbeitsauftrag. Er bündelt die mit dem Betreiber abgestimmten Entscheidungen aus dem
EVMS-Planungsrepository und den Paarverträgen. Bei Widerspruch gilt der jeweilige Vertrag;
dieser Plan ist dann im selben Arbeitspaket zu korrigieren.

Vor der ersten Änderung vollständig lesen:

- `AGENTS.md`, `docs/architektur.md`, `docs/entwicklerrichtlinien.md`, `docs/konfiguration.md`,
  `docs/datenmodell.md`, `docs/test-strategie.md`, `docs/bekannte-luecken.md`
- `docs/device_classes/controllable.md`, `charging.md`, `global.md`, `battery.md`
- `contract/contract_hems_evms/contract_hems_evms.md` (ab 0.11) und `charging_protocol.md`
- `contract/contract_hems_data_insight/contract_hems_data_insight.md` (ab 0.4)
- `contract/contract_powerflow_card_hems/kontrakt.md`
- vor Schritt 1c zusätzlich `docs/frontend.md` und `docs/design-system.md`

Arbeitsbranch `claude/main`. Jeder Schritt ist ein eigenes Arbeitspaket mit Tests, Linting,
Changelog und Doku und wird einzeln committet und gepusht.

## Ausgangslage im Code

- `app/ems/charging.py`: `ChargingDevice(ControllableDevice)` mit Watt-Ladeprotokoll 1
  (Rückmeldung, Frische, Zuordnung, Freigabe, dynamische Grenzen). Aktiviert über
  `class: controllable` plus `charging_backend` (`evms`, `wallbox_provider`, `automation`).
- `app/ems/controller.py`: `_build_devices` wählt `ChargingDevice` bei gesetztem
  `charging_backend`; `charging_interface_values` liefert `ladeziele` für
  `sensor.hems_schnittstelle`. Zuteilung in Schritt 9 nach `priority`, stabile Sortierung:
  bei gleicher Priorität entscheidet die Reihenfolge der Geräteliste.
- `ControllableDevice.calculate_ramp`: Hoch-/Runterregelzeit und Schrittweite; Zwang und
  Zwang-Ende springen ohne Rampe.
- Mindestlaufzeit und Mindestauszeit gibt es bisher nur bei `BinaryDevice`.
- D-060: Überbrückung durch Speicher mit `ems_<prefix>_aus_speicher_decken` am Verbraucher
  und `ems_<prefix>_uberschussverbraucher_versorgen` am Speicher.
- Bestandsgerät `wallbox_1` (Ampere, ohne `charging_backend`) bleibt unverändert `controllable`.

## Verbindliche Entscheidungen

### Klasse und Konfiguration

1. Neue Geräteklasse `class: wallbox`, im Code `WallboxDevice(ChargingDevice)`.
   `charging_backend` ist Pflicht, `output_unit` ist immer `watt`, keine Phasenwahl im HEMS.
2. Einträge `class: controllable` mit gesetztem `charging_backend` werden beim Laden der
   Konfiguration als `wallbox` gelesen und beim nächsten Speichern so geschrieben. Ohne
   `charging_backend` bleibt `controllable` unverändert. Kein automatischer Umbau von
   Ampere-Geräten.
3. Add-on-Felder: `charging_backend`, `charging_feedback_timeout_s`, die sechs Grenz- und
   Rampenfelder in Watt bzw. Sekunden, neu `min_runtime_s` und `min_offtime_s`
   (Ersatzwerte der neuen Helfer, wie bei `binary`). `actual_power_entity` entfällt.
4. Die Wallbox-Klasse hat **keinen Zwang** (`force`, `force_leistung_w`). „Schnell“ ersetzt ihn.

### Helfer des Ladepunkts

Ersatzwerte nach D-061 (Helfer → im HEMS eingegebener Wert → Add-on-Feld → interner Wert).
Freigaben werden nie ersetzt.

| Helfer | Werte | Ersatz | Wirkung |
|---|---|---|---|
| `input_select.ems_<prefix>_profil` | `Ladepunkt`, `Fahrzeug` | `Ladepunkt` | Quelle von Ladeplan und Priorität; `Fahrzeug` nur mit `charging_backend: evms` wirksam |
| `input_select.ems_<prefix>_zugang` | `Nur bekannte Fahrzeuge`, `Frei` | `Nur bekannte Fahrzeuge` | Wird veröffentlicht, EVMS entscheidet die Zulassung |
| `input_select.ems_<prefix>_ladeplan` | `Überschuss`, `Schnell` | `Überschuss` | Ladeplan des Ladepunktprofils |
| `input_number.ems_<prefix>_prioritat` | Zahl | wie heute | Priorität des Ladepunktprofils |
| `input_number.ems_<prefix>_min_technisch_w`, `_max_technisch_w` | W | `technical_minimum`, `technical_maximum` | Technische Grenzen, gelten immer |
| `input_number.ems_<prefix>_mindestlaufzeit_s`, `_mindestauszeit_s` | s | `min_runtime_s`, `min_offtime_s` | Zeitschutz am Ladepunkt |
| Rampenhelfer wie `controllable` | | Add-on-Felder | nur im Plan „Überschuss“ |
| `input_boolean.ems_<prefix>_freigabe` | on/off | nie ersetzt | Ladepunktfreigabe |
| `input_boolean.ems_<prefix>_technische_freigabe` | on/off | nie ersetzt | Hartes technisches Gate wie bei allen Geräten, gilt auch im EP-Modus und bei „Schnell“ |
| `input_select.ems_<prefix>_modus` | `auto`, `manuell`, `aus` | wie heute | Gerätemodus wie bei allen Geräten; `aus` ergibt auch bei „Schnell“ 0 W |
| `input_number.ems_<prefix>_reserve_w` | W | intern `0` | Gerätespezifischer Zusatzpuffer im Plan „Überschuss“ |
| `input_number.ems_<prefix>_geschutzte_mindestleistung_w` | W | intern `0` | Schutzsockel gegenüber Binärverbrauchern im Plan „Überschuss“ |
| `input_boolean.ems_<prefix>_aus_speicher_decken` | on/off | aus | D-060-Überbrückung im Plan „Überschuss“ |
| `input_boolean.ems_<prefix>_schnell_aus_speicher_decken` | on/off | aus | Speicherdeckung im Plan „Schnell“ |

Entfallen gegenüber `controllable`: `force`, `force_leistung_w`, `anzahl_phase`,
`min_umschaltzeit_s` (Phasen wählt der Provider). Ausgabe bleibt
`input_number.ems_<prefix>_anforderung_leistung_w`.

Profilabhängig sind nur Ladeplan und Priorität. Technisches Minimum, technisches Maximum
und Freigabe gibt es zusätzlich am Fahrzeugplatz (`input_*.evms_fahrzeugN_*`); sie gelten
immer und werden vom EVMS in die Protokollfelder eingerechnet. Alle übrigen Helfer gibt es
nur am Ladepunkt.

Ohne EVMS (`wallbox_provider`, `automation`) gilt stets das Ladepunktprofil; `zugang`
wird ignoriert und als nicht wirksam angezeigt.

### Werte vom EVMS

Das EVMS verrechnet technische Fahrzeuggrenzen mit den Provider-Grenzen in die bestehenden
Felder `<prefix>_minimum_w` / `<prefix>_maximum_w` und die Fahrzeugfreigabe in
`<prefix>_freigabe` samt `<prefix>_sperrgrund` des Watt-Ladeprotokolls. Zusätzlich liest das
HEMS aus `sensor.evms_schnittstelle` die am 06.12.2026 festgelegten Attribute
`<prefix>_zuordnung_art`, `_fahrzeugplatz`, `_fahrzeug_name`, `_fahrzeug_ladeplan` und
`_fahrzeug_prioritat`. Namen, Typen und Regeln stehen autoritativ im
[Vertrag HEMS–EVMS 0.13](../../contract/contract_hems_evms/contract_hems_evms.md).

Ist `zuordnung_art = fahrzeug`, `profil = Fahrzeug` und Ladeplan oder Priorität null, gibt
das HEMS 0 W vor (Grund `fahrzeugprofil_ungueltig`). Bei `gast` oder `keine` gilt das
Ladepunktprofil.

### Ladepläne

**Überschuss.** Verhalten wie `controllable`: Zuteilung aus dem Pool nach Priorität,
Rampen, Schrittweiten und Totband. Zusätzlich Mindestlaufzeit und Mindestauszeit.

**Schnell.** Das Soll ist das wirksame Maximum (kleinste technische Grenze aus Helfer,
Rückmeldung inkl. Fahrzeug). Der Ladepunkt wird vor allen anderen Verbrauchern bedient
und reserviert sein **Soll**, nicht die Istleistung: Der Pool für die übrigen Geräte sinkt um
`Soll − Istleistung` zusätzlich zur bereits im Residual enthaltenen Istleistung. Beispiel:
13 kW Überschuss vor der Wallbox, 11 kW Soll, 7 kW Ist → 2 kW für andere. Fehlende Leistung
liefert das Netz. Der Prioritätshelfer behält seinen Wert. Mehrere Wallboxen auf „Schnell“
werden untereinander nach Priorität und Geräteliste bedient; jede erhält ihr Maximum.

**Speicher bei „Schnell“.** Nur mit `schnell_aus_speicher_decken: on` an der Wallbox und
`uberschussverbraucher_versorgen: on` am Speicher deckt ein Speicher den Fehlbetrag der
Wallbox, nach dem Hausdefizit, nach `entlade_prioritat`, bis `soc_min_prozent`. Umsetzung
analog `verbraucherdefizit_w` aus D-060, jedoch für den vollen Fehlbetrag statt nur für die
Abregelphase. Sonst liefert das Netz.

**Regelmodus hat Vorrang.** Bei `aus`, deaktivierter Regelung, einem Modus außerhalb von
`allowed_modes` oder Notabschaltung gibt auch „Schnell“ 0 W vor. Im Modus `auto` verhält
sich die Wallbox wie ein regelbares Gerät unter Energy Pilot; eine eigene Einbindung in
den Energy Pilot ist zurückgestellt (EVMS F-08).

### Planwechsel und Zeitschutz

- Wechsel auf „Schnell“: im nächsten Zyklus Sprung auf das wirksame Maximum, ohne
  Hochregelzeit und Schrittweite, auch während der laufenden Mindestauszeit.
- Rückwechsel auf „Überschuss“: im nächsten Zyklus Sprung auf die Überschusszuteilung,
  ohne Runterregelzeit, Schrittweite und Mindestlaufzeit. Unter der Startschwelle sofort 0 W,
  die Mindestauszeit beginnt. Danach wieder Rampen.
- Mindestlaufzeit beginnt beim Sprung 0 → positiv, Mindestauszeit beim Sprung → 0 W.
  Während der Mindestlaufzeit nur bis zum technischen Minimum abregeln.
- Ein Profilwechsel oder eine Änderung zwischen positiven Sollwerten startet die Zeiten
  nicht neu. Ein Profilwechsel, der den wirksamen Ladeplan ändert, ist ein Planwechsel.
- Notabschaltung, entzogene Freigabe, ungültige Rückmeldung oder Zuordnungswechsel: sofort
  0 W ohne Zeitschutz.

### Veröffentlichung in `sensor.hems_schnittstelle`

`ladeziele.<prefix>` erhält zusätzlich `profil`, `profil_gewaehlt`, `zugang`, `ladeplan`,
`prioritat`, `minimum_w`, `maximum_w`, `freigabe`, `grund` und `quelle` (Objekt je Feld).
Festgelegt am 06.12.2026 als optionale Zusatzfelder im
[Watt-Ladeprotokoll 1](../../contract/contract_hems_evms/charging_protocol.md), Abschnitt
„Zusatzfelder der geplanten Wallbox-Klasse“. Sie werden bei allen drei Anbindungen
veröffentlicht; Provider und Eigenautomation dürfen sie ignorieren.

### Zuteilungsrang für Data Insight

Je Gerät mit Zuteilung im Zyklus ein Rang ab 1 in tatsächlicher Bedienreihenfolge:
Wallboxen auf „Schnell“ zuerst, danach Priorität und Geräteliste; für Speicher der Rang der
Ladung. Das Preis- und Prognosemodul schreibt je Minute den Rang zum Minutenbeginn als
`hems.rang_<geraet>` mit Rolle `rang:<geraet>` (Vertrag HEMS–Data Insight 0.4). Keine
HA-Entität.

## Arbeitsschritte

### 1a Regelkern ohne EVMS-Fahrzeugwerte — erledigt 06.12.2026

1. `configuration.py`: Klasse `wallbox`, Felder, Validierung, Migration
   `controllable + charging_backend → wallbox`, Schema in `config.yaml`.
2. `app/ems/wallbox.py`: `WallboxDevice(ChargingDevice)` mit Helfern, Ladeplan,
   Mindestzeiten, Planwechsel-Sprüngen, ohne Zwang.
3. `controller.py`: Schnell-Reservierung vor Schritt 6, Speicherdeckung „Schnell“ in der
   Entladeplanung, Rangliste je Zyklus, `charging_interface_values` mit neuen Feldern.
4. `status_publisher.py`, `flow_publisher.py`: Klasse `wallbox` und neue Felder.
5. Verträge: HEMS–EVMS (Felder in `ladeziele`), Powerflow Card (neue Klasse `wallbox`,
   `power_kind: watt`) jeweils wortgleich mit der Gegenstelle samt Changelog dort.
6. Doku: `docs/device_classes/wallbox.md` neu, `charging.md` verweist darauf, Konfiguration,
   Datenmodell, Entscheidungslog (neue D-Nummer), `bekannte-luecken.md`.

### 1b Fahrzeugwerte vom EVMS — erledigt 06.12.2026

Attribute laut HEMS–EVMS-Vertrag 0.13 lesen,
Profil `Fahrzeug` implementieren, Gast- und Fehlerfälle testen.

### 1c Oberfläche — erledigt 06.12.2026

Klasse „Wallbox“ im Geräteformular (Anbindung, Grenzen, Rampen, Mindestzeiten),
Statusseite mit Profil, Plan, Zugang und Quelle, Steuerungsseite mit internen Ersatzwerten.
Hell/Dunkel, 375 px, Bundle mit committen.

### 1d Zuteilungsrang — erledigt 06.12.2026

Rangreihe im Insight-Modul, verwaltete Sensoren `hems.rang_<geraet>`, Rollenabgleich,
Integrationstest gegen Data Insight, sobald dessen Seite 0.4 umsetzt.

## Pflicht-Testfälle

| Fall | Erwartung |
|---|---|
| 3 kW Überschussladung, Wechsel auf „Schnell“, Maximum 8 kW | nächster Zyklus 8 kW |
| 8 kW „Schnell“, Rückwechsel, 2 kW Überschuss, Mindestlaufzeit läuft | 2 kW bei 1,4 kW Startschwelle; 0 W bei 2,3 kW, Mindestauszeit beginnt |
| Pause, Mindestauszeit läuft, Wechsel auf „Schnell“ | Start sofort bei gültiger Freigabe und Rückmeldung |
| 13 kW Überschuss, 11 kW Soll, 7 kW Ist | 2 kW für andere Verbraucher |
| „Schnell“, 3 kW PV, kein `schnell_aus_speicher_decken` | Fehlbetrag aus dem Netz, Speicher entlädt nicht dafür |
| „Schnell“ mit beiden Schaltern, SoC über Minimum | Speicher deckt Fehlbetrag nach Hausdefizit, stoppt bei `soc_min_prozent` |
| Regelmodus `aus` oder Modus nicht in `allowed_modes` | 0 W auch bei „Schnell“ |
| Zwei Wallboxen gleicher Priorität | obere in der Geräteliste zuerst, Rang 1 und 2 |
| `profil = Fahrzeug` ohne EVMS-Weg | Ladepunktprofil wirksam, Hinweis |
| `profil = Fahrzeug`, Fahrzeugpriorität fehlt | 0 W, `fahrzeugprofil_ungueltig` |
| Zuordnungswechsel während „Schnell“ | sofort 0 W, neues Budget erst nach frischer Rückmeldung |
| Konfiguration `controllable + charging_backend` | wird als `wallbox` geladen; Ampere-`controllable` unverändert |

## Folgeschritt: Ampere-Modus entfernen (D-074)

Zusammen mit der Watt-Umsetzung im Wallbox-Provider (EVMS-Plan P4) in einem Arbeitspaket:
HEMS ohne `output_unit`, Phasenwahl (`select_phases`), Spannungssensoren und `_a`-Helfer;
Provider ohne Ampere-Brücke und Vertrag 2.1; Energy Pilot ohne `_a`-Felder; Powerflow Card ohne
`power_kind: ampere`. Ein gespeichertes Ampere-Gerät wird danach als ungültig übersprungen; der
Betreiber löscht `wallbox_1` selbst.

## Offene Punkte

- Fahrzeugpriorität unter Energy Pilot: ersetzt derzeit den EP-Vorschlag; vom User am 06.12.2026 zurückgestellt (EVMS F-08).
- Einbindung in den Energy Pilot (zurückgestellt, EVMS F-08).
- Hardwareverhalten der go-e (EVMS F-11 und Hardwareliste).
- Umrechnung Watt → Strom/Phasen und Ermittlung der Istleistung: offener Punkt beim Wallbox-Provider; das HEMS rechnet bei der Wallbox-Klasse keine Ampere.
