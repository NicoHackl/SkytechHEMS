# Teststrategie

## Befehle

```bash
bash scripts/check.sh              # venv, Linting und alle Tests nach der Tabelle in AGENTS.md
pytest -q                          # alle Tests
pytest -q tests/test_controller.py # gezielt eine Datei
ruff check app tests               # Linting und Formatprüfung
cd web && npm run build            # enthält `tsc --noEmit` — Typfehler brechen den Build
```

Alle drei müssen vor jedem Commit fehlerfrei durchlaufen — siehe [git-workflow.md](git-workflow.md).

## Testarten

Die Tests liegen **flach** in `tests/`, benannt nach dem geprüften Aspekt statt nach Ordnerebenen —
bei dieser Anzahl ist eine Unterordnerstruktur reine Bewegung ohne Orientierungsgewinn.

| Datei | Umfang |
|---|---|
| `test_state.py` | `StateProxy`, Resolve-Vertrag (`missing`/`unavailable`/`invalid`/`valid`, Quelle), `safe_float`, `parse_ts` |
| `test_configuration.py` | Normalisierung, Validierung mit Feldpfaden, Modus-Listen, Eindeutigkeit, Revisions-Hash, Diff für die sichere Deaktivierung |
| `test_controllable_device.py` | `ControllableDevice`: Rampe, Deadband, Pool-Rückrechnung |
| `test_binary_device.py` | `BinaryDevice`: Hysterese, Mindestlaufzeit, Mindestauszeit, Abschaltverzögerung |
| `test_controller.py` | Prioritätskaskade, One-Change-Limit, Pool-Berechnung |
| `test_run_cycle.py` | Vollständiger Zyklus gegen einen gefälschten HA-State — die Integrationsebene |
| `test_ep_uebernahme.py` | Übernahme der Energy-Pilot-Vorschläge je Regelmodus, Fallback auf Nutzerwerte |
| `test_battery_device.py` | `BatteryDevice`: Pool-Semantik, SoC-Grenzen, getrennte `available_*`-Limits, Richtungsauflösung, Rampe, signierter Schreibvertrag |
| `test_emergency.py` | Notabschaltung (D-059): Bedingung je Operator, Zielzeilen je Domain, Merkerdatei, Abschaltfolge, Wiederholung, Quittieren, Einbindung in den Zyklus von `main.py` |
| `test_allocation_properties.py` | Property-Tests mit Hypothesis über die Pool-Verteilung und die Speicher-Invarianten P1–P7 |

`tests/conftest.py` stellt die gemeinsamen Fixtures bereit (State-Schnappschüsse, Gerätekonfiguration).

## Pflicht-Testfälle

Für jede neue Funktion mindestens:

1. **Normalfall** — erwartete Eingabe, erwartetes Ergebnis
2. **Fehlerfall** — ungültige Eingabe, definierter Fehler statt Absturz
3. **Leerzustand** — leere Geräteliste, `unavailable`-Sensor, fehlender Helfer

Für die Regellogik zusätzlich verpflichtend:

4. **Zeitschutz** — Mindestlaufzeit, Mindestauszeit und Abschaltverzögerung gelten **auch** bei
   erlaubter Mehrfachabschaltung. Wer daran etwas ändert, ändert eine Invariante (siehe
   [architektur.md](architektur.md)).
5. **Hard-Lockout** — ungültiger oder stark negativer Überschuss-Sensor schaltet alles ab.

Für Speicher zusätzlich verpflichtend:

6. **Die Entladung erhöht den Pool nicht.** Der wichtigste Test der Speicher-Erweiterung —
   ohne ihn steht die Aufschaukelung wieder offen.
7. **Das Hausdefizit schließt HEMS-Lasten aus**, auch fremdgesteuerte — **nicht** aber eine
   Zwangslast (D-053), die bewusst als Hausverbrauch gilt. Sonst deckt der Speicher den von Hand
   eingeschalteten Heizstab.
8. **Ohne konfigurierten Speicher bleibt das Verhalten unverändert.**
   `test_pool_ohne_speicher_unveraendert` und die Property P7 sind der Beweis, dass die
   Erweiterung wirklich additiv ist.
9. **Der sichere Zustand wird aktiv geschrieben**, nicht ausgelassen.
10. **Beide `available_*_w`-Limits begrenzen getrennt.** Ein konfigurierter Wert `0` sperrt nur
    die jeweilige Richtung bewusst; negative, fehlende oder nicht endliche Werte sind ungültig.
11. **Nach der Rampe nie über dem konfigurierten Speicherlimit.**
12. **Separate Hausleistungsbilanz:** Die drei Fälle selbstregelnder E3DC/AC-Speicher (`−700 W`, `0 W`,
    `−1400 W`) ergeben jeweils das erwartete Entladeziel. Ein ausgefallener Bilanzsensor schreibt
    den Speicher aktiv auf `0 W` und `standby`, ohne den Verbraucher-Pool zu sperren; der globale
    Entlade-Abschlag wirkt weiterhin genau einmal.

Für jeden Fallback zusätzlich verpflichtend:

13. **Die volle Matrix je Feld:** gültiger HA-Wert, gültiger HA-Nullwert, fehlende Entität,
    `unavailable`, `unknown` und nicht numerischer Wert. Wert und Diagnose werden getrennt
    geprüft — `missing` und `unavailable` liefern denselben Wert, aber verschiedene Ursachen.

Für den Zwang (D-053) zusätzlich verpflichtend:

14. **Zwang wirkt bei jeder Sperre außer der technischen Freigabe** — globales Aus, Regelmodus
    `aus`, Hard-Lockout, Gerätemodus `aus`, fehlende Bedienfreigabe — und nie bei
    `runtime_active: false`. Er ignoriert die Mehrfachabschaltung, Mindestauszeit, Rampe, Totband,
    Kaskade und One-Change; reserviert nichts und rechnet nichts in den Pool zurück; die
    Zwangslast wird vom Speicher gedeckt. Das Zwang-Ende schaltet im selben Zyklus sofort ohne
    Mindestlaufzeit, Abschaltverzögerung, Rampe und Totband; die Mindestauszeit ist für den
    ersten regulären Neustart ausgesetzt; ab dem Folgezyklus gilt der Zeitschutz wieder. Für
    `force` und `force_leistung_w` gilt die volle Matrix aus Punkt 13.

Für die Notabschaltung (D-059) zusätzlich verpflichtend:

15. **Ohne Ausnahme, in fester Reihenfolge** — alle Geräte (auch Zwangsgeräte) auf ihren sicheren
    Zustand, dann Post-Cycle-Skript, dann Zielzeilen. Bei gesetztem Merker läuft
    `EMSController.run_cycle()` nicht; nach einem Neustart läuft die Folge genau einmal erneut.
16. **Nicht auswertbar löst nie aus, sperrt aber das Quittieren** — `unavailable`, `unknown`,
    fehlende Entität, nicht erreichbares HA. Quittieren geht nur bei `not_met`; eine unlesbare
    Merkerdatei gilt als aktiv.

Für die Überbrückung durch Speicher (D-060) zusätzlich verpflichtend:

17. **Nur mit beiden Helfern** — `aus_speicher_decken` am Verbraucher und
    `uberschussverbraucher_versorgen` am Speicher; fehlend oder ausgefallen heißt aus. Gedeckt wird
    nur `current_w`, nie Fremdsteuerung. Der Pool bleibt unverändert, der Verbraucher regelt
    weiter ab. Hausdefizit vor Verbraucheranteil, Verbraucheranteil nur auf freigegebene Speicher,
    Abschlag einmal, `soc_min_prozent` als Grenze, ohne Speicher `verbraucherdefizit_w = 0`.

Für die HEMS-internen Ersatzwerte (D-061) zusätzlich verpflichtend:

18. **Helfer vor intern vor Add-on-Feld** — ein gültiger HA-State (auch `0`) schlägt den internen
    Wert; bei `missing`, `unavailable` und `invalid` greift der interne Wert mit erhaltener
    Ursache und `source: hems`, ohne ihn die bisherige Kette. Freigaben und Zwang ignorieren
    interne Werte in Steuerschema, Speicher, Datei und `StateProxy`. Eine unlesbare Datei wirkt
    nicht und wird nicht überschrieben.

**Dynamischer Strompreis (D-065, `tests/test_tariff.py`):** Preiskurve gültig mit negativen
Preisen, 15- und 60-min-Raster samt fester Einstellung, jede Prüfregel mit Grund (Einheit, fehlende
Daten, `unavailable`, NaN, Zeitstempel ohne Zone, Lücke, falsche Reihenfolge, gemischtes Raster,
Zeitpunkt außerhalb), Zeitumstellung (100 Viertelstunden am 25.10.2026), PV-Tageswerte und -Kurve,
PV-Kurve im Wanduhr-Format von Helios über beide Zeitumstellungen (Herbst aufgefüllt, Frühjahr
verworfen, 15 und 60 min, Schranke 0 W, falscher Tag, fehlende Zwillinge, Lücke mit Ortsangabe),
Warnung „Preise für morgen fehlen“ vor und nach der Uhrzeit, veralteter Schnappschuss, Modul aus,
Anzeige-Sensoren nur bei Änderung oder fehlender Entität, Prüfung der Optionen.

**Data Insight (D-065, `tests/test_insight.py`):** Rollen der Referenzanlage, Grundlast mit
Lücken, Abdeckung und Einheitenprüfung, Secret nie an die Oberfläche (auch
`test_supervisor_config_api.py`), Abgleich mit Attrappe: Tausch des Hausverbrauch-Sensors legt
den alten still, kein doppelter Preislauf nach Neustart, PV-Lauf höchstens alle 15 min und
stündlich, Grundlast nur für abgeschlossene Slots, Fehlertexte. Der Integrationstest läuft gegen
eine von Data Insight migrierte Datenbank, wenn `HEMS_INSIGHT_TEST_DSN` gesetzt ist: erst im Repo
Skytech-Data-Insight `SKYTECH_TEST_DSN=postgresql://postgres:test@127.0.0.1:15432/postgres pytest -q`
(legt `skytech_test` an), dann hier
`HEMS_INSIGHT_TEST_DSN=postgresql://postgres:test@127.0.0.1:15432/skytech_test pytest -q`.
Der Integrationstest schreibt auch einen Verbrauchslauf mit Band, einen Auswertungslauf ohne Werte
und die Reihen `hems.nutzbar_kwh` und `hems.netzladen_zulaessig` je Minute, rechnet die Grundlast je
Minute, prüft den Fortschritt nur an echten Rohwerten (`anzahl > 0`) und das Zählerkennzeichen.
Ohne Integration (Vertrag 0.3): Rollen für Netzanschluss und Zähler, Einheitenprüfung (kWh-Zähler
als PV-Leistung wird abgelehnt), Grundlast-Fortschritt über Lücken hinweg, keine Grundlast aus
Minuten ohne Hausverbrauch-Rohwert, Selbstheilung fehlender Minuten der letzten 24 h, Auflösung des
Hosts nur über IPv4.

**Phase P5 (`tests/test_tariff_p5.py`):** gewichtete Quantile, Mindesthistorie, Tagtypen,
Zeitumstellung (02:30 Sommer- und Winterzeit gleich, 48 h über Zeitstempel), Speicher aus dem
Zyklusstatus, Reichweite mit Defizit und nächstem Überschuss, Laden bei Überschuss, Preisblock mit
Grenze, Gesamtauswertung, Begründungen ohne Prognosen, Netzlade-Freigabe, neue Anzeige-Sensoren,
Verbrauchslauf stündlich, Slot-Mittel der eigenen Reihen und Auswertungslauf, Wirkungsgrade.

Ein Bugfix ohne Regressionstest ist nicht abgeschlossen. Der Test muss **vor** dem Fix
nachweislich fehlschlagen.

## Grundregeln

- Tests laufen **ohne** Netzwerkzugriff, ohne echte Zugangsdaten und ohne Home Assistant. Der
  HA-State wird als Dictionary gestellt, der `HAClient` wird nicht angefasst.
- Tests sind reihenfolgeunabhängig und hinterlassen keinen Zustand.
- Keine `sleep`-Aufrufe zur Synchronisierung. Zeitabhängige Logik bekommt den Zeitstempel
  **übergeben** (`now_ts`) — genau dafür ist der Parameter da.
- Ein Test prüft **eine** Aussage. Der Testname beschreibt sie:
  `test_binaeres_geraet_bleibt_an_waehrend_mindestlaufzeit`.

## Property-Tests

Invarianten auf **Zuteilungs**- und **Sollwertebene** auseinanderhalten: `_alloc_w` und
`_entlade_ziel_w` dürfen Pool und Hausdefizit nie überschreiten. Der geschriebene Sollwert darf
das vorübergehend sehr wohl — die Schrittbegrenzung dämpft eine Zielabsenkung absichtlich, sonst
wird aus Sensor-Versatz ein Grenzzyklus. Auf Sollwertebene gilt deshalb nur die Monotonie-Form:
nie über Ziel **und** bisherigen Wert hinaus.

`test_allocation_properties.py` prüft mit Hypothesis Zusicherungen, die für **jede** zufällige
Gerätekonstellation gelten müssen — etwa dass die Summe der Zuteilungen den Pool nie übersteigt und
dass kein Gerät über `max_technisch` hinaus zugeteilt bekommt. Neue Regeln der Verteilungslogik
gehören hierher, nicht in ein weiteres Beispiel.

`test_tariff.py` prüft mit Hypothesis die Preiskurve: jede lückenlose Kurve mit 15- oder 60-min-Raster
und beliebigen Preisen ist gültig und findet den laufenden Slot; jede Lücke macht sie ungültig.

## Coverage

Zielwert: keine feste Quote — jede Regelentscheidung im EMS-Zyklus ist durch mindestens einen Test
abgedeckt. Coverage ist ein Warnsignal, kein Ziel an sich; 100 % ohne Zusicherungen im Test ist
wertlos. Ungetestet bleiben dürfen die HTTP-Verdrahtung in `main.py` und der `HAClient` — beide
haben keine Fachlogik und wären nur gegen einen Mock getestet.

## Frontend

Für die Oberfläche gibt es bewusst keine automatisierten Tests: Die Seiten enthalten keine
Fachlogik, sie stellen `/api/status` dar. Abgesichert wird sie durch `tsc --noEmit` im Build und
durch die Sichtprüfung aus [frontend.md](frontend.md) („Was ein Agent vor dem ersten Commit
prüft").

## Watt-Ladeziele (D-071)

`tests/test_charging.py` prüft die drei Wege im vollständigen Controllerzyklus:
Watt-Ausgabe, fehlende/falsche/veraltete Rückmeldung, Erstkontakt, Zuordnungswechsel,
Minimum/Maximum trotz Totband, gesperrter Zwang sowie Budgetbestätigung bei Schreibfehler
und Notabschaltung. Reale RFID-, Phasen- und Zählerprüfungen folgen nach Hardwarelieferung.

`tests/test_wallbox.py` prüft die Pflicht-Testfälle der Klasse `wallbox` (D-073): Migration,
Sprung auf „Schnell“, Rückwechsel mit und ohne Startschwelle, Mindestauszeit und Start bei
„Schnell“, Mindestlaufzeit, Reservierung des Sollwerts (13/11/7 kW), Speicherdeckung nur mit
beiden Schaltern, Vorrang des Regelmodus, kein Zwang, gleiche Priorität, Zuordnungswechsel,
Profile (ohne EVMS, Fahrzeug, ungültige Priorität, Gast) und die Zusatzfelder in `ladeziele`.
