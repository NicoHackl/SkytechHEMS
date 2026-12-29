# Changelog

Alle nennenswerten Änderungen an diesem Projekt werden in dieser Datei dokumentiert.

Das Format orientiert sich an [Keep a Changelog](https://keepachangelog.com/de/1.1.0/).
Die Add-on-Version in `config.yaml` wird bei jedem Merge nach `main` automatisch
um eine Patch-Stelle erhöht (siehe `.github/workflows/bump-version.yaml`).

## [Unreleased]

### Geändert — 29.12.2026 (Weg nach main)

- `skytech-product.json` beschreibt das Produkt für die Überwachung durch Skytech X: Update-Entität, geprüfte Entitäten und Protokollfilter.
- Skytech X prüft jeden Stand auf `dev/dev` samt Oberfläche und schiebt grüne nach `dev/main`; nach `main` übernimmt sie nur der Repo-Besitzer. Der Prüf-Workflow auf GitHub und `scripts/ci-fallback.sh` entfallen, die Version erhöht weiter GitHub.
- Für Nutzer des Add-ons ändert sich nichts.

### Geändert — 24.12.2026 (Aufzeichnung der Prognose-Sensoren, Ladefenster bei leerem Speicher)

- `sensor.ems_dyn_verbrauch_prognose` zeigt jetzt den Verbrauch für den Rest von heute, dazu „morgen“ mit Band als Attribute. Der Wert ändert sich nur noch mit einer neuen Prognose (stündlich) und zum Tageswechsel. Bisher schrieb der Sensor jede Minute einen neuen Wert (rund 7 100 Einträge je Woche).
- `sensor.ems_dyn_speicher_reichweite` zeigt die Reichweite jetzt in Stunden und lässt sich als Kurve darstellen. Er zappelt nicht mehr an der Rundungsgrenze und läuft bei leerem Speicher nicht mehr mit der Uhr mit (dann `0`). Vorsichtige und zuversichtliche Reichweite stehen ebenfalls in Stunden in den Attributen.
- Das günstigste Ladefenster gibt es jetzt auch bei leerem Speicher: Die Frist reicht dann bis zum nächsten PV-Überschuss bzw. bis zum Ende der Prognose (Attribut `frist`). Bisher war `sensor.ems_dyn_preisfenster` genau in diesem Fall nicht verfügbar.
- Die Blocklänge des Ladefensters deckt höchstens die freie Kapazität der Speicher und rechnet jetzt mit Lade- und Entladeverlust; bisher war sie dadurch zu kurz (z. B. 7 statt 8 Viertelstunden für einen leeren Speicher). Sie ist nie kürzer als der Bedarf und wird erst kürzer, wenn der Bedarf anderthalb Slots darunter liegt. Dadurch springt das Fenster nicht mehr im Minutentakt.
- Liegt der SoC unter dem Entladeboden, rechnet die Blocklänge die Energie zum Wiederauffüllen der Reserve mit ein; bisher war der Block dann zu kurz (bei 0 % statt 10 % SoC 8 statt 9 Viertelstunden). Sie rechnet außerdem mit dem ungerundeten Bedarf, damit ein knapp ausreichender Slot nicht durch Rundung wegfällt. Die Übersicht zeigt zusätzlich die Energie aus dem Netz.
- Ist bei allen Speichern die Ladeleistung 0 W (Ladesperre), gibt es kein Ladefenster; Sensor und Oberfläche nennen „Keine Ladeleistung verfügbar“.
- Die Blocklänge des Ladefensters rechnet jeden Speicher mit seiner eigenen Ladeleistung samt Ladestufen bis zu seiner eigenen Grenze. Bisher galt die Summe aller Leistungen für den ganzen Block; bei 5 kW und 1 kW kamen so 3,5 statt 10 Stunden heraus, und ein voller Speicher verkürzte den Block. Ladegesperrte Speicher (Ladefreigabe aus, SoC-Sperre, Ladestufe 0 W, Gerätesperre) zählen nach der tatsächlich zulässigen Leistung aus dem Regelzyklus nicht mehr mit.
- Freiraum, Reserve und Wirkungsgrad des Ladefensters zählen nur Speicher, die laden können. Ein ladegesperrter Speicher (0 W) erzeugt damit keinen Ladebedarf mehr; ist der ladbare voll, gibt es kein Fenster („Kein ladbarer Speicher kann Energie aufnehmen“).
- Passt die gedämpfte Blocklänge nicht mehr vor die Frist, wird die tatsächlich nötige Länge gesucht. Ein knapp ausreichendes Fenster kurz vor dem PV-Überschuss geht dadurch nicht mehr verloren.
- Das Ladefenster beginnt erst mit einem noch nicht angefangenen Preisslot. Bisher zählte der laufende Slot voll mit, obwohl ein Teil schon vorbei war; der Block lieferte dann weniger als den Bedarf (z. B. um 20:05 ein Fenster ab 20:00).
- Die Seite „Dynamischer Strompreis“ zeigt Verbrauch „Rest heute“ und „morgen“, den Ladebedarf und die Frist des Ladefensters.
- Eine Seite der Oberfläche, die als Pfad statt mit `#/` geöffnet wird (etwa `…/dynamischer-strompreis/uebersicht` im Entwicklungsserver), öffnet jetzt diese Seite statt der Status-Seite.

### Geändert — 14.12.2026 (Vorlage angebunden, D-076)

- Arbeitsbranch ist jetzt `dev/dev` statt `claude/main`. Die CI prüft jeden Push mit `scripts/check.sh` und dem Frontend-Build, übernimmt grüne Stände nach `dev/main` und öffnet den Freigabe-PR nach `main`. Bei Actions-Ausfall gibt es den lokalen Fallback `scripts/ci-fallback.sh`.
- Das Projekt steht unter der MIT-Lizenz; die README nennt sie und verlinkt „Unterstützen“.
- Die Projektregeln in `AGENTS.md` kommen aus der Vorlage (Basis und Profile `python`, `web`, `home-assistant`); die Sonderregeln des Repos stehen als Ergänzungen darunter.
- Für Nutzer des Add-ons ändert sich nichts.

### Dokumentation — 08.12.2026 (HEMS–EVMS 0.15)

- Vertrag HEMS–EVMS 0.15: Ein erkanntes Fahrzeug ohne Fahrzeugplatz meldet das EVMS als Gast; es lädt mit dem Ladepunktprofil. Im HEMS ändert sich nichts.

### Dokumentation — 08.12.2026 (EVMS implementiert)

- Vertrag HEMS–EVMS 0.14 und Watt-Ladeprotokoll 1: Das EVMS ist in Software implementiert (Add-on 0.2.0); Wiederanlauf festgehalten. Im HEMS ändert sich nichts.

### Dokumentation — 08.12.2026 (Watt-Ladeprotokoll, Pflicht 4)

- Watt-Ladeprotokoll 1: Empfänger mit eigenem Helfer übernehmen den Betrag aus dem Helfer; `ladeziele` bestätigt Weg und Zuordnung. Damit stoppt eine Wallbox nicht mehr kurz zwischen Helferschreiben und Commit. Im HEMS ändert sich nichts. Eigene Automationen nach diesem Protokoll dürfen ebenso verfahren.

### Entfernt — 07.12.2026 (Ampere-Modus, D-074)

- **Der Ampere-Modus regelbarer Geräte entfällt** samt Phasenwahl, Spannungssensoren, Phasenhelfer `anzahl_phase` und Freigabe-Auswertung des Wallbox-Providers für regelbare Geräte. Ein Gerät mit Ausgabeeinheit Ampere wird als ungültig gemeldet und nicht mehr geregelt: **bitte löschen** und Heizstäbe in Watt bzw. Wallboxen in der Klasse „Wallbox“ neu anlegen. Beim Löschen setzt das HEMS den alten Ampere-Helfer einmal auf 0.
- Statusfelder `output_unit`, `new_a`, `schutz_a`, `current_phases` und weitere Ampere-Felder entfallen; im Steuerschema und in den Kartendaten bleiben `output_unit` (immer `watt`), Phasen- und Spannungsfelder mit festen Werten. Verträge HEMS-Energy-Pilot 2.1, Flow-Card, HEMS-Wallbox-Provider 3.0, Watt-Vertrag 0.2. **Nur zusammen mit Wallbox-Provider, Energy Pilot und Powerflow Card aktualisieren.**

### Dokumentation — 07.12.2026 (Watt-Empfänger im Provider)

- Watt-Ladeprotokoll 1 und Watt-Vertrag: Der Wallbox-Provider setzt Wattbudgets jetzt um (Befehlsweg „SkytechHEMS in Watt“, Provider D-008), noch ohne Hardware-Abnahme. Für das HEMS ändert sich nichts.

### Geändert — 07.12.2026 (Bereich „Energie“, D-075)

- Neuer Bereich „Energie“ unter Einrichtung: Gesamtzähler des Hausverbrauchs, Netz- und PV-Zähler sowie je Gerät ein Energiezähler und der Schalter „Steckt im Gesamtzähler“. Die Zählerfelder ziehen aus „Dynamischer Strompreis › Quellen“ hierher.
- **Die Grundlast rechnet jetzt mit Energie** statt Leistung, je 15 Minuten: Gesamtzähler minus Energie aller enthaltenen Geräte (Wallboxen über den Zählerstand der Laderückmeldung, Speicher über Lade- und Entladezähler). Nur echte Zähler zählen – fehlt einem enthaltenen Gerät der Zähler, gibt es keine Grundlast. **Nach dem Update Zähler eintragen**, sonst bleibt die Verbrauchsprognose ohne neue Daten.
- Data Insight erfährt je Gerät, ob es im Gesamtzähler steckt; die Einstellung dazu in Data Insight entfällt. Vertrag HEMS-Data-Insight 0.6 – **nur gemeinsam mit Data Insight aktualisieren**.

### Veraltet — 07.12.2026 (Ampere-Modus, D-074)

- Der Ampere-Modus regelbarer Geräte (Ausgabeeinheit Ampere, Phasenwahl, Spannungssensoren) ist veraltet. Er entfällt zusammen mit der Watt-Umsetzung im Wallbox-Provider; Wallboxen dann nur noch als Klasse „Wallbox“. Bis dahin funktioniert er unverändert; das Formular kennzeichnet ihn.

### Hinzugefügt — 06.12.2026 (Geräteklasse Wallbox)

- Neue Geräteklasse `wallbox` für Ladepunkte in Watt (D-073): Ladeplan „Überschuss“ oder „Schnell“, Profil „Ladepunkt“ oder „Fahrzeug“, Zugang, Mindestlaufzeit und Mindestauszeit. „Schnell“ reserviert die volle Ladeleistung vor allen anderen Verbrauchern; ein Speicher deckt sie nur mit `schnell_aus_speicher_decken` an der Wallbox und `uberschussverbraucher_versorgen` am Speicher. Planwechsel wirken im nächsten Zyklus ohne Rampe. Kein Zwang.
- Bisherige Watt-Ladeziele (`controllable` mit `charging_backend`) werden automatisch als `wallbox` gelesen und beim nächsten Speichern so geschrieben. Ampere-Wallboxen bleiben unverändert.
- `sensor.hems_schnittstelle` → `ladeziele` enthält je Wallbox Profil, Zugang, Ladeplan, Priorität, wirksame Grenzen, Freigabe, Grund für 0 W und die Herkunft der Werte. Beim Fahrzeugprofil übernimmt das HEMS Ladeplan und Priorität aus `sensor.evms_schnittstelle`.
- Verträge: Watt-Ladeprotokoll 1 (Werteliste `grund`, Klasse `wallbox`), HEMS-EVMS 0.13 (Status), Powerflow Card (Klasse `wallbox`, additiv). Gemeinsam mit Skytech-EVMS, Skytech-HEMS-Wallbox-Provider und Skytech-Powerflow-Card.
- Mindestlaufzeit und Mindestauszeit überstehen einen Neustart des Add-ons: der Startpunkt kommt wie beim Binärgerät aus `last_changed` in Home Assistant.
- Oberfläche: Geräteklasse „Wallbox (Ladepunkt in Watt)“ im Geräteformular mit Anbindung, Zeitschutz, Grenzen und Rampe; die Wallbox-Anbindung im Formular für regelbare Geräte entfällt. Die Statusseite zeigt Wallboxen in einem eigenen Abschnitt mit Ladeplan, Profil, Zugang, Fahrzeug, Grund für 0 W und Restzeiten. Ladeplan, Profil und Zugang sind auf der Steuerungsseite einstellbar.
- Zuteilungsrang je Gerät: das HEMS schreibt je Minute `hems.rang_<geraet>` (Rolle `rang:<geraet>`) nach Data Insight, mit „Schnell“ vorne.
- Wallbox-Energie: liefert die Gegenstelle den Zählerstand `<prefix>_energie_wh` (neues optionales Feld im Watt-Ladeprotokoll), schreibt das HEMS je Minute die gemessene Energie `hems.energie_<geraet>` in Wh nach Data Insight. Nie geschätzt; Rücksprung, Neustart der Gegenstelle oder fehlender Stand ergeben eine Lücke. Data Insight rechnet daraus Herkunft und Kosten.
- Vertrag HEMS-Data-Insight 0.5 implementiert; **HEMS und Data Insight nur gemeinsam aktualisieren**, das HEMS erwartet genau Version 0.5.
- Mit einer Wallbox der Klasse `wallbox` entfällt die Grundlast für den dynamischen Strompreis (kein Istleistungssensor), mit Hinweis im Status.

### Dokumentation — 06.12.2026 (Feldnamen Wallbox-Klasse)

- Zusatzfelder in `ladeziele` (Profil, Zugang, Ladeplan, Priorität, wirksame Grenzen, Freigabe, Grund, Quelle je Feld) im Watt-Ladeprotokoll 1 festgelegt, additiv und optional. EVMS-Attribute (Zuordnungsart, Fahrzeugplatz, Fahrzeugname, Ladeplan, Priorität) im Vertrag HEMS-EVMS 0.13. Noch nicht implementiert.

### Dokumentation — 06.12.2026 (Ampere-Umrechnung)

- Wallbox-Klasse: Umrechnung Watt → Strom/Phasen und Istleistung liegt beim Wallbox-Provider (offener Punkt dort).

### Dokumentation — 06.12.2026 (Wallbox-Klasse geplant)

- Umsetzungsplan für die Geräteklasse `wallbox` (Ladepläne, Schnell-Reservierung, Mindestzeiten, Profil, Zuteilungsrang). HEMS-EVMS-Vertrag 0.12: Fahrzeugwerte über Protokollfelder, Regelmodus hat Vorrang, Speicherdeckung bei „Schnell“ mit `ems_<prefix>_schnell_aus_speicher_decken`, kein Zwang. Gemeinsam mit Skytech-EVMS.

### Dokumentation — 06.12.2026 (Profil und Zugang)

- HEMS-EVMS-Vertrag 0.11: Helfer `ems_<prefix>_profil` und `ems_<prefix>_zugang` am Ladepunkt; der wirksame Zugang wird in `sensor.hems_schnittstelle` veröffentlicht. Gemeinsam mit Skytech-EVMS.

### Dokumentation — 06.12.2026 (technische Grenzen)

- HEMS-EVMS-Vertrag 0.10: Die geplante Wallbox-Klasse nutzt technisches Minimum und Maximum wie der Heizstab, ergänzt um Fahrzeuggrenzen; fachliche Grenzen je Profil folgen optional später. Gemeinsam mit Skytech-EVMS.

### Dokumentation — 06.12.2026 (Zuteilungsrang)

- Vertrag HEMS-Data-Insight 0.4 (Entwurf): neue Minutenreihe `hems.rang_<geraet>` mit der tatsächlichen Zuteilungsreihenfolge für die Herkunftssicht der Ladeenergie. Noch nicht implementiert; gemeinsam mit Skytech-Data-Insight und Skytech-EVMS.

### Dokumentation — 06.12.2026 (Gasterkennung)

- HEMS-EVMS-Vertrag 0.9: Späte Erkennung eines Gasts erzeugt eine neue Zuordnungskennung; HEMS startet das Budget wie bei jedem Zuordnungswechsel neu. Gemeinsam mit Skytech-EVMS.

### Dokumentation — 06.12.2026 (F-13)

- Profilhelfer der geplanten Wallbox-Klasse festgelegt: Ladeplan, Priorität, Min/Max-Ladeleistung und Freigabe je Ladepunkt und Fahrzeugplatz. Ersatzwerte am Ladepunkt nach D-061, Fahrzeugwerte über `sensor.evms_schnittstelle`. HEMS-EVMS-Vertrag 0.8, gemeinsam mit Skytech-EVMS.

### Dokumentation — 06.12.2026 (F-12)

- Planwechsel der geplanten Wallbox-Klasse festgelegt: „Schnell“ springt ohne Rampe auf das wirksame Maximum, der Rückwechsel springt ohne Rampe und Mindestlaufzeit auf die Überschusszuteilung. HEMS-EVMS-Vertrag 0.7, gemeinsam mit Skytech-EVMS.

### Dokumentation — 06.12.2026

- V1-Ladepläne, Sollwertreservierung und offene Entscheidungen zum Planwechsel mit Abnahmefällen dokumentiert.

### Dokumentation — 04.12.2026

- Ausnahme von der Mindestauszeit beim Wechsel von „Überschuss“ auf „Schnell“ im V1-Plan festgelegt.
- V1-Obergrenze aus technischen Grenzen und optionalem Wallbox- oder Fahrzeuglimit dokumentiert.
- Startschwelle und ladepunktgebundene Mindestzeiten für die geplante Wallbox-Klasse festgelegt.

### Dokumentation — 26.11.2026

- Virtuellen Ladepunkt, geplante Wallbox-Klasse und Profilwahl beschrieben. Der Konfigurationsleitfaden erklärt die direkte Wallbox-Steuerung ohne EVMS.

### Hinzugefügt — 24.11.2026

- Das HEMS-Panel bestätigt QR-Kopplungen von Skytech Energy TV auf dem in der Companion App ausgewählten Server.

### Dokumentation — 05.11.2026 (Battery-Provider D-022)

- Battery-Provider-Vertrag nachgezogen: Der Provider kann einen Marstek zusätzlich über Modbus
  anbinden. Dort läuft ein Sollwert nicht von selbst ab, und beim Entladen sowie beim HA-Stopp geht
  der Speicher auf Standby. Am HEMS ändert sich nichts.

### Dokumentation — 04.11.2026 (Battery-Provider D-021)

- Battery-Provider-Vertrag nachgezogen: Der Provider meldet einen Marstek-Ausfall erst nach bis zu
  9 s, prüft im Ausfall alle 10 s und sendet danach den aktuellen Sollwert sofort erneut. Am HEMS
  ändert sich nichts.

### Hinzugefügt — 26.10.2026 (Grafik Regelverhalten)

- `docs/grafiken/`: Grafik des HEMS-Regelverhaltens bei steigendem PV-Überschuss (E3DC Speicher,
  Heizstab, Heizlüfter 1; AC Speicher 1 ohne Freigabe). Verläufe stammen aus einer Simulation mit
  dem echten Regelcode und den Helferwerten der Anlage (Testannahmen: geschützte Mindestleistung
  Heizstab 1.000 W, alle Reserven und Puffer 0 W, Einschaltverzögerung Heizlüfter 0 s); Skripte zum Neuerzeugen liegen daneben. Leistungswerte je Gerät, Grenzen und
  Einschaltzeitpunkte stehen direkt im Diagramm.

### Hinzugefügt — 21.10.2026 (Watt-Ladeziele, Version 4.1.0)

- Wallbox-Anbindung wählbar: EVMS, direkter Wallbox-Provider oder eigene HA-Automation.
  Neue Wege verwenden Watt, prüfen aktuelle Rückmeldungen und binden Vorgaben an die
  aktuelle Zuordnung. Ohne gültige Gegenstelle bleibt das Ladeziel gestoppt.
- Bestehende Watt-/Ampere-Geräte bleiben unverändert; keine automatische Migration.
- EVMS-Verträge und Integrationsplan vorbereitet. EVMS-Laufzeit, Providerumsetzung,
  RFID und Data-Insight-Erweiterung sind noch nicht implementiert; Hardwareabnahme folgt.

### Geändert — 20.10.2026 (Energy Pilot und Wallbox über je eine Schnittstelle, Version 4.0.0)

- Die Vorschläge des Energy Pilot liest das HEMS jetzt aus dessen Sensor
  „Energy-Pilot-Schnittstelle“ (`sensor.energy_pilot_schnittstelle`). Die bisherigen Einzelsensoren
  je Gerät und `sensor.ep_plan_commit` werden nicht mehr gelesen (D-070). **Energy Pilot und HEMS
  müssen zusammen aktualisiert werden** — sonst wirken keine Vorschläge, und das HEMS nimmt die
  eigenen Einstellungen.
- Die Seite „Energy Pilot → Vorschläge“ zeigt die Vorschläge aus der neuen Schnittstelle.
- Neu: Meldet die Wallbox-Integration eine Wallbox als gesperrt (nicht erreichbar, Gerätefehler,
  kein Fahrzeug verbunden), nimmt das HEMS sie aus der Verteilung, schreibt 0 A und gibt den
  Überschuss an den nächsten Verbraucher. Die Statuskarte nennt den Grund.

### Geändert — 20.10.2026 (eine Schnittstelle je Einheit, Version 3.0.0)

- Das HEMS veröffentlicht jetzt genau einen Sensor für die Speicher- und Wallbox-Integrationen:
  **„HEMS-Schnittstelle“** (`sensor.hems_schnittstelle`). Er enthält das Lebenszeichen und je
  Speicher die gemessene Lade- und Entladeleistung. Der bisherige Sensor
  `sensor.skytech_hems_status` entfällt (D-069).
- Ob ein Speicher laden oder entladen darf, liest das HEMS jetzt aus dem einen Sensor der
  Speicher-Integration („Battery-Provider-Schnittstelle“). Das Feld „Schnittstelle zum Speicher“
  im Geräteformular entfällt; Ladezustand und Leistung kommen wieder aus den eingetragenen
  Sensoren.
- Die Statuskarte zeigt „Speicher: sperrt … (nicht erreichbar)“, wenn die Speicher-Integration den
  Speicher nicht erreicht.
- **Speicher- und Wallbox-Integration müssen zusammen mit dieser Version aktualisiert werden** —
  sonst sehen sie kein Lebenszeichen und halten die Geräte gestoppt.
- Empfehlung: `sensor.hems_schnittstelle` im Recorder ausschließen; er ändert sich jeden Zyklus.

### Geändert — 19.10.2026 (Speicher reagiert nicht)

- Die Statuskarte eines Speichers zeigt jetzt auch, wenn die Speicher-Integration erkannt hat,
  dass der Speicher einen Sollwert nicht umsetzt: „Speicher: sperrt Entladen (reagiert nicht auf
  Entladen)“. Hintergrund: Der Marstek meldet seine Entladesperre nicht selbst; die
  Speicher-Integration vergleicht deshalb Soll und Ist (Vertrag 1.3). Das HEMS lässt dann den
  nächsten Speicher einspringen — dafür muss beim Speicher die „Schnittstelle zum Speicher“
  eingetragen sein.

### Behoben — 19.10.2026 (PV-Prognosekurve über die Zeitumstellung)

- Die PV-Prognosekurve war seit 19.10.2026 ungültig („Kurve ist lückenhaft, unsortiert oder hat
  gemischte Abstände“): Helios zählt die Viertelstunden nach Wanduhr und liefert am 25.10.2026 die
  doppelte Stunde 02:00–02:59 nur einmal, also 96 statt 100 Slots. Eine einzige solche Stelle machte
  die ganze Kurve ungültig – ohne Kurve keine Speicherreichweite mit PV, keine Tagessummen in der
  Übersicht und kein PV-Prognoselauf in Data Insight. Jetzt werden die fehlenden Slots der
  Winterzeit mit den Werten derselben Wanduhrzeit eingefügt.
- Im Frühjahr (erstmals 28.03.2027) liefert Helios die übersprungene Stunde 02:00–02:59 mit, als
  Doppel realer Zeitpunkte. Diese Einträge werden verworfen.
- Beides nur, wenn die betroffenen Werte 0 W sind (nachts); sonst bleibt die Kurve ungültig, mit
  Grund. Echte Lücken nennen jetzt die Stelle, z. B. „Kurve ist lückenhaft zwischen 19.10.2026 01:45
  und 19.10.2026 03:00“.
- `sensor.ems_dyn_pv_prognose` hat das neue Attribut `kurve_grund`: der Grund einer ungültigen
  Kurve, sonst leer.

### Hinzugefügt — 18.10.2026 (Speicher über die Schnittstelle der Speicher-Integration)

- Ein Speicher lässt sich jetzt über den Sensor „HEMS-Schnittstelle“ der Speicher-Integration
  (Skytech HEMS Battery Provider) einbinden: neues Feld **Schnittstelle zum Speicher** im
  Geräteformular (`provider_entity`). Ladezustand und Ist-Leistung kommen dann aus diesem einen
  Sensor; die einzelnen Sensorfelder werden für die Regelung nicht mehr gebraucht. Ohne das Feld
  bleibt alles wie bisher (D-068).
- Das HEMS erfährt so, wenn der Speicher selbst Laden oder Entladen sperrt. Sperrt er das
  Entladen, übernimmt der nächste Speicher in der Entladereihenfolge das Hausdefizit, statt dass
  der Bedarf aus dem Netz kommt. Anlass war der 18.10.2026: Der AC-Speicher hat von 09:01 bis 09:16
  nicht entladen, obwohl das HEMS es anforderte, und der E3DC sprang nicht ein.
- Die Statuskarte des Speichers zeigt eine Sperre des Geräts mit Ursache, z. B. „Speicher: sperrt
  Entladen (Notstromreserve erreicht)“. Neue Sperrgründe „Speicher sperrt Laden“ und „Speicher
  sperrt Entladen“.
- Vertrag mit der Speicher-Integration auf Version 1.2 (Schnittstellen-Sensor). Ob der Marstek
  seine Entladesperre im unteren Ladezustand wirklich meldet, ist noch zu bestätigen.

### Geändert — 16.10.2026 (Sidebar-Fuß führt zur Add-on-Konfiguration)

- Links unten in der Sidebar stehen jetzt ein Solarmodul-Icon, der Name des Add-ons („Skytech
  HEMS“) und darunter „Addon-Config“. Ein Klick öffnet die Konfigurationsseite des Add-ons in Home
  Assistant (D-067). Der bisherige Text „PV-Überschuss / Regelung über HA-Helfer“ entfällt. Der Fuß
  ist in allen Skytech-Add-ons gleich aufgebaut.
- Neuer Endpunkt `GET /api/addon` liefert Name und Pfad der Konfigurationsseite vom Supervisor.

### Geändert — 14.10.2026 (Vorausschau in Unterseiten aufgeteilt)

- „Energy Pilot“ und „Dynamischer Strompreis“ unter „Vorausschau“ sind keine langen Einzelseiten
  mehr. Der aktive Bereich klappt seine Unterseiten eingerückt in der Sidebar auf:
  - Energy Pilot: **Übersicht** (Plan-Status, Verbindung) und **Vorschläge** (je Gerät).
  - Dynamischer Strompreis: **Übersicht** (Preis, PV-Prognose, Verbrauch, Reichweite, Kennzahlen),
    **Preise** (kommende Slots), **Netzladen**, **Data Insight** (Zustand und Verbindung) und
    **Quellen** (Sensoren, Zähler, Grundlast, Wirkungsgrade).
- Der Punkt für ungespeicherte Änderungen steht am Bereich und an den Unterseiten Data Insight und
  Quellen. Alte Adressen (`#/energy-pilot`, `#/dynamischer-strompreis`) leiten auf die Übersicht um.

### Behoben — 13.10.2026 (Speicher lädt nach Neustart nicht mehr im Hysterese-Band nach)

- Die Sperre am SoC-Maximum („Wiedereinstieg unter SoC-Maximum“) ging bei jedem Neustart von
  Add-on oder Home Assistant verloren. Beispiel: Ein Speicher, der nach dem Vollladen auf 99 % fiel,
  wurde bei 3 % Wiedereinstieg trotzdem wieder auf 100 % geladen. Jetzt steht die Sperre in
  `/data/speicher_sperre.json` und wird beim Start und nach dem Quittieren der Notabschaltung
  übernommen (D-066). Fehlt die Datei oder ist sie unlesbar, startet das HEMS wie bisher ohne
  Sperre.

### Behoben — 13.10.2026 (Grundlast stabil bei Neustarts von Data Insight)

- Während einer Aufzeichnungslücke von Data Insight rechnete das HEMS die Grundlast aus nur
  fortgeführten Werten (an der Referenzanlage 5635 W statt rund 2800 W). Jetzt entfällt eine
  Minute, in der der Hausverbrauch-Sensor keinen Rohwert geliefert hat.
- Selbstheilung: Alle 15 min prüft das HEMS die letzten 24 h und rechnet Grundlast-Minuten nach,
  deren Quellen inzwischen vollständig sind (z. B. nachdem Data Insight eine Lücke nachgeladen hat).
- Verbindung zu Data Insight nur über IPv4: Der Versuch über IPv6 wurde abgelehnt und erzeugte bei
  jeder Verbindung einen Fehlereintrag im Log von Data Insight.
- Vertrag `contract_hems_data_insight` 0.3 präzisiert; Skytech Data Insight im selben Arbeitspaket
  nachgezogen (Nachladen mit Wiederholung, Abgleich ohne Meldung, Aufzeichnung trotz gescheiterter
  Migration).

### Behoben — 13.10.2026 (Grundlast wurde nicht fortgeschrieben)

- Das HEMS schrieb nach dem ersten Wert keine Grundlast mehr: Data Insight führte den Wert als
  Konstante fort, und das HEMS hielt die Reihe deshalb für aktuell. Mit Vertrag 0.3 zählt nur noch
  eine Minute mit echtem Rohwert; die fehlende Grundlast wird bis 10 Tage zurück nachgerechnet.

### Geändert — 13.10.2026 (Vertrag mit Data Insight 0.3)

- Grundlast `hems.grundlast_w` je Minute statt je Viertelstunde, damit kurze Spitzen (z. B.
  Herdplatten) sichtbar bleiben. Die eigenen Reihen `hems.nutzbar_kwh`, `hems.reichweite_h` und
  `hems.netzladen_zulaessig*` ebenfalls je Minute.
- Neue, optionale Datenerhebung: Netzanschluss (Leistung, positiv = Bezug), Zähler für Netzbezug,
  Einspeisung, PV-Ertrag und Hausverbrauch sowie je Speicher für Laden und Entladen. Felder im
  Bereich „Dynamischer Strompreis“.
- Einheitenprüfung: Leistungsrollen nur mit W, Zähler nur mit kWh oder Wh. Ein falscher Sensor wird
  nicht zugeordnet, die Karte „Speicherung in Data Insight“ zeigt einen Hinweis.
- Die Verbrauchsprognose nimmt nur Viertelstunden mit mindestens 80 % Grundlast-Abdeckung.
- Skytech Data Insight im selben Arbeitspaket nachgezogen (Migration 0004). Beide Add-ons zusammen
  aktualisieren: Bis beide auf 0.3 sind, schreibt das HEMS nichts.

### Dokumentation — 13.10.2026 (Dynamischer Strompreis, Phase P6)

- Das Grafana-Dashboard „Skytech Dynamischer Strompreis“ steht in Skytech Data Insight
  (`grafana/dashboards/`, uid `skytech-dynamischer-strompreis`). Roadmap M6 und D-065 nachgezogen.
  Es folgt P7: mindestens 14 Tage beobachten.

### Hinzugefügt — 13.10.2026 (Dynamischer Strompreis, Phase P5)

- **Verbrauchsprognose** `profil_v1` aus der Grundlast der letzten 28 Tage: je Uhrzeit und Tagtyp
  (Werktag, Samstag, Sonntag) ein gewichteter Median mit Band p10–p90, jüngere Tage zählen mehr.
  Ab 7 Tagen Historie; stündlich neu und in Data Insight gespeichert.
- **Reichweite der Speicher** (alle zusammen) mit Verbrauchs- und PV-Prognose, dreifach: erwartet,
  vorsichtig, zuversichtlich. Neue Einstellung je Speicher: Lade- und Entladewirkungsgrad (Start 0,92).
- **Kennzahlen** für die spätere Steuerung: PV bis zur Reichweite, Netzbezug danach bis zum nächsten
  PV-Überschuss, günstigstes Ladefenster innerhalb der Reichweite und im ganzen Preishorizont, Rang
  des aktuellen Preises. Stündlich als Auswertungslauf in Data Insight.
- **Netzlade-Freigabe als Anzeige:** liest `input_boolean.ems_netzladen_freigabe`,
  `input_boolean.ems_netzladen_manuell` und je Speicher `input_boolean.ems_<prefix>_netzladen_erlaubt`.
  Das HEMS lädt weiterhin nie aus dem Netz.
- Neue Anzeige-Sensoren `sensor.ems_dyn_verbrauch_prognose`, `sensor.ems_dyn_speicher_reichweite`,
  `sensor.ems_dyn_preisfenster`, `sensor.ems_dyn_netzladen`; Reihen `hems.nutzbar_kwh`,
  `hems.reichweite_h`, `hems.netzladen_zulaessig*` in Data Insight; Karten „Verbrauch und
  Reichweite“ und „Netzladen“ im Bereich „Dynamischer Strompreis“.
- Vertrag `contract_hems_data_insight` 0.2: HEMS-Seite vollständig implementiert (Skytech-Data-Insight
  im selben Arbeitspaket nachgezogen).

### Hinzugefügt — 13.10.2026 (Dynamischer Strompreis, Phase P4)

- **Speicherung in Skytech Data Insight.** Mit gesetztem `insight_password` meldet sich das HEMS als
  `skytech_hems` bei Data Insight an (Host automatisch über den Supervisor). Es legt die benötigten
  Sensoren dort an oder übernimmt vorhandene, ordnet sie festen Rollen zu und legt bei einem Tausch
  den alten Sensor still. Preisläufe (nur bei geänderter Kurve, kein Duplikat nach Neustart) und
  PV-Prognoseläufe (stündlich oder bei Änderung) werden gespeichert.
- **Grundlast** `hems.grundlast_w` je Viertelstunde: Hausverbrauch minus Istleistung der
  HEMS-Verbraucher minus Leistung der Speicher, die im Hausverbrauch-Sensor stecken (neue Einstellung
  je Speicher). Gerechnet aus den in Data Insight aufgezeichneten Werten; Lücken werden bis zu 10 Tage
  nachgerechnet.
- Im Bereich „Dynamischer Strompreis“: Hausverbrauch- und PV-Ist-Sensor, je Speicher „steckt im
  Hausverbrauch-Sensor“, Verbindung zu Data Insight und eine Karte mit Zustand, Rollen und den letzten
  Schreibvorgängen.
- Das Passwort verlässt das Add-on nie: `GET api/config` liefert es leer, dazu nur „gesetzt ja/nein“.
- Neue Abhängigkeit `psycopg` 3 mit `libpq5` im Image. Vertrag `contract_hems_data_insight` 0.2:
  HEMS-Seite implementiert (Skytech-Data-Insight im selben Arbeitspaket nachgezogen).

### Hinzugefügt — 13.10.2026 (Dynamischer Strompreis, Phase P3)

- **Neuer Bereich „Dynamischer Strompreis“** unter „Vorausschau“. Er zeigt den aktuellen Endpreis,
  bis wann Preise bekannt sind, ob die Preise für morgen schon da sind, den günstigsten und teuersten
  kommenden Slot, eine Tabelle der nächsten Preise sowie die PV-Prognose (heute, morgen, Rest heute,
  Prognosekurve mit Tagessummen). Darunter werden die Quellen eingestellt: Preissensor im Format von
  `sensor.epex_spot_data_total_price_2`, Raster automatisch, 15 oder 60 min, Uhrzeit der Warnung und
  die Helios-Sensoren (D-065).
- **Anzeige-Sensoren** `sensor.ems_dyn_preis` (aktueller Endpreis) und `sensor.ems_dyn_pv_prognose`
  (PV Rest heute) mit Gültigkeit und Grund. Sie werden nur bei Änderung geschrieben.
- **`GET api/tariff/status`** mit dem vollständigen Zustand.
- Das Modul läuft im eigenen Minutentakt auf dem Zustand, den der Regelzyklus ohnehin holt. Es schaltet
  nichts, löst keine zusätzliche Abfrage bei Home Assistant aus und ist ohne `tariff_enabled` aus.
  Ungültige Daten (falsches Raster, Lücke, falsche Einheit, Zeitpunkt außerhalb der Kurve …) werden mit
  Grund angezeigt, nie durch Ersatzwerte überdeckt.

### Dokumentation — 12.10.2026 (Vertrag mit Data-Insight 0.2)

- Vertrag `contract_hems_data_insight` auf Version 0.2, wortgleich mit Skytech-Data-Insight: Das HEMS
  schreibt dort nur über geprüfte Datenbankfunktionen (`hems_sensor_sichern`, `hems_zuordnen`,
  `hems_messwerte_schreiben`, `hems_lauf_schreiben` …) statt direkt in Tabellen; Grund ist das
  Nachrechnen der Minutenwerte für Slot-Mittelwerte, die erst nach Slot-Ende vorliegen. Zugelassenes
  Netz `172.30.33.0/24`. Die Data-Insight-Seite ist implementiert, der HEMS-Client folgt (M6, P4).

### Dokumentation — 12.10.2026 (Vertrag mit Data-Insight)

- **Vertrag `contract_hems_data_insight` 0.1 (Entwurf)** wortgleich mit Skytech-Data-Insight:
  Verbindung über das interne Add-on-Netz (Host automatisch über den Supervisor), Rolle
  `skytech_hems` mit abschließend aufgezählten Rechten, vom HEMS verwaltete und in Data Insight
  gesperrte Sensoren, Rollen-Zuordnung für den Sensortausch, eigene `hems.*`-Messreihen sowie
  Prognose- und Preisläufe. Noch nicht implementiert. Verlinkt aus D-065, `architektur.md`,
  `roadmap.md` (M6, P1) und `contract/README.md`.

### Entfernt — 12.10.2026

- **Alte Netzlade-Helfer wirken nicht mehr (D-064, B-4 behoben).** `input_boolean.ems_<prefix>_netzladen_aktiv`
  und `input_number.ems_<prefix>_netzlade_leistung_w` werden nicht mehr gelesen. Bisher konnte
  `netzladen_aktiv: on` einen Speicher ohne SoC-Ziel und Zeitlimit aus dem Netz laden. Ein Speicher
  lädt jetzt ausschließlich aus PV-Überschuss, bei Hausdefizit nie. Stehen die Helfer noch in Home
  Assistant, bleiben sie wirkungslos und können gelöscht werden. Im Status entfallen das Feld
  `netzladen_aktiv` und der Sperrgrund „Netzladen aktiv“.

### Dokumentation — 12.10.2026 (dynamischer Strompreis)

- **Grundsatzentscheidung D-065:** Für den dynamischen Strompreis wertet das HEMS künftig Preis-,
  PV- und Verbrauchsprognose selbst aus, in einem eigenen Modul außerhalb des Regelzyklus, mit
  Datenhaltung in Skytech Data Insight. Noch nicht gebaut; Phasen in `roadmap.md` (neuer
  Meilenstein M6). Abgrenzung in `architektur.md`, Abschnitt 11 des AC-Speicher-Entwurfs und
  Speicher-Doku angepasst. Zugehörige Doku-Commits: Skytech-Energy-Pilot und Skytech-Data-Insight.

### Dokumentation — 12.10.2026

- **E3DC als HEMS-Speicher (D-063).** Die Doku beschreibt jetzt den tatsächlichen Anlagenstand:
  Der E3DC ist HEMS-Gerät `e3dc_speicher` (`class: battery`), angebunden über den E3DC-RSCP-Adapter
  des Battery-Providers, und nicht mehr Teil der Hausleistungsbilanz. Allgemein gilt: Die Bilanz
  enthält die Netzleistung plus Speicher, die das HEMS **nicht** regelt; ein geregelter Speicher
  darin zählte doppelt. Angepasst: README, `konfiguration.md`, `bekannte-luecken.md`,
  `datenmodell.md`, `roadmap.md`, `device_classes/battery.md` und `global.md`,
  `test-strategie.md`, Hinweise in D-040, D-044 und im Entwurf `erweiterung_ac_speicher_1.md`,
  Kommentar in der HA-Vorlage unter `erweiterungen/`, Feldbeschreibungen (de, en) und der
  Hinweistext zur Hausleistungsbilanz im Bereich „Konfiguration“. Kein Regelverhalten geändert.
  Zugehörige Doku-Commits: Battery-Provider, Energy-Pilot, Powerflow-Card (Kartenvertrag).

### Hinzugefügt — 07.10.2026

- **HEMS-Lebenszeichen (D-062).** Nach jedem Zyklus veröffentlicht das HEMS `sensor.skytech_hems_status`
  mit Zykluszähler und Zykluslänge. Wallbox- und Battery-Provider erkennen daran einen HEMS-Ausfall und
  stoppen ihr Gerät. Auch während der Notabschaltung wird es weiter veröffentlicht. Der Battery-Provider
  wertet es aus (Vertrag `contract_hems_battery_provider` Version 1.1: implementiert), ebenso der neue
  Wallbox-Provider (Vertrag `contract_hems_wallbox_provider`: implementiert, Hardware-Abnahme offen).
- **Wallbox ohne Istleistung fährt auf 0 A.** Ein Ampere-Gerät mit fehlender oder ungültiger Istleistung
  wird mit dem Grund „Istleistung ungültig“ aus der Regelung genommen und auf `0` gesetzt — wie ein
  Speicher mit ungültigem Sensor. Heizstäbe und andere Watt-Geräte bleiben unverändert.

### Dokumentation — 07.10.2026

- Vertrag zum Wallbox-Provider auf Version 1.1 überarbeitet: Betriebsart `HEMS`/`manuell`,
  HEMS-Lebenszeichen `sensor.skytech_hems_status` (Entwurf, im HEMS noch nicht umgesetzt),
  Phasenbetrieb, Befehlsfolge und Statuskennzeichnung je Abschnitt.
- Vertrag zum Battery-Provider auf Version 1.1: HEMS-Lebenszeichen als Entwurf ergänzt.
- Umsetzungsreihenfolge: `umsetzungsplan.md` im Repo Skytech-HEMS-Wallbox-Provider.

### Behoben — 07.10.2026

- **Phasenwechsel schreibt den Strom mit.** Bei einem Wechsel der Phasenanzahl (Ampere-Modus) blieb der
  Stromhelfer unverändert, wenn die Änderung kleiner als das Totband der neuen Phasenzahl war. Beispiel:
  1 Phase mit 16 A → 3 Phasen schrieb nur `anzahl_phase = 3`, der Strom blieb auf 16 A (11 kW statt 6 A).
  Der Strom wird jetzt bei jedem Phasenwechsel zusammen mit der Phase geschrieben. Regressionstests für
  beide Richtungen in `tests/test_run_cycle.py`. Gegenstelle: Wallbox-Provider
  (`contract/contract_hems_wallbox_provider/`).

### Dokumentation — 06.10.2026

- Gemeinsame Contract-Ablage mit einem Ordner je Projektpaar und aktualisierten Verweisen.
- Aktueller Austausch mit Energy-Pilot und Battery-Provider einschließlich bestehender Kompatibilitäts- und Betriebsgrenzen dokumentiert.
- Regel zur Pflege projektübergreifender Verträge in `AGENTS.md` verankert, damit KI-Assistenten sie automatisch beachten.


### Hinzugefügt

- **Steuerwerte ohne HA-Helfer (D-061).** Fehlt ein Helfer der Namenskonvention, ist er nicht
  verfügbar oder ungültig, lässt sich sein Wert jetzt direkt im Tab „Steuerung“ eingeben. Bisher
  stand dort nur „Helfer nicht gefunden“.
  - **Vorrang:** Ein gültiger HA-Helfer gilt immer. Erst danach greift der im HEMS eingegebene
    Wert, dann wie bisher das Add-on-Feld und der Default. Vorhandene Helfer werden weiter in
    Home Assistant geschrieben und nicht gespiegelt.
  - **Ausgenommen:** „EMS aktiv“, Freigabe, technische Freigabe, Zwang und Zwangsleistung gibt es
    nur als echten HA-Helfer — ein im HEMS gespeicherter Wert gibt nie ein Gerät frei.
  - **Speicherung:** in `/data/interne_werte.json`, sofort wirksam und über Neustarts hinweg.
    „Zurücksetzen“ löscht einen internen Wert wieder.
  - **Neuer Tab „Steuerung Info“:** zeigt je Wert, ob der HA-Helfer vorhanden ist, woher der
    wirksame Wert gerade kommt (HA-Helfer, HEMS-intern, Add-on-Wert, Default), welcher Wert gilt
    und wohin die Steuerung schreibt. Verwaiste interne Werte lassen sich dort löschen.
  - **Schnittstellen:** neue Endpunkte `GET/POST /api/internal_values` und
    `POST /api/internal_values/reset`; additiv im Status `global_entity_diagnostics`, `value` je
    Diagnose und Quelle `hems`, im Steuerschema `internal_editable` samt Eingabegrenzen.

- **Speicher überbrückt Überschussverbraucher (D-060).** Bricht die PV-Leistung plötzlich ein,
  regeln Heizstab, Wallbox oder Heizlüfter wegen Rampe, Mindestlaufzeit und Abschaltverzögerung
  nur langsam ab. Bisher kam diese Lücke aus dem Netz. Jetzt kann ein Speicher sie decken, bis
  das Gerät abgeregelt hat.
  - **Freischalten:** zwei neue, optionale HA-Helfer. Am Verbraucher
    `input_boolean.ems_<prefix>_aus_speicher_decken` („Aus Speicher decken") und am Speicher
    `input_boolean.ems_<prefix>_uberschussverbraucher_versorgen` („Überschussverbraucher
    versorgen"). Beide erscheinen im Tab Steuerung. Wirksam ist die Überbrückung nur, wenn beide
    auf `on` stehen; ein fehlender Helfer gilt als `off`, bestehende Anlagen verhalten sich
    unverändert.
  - **Verhalten:** Der Verbraucher regelt weiter normal ab, der Speicher läuft nicht dauerhaft in
    ihn hinein. Gedeckt wird nur die vom HEMS angeforderte Last, nie ein von Hand eingeschaltetes
    Gerät. Das Hausdefizit hat Vorrang, Grenze ist `soc_min_prozent`.
  - **Anzeige:** Die Kachel „Hausdefizit" nennt die Überbrückung, die Speicherkarte zeigt
    „Überbrückung Überschussverbraucher". Neue Statusfelder: `speicher_deckbar_w`,
    `verbraucherdefizit_w`, `aus_speicher_decken`, `uberschussverbraucher_versorgen`,
    `verbraucher_anteil_w`. `hausdefizit_anteil_w` enthält jetzt nur noch den Hausanteil.

- **Notabschaltung (D-059).** Neuer Tab „Notabschaltung“ im Ingress-Panel.
  - **Auslösen:** Eingetragen werden eine Entität, ein Operator (`=`, `≠`, `>`, `≥`, `<`, `≤`) und
    ein Sollwert, z. B. `binary_sensor.netz = off`. Die Bedingung wird jede Sekunde geprüft, eine
    Live-Prüfung zeigt schon vor dem Speichern, ob sie gerade zutrifft. Trifft sie zu, gehen
    sofort und ohne Ausnahme alle HEMS-Geräte auf 0 W bzw. aus – auch mit Zwang, ohne
    Mindestlaufzeit, Abschaltverzögerung oder Rampe. Danach laufen das Post-Cycle-Skript und die
    frei konfigurierbaren Zielzeilen, z. B. die Betriebsart eines Speichers zurück auf Automatik.
    Zielzeilen gibt es für `switch`, `input_boolean`, `light`, `fan` (an/aus), `select`,
    `input_select` (Option), `number`, `input_number` (Zahl), `button`, `input_button` und
    `script`.
  - **Danach still:** Das HEMS schreibt nichts mehr, nur fehlgeschlagene Befehle werden je Zyklus
    wiederholt. `unavailable`, `unknown` oder eine fehlende Entität lösen nicht aus.
  - **Merker und Quittierung:** Der Zustand überdauert Neustarts von Add-on, Home Assistant und
    Host; er liegt in `/data/notabschaltung.json`. Im Tab Status erscheint ein roter Alarmblock
    mit dem Button „Notabschaltung quittieren“; er ist gesperrt, solange die Bedingung zutrifft
    oder nicht prüfbar ist. `sensor.ems_notabschaltung_aktiv` (`on`/`off`) zeigt den Zustand in
    Home Assistant an.
  - **Hinweis:** Automationen, die HEMS-Helfer an echte Geräte weiterreichen, sollten diesen Sensor
    als Bedingung prüfen.
  - **Neue Optionen:** `emergency_condition_entity`, `emergency_condition_operator`,
    `emergency_condition_value`, `emergency_targets`.

- **Ladelimit-Sensor je AC-Speicher (D-057).** Nach jedem Regelzyklus schreibt das Add-on für
  jeden Speicher `sensor.ems_<prefix>_lade_limit_w` nach Home Assistant — z. B.
  `sensor.ems_e3dc_speicher_lade_limit_w`. Der Wert ist genau die maximale Ladeleistung, mit der
  das HEMS im selben Zyklus rechnet: Wechselrichtergrenze, gesenkt durch eine greifende Ladestufe,
  und `0 W`, wenn Laden gesperrt oder der SoC-Deckel erreicht ist. Greifende Stufe, WR-Grenze,
  Sperrgrund und SoC stehen als Attribute. Immer aktiv, keine neue Option.
- **Ladestufen für AC-Speicher (D-056).** Optional je Speicher beliebig viele Stufen aus
  `input_boolean.ems_<prefix>_ladestufe_<n>_aktiv`, `input_number.ems_<prefix>_ladestufe_<n>_soc_prozent`
  und `input_number.ems_<prefix>_ladestufe_<n>_max_ladeleistung_w`. Ab der SoC-Schwelle begrenzt
  eine eingeschaltete Stufe die maximale Ladeleistung; greifen mehrere, gilt das kleinste
  Maximum. Der Überschuss darüber geht an die nachrangigen Verbraucher. Gelesen wird ab Stufe 1
  bis zur ersten Lücke — ein fehlender oder ausgefallener Helfer beendet die Liste. Die
  Statuskarte zeigt die greifende Stufe in der Zeile „Limits" und einen Hinweis, wenn die Liste an
  einer unvollständigen Stufe abbricht; neuer Sperrgrund „Ladestufe begrenzt auf 0 W".
- **Einschaltverzögerung für binäre Geräte (D-054).** Neuer optionaler Helfer
  `input_number.ems_<prefix>_einschaltverzogerung_s` (Add-on-Fallback `on_delay_s`, Default `0`):
  Ein Binärgerät schaltet erst ein, wenn der Überschuss und alle übrigen Bedingungen so lange
  ununterbrochen erfüllt sind. Die Bedienfreigabe zählt nicht dazu — wird sie eingeschaltet,
  während die Bedingung schon lange genug anliegt, schaltet das Gerät sofort ein. Mindestauszeit
  läuft parallel, die Leistung bleibt in der Wartezeit reserviert. Status und Oberfläche zeigen
  die Restzeit; im Geräteformular gibt es das neue Feld „Einschaltverzögerung".

### Geändert

- **„Notabschaltung" heißt jetzt „Mehrfachabschaltung erlaubt".** Der alte Name klang nach
  Gefahr, die Funktion hebt aber nur das One-Change-Limit auf: Übersteigt das Defizit, was
  regelbare Geräte und Speicher sofort abregeln können, dürfen mehrere Binärgeräte im selben
  Zyklus umschalten. Verhalten unverändert, das Statusfeld bleibt `binary_immediate_off`. Die
  Pille im Status-Panel ist jetzt orange statt rot (neues Design-Token `--caution`, Klasse
  `.pill.caution`); der Schaltgrund im Debug-Log lautet „Mehrfachabschaltung".
- **Totzone um Null am Speicher nur beim Start aus Standby (D-058).** `umschalt_totzone_w`
  verhindert nur noch das Verlassen von `0 W` und einen Richtungswechsel auf ein kleines Ziel.
  Läuft der Speicher bereits, darf er in derselben Richtung unter die Totzone absenken. Beispiel
  Totzone 75 W: aus Standby bleibt ein Ziel von 45 W bei 0 W; läuft der Speicher mit 100 W, wird
  im nächsten Zyklus 45 W gesetzt. Mindeständerung, Regelzeiten und Mindestleistungen gelten
  unverändert.
- **Regelzeiten und Mindeständerung gelten ohne Ausnahme (D-055).** Das Zurücknehmen einer
  Speicher-Entladung wartet jetzt auf die Runter-Regelzeit und unterliegt der Mindeständerung.
  Bisher kam es jeden Zyklus und auch in Kleinstschritten durch, und der Entlade-Sollwert lief
  als Sägezahn. Die Ausnahme „bei Defizit sofort" entfällt: Auch bei Netzbezug senken Heizstab,
  Wallbox und Speicherladung nur im Takt ihrer Runter-Regelzeit und Schrittbegrenzung ab. Ein
  Start aus 0 wird erst ab der Mindeständerung geschrieben (vorher z. B. 0 → 2 W). Das Stoppen
  auf 0 und der Richtungswechsel am Speicher gehen weiterhin sofort durch.
- **`flow_icon` akzeptiert jedes Icon-Set.** Bisher musste das Symbol eines Geräts auf der Power
  Flow Card mit `mdi:` beginnen; eigene Icon-Sets wie `cli:` oder `phu:` waren damit
  ausgeschlossen. Geprüft wird jetzt nur noch die Form `satz:name` — ein fehlendes Präfix bleibt
  ein Feldfehler, weil die Karte ein solches Symbol stumm leer ließe.
- **„Force-Modus" heißt jetzt Fremdsteuerung.** Der Begriff für ein extern eingeschaltetes Gerät
  ohne HEMS-Anforderung wurde in Code-Kommentaren, Doku und Oberfläche umbenannt, damit `force`
  eindeutig den neuen Zwang bezeichnet. Verhalten unverändert.
- **`binary_total_w` und Flow-`runtime_active` präzisiert.** `binary_total_w` im Status zählt
  Zwangsgeräte nicht mit (ihre Last steckt bereits im Residual); `runtime_active` der Power Flow
  Card ist für ein Zwangsgerät `true` mit leeren `inactive_reasons`. Ohne Zwang-Helfer bleibt
  beides wie bisher.

### Behoben

- **Die Power Flow Card nennt jetzt die Freigabe, die tatsächlich fehlt.** Unter einem gesperrten
  Überschussverbraucher stand bisher immer „Technische Freigabe aus" — auch dann, wenn die
  technische Freigabe an war und nur die Bedienfreigabe fehlte. Sind beide aus, steht „Freigabe
  aus": der Schalter, den man selbst umlegt, wird zuerst genannt. Gilt für regelbare, binäre und
  Speichergeräte gleichermaßen.

### Hinzugefügt

- **Zwangsbetrieb je Gerät.** Mit dem neuen Helfer `input_boolean.ems_<prefix>_force` läuft ein
  regelbares oder binäres Gerät unabhängig vom PV-Überschuss — auch ohne Bedienfreigabe, bei
  Gerätemodus „aus", bei global ausgeschalteter Regelung und während einer Notabschaltung. Nur die
  technische Freigabe und ein kaputtes Schreibziel bleiben hartes Gate. Regelbare Geräte bekommen
  ihre Leistung aus `input_number.ems_<prefix>_force_leistung_w` (immer Watt, auch bei Ampere-
  Geräten; geklemmt auf die technischen Grenzen; fehlend oder 0 = Zwang unwirksam) und schreiben
  sie sofort ohne Rampe und Totband. Endet der Zwang, folgt die Anforderung sofort: ohne
  Überschuss geht das Gerät im selben Zyklus aus bzw. auf 0 W — ohne Mindestlaufzeit,
  Abschaltverzögerung und Rampe; mit Überschuss übernimmt sofort die Normalregelung. Nach einem
  Zwang-Aus darf der Pool das Gerät ohne Mindestauszeit wieder einschalten. Ein Zwangsgerät nimmt
  nichts aus dem Pool, wird nicht in ihn zurückgerechnet und zählt nicht gegen Kaskade oder
  One-Change-Limit; seine Last gilt als
  Hausverbrauch und wird vom AC-Speicher gedeckt. Der Status trägt `force_requested`,
  `force_active`, `force_blocked_reason` und `force_w`; die Statuskarte zeigt „Zwang" bzw. „Zwang
  unwirksam" mit Grund, der Steuerung-Tab beide Helfer, die Power Flow Card additiv `zwang`.
  Beide Helfer sind optional und müssen wie alle anderen in Home Assistant angelegt werden.
  Entscheidung D-053.
- **Eigenes Icon und Logo im Supervisor.** Das Add-on erscheint jetzt mit dem Skytech-HEMS-Marken-
  icon statt des bisherigen Platzhalters, u. a. im Add-on-Store und auf der Übersichtsseite.
- **Farbe des Freigabe-Rings der Power Flow Card einstellbar.** Der Ring um ein freigegebenes
  Gerät ist standardmäßig weiß; im Panel unter „Flow Card" lässt sich dafür ein beliebiger
  CSS-Farbwert hinterlegen. Leer lassen ergibt den weißen Standardwert. Der graue gestrichelte
  Ring eines gesperrten Geräts ist davon unabhängig.
- **Wählbarer Geltungsbereich der geschützten Mindestleistung.** Unter „Konfiguration → Globale
  Einstellungen" legt `protected_minimum_scope` fest, ob der Schutz wie bisher nur gegenüber
  Binärverbrauchern (`binary_only`, Standard) wirkt oder zusätzlich die Verteilung regelbarer
  Verbraucher steuert (`binary_and_controllable`). Im erweiterten Modus erhalten regelbare Geräte
  ihre geschützte Mindestleistung in Prioritätsreihenfolge, bevor freie Leistung bis zu den
  technischen Obergrenzen verteilt wird. Sockel ist dabei genau der Helferwert: Stehen 500 W in
  `geschutzte_mindestleistung_w`, teilt der Durchlauf 500 W zu. `reserve_w` und der globale Puffer
  gehen nicht ein — sie bleiben Reservierung gegenüber Binärgeräten und werden nie zum Sollwert.
  Bei sinkendem Pool fällt erst Leistung oberhalb der Sockel weg, danach
  der niedrigste Teilnehmer unter seinen Sockel; Binärgeräte behalten ihren Zeitschutz.
- **Navigationsziele für die Power Flow Card.** Je Knoten — Erzeugung, Netz, Haus, Übriges Haus,
  Batterie und je Gerät — lässt sich eine Dashboard-Ansicht hinterlegen, auf die ein Klick auf der
  Karte springt. Ohne Ziel öffnet der Klick wie bisher den More-Info-Dialog.
  - Im Panel unter „Flow Card" steht dafür ein **Auswahlfeld** mit allen Dashboards und ihren
    Ansichten. Die Liste holt das Add-on über den neuen Endpunkt `GET api/flow/dashboards`.
  - Dafür spricht das Add-on erstmals **WebSocket** mit Home Assistant (D-049): die
    Lovelace-Konfiguration gibt es nur über `lovelace/dashboards/list` und `lovelace/config`,
    einen REST-Endpunkt dafür gibt es nicht. Die Abfrage liegt außerhalb des Regelpfads und wirft
    nie; fällt sie aus, wird das Feld ein Textfeld.
  - Strategie-Dashboards und YAML-Dashboards liefern keine Ansichtsliste. Sie erscheinen mit einer
    Warnung; ein Pfad lässt sich dort von Hand eintragen.
  - Zulässig ist nur ein Pfad innerhalb dieser Instanz. `http://…` und `javascript:…` werden
    abgelehnt — geprüft im Add-on **und** noch einmal in der Karte.

### Behoben

- **Das Add-on ließ sich ohne einen Wert für die Batteriekapazität der Flow Card nicht starten.**
  Die Option hatte als einzige im Manifest den Default `null`; die Schemaprüfung des Supervisors
  sieht darin einen Schlüssel ohne Wert und verlangt eine Eingabe, obwohl das Feld optional ist.
  Die Option entfällt ersatzlos — die Kapazität wurde für nichts gebraucht und war reine Anzeige,
  die die Karte nie gezeichnet hat. Bestehende Konfigurationen dürfen den Schlüssel behalten, er
  wird ignoriert. Ein Test stellt sicher, dass künftig **keine** Option den Wert `null` trägt.

### Hinzugefügt

- **Erzeugung: Systemleistung und einzelne Strings nebeneinander.** Jede Zeile unter „Erzeugung"
  hat neu den Schalter „In Summe". Nur gehakte Zeilen zählen in die Erzeugungsleistung; die
  übrigen erscheinen auf der Karte als Aufschlüsselung unter dem Knoten. Damit lassen sich der
  Sensor für die Anlagenleistung **und** die Sensoren der einzelnen Strings eintragen, ohne dass
  beides zusammengezählt wird — das zeigte sonst die doppelte Erzeugung. Bestehende Zeilen ohne
  den Schalter zählen weiter mit, das Verhalten ändert sich für sie nicht.
- Eine Entität, die bereits als Netzsensor eingetragen ist, wird als Erzeugung nun abgelehnt.
  Netzleistung ist keine Erzeugung; die Karte rechnet daraus die Hausbilanz und kam auf Unsinn.
- **Kartendaten für die Skytech Power Flow Card (D-046, D-047).** Ist die Veröffentlichung
  eingeschaltet, schreibt das Add-on nach jedem Regelzyklus zwei Anzeige-Sensoren nach Home
  Assistant. Aus ihnen baut sich die Lovelace-Karte vollständig selbst auf — im Dashboard genügt
  `type: custom:skytech-power-flow-card`, es wird dort keine einzige Entität verdrahtet. Ein im
  HEMS neu angelegtes Gerät erscheint innerhalb eines Zyklus auf der Karte, ein umbenanntes
  behält seine Position.
  - `sensor.skytech_hems_flow_config` trägt Layout, Anlagenwerte und die Geräteliste als reine
    **Verweise** auf HA-Entitäten. Die Karte löst sie selbst auf und aktualisiert dadurch im Takt
    von Home Assistant statt im Regelintervall. Geschrieben wird nur bei geänderter Revision oder
    wenn die Entität nach einem HA-Neustart fehlt.
  - `sensor.skytech_hems_flow_status` trägt die Kennzahlen des letzten Zyklus und je Gerät einen
    Rückfallwert, falls ein Direktsensor ausfällt. Ein unbrauchbarer Messwert wird nie zu `0` —
    eine fehlende Messung sieht sonst aus wie ein ausgeschaltetes Gerät.
  - Neue Anlagenwerte unter `flow_*`: PV-Sensoren (werden summiert), Netz wahlweise signiert oder
    als getrennte Sensoren, optional die Hausleistung sowie der Hausspeicher mit Ladestand und
    Kapazität. Dazu die Anzeigeoptionen Überschrift, W/kW-Schwelle, Animation und Hausknoten.
  - Je Gerät neu: `flow_show`, `flow_icon` und `flow_color`. Sie ändern ausschließlich die
    Darstellung; ein geändertes Icon schaltet kein Gerät ab (D-048).
  - Neuer Diagnoseendpunkt `GET api/flow/preview` zeigt beide Nutzlasten und je Verweis, ob er
    gerade trägt.
  - Die Konfigurationsentität trägt zusätzlich das Regelintervall. Ohne diesen Wert könnte die
    Karte nicht beurteilen, ab wann ihre Statusdaten veraltet sind — die Regel stand im Vertrag,
    die Größe dazu fehlte. Additiv, ohne Sprung der Schemaversion.
  - Neuer Sidebar-Bereich „Flow Card" im Panel: Veröffentlichung ein- und ausschalten, Erzeugung,
    Netz, Haus und Batterie pflegen, je Gerät Sichtbarkeit, Symbol und Farbe setzen, dazu die
    Anzeigeoptionen. Die Vorschau zeigt auf Knopfdruck, welcher Verweis gerade trägt und welcher
    nicht.
  - Rein additiv: ohne `flow_publish: true` wird keine einzige Entität geschrieben, und eine
    Bestandsanlage ohne `flow_*`-Optionen verhält sich unverändert. Empfehlung: beide Entitäten
    vom `recorder` ausschließen, solange keine Historie gewünscht ist.
- **Formel-basierte Sensorwerte für Überschuss und Hausleistungsbilanz (D-045).** Neuer
  Sidebar-Bereich „Sensoren" mit den Tabs „Überschuss" und „Hausbilanz": beliebig viele benannte
  HA-Entitäten kombinieren und in einem eingeschränkten Python-Ausdruck zu `ueberschuss` bzw.
  `hausbilanz` verrechnen. Ein „Testen"-Button führt den Entwurf live gegen den aktuellen
  HA-Schnappschuss aus, bevor gespeichert wird.
  - Liefert die Formel einen gültigen Wert, ersetzt sie die konfigurierte Einzel-Entität
    vollständig; sonst greift unverändert der bisherige Sensor. Welche Quelle gerade wirkt, steht
    neu als `residual_source`/`battery_residual_source` in `/api/status` und wird im
    Sensoren-Formular sowie auf der Status-Seite angezeigt.
  - Ausführung über einen selbstgebauten AST-Whitelist-Interpreter (`app/formula.py`, reine
    Stdlib, keine neue Abhängigkeit) — keine Schleifen, Imports, Funktionsdefinitionen oder
    Attributzugriffe möglich; ein Fehler in der Formel bricht einen Regelzyklus nie ab.
  - Rein additiv: ohne gepflegte Formel ist das Verhalten jeder Bestandsanlage unverändert, keine
    Migration nötig. Ergänzt die externe HA-Vorlage aus D-044, ersetzt sie nicht.
- **Optionaler Ist-Leistungssensor bei binären Geräten.** Neues Add-on-Feld `power_actual_entity`
  (`class: binary`): Entity-ID eines Sensors mit der tatsächlichen Ist-Leistung. Rein optional und
  ohne jede Wirkung auf Pool-Reservierung, Hysterese oder Zeitschutz — reine Datenquelle für
  spätere Ausbaustufen. Ist der Sensor konfiguriert und liefert er einen gültigen Wert, erscheint
  er zusätzlich als `power_actual_w` in `/api/status`.

## [2.0.0] - 22.08.2026

### Behoben

- **Speichern aus der Ingress-Konfiguration scheiterte mit `HTTP 403`.** Das Manifest verwendete
  `hassio_role: default`, obwohl diese Rolle nur Supervisor-Informationsaufrufe erlaubt. Das Add-on
  fordert jetzt die für Optionsvalidierung, Speichern und Neustart erforderliche Manager-Rolle an.
  Ein 403 erklärt außerdem verständlich, dass eine ältere Installation aktualisiert oder neu
  gebaut werden muss. Bereits beim Start übersprungene Geräte bleiben bis zum erfolgreichen
  Speichern und Neustart bewusst als Laufzeitstatus sichtbar.

### Migration bestehender Anlagen

1. **Regelbare Geräte** brauchen sechs neue Felder: `technical_minimum`, `technical_maximum`,
   `increase_delay_s`, `decrease_delay_s`, `maximum_step_change` und `minimum_step_change` — in der
   zu `output_unit` passenden Einheit, also bei einer Wallbox in **Ampere**. `technical_maximum`
   muss größer als `0` sein.
2. **Binäre Geräte** brauchen fünf neue Felder: `power_w` (größer als `0`), `on_reserve_w`,
   `min_runtime_s`, `min_offtime_s` und `off_delay_s`.
3. **AC-Speicher** brauchen die direkten Wattwerte `available_charge_power_w` und
   `available_discharge_power_w` (jeweils mindestens `0`). Die zuvor geplanten Felder
   `available_charge_power_entity` und `available_discharge_power_entity` entfallen. Optional,
   aber empfohlen: `soc_max_hysteresis_percent` (Default `2`) und
   `direction_switch_delay_s` (Default `5`). Neue Speicherformulare lassen die beiden
   Leistungswerte bewusst leer und markieren sie bis zur Eingabe als Pflichtfehler.
4. Ein Gerät ohne diese Felder wird beim Start **nicht registriert**. Es verschwindet nicht:
   `/api/status` führt es unter `inactive_devices` samt Feldfehlern auf, und die Konfigurationsseite
   zeigt sie direkt am betroffenen Feld.
5. **Löschbar** sind danach die sieben entfallenen Speicher-Helfer (siehe „Entfernt"). Beim
   regelbaren Gerät bleibt `min_umschaltzeit_s` als Phasenwechsel-Sperre erhalten.
6. Die Add-on-Optionen lassen sich jetzt im Ingress-Panel unter **Konfiguration** pflegen —
   dieselbe Quelle, die auch die native Add-on-Seite schreibt.
7. **AC-Speicher** brauchen zusätzlich `battery_residual_power_entity`: eine `sensor.<name>`-
   Entity für die signierte Hausleistungsbilanz (negativ = Unterdeckung, positiv = Einspeisung).
   Der Sensor muss Netzleistung und E3DC-Batterieleistung zusammenführen. Ohne ihn bleiben
   AC-Speicher nach dem Neustart sicher in `standby`; Laden und übrige Verbraucher verwenden
   weiterhin `residual_power_entity`.

### Hinzugefügt
- **Separate Hausleistungsbilanz für AC-Speicher (D-044).** Die globale Add-on-Option
  `battery_residual_power_entity` steuert ausschließlich die Entladeplanung: negativ =
  Netzbezug/Unterdeckung, positiv = Einspeisung. Sie führt Netzleistung und E3DC-Batterieleistung
  zusammen, während der bestehende Überschuss-Sensor unverändert für PV-Laden und Verbraucher
  bleibt.
  - Das HEMS zieht die bereits gemessene AC-Entladung aus der Bilanz heraus, rechnet gemessene
    HEMS-Lasten zurück und zieht `input_number.ems_ac_speicher_entlade_abschlag_w` einmal für die
    gesamte Speicherflotte ab.
  - Ein fehlender, `unknown`, `unavailable` oder nicht numerischer Bilanzwert schickt alle
    AC-Speicher aktiv auf `0 W` und `standby`, löst aber keinen Hard-Lockout der Verbraucher aus.
  - Ingress-Konfiguration, native Add-on-Übersetzungen, Statusvertrag und Steuerungsschema
    zeigen die zusätzliche Entity und ihren Zustand. Die HA-Template-Vorlage und die Tests
    bilden die drei geprüften `700-W`-Fälle für E3DC und AC-Speicher ab.
- **Doppelte Fallback-Auflösung mit Ursache und Quelle.** `StateProxy` kann jetzt zwischen
  `missing` (Entity-ID im HA-Schnappschuss nicht vorhanden), `unavailable` (Entität da, State
  `unknown`/`unavailable`/`null`), `invalid` (State da, aber falscher Typ, nicht endlich oder
  außerhalb eines zwingenden Bereichs) und `valid` unterscheiden. Jeder aufgelöste Wert meldet
  zusätzlich seine Quelle: `ha`, `addon` oder `internal`. Die neuen Methoden `has()`,
  `availability()`, `resolve_number()`, `resolve_bool()` und `resolve_select()` sind ab sofort der
  einzige Weg, einen HA-State in einen Regelwert zu verwandeln.
  - **Ein gültiger Wert `0` wird nie mehr verworfen.** Wahrheitswert-Ausdrücke wie
    `wert or fallback` konnten eine ausdrücklich eingetragene Null nicht von „kein Wert"
    unterscheiden. Zahlen laufen zusätzlich durch `math.isfinite`, damit `NaN` und `±inf` nicht als
    Regelgröße in die Anlage gelangen.
  - **Fehlend und ausgefallen sind trennbar.** `resolve_bool()` kennt dafür einen eigenen
    `missing_fallback` — eine gar nicht angelegte Freigabe darf anders behandelt werden als eine
    ausgefallene.
- **Status- und Steuerungsseite zeigen die neuen Diagnosen.**
  - Die Statusseite unterscheidet jetzt sichtbar drei Fälle: keine Freigabe (`eligible`),
    technisch nicht regelbar (`runtime_active`, mit dem Grund im Klartext und der bereinigten
    Schreibfehlermeldung) und beim Start übersprungen. Übersprungene Einträge stehen in einem
    eigenen Abschnitt mit ihren Feldfehlern — ausdrücklich **ohne** erfundene Leistungs-, SoC-
    oder Schaltwerte.
  - Ein global nicht aktivierter Regelmodus wird als solcher benannt, statt wie ein normaler
    Modus auszusehen.
  - Der SoC-Balken der Speicherkarte trägt nur noch Minimum und Ladeschluss; die Limit-Zeile
    zeigt die statischen Wattgrenzen aus der Add-on-Konfiguration.
  - Die Steuerungsseite markiert je Helfer, ob gerade der HA-Wert, der Add-on-Wert oder ein
    interner Default wirkt. Bei einem Helfer mit Add-on-Fallback war das vorher nicht erkennbar.
  - Der Energy Pilot zeigt `lade_max_w` und `entlade_max_w` nicht mehr an. Die HA-Entitäten
    dürfen in einer Bestandsanlage weiterleben; sie anzuzeigen behauptete aber, sie wirkten noch.
- **Neuer Bereich „Konfiguration" in der Oberfläche.** Globale Einstellungen und Geräte lassen
  sich jetzt bedienbar pflegen, statt nur im YAML-Editor der Add-on-Seite.
  - **Geräteliste** mit Klasse, Name, Präfix, erlaubten Modi, Validität, Laufzeitstatus,
    Bearbeiten, Löschen und Hoch/Runter. Die Reihenfolge bleibt erhalten — sie entscheidet bei
    gleicher Priorität.
  - **Ein Formular für Anlegen und Bearbeiten**, mit bedingten Abschnitten je Geräteklasse. Ein
    leeres `allowed_modes` wird als **Nur Energy Pilot** gekennzeichnet, Pflichtfelder sind am
    Label markiert, und Server-Feldfehler stehen direkt am betroffenen Feld.
  - **Entitätsauswahl mit Suche** aus dem laufenden HA-Schnappschuss, gefiltert nach Domain. Ein
    gespeicherter Wert, den es gerade nicht gibt, wird mit Warnung angezeigt statt gelöscht.
  - **Abgeleitete HA-Helfer mit Zustand:** vorhanden, fehlt, nicht verfügbar, ungültig oder
    Schreiben fehlgeschlagen — dazu, ob gerade der HA-Wert, der Add-on-Wert oder ein interner
    Default wirkt.
  - **Drei getrennte Aktionen** in einer klebrigen Leiste: Speichern, Neu starten sowie als
    einzige Primäraktion Speichern und neu starten. Ungespeicherte Änderungen sind sichtbar, warnen
    vor Navigation und Neuladen und werden vor einem Neustart erst nach Bestätigung verworfen.
    Nach reinem Speichern bleibt sichtbar, dass die laufende Regelung erst nach einem Neustart
    wechselt.
  - Wird ein globaler Regelmodus deaktiviert, nennt die Oberfläche die betroffenen Geräte und
    entfernt ihn erst nach Bestätigung aus deren `allowed_modes`.
- **Add-on-Optionen sind jetzt aus dem Ingress-Panel heraus pflegbar.** Neue Endpunkte
  `GET /api/config`, `GET /api/config/entities`, `POST /api/config/validate`, `PUT /api/config`,
  `POST /api/config/restart` und `POST /api/config/save-and-restart`. Geschrieben wird
  ausschließlich über die Supervisor-API (`http://supervisor/addons/self/…`) — **dieselbe Quelle**,
  die die native Add-on-Seite bedient. Es gibt keine zweite Konfigurationsdatei und kein direktes
  Schreiben nach `/data/options.json`; die Datei wird nur noch gelesen.
  - **Revisionsschutz.** Ein Hash über die **rohen** gespeicherten Optionen erkennt auch eine
    Änderung an einem Feld, das diese Oberfläche gar nicht anzeigt. Wurde zwischenzeitlich an
    anderer Stelle gespeichert, antwortet der Server mit `409` statt die fremde Änderung zu
    überschreiben. Beim Speichern werden die bekannten Felder in die **frisch gelesenen** rohen
    Optionen gemischt, damit unbekannte künftige Top-Level-Felder erhalten bleiben.
  - **Speichern und Neustarten sind getrennt.** Speichern startet nie neu; `restart_required`
    zeigt an, dass die laufende Regelung noch mit dem alten Stand arbeitet. Vor einem Neustart
    werden geänderte oder gelöschte Altgeräte über ihre **alten** Schreibziele sicher deaktiviert
    (`controllable` → `0`, `binary` → `off`, `battery` → erst `0 W`, dann `standby`). Schlägt das
    fehl, wird **nicht** neu gestartet — bei „Speichern und neu starten" bleibt die Konfiguration
    dann gespeichert, und die Antwort benennt diesen Teilstatus ausdrücklich.
  - **`instance_id` in `/api/status`.** Eine je Prozessstart neue Kennung; erst eine andere
    `instance_id` gilt als abgeschlossener Neustart. Eine sehr kurze Unterbrechung sähe sonst wie
    ein erfolgreicher Neustart aus.
  - **Nur-Lese-Modus ohne Supervisor.** Läuft das Add-on außerhalb von Home Assistant, ist die
    Konfiguration weiterhin sichtbar, `can_save` und `can_restart` sind `false` und die Oberfläche
    erklärt warum. Es wird nie vorgetäuscht, ein Schreibvorgang sei gelungen.
  - `config.yaml` erhält dafür `hassio_api: true`, ausdrücklich `hassio_role: manager` für die
    Supervisor-Schreibaufrufe und `panel_admin: true`.
- **Zentrales Konfigurationsmodell `app/configuration.py`.** Normalisierung, Validierung mit
  Feldpfaden (`devices[2].technical_maximum`) und deutschen Meldungen, stabiler Parser und
  Serializer für Modus-Listen, Eindeutigkeitsprüfung von Gerätename und Präfix, kanonischer
  Revisions-Hash über die rohen Optionen und der Diff, der vor einem Neustart sagt, welche alten
  Geräte sicher zu deaktivieren sind. Die gemischte Objektliste im Supervisor-Schema kann keine
  bedingten Pflichtfelder je Geräteklasse ausdrücken — die Anwendung ist deshalb die autoritative
  Validierung, und Oberfläche wie Controller bekommen dieselbe Antwort auf „ist dieser Eintrag
  gültig".
- **Verpflichtende Add-on-Fallbacks für `controllable` und `binary`.** Ein regelbares Gerät bringt
  jetzt `technical_minimum`, `technical_maximum`, `increase_delay_s`, `decrease_delay_s`,
  `maximum_step_change` und `minimum_step_change` mit, ein binäres `power_w`, `on_reserve_w`,
  `min_runtime_s`, `min_offtime_s` und `off_delay_s`. Die gleichnamigen HA-Helfer bleiben optional
  und haben bei einem gültigen State weiterhin Vorrang; fehlt der Helfer, fällt oder ist er
  unbrauchbar, greift der konfigurierte Wert. Bisher lief ein Gerät ohne seine Helfer still mit
  Nullwerten weiter — ein binäres Gerät mit `leistung_w = 0` machte die Pool-Rechnung fachlich
  unbrauchbar, ohne dass irgendwo etwas zu sehen war.
  - Die Werte eines Ampere-Geräts liegen in **Ampere**, nicht in Watt; die Umrechnung über
    Phasenzahl × Spannung erfolgt erst danach.
  - `phase_switch_delay_s` behält seine eigene Kette HA → Add-on → intern, verwirft aber keine
    gültige `0` mehr: sie bedeutet jetzt „keine Sperrzeit" statt „nimm den Default".
- **Globale Option `available_modes`.** Sie legt fest, welche der drei normalen Regelmodi
  (`manuell`, `nur_heizen`, `nur_laden`) in dieser Anlage überhaupt verwendet werden; Default sind
  alle drei, Bestandsanlagen verhalten sich also unverändert. `devices[].allowed_modes` muss eine
  Teilmenge davon sein. Meldet `input_select.ems_regelmodus` einen normalen, nicht aktivierten
  Modus, bleibt der Zyklus sicher inaktiv; der rohe HA-State bleibt als `global_mode` sichtbar und
  `global_mode_configured: false` nennt die Ursache. Die Optionen des HA-Helfers legt oder ändert
  das Add-on weiterhin nicht.
- **Ein leeres `allowed_modes` ist ein unterstütztes Gerät.** Es bedeutet **Nur Energy Pilot**:
  normale Nutzerregeln aktivieren das Gerät nie, der Energy Pilot erreicht es weiterhin. Fehlt das
  Feld ganz, gilt wie bisher `manuell`.
- **`inactive_devices` im Status.** Geräteeinträge mit fehlenden oder unbrauchbaren Pflichtfeldern
  werden beim Start nicht instanziiert, verschwinden aber nicht mehr in einer Log-Zeile: sie stehen
  mit Geräte-ID, Klasse, Label und konkreten Feldfehlern in `/api/status`. Für sie werden
  ausdrücklich **keine** Ist-, SoC- oder Schaltwerte erfunden, und sie beeinflussen den Pool nicht.
- **`entity_diagnostics` je Gerät.** `{entity_id: {role, state, source}}` beantwortet je gelesener
  Entität, welcher Wert gerade wirkt und warum nicht der aus Home Assistant.

- **Geräteklassen-Referenz unter `docs/device_classes/`.** Je eine Seite für `controllable`,
  `binary`, `battery` und globale Werte dokumentiert den tatsächlichen HA-Lese-/Schreibvertrag,
  Pflichtfelder der Add-on-Konfiguration, externe Entitätszuordnungen, Defaults und echte
  Add-on-Fallbacks. Die Prüfung hat außerdem B-4 sichtbar gemacht: Die reservierte
  Netzlade-Schnittstelle ist entgegen der bisherigen Dokumentation nicht hart gesperrt und muss
  bis zur vollständigen Implementierung deaktiviert bleiben.
- **AC-gekoppelte Speicher als eigene Geräteklasse (D-040, 1.1.0 → 1.2.0).** Mit
  `class: battery` verwaltet das HEMS jetzt auch Batteriespeicher: geladen wird aus
  PV-Überschuss und in derselben Prioritätsreihenfolge wie jeder andere Verbraucher, entladen
  wird zur Deckung des **normalen Hausverbrauchs** — ausdrücklich nicht für Heizstab, Wallbox
  oder Heizlüfter. Der Heizstab läuft damit nie aus der Batterie.
  - **Der Pool wird bereinigt, bevor er verteilt wird.** Ein Speicher ist der erste Teilnehmer,
    der den Messwert verfälscht, auf dem das HEMS aufbaut: seine Entladung erhöht den
    Überschuss-Sensor, ist aber kein Überschuss. `residual_bereinigt_w` zieht die gemessene
    Entladung ab; erst darauf laufen Pool und Verbraucher-Defizit. Ohne das läse das HEMS die eigene
    Entladung als Überschuss, schaltete Verbraucher zu — und der Speicher wäre in einem Zyklus
    leer.
  - **Das Hausdefizit stammt aus der separaten Bilanz.** `gemessene_last_w` rechnet alle
    HEMS-Lasten zurück; ein von Hand eingeschalteter Heizstab bleibt damit Überschussverbraucher
    und wird vom Speicher nicht gedeckt. Pool und Hausdefizit können diagnostisch gleichzeitig
    positiv sein; ein einzelner signierter Sollwert verhindert trotzdem gleichzeitiges Laden und
    Entladen.
  - **Getrennte Lade- und Entladepriorität.** `prioritat` gilt fürs Laden,
    `entlade_prioritat` fürs Entladen. „Lade mich zuletzt, entlade mich zuerst" ist damit
    konfigurierbar — mit einer Zahl wäre es nicht ausdrückbar.
  - **Ausgabe: ein signierter Sollwert plus Betriebsart.**
    `input_number.ems_<prefix>_anforderung_leistung_w` trägt „+ laden / − entladen",
    `input_select.ems_<prefix>_anforderung_betriebsart` die Betriebsart. Die Übersetzung nach
    Modbus oder MQTT macht eine HA-Automation, nicht das Add-on. **Der Zahlen-Helfer braucht ein
    negatives Minimum**, sonst klemmt Home Assistant jede Entladeanforderung auf 0.
  - **SoC-Grenzen mit Drosselband und Hysterese**, statische Leistungsgrenzen in der
    Add-on-Konfiguration, Totzone um Null, Sperrzeit nach Richtungswechsel und
    eine asymmetrische Entladerampe: ein echter Lastabwurf wird sofort zurückgenommen, eine
    kleine Abweichung gedämpft — sonst wird aus Sensor-Versatz ein Grenzzyklus.
  - **Der sichere Zustand wird aktiv geschrieben.** Bei Lockout, fehlender Freigabe oder
    unbrauchbaren Messwerten schreibt das HEMS `0 W` und `standby`, statt den letzten Sollwert
    stehen zu lassen. Ein Speicher ohne gültigen Leistungsmesswert fällt aus der Regelung, die
    übrigen laufen weiter.
  - **Neue Statuskacheln und eine Speicherkarte** in der Oberfläche: Speicher netto,
    kapazitätsgewichteter SoC-Schnitt und Hausdefizit, dazu ein Ladezustandsbalken mit Markern
    für Minimum, Notstromreserve und Ladeschluss. Läuft ein HEMS-Gerät fremdgesteuert, benennt
    die Hausdefizit-Kachel den ausgenommenen Betrag — sonst sähe das im Energiedashboard wie ein
    Regelfehler aus.
  - **Ohne konfigurierten Speicher bleibt das Verhalten unverändert.** `netz_support_w` ist
    dann 0, die Bereinigung eine Identitätsoperation und die Entladeplanung läuft über eine
    leere Liste. Abgesichert durch `test_pool_ohne_speicher_unveraendert` und die Property P7.
  - Neue Add-on-Optionen `speicher_in_residual_enthalten` (Default `an`) und
    `battery_residual_power_entity`; die zweite ist bei AC-Speichern ein Pflichtfeld.
- **Versionierter Gerätevertrag für den Energy Pilot (D-039, 1.0.25 → 1.1.0).**
  `/api/device_controls_schema` bleibt in seiner bisherigen Listen-/Gruppenform kompatibel und
  ergänzt Geräteklasse, Entitätspräfix, Einheit, erlaubte Modi, Überschuss-Regelprinzip,
  Istleistungs- beziehungsweise Schaltentität und HEMS-Anforderung. Jedes `ems_*`-Item trägt nun
  einen stabilen Schlüssel, Datentyp, Einheit, semantische Rolle und die Angabe, ob es für die
  Planung relevant ist. Damit muss Energy Pilot keine Entity-Suffixe mehr erraten und kann
  Regelparameter aus dem KI-Kontext heraushalten.
- **Atomare, ablaufende EP-Vorschläge.** HEMS akzeptiert einen `sensor.ep_*_vorschlag` nur noch,
  wenn `sensor.ep_plan_commit` dieselbe `plan_id` und ein aktuelles Zeitfenster bestätigt.
  Fehlende, fehlerhafte, teilweise geschriebene oder abgelaufene Vorschläge fallen feldweise
  auf den Nutzerwert zurück. `/api/status` zeigt je Gerät den Diagnosewert
  `ep_proposal_status`; die bestehende Moduslogik bleibt unverändert.

### Geändert
- **Der Speichervertrag ist deutlich schmaler (BRECHEND).** Die physische Grenze eines AC-Speichers
  kommt jetzt ausschließlich aus den beiden verpflichtenden Wattwerten
  `available_charge_power_w` und `available_discharge_power_w` in der Add-on-Konfiguration.
  Dafür werden keine HA-Sensoren gelesen.
  - **Getrennte Grenzen.** Ein Wert `0` sperrt nur die jeweilige Richtung bewusst. Fehlende,
    negative oder nicht endliche Werte machen den Geräteeintrag ungültig.
  - **Harte Obergrenze.** Die Rampe darf einen Sollwert nie über den konfigurierten Wert führen.
  - **Kein SoC-Taper mehr.** Innerhalb der SoC-Grenzen ist allein der konfigurierte Wert
    maßgeblich, an der Grenze wird die Richtung `0`.
- **`max_anderung_pro_schritt_w` beim Speicher ist optional.** Ohne gültigen Wert gibt es keine
  Schrittbegrenzung und das Ziel wird unmittelbar erreicht. Intern ist das ein echtes „kein Limit",
  kein magischer Großwert — im Status steht deshalb nirgends `Infinity`.
- **Speicher-Reserve fällt auf 50 W statt 0 W.** Eine vorhandene Entität mit gültiger `0` setzt den
  Puffer weiterhin bewusst ab.
- **`laden_erlaubt` und `entladen_erlaubt` trennen fehlend von ausgefallen.** Eine gar nicht
  angelegte Freigabe heißt „erlaubt" — wer den Schalter nie angelegt hat, will keine zusätzliche
  Sperre. Eine vorhandene Entität mit `unknown`, `unavailable` oder unbrauchbarem State heißt
  dagegen „gesperrt": ein ausgefallener Schalter ist kein Grund weiterzuregeln.
- **Gerätename und effektives Entitätspräfix müssen eindeutig sein.** Zwei Geräte mit demselben
  Präfix schrieben bisher unbemerkt auf dieselben HA-Helfer.
- **`/api/status` liefert die Zwischengrößen der Pool-Rechnung mit.** Neu sind
  `residual_bereinigt_w`, `netz_support_w`, `hems_last_w`, `hems_last_gemessen_w`, `pool_roh_w`,
  `entlade_basis_w` und `hausdefizit_w`. Rein additiv — bestehende Felder ändern weder Namen noch
  Bedeutung. Für Planer wichtig: Regelentscheidungen beziehen sich jetzt auf
  `residual_bereinigt_w`, nicht mehr auf `residual_w`.
- **`current_deficit_w` rechnet gegen den bereinigten Überschuss.** Ohne diese Änderung
  verschwände das Defizit, sobald ein Speicher die Hauslast deckt — und die Verbraucher liefen
  faktisch aus der Batterie. Ohne Speicher ist der Wert unverändert.
- **Neue Weboberfläche (React + TypeScript + Vite).** Die Bedienung ist dieselbe
  geblieben, nur besser: Aus den drei Tabs sind drei Seiten mit eigener Adresse
  geworden (Status, Steuerung, Energy Pilot), die Navigation sitzt links und
  fährt auf schmalen Bildschirmen als Menü aus. **Neu ist ein sichtbarer
  Schalter zwischen Hell- und Dunkel-Modus**; die Wahl bleibt über das Neuladen
  hinweg erhalten, voreingestellt ist die Systemvorgabe. Es gibt keine
  Funktionseinbuße: Live-Zähler für Mindestlauf-/Mindestauszeit,
  Abschaltverzögerung und Phasenwechsel-Sperre laufen weiterhin sekündlich
  herunter, Zahlenfelder speichern wie bisher verzögert (700 ms) und beim
  Verlassen des Felds, die Vorschläge des Energy Pilot werden weiterhin um
  verwaiste Altwerte bereinigt. Neu ist außerdem, dass ein fehlgeschlagenes
  Speichern als Meldung erscheint statt nur als Zeichen in der Zeile.
- **Rückmeldung zum letzten Zyklus in deutschem Zeitformat.**
  `/api/status.last_cycle_at` liefert jetzt `TT.MM.JJJJ hh:mm:ss` in Berliner
  Zeit. Das bisherige Maschinenformat bleibt zusätzlich erhalten und steht neu
  in `last_cycle_at_iso` — bestehende Auswertungen lesen unverändert weiter.
- **Beschreibung des Log-Levels korrigiert.** Der Helfer
  `input_boolean.ems_pyems_debug_output` schaltet das zusätzliche
  Regelentscheidungs-Logging, nicht den Log-Level. Die Add-on-Optionen sagten
  bisher etwas anderes.

### Hinzugefügt
- **Roher Schutz-Sockel im Gerätestatus (`geschuetzte_mindestleistung_w`/`_a`).**
  `ControllableDevice.to_status_dict` liefert jetzt zusätzlich zum effektiven Schutz
  `schutz_w`/`schutz_a` auch den **rohen**, vom User gepflegten Sockel
  `geschuetzte_mindestleistung_w` (Watt) bzw. `geschuetzte_mindestleistung_a` (Ampere).
  Hintergrund: `schutz_w = geschützte Mindestleistung + reserve_w + global_puffer_w`
  (geklemmt) ist der effektive Schutz und NICHT die vom User eingetragene geschützte
  Mindestleistung. Der Energy-Pilot verglich in der Plan-Rückkopplung fälschlich gegen
  `schutz_w` und zeigte so z.B. 900 W statt der eingetragenen 600 W. Rein additiv –
  `schutz_w`/`schutz_a` bleiben unverändert erhalten (weiter für die Regelung genutzt).
- **Energy-Pilot-Tab in der Weboberfläche (Anzeige der EP-Daten).** Neuer Tab
  „Energy Pilot" spiegelt die vom Energy Pilot gelieferten Daten – EP schreibt
  seine KI-Vorschläge und Statuswerte als HA-`sensor.ep_*`-Entitäten, HEMS liest
  sie wie den Rest über die HA-REST-API (neuer Endpunkt `GET /api/ep`, filtert
  `sensor.ep_*`) und stellt sie dar: Plan-Status (Label, Gültigkeits-Countdown,
  Zeitfenster, Abweichungen aus `sensor.ep_plan_status`), EP↔HEMS-Verbindung
  (online/offline, letzter Zyklus, Modus aus `sensor.ep_hems_verbindung`) sowie
  die Vorschläge je Gerät (Freigabe/Priorität/geschützte Mindestleistung/Extras,
  aus `sensor.ep_<gerät>_*_vorschlag`). **Rein additiv/Anzeige** – kein direkter
  Add-on-zu-Add-on-Aufruf, keine Änderung am Regelzyklus.
  - **Verwaiste Vorschläge werden ausgeblendet.** HEMS spiegelt nur und löscht keine
    HA-Entitäten; tauscht man in EP einen Quellsensor, schreibt EP eine neue
    `entity_id`, während die alte mit eingefrorenem Wert in HA verbleibt. Der EP-Tab
    blendet solche Altwerte aus: (1) abgelaufene Vorschläge (`valid_until` in der
    Vergangenheit) werden nicht angezeigt, (2) bei doppeltem Feld je Gerät wird nur
    der frischere (späteres `valid_until`) behalten – ohne Kopplung an die
    Publish-Reihenfolge von `sensor.ep_plan_status`.
- **Steuermodus-abhängige Energy-Pilot-Übernahme (EP → HEMS, D-033).** Der
  Regelmodus entscheidet pro Gerät, ob die Regelung die Nutzer-Helfer (`ems_*`)
  oder die KI-Vorschläge (`sensor.ep_*_vorschlag`) verwendet. Neuer Wert
  `manuell` in `input_select.ems_regelmodus`. Semantik überall: **auto = KI,
  manuell = normale Regeln, aus = aus**.
  - `regelmodus = auto` → alle Geräte folgen dem EP-Vorschlag.
  - `regelmodus = manuell` / `nur_heizen` / `nur_laden` → normale Regeln; pro
    Gerät über `input_select.ems_<gerät>_modus` verfeinerbar (`auto` = EP für
    dieses Gerät und überspringt das Typ-Gate, `manuell` = normale Regeln,
    `aus` = Gerät aus – gilt auch als Kill-Switch bei `regelmodus = auto`).
  - Übernommen werden **Priorität** (`ep_<p>_prio_vorschlag` → `prioritat`),
    **Freigabe** (`ep_<p>_freigabe_vorschlag` → `freigabe`) und **geschützte
    Mindestleistung** (`ep_<p>_geschutzte_mindestleistung_w_vorschlag`, nur
    Watt-Geräte). Die technische Freigabe (`ems_<p>_technische_freigabe`) bleibt
    in jedem Modus hartes Gate; harte Grenzen (min/max, Lockout) gelten weiter.
  - **Fallback:** Fehlt/stört ein `sensor.ep_*_vorschlag`, greift der Nutzerwert
    (KI-Ausfall blockiert die Anlage nie). Gerätestatus (`/api/status`) enthält
    neu das Feld `source` (`aus`/`user`/`ep`).
  - **Migration:** Bestandskonfigurationen mit `allowed_modes: "auto"` werden auf
    `manuell` abgebildet. Anlagen, die zuvor `regelmodus = auto` als normale
    Regelung nutzten, müssen auf `manuell` wechseln.
- **Responsive Darstellung (Handy/Tablet).** Die Ingress-Oberfläche passt sich an kleine
  Bildschirme an – **kein horizontales Scrollen mehr, nur vertikal**: Gerät- und Steuerungs-
  Kacheln werden am Handy (≤480 px) einspaltig (kein `minmax`-Überlauf schmaler Raster), die
  Tab-Leiste bricht um statt seitlich zu scrollen, Werte/Namen brechen um, größere Touch-Ziele.
  Tablet-Breakpoint (≤900 px). **Rein visuell/additiv** – Karten, IDs und `app.js` unverändert.
- **`/api/status` liefert für Ampere-Geräte zusätzlich `schutz_a`.** Der effektive
  Mindestleistungs-Schutz (`schutz_w`, Watt) wird über Phasenanzahl × Spannung nach Ampere
  umgerechnet und im Gerätestatus mitgegeben – analog zum bestehenden `new_a`. Ohne dieses
  Feld konnten Ampere-Konsumenten (Energy Pilot) den Schutz nicht einheitengleich mit ihrem
  Ampere-Vorschlag (`geschutzte_mindestleistung_a_vorschlag`) vergleichen: Watt-Geräte hatten
  `schutz_w`, Ampere-Geräte (Wallbox) gar kein Pendant, sodass die Plan-Rückkopplung dort
  „unbekannt" statt eines Vergleichs zeigte.

### Behoben
- **Ungültige Geräteeinträge erreichten den Status nicht.** `main.py` reichte nur die bereits
  gefilterten, gültigen Einträge an den Controller weiter — der fand darin folgerichtig nichts
  Ungültiges mehr, und `inactive_devices` blieb im Status immer leer. Der Controller bekommt
  jetzt die vollständige Liste und ist die eine autoritative Validierung.
- **Fehlgeschlagene Schreiboperationen verschwinden nicht mehr im Log (B-2).** Bisher wurde ein
  Nicht-2xx-Status nur geloggt, der Zyklus galt danach als erfolgreich (`error: ""`) und in der
  Oberfläche war nichts zu sehen — ein vertippter Helfername schlug jeden Zyklus still fehl. Jede
  Operation trägt jetzt ihr verursachendes Gerät mit; `HAClient.execute_write_ops()` meldet je
  Operation Erfolg oder bereinigten Fehler zurück, und der Controller ordnet ihn zu.
- **Schreibziele werden vor der Zuteilung geprüft.** Existenz, Verfügbarkeit, Domain, die nötigen
  `input_select`-Optionen und beim signierten Speicher-Sollwert das negative Minimum. Fehlt oder
  taugt eines davon, wird **nur dieses** Gerät `runtime_active: false`: keine Zuteilung, keine
  Pool-Reservierung — aber weiterhin der sichere Zustand (`0`, `off` beziehungsweise `0 W` und
  `standby`), und zwar bedingungslos, damit eine reparierte Entität ohne Add-on-Neustart wieder
  eingefangen wird. Die übrigen Geräte regeln unverändert weiter, und der Zyklus gilt nicht als
  fehlgeschlagen.
  - Neu im Status je Gerät: `runtime_active`, `inactive_reasons` und `write_error`; global
    `devices_inactive_runtime`.
  - `eligible: false`, `runtime_active: false` und ein Eintrag in `inactive_devices` sind drei
    verschiedene Aussagen und werden getrennt angezeigt.

### Entfernt
- **Sieben Speicher-Helfer entfallen (BRECHEND).** Sie werden nicht mehr gelesen, haben keine
  Wirkung mehr und dürfen in Home Assistant gelöscht werden:
  `max_ladeleistung_w`, `max_entladeleistung_w`, `soc_reserve_prozent`, `soc_taper_band_prozent`,
  `soc_max_hysterese_prozent`, `entlade_sofort_schwelle_w` und `min_umschaltzeit_s` (nur beim
  Speicher — beim regelbaren Gerät bleibt `min_umschaltzeit_s` die Phasenwechsel-Sperre).
  - Die beiden Maximalleistungen werden durch `available_charge_power_w` und
    `available_discharge_power_w` in der Add-on-Konfiguration ersetzt.
  - Hysterese und Umschaltsperre sind jetzt statische Add-on-Felder
    `soc_max_hysteresis_percent` (Default `2`) und `direction_switch_delay_s` (Default `5`).
  - **Notstromreserve, Drosselband und Entlade-Sofort-Schwelle entfallen ersatzlos.** Der
    Entladeboden ist nur noch `soc_min_prozent`. Absenkungen der Entladeanforderung laufen
    ausschließlich über `max_anderung_pro_schritt_w`; die Fälle, die wirklich sofort auf `0 W`
    müssen — sicherer Standby, ungültiger Sensor, Richtungswechsel, Netzdefizit — greifen ohnehin
    vor der Rampe. Der Status verliert dadurch `soc_reserve_prozent` und den Sperrgrund
    `soc_reserve`.
- **Die Energy-Pilot-Vorschläge `lade_max_w` und `entlade_max_w` werden nicht mehr gelesen** und
  sind aus dem HEMS-Gerätevertrag entfernt. Der Energy Pilot darf physische Grenzen des
  Wechselrichters nicht überschreiben.

### Behoben
- **Gültig korrigierte Geräte bleiben nicht mehr als übersprungen markiert.** Die Geräteliste
  unterscheidet jetzt den aktuellen Entwurf vom geladenen Altzustand. Nach einer erfolgreichen
  Speicherung werden die veralteten Fehler- und `inactive_devices`-Daten ebenfalls entfernt.
  Dadurch ist sichtbar, dass Speichern erfolgreich war und nur noch der Neustart aussteht.
- **Neue Speichergrenzen werden nicht mehr still mit `0 W` vorbelegt.** Beide Pflichtfelder
  starten leer und bleiben rot markiert, bis der User die reale Lade- beziehungsweise
  Entladegrenze ausdrücklich eingetragen hat. Eine bewusst eingegebene `0` bleibt gültig.
- **Geräteformular bleibt nach Korrekturen nicht mehr rot.** Feldfehler aus dem geladenen Stand
  werden bei einer lokalen Korrektur sofort ausgeblendet und der übernommene Entwurf danach erneut
  serverseitig validiert. Langsame alte Validierungsantworten können keinen neueren Stand mehr
  überschreiben.
- **Konkrete Fehler beim Speichern sind wieder sichtbar.** Der Frontend-API-Client behält bei
  `422` den vollständigen JSON-Fehlerrumpf. `field_errors` gingen zuvor verloren, sodass nur ein
  allgemeiner Fehler erschien und die tatsächlich beanstandeten Felder nicht aktualisiert wurden.
- **Fremdgesteuerte Verbraucher blähen den Pool nicht mehr auf.** Der Pool wird als
  `residual_w + Summe(current_w)` gebildet – diese Rückrechnung ist nur zulässig, wenn HEMS
  die Leistung selbst angefordert hat und sie daher auch wieder freigeben kann. Wurde ein
  Gerät extern („Force-Modus" außerhalb HEMS) eingeschaltet, rechnete HEMS diese Fremdlast
  als eigenen, abschaltbaren Überschuss gut, verteilte sie an weitere Verbraucher und erzeugte
  Netzbezug. Jetzt gilt:
  - `BinaryDevice.current_w` liefert `power_w` nur, wenn der Schalter AN **und** die
    HEMS-Anforderung (`input_boolean.ems_<prefix>_anforderung_an`) aktiv ist. Der
    Anforderungszustand wird dazu neu aus HA gelesen und als `anforderung_an` im
    Gerätestatus (`/api/status`) ausgegeben; die Oberfläche zeigt bei Fremdsteuerung
    den Hinweis „⚠ extern AN – zählt nicht zum Pool".
  - `ControllableDevice.current_w` wird auf den HEMS-Sollwert gedeckelt
    (`min(actual_w, anforderung_current_w)`, 0 wenn nicht freigegeben). Damit zählt auch
    ein Teil-Fremdbezug (HEMS fordert 3 kW an, extern laufen 11 kW) nur mit 3 kW.
    `max_relief_w` nutzt dieselbe gedeckelte Größe, sonst überschätzte die
    Defizit-Notabschaltung die tatsächlich abregelbare Leistung.

  Die Fremdlast bleibt implizit über `residual_w` berücksichtigt (dort ist sie bereits
  abgezogen); HEMS regelt konservativ um sie herum. Der Normalbetrieb ist unverändert.

### Geändert
- **Lesbare deutsche Anzeigetexte (UI-Audit).** Verbliebene englische/technische Bezeichner
  in der Oberfläche durch deutsche ersetzt: Status-Tab-Zeile `Ziel (alloc)` → `Ziel (Zuteilung)`;
  Warn-Chip `⚠ LOCKOUT` → `⚠ SPERRE`;
  Regelmodus-Chip zeigt den Wert lesbar (`nur_heizen` → „Nur Heizen", `auto` → „Automatik" …)
  statt in snake_case; Steuerung-Tab-Label `Deadband` → `Totband (Deadband)` (im Kontrollschema,
  `/api/device_controls_schema`). Rein anzeigeseitig – Entitäts-IDs unverändert.
- **Weboberfläche im Home-Assistant-Design neu gestaltet.** Layout, Farben und Aufbau des
  Monitoring-/Steuerungs-UIs sind jetzt stark an das HA-Standardtheme (Material Design)
  angelehnt: blaue App-Bar (Primärfarbe `#03a9f4`) mit den View-Tabs „Status"/„Steuerung" und
  Unterstrich-Indikator, abgerundete `ha-card`-Karten (12 px, weiche Schatten) für Kennzahlen,
  Geräte- und Steuerkarten, HA-typische Statuschips, `ha-switch`-artige Toggle-Pillen und
  HA-Textfelder – inklusive hellem **und** dunklem Theme über `prefers-color-scheme`.
  - **Rein visuell – keine funktionale Änderung:** beide Tabs, alle API-Aufrufe (`/api/status`,
    `/api/controls`, `/api/device_controls_schema`, `/api/set`), sämtliche Element-IDs und das
    gesamte `app.js`-Verhalten (Polling, Countdown-Ticker, Auf-/Zuklappen, Speichern) bleiben
    unverändert. Die Klassennamen sind identisch.
  - **CSS jetzt inline in `templates/index.html`** (wie beim Energy Pilot) statt in einer
    separaten `static/styles.css` – letztere wurde entfernt. Damit greift das neue Design unter
    HA-Ingress zuverlässig, ohne dass ein separat gecachtes Stylesheet veralten und die alte
    Optik plus überdimensioniertes Kopf-Logo stehenlassen kann. `static/app.js` bleibt separat.
- **`/api/device_controls_schema` liefert je Gerät zusätzlich `name`.** Das Kontrollschema
  gab bisher nur `label` (Anzeigename) + `items` aus. Konsumenten (Energy Pilot) mussten die
  technische Geräteidentität aus dem `entity_prefix` erraten und hingen für die Zuordnung am
  Label – ein Label-Rename in der Geräteverwaltung brach die Korrelation. Das Schema enthält
  nun `name` (technischer Bezeichner, identisch mit der `id` in `/api/status`), sodass EP die
  Identität am stabilen `name` festmacht und `label` nur noch anzeigt. Rein additiv,
  abwärtskompatibel.
- **Doppelte Geräte-Freigabe:** Ein Gerät wird für das HEMS nur noch dann
  freigegeben (eligible), wenn **beide** Freigabe-Schalter aktiv sind:
  `input_boolean.ems_<prefix>_freigabe` (Bedien-/Nutzungsfreigabe) **und** der
  neue `input_boolean.ems_<prefix>_technische_freigabe` (technische Freigabe).
  Zusätzlich muss – wie bisher – `input_select.ems_<prefix>_modus` auf `auto`
  stehen.

### Hinzugefügt
- Neuer Pro-Gerät-Helfer `input_boolean.ems_<prefix>_technische_freigabe`.
  Er erscheint im Steuerung-Tab der Web-UI (Label „Technische Freigabe") und ist
  in der README bei den gemeinsamen Geräte-Helfern dokumentiert.

### Migration
- Für **jedes** bereits konfigurierte Gerät muss in Home Assistant der neue
  Helfer `input_boolean.ems_<prefix>_technische_freigabe` angelegt werden.
  Solange dieser Helfer fehlt oder auf `off` steht, gilt das Gerät als **nicht**
  freigegeben und wird vom EMS nicht geregelt.
