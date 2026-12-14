# Bekannte Lücken und Stolpersteine

## Gemeinsamer Contract-Stand — 06.10.2026

EP unterstützt `battery` nicht ausdrücklich in der Discovery. EP liest die HEMS-interne Ersatzwertkette nicht vollständig.
Details und geprüfte Codebasis: [gemeinsamer Vertrag](../contract/contract_hems_energy_pilot/contract_hems_energy_pilot.md).

## Provider-Schnittstellen — 07.10.2026

HEMS-Lebenszeichen (D-062) ist im HEMS implementiert; „ungültige Istleistung ⇒ 0 A“ galt nur
für Ampere-Geräte und ist mit D-074 entfallen. Ob ein Provider sie auswertet, steht im jeweiligen Vertrag unter `contract/`.
Physische Ausführung bestätigt das HEMS weiterhin nicht.

**Vor jeder Annahme lesen.** Diese Datei existiert, weil Doku und Code auseinanderlaufen. Steht
etwas in [architektur.md](architektur.md), heißt das nicht, dass es implementiert ist — hier steht,
wo nicht.

Stand: 15.09.2026.

## Abweichungen Spec ↔ Code

| Thema | Doku sagt | Code macht | Folge für die Arbeit |
|---|---|---|---|
| Sprache der Bezeichner | Eiserne Regel 2 verlangt englische Namen | HA-Helfer und die davon abgeleiteten Statusfelder sind deutsch | Bewusst so, D-034. Neuer Code ist englisch; bestehende Felder werden erweitert, nie umbenannt |
| Nutzertexte (seit D-076, 14.12.2026) | Eiserne Regeln 8, 9 und 12 aus der Vorlage verweisen auf `docs/nutzertexte.md` | Die Datei gibt es im Repo noch nicht | Bis ein eigener Auftrag sie anlegt, gelten Regel 9 und 12 aus `AGENTS.md` direkt; nicht auf die fehlende Datei verlinken, als gäbe es sie |
| Seitenleiste (seit D-076, 14.12.2026) | Eiserne Regel 8 verlangt Einstellungen links unten und den Produktnamen oben und unten in der Seitenleiste | An der vorhandenen Oberfläche unter `web/` nicht überprüft | Vor Arbeiten an der Navigation abgleichen; Abweichungen in einem eigenen Auftrag beheben |
| Lokaler CI-Fallback (seit D-076, 14.12.2026) | Der Fallback ersetzt bei Actions-Ausfall die CI | `scripts/ci-fallback.sh` ruft nur `scripts/check.sh` auf und prüft den Frontend-Build und den Drift von `app/static/` (Job `frontend`) nicht | Nach Änderungen an `web/` vorher `cd web && npm ci && npm run build` ausführen und `git status` prüfen (Projektergänzung zu Regel 15 in `AGENTS.md`) |
| Vertragsordner (seit D-076, 14.12.2026) | Eiserne Regel 16 verlangt `contract/contract_<master-besitzer>_<gegenstelle>/` | Bestand heißt `contract/contract_<projektpaar>/` | Bewusst nicht umbenannt, die Kopien in den Gegenstellen müssen wortgleich bleiben (Projektergänzung zu Regel 16) |

## Stolpersteine

Dinge, die schon einmal Zeit gekostet haben:

- **Verwaister Ladelimit-Sensor.** Wird ein Speicher aus der Konfiguration entfernt oder sein
  Präfix geändert, bleibt `sensor.ems_<alter_prefix>_lade_limit_w` mit dem letzten Wert stehen,
  bis Home Assistant neu startet. Das HEMS löscht keine Entitäten (D-057). Ebenso bleibt der
  Wert stehen, wenn ein Zyklus fehlschlägt oder das Add-on steht — der Sensor zeigt dann nicht
  „unbekannt“, sondern den Stand des letzten erfolgreichen Zyklus.
- **`force` heißt Zwang, nicht Fremdsteuerung.** Seit D-053 bezeichnet `force` ausschließlich
  den Zwang-Helfer `ems_<prefix>_force`. Das frühere „Force-Modus" — Schalter extern an, ohne
  HEMS-Anforderung — heißt in Code und Doku **Fremdsteuerung**; die Testnamen
  `*extern_erzwungen*` meinen weiterhin diese Fremdsteuerung. Wer `current_w` liest: es filtert
  **beides** heraus, `gemessene_last_w` nur den Zwang.
- **`force_active: true` bei `eligible: false` ist kein Bug.** Zwang ist eine eigene Achse; ein
  Zwangsgerät mit gesperrter Freigabe ist der Normalfall. Wer „regelt gerade mit" braucht, prüft
  `runtime_active and (eligible or force_active)` — so macht es der Flow-Publisher.
- **`_force*`-Helfer sind optional.** Im Steuerung-Tab und in `HelferStatus` erscheinen sie ohne
  Anlage als „Helfer nicht gefunden" bzw. „fehlt" — das ist kein Fehler, sondern „kein Zwang".

- **`entity_diagnostics[…]["state"]` ist der Auflösungszustand, nicht der HA-State.** Dort steht
  `valid`, `missing`, `invalid` oder `unavailable` — nie `on`/`off` und nie der Zahlenwert
  (`app/ems/devices.py`, `_note()`). Wer ihn mit einem HA-State vergleicht, bekommt eine Bedingung,
  die immer zutrifft. Genau daran sind die Freigabegründe der Power Flow Card gescheitert: sie
  meldeten jedem gesperrten Gerät „Technische Freigabe aus", gleich wie die Schalter standen. Wird
  ein *Wert* gebraucht, muss ihn das Gerät ausdrücklich in `to_status_dict()` legen — siehe
  `freigabe_status()`.
- **Von Hand gebaute Statuseinträge in Tests prüfen nichts.** Derselbe Fehler stand in
  `tests/test_flow_publisher.py` als bestätigende Vorlage (`"state": "on"`), eine Form, die
  `to_status_dict()` nie erzeugt. Für alles, was am Statuswörterbuch hängt, gehört mindestens ein
  Test über einen echten `EMSController.run_cycle()` dazu.
- **`schutz_w` ist nicht die geschützte Mindestleistung.** `schutz_w` ist der effektive Schutz
  (`Sockel + reserve_w + globaler Puffer`, geklemmt). Der Energy Pilot verglich anfangs dagegen und
  zeigte 900 W statt der eingetragenen 600 W. Der rohe Nutzerwert steht in
  `geschuetzte_mindestleistung_w` bzw. `_a`.
- **Semantik des Überschuss-Sensors.** Der Sensor muss den Netz-Überschuss liefern, in dem die
  EMS-Lasten noch enthalten sind. Liefert er den bereits bereinigten freien Überschuss, kommt es zu
  Doppelzählung und Aufschwingen — siehe [konfiguration.md](konfiguration.md).
- **Hausleistungsbilanz ist ein zweiter Vertrag.** `battery_residual_power_entity` ersetzt den
  Überschuss-Sensor nicht: negativ bedeutet Unterdeckung, positiv Einspeisung und die Bilanz
  enthält die Netzleistung plus die Leistung von Speichern, die das HEMS **nicht** regelt. Ein
  vom HEMS geregelter Speicher gehört nicht hinein, sonst zählt seine Entladung doppelt (D-063).
  Sie steuert nur die Speicher-Entladung. Fehlt ihr Wert,
  gehen die AC-Speicher auf `standby`; Verbraucher laufen über `residual_power_entity` weiter.
  Formel und die drei `700-W`-Kontrollfälle stehen in
  [konfiguration.md](konfiguration.md#hausleistungsbilanz-für-ac-speicher).
- **Verwaiste EP-Vorschläge.** Wird im Energy Pilot ein Quellsensor getauscht, bleibt die alte
  `sensor.ep_*`-Entität mit eingefrorenem Wert in HA stehen. Die Oberfläche filtert doppelt
  (abgelaufen; je Feld nur der frischere) — wer diese Filter entfernt, holt die Altwerte zurück.
- **Interne Timer überleben keinen Neustart.** `_off_since_ts` und die Rampen-Zeitstempel liegen im
  Speicher. Nach einem Add-on-Neustart beginnt der Zeitschutz von vorn.
- **Der Namensraum `ems_speicher_*` gehört nicht dem HEMS.** In dieser Anlage hat früher eine
  eigene HA-Automation den E3DC über `input_number.ems_speicher_mindesladeleistung_1/2`,
  `ems_speicher_soc_mindestwert_1/2` und `input_boolean.ems_speicher_regelung_stufe_1_aktiv`
  geregelt; die Helfer existieren noch. Die HEMS-Speicher benutzen deshalb eigene Präfixe
  (`acspeicher1`, `e3dc_speicher`), der globale Helfer heißt
  `input_number.ems_ac_speicher_entlade_abschlag_w`. Seit D-063 ist der E3DC selbst HEMS-Gerät
  `e3dc_speicher` (über den Battery-Provider) und **nicht** mehr Teil der Hausleistungsbilanz.
- **Parallelbetrieb E3DC-Automation (Stand 12.10.2026).** `automation.e3dc_manuelle_leistung`
  ist in dieser Anlage noch eingeschaltet. Schreibt sie weiter auf den E3DC, steuern zwei Stellen
  dasselbe Gerät. Prüfung und Abschaltung gehören zur Inbetriebnahme des E3DC-Adapters, siehe
  `docs/bekannte-luecken.md` im Battery-Provider (D-015).
- **`acspeicher1` bekommt künftig eine zusätzliche Datenquelle für seine Lese-Entitäten.** Für
  Marstek-Speicher entsteht das eigenständige Repo
  [Skytech-HEMS-Battery-Provider](https://github.com/NicoHackl/Skytech-HEMS-Battery-Provider)
  (Home-Assistant-Integration `battery_bridge`) — sobald produktiv, liefert es
  `sensor.<prefix>_soc`/`_ist_ladeleistung`/`_ist_entladeleistung` für die
  `soc_entity`/`charge_power_entity`/`discharge_power_entity`-Felder aus
  [device_classes/battery.md](device_classes/battery.md). Welche Entity-IDs das für `acspeicher1`
  konkret werden, steht erst nach der Inbetriebnahme fest (offen, siehe F-13/F-14 oben) — **nicht
  vorab eintragen**. Die Schreibseite bleibt außerhalb des HEMS: die Integration selbst übersetzt
  die `anforderung_*`-Helfer künftig in ihre eigenen Sollwert-Entities (keine Codeänderung in HEMS
  nötig), genau wie bisher die Modbus-Automation — nur eingebaut statt handgepflegt.
- **Der Sollwert des Speichers ist signiert.** `input_number.ems_<prefix>_anforderung_leistung_w`
  trägt „+ laden / − entladen" in einer Entität. Der HA-Helfer braucht ein **negatives Minimum** —
  steht dort `min: 0`, klemmt Home Assistant jede Entladeanforderung serverseitig auf 0 und der
  Speicher entlädt nie.
- **Add-on-Optionen erscheinen als YAML-Editor.** Weil das Schema eine Objektliste enthält, zeigt
  Home Assistant die Feldbeschreibungen aus `translations/` nicht an. Bequemer ist der Bereich
  **Konfiguration** im Ingress-Panel; er schreibt dieselbe Quelle (D-042). Maßgeblich bleibt
  [konfiguration.md](konfiguration.md).
- **Das Manifest-Schema kann Pflichtfelder je Geräteklasse nicht ausdrücken.** Eine gemischte
  Objektliste kennt keine bedingten Pflichtfelder, und eine Pflichtmarkierung für `switch_entity`
  machte jedes `controllable`-Gerät ungültig. Alle klassenspezifischen Felder stehen deshalb als
  `?` im Schema — autoritativ validiert [`app/configuration.py`](../app/configuration.py). Wer die
  Pflichtangaben sucht, findet sie in [device_classes/](device_classes/global.md), nicht in
  `config.yaml`.
- **Neue Pflichtfelder machen Bestandsgeräte inaktiv.** Nach dem Update auf den Entitäts-Fallback-
  Vertrag laufen `controllable`- und `binary`-Geräte ohne ihre neuen Add-on-Felder nicht mehr an,
  ebenso ein Speicher ohne die beiden `available_*_w`-Werte. Sie verschwinden nicht, sondern
  stehen mit ihren Feldfehlern unter `inactive_devices`. Die Migrationsschritte stehen im
  [CHANGELOG.md](../CHANGELOG.md).
- **Ein Schreibziel hat keinen Fallback.** Fehlt der `anforderung_*`-Helfer, hat er die falsche
  Domain, fehlen dem Betriebsart-Helfer Optionen oder erlaubt der Speicher-Sollwert keinen
  negativen Wert, ist **nur dieses** Gerät `runtime_active: false`. Es schreibt weiter seinen
  sicheren Zustand — der Grund steht in `inactive_reasons`, nicht nur im Log.
- **Weiterleitungs-Automationen können die Zielzeilen der Notabschaltung überholen (D-059).** Die
  Abschaltfolge setzt zuerst die HEMS-Helfer und danach die Zielzeilen. Eine HA-Automation, die
  auf einen Helferwechsel reagiert und ihn an das echte Gerät weiterreicht, läuft asynchron und
  kann **nach** den Zielzeilen schalten — z. B. einen Speicher wieder auf `standby` statt
  Automatik. Solche Automationen brauchen die Bedingung
  `sensor.ems_notabschaltung_aktiv` ist `off`.
- **Während der Notabschaltung steht die Statusseite still.** Kein Regelzyklus läuft:
  `status` und `cycle_count` zeigen den letzten Zyklus davor, die Flow Card wird nicht
  aktualisiert. Nur die Ladelimit-Sensoren gehen auf 0 W.

## Offene Bugs

B-4 (reservierte Netzlade-Helfer wurden ausgeführt) ist seit 12.10.2026 behoben: Die Helfer
entfallen ersatzlos ([D-064](adr/D-064-netzlade-helfer-entfallen.md)).

| ID | Beschreibung | Auswirkung | Umgehung |
|---|---|---|---|
| B-3 | `POST /api/set` schränkt die Ziel-Entität innerhalb der erlaubten Domains nicht auf `ems_*` ein | Wer den Endpunkt direkt aufruft, kann jeden `input_*`-Helfer setzen. Hinter dem Ingress authentifiziert, deshalb bewusst belassen | — |

## Offene Fachfragen der AC-Speicher-Erweiterung

Aus [`erweiterungen/erweiterung_ac_speicher_1_antworten_2.md`](../erweiterungen/erweiterung_ac_speicher_1_antworten_2.md).
Der Code ist gebaut und getestet; diese Fragen betreffen die **Inbetriebnahme am realen Gerät**:

| # | Frage | Blockiert |
|---|---|---|
| F-13 | ~~Welches Gerät wird der AC-Speicher?~~ **Beantwortet (03.09.2026):** Marstek Venus E 3.0, Präfix `acspeicher1`, aktuell über die bestehende Modbus-Automation angebunden. | — |
| F-14 | Bringt das Gerät eine eigene Nulleinspeisung mit, und lässt sie sich abschalten? Nicht abschaltbar heißt: HEMS und Gerät regeln gegeneinander | Inbetriebnahme |

## Gerätefreigaben über den Battery-Provider (D-068)

Anlass: Am 18.10.2026 von 09:01 bis 09:16 forderte das HEMS beim Marstek `acspeicher1` bis 2320 W
Entladung an; der Provider sendete sie, der Speicher führte sie nicht aus (Shelly: rund 8 W
Leerlauf). Das Defizit ging ins Netz, der E3DC (Entladepriorität 10) bekam 0 W. In den drei Tagen
davor nur bei 12–15 % SoC nach Wiederaufladen vom Boden, ab 17 % entlud er wieder. Seit D-069 liest
das HEMS die Freigaben aus `sensor.battery_provider_schnittstelle`.

| Grenze | Folge | Stand |
|---|---|---|
| Marstek `dischrg_flag` meldet die Verweigerung **nicht** (Test des Users am 19.10.2026 bei 12 % SoC) | Ohne weitere Maßnahme bliebe das Verhalten wie am 18.10.2026 | Gelöst im Provider: Soll/Ist-Vergleich mit den HEMS-Istwerten aus `sensor.hems_schnittstelle` (Provider D-018/D-019, Vertrag 2.0) |
| Bis zur Erkennung fließt Leistung aus dem Netz | Je Fehlversuch bis zur Erkennungszeit des Providers (Default 30 s); nach der Freigabe bei SoC +1 % sind weitere Fehlversuche möglich, solange das Gerät noch sperrt | Provider-Option je Speicher |
| E3DC: kein Soll/Ist-Vergleich, Statusbits nicht negativ getestet | Eine Verweigerung ohne gesetztes Bit erkennt weder Provider noch HEMS | Offen, Entscheidung des Users |
| Die Freigaben sind bis zu 15 s plus ein Poll-Intervall alt | Eine neue Sperre greift entsprechend später | Provider-Taktung, Vertrag 2.0 |
| HEMS 3.0.0 und Battery-/Wallbox-Provider müssen zusammen aktualisiert werden | Ohne `sensor.hems_schnittstelle` sehen die Provider kein Lebenszeichen und halten Speicher bzw. Wallbox gestoppt | Vertrag Battery 2.0, Wallbox 2.0 |
| `sensor.hems_schnittstelle` ändert sich jeden Zyklus und wird per REST geschrieben | Der Recorder speichert jede Änderung samt Attributen; `_unrecorded_attributes` greift für REST-Zustände nicht | Empfehlung: im Recorder ausschließen (`recorder: exclude: entities`) |

## Schnittstellen-Grundsatz ausgerollt (D-070)

| Grenze | Folge | Stand |
|---|---|---|
| HEMS 4.0.0 und Energy Pilot müssen zusammen aktualisiert werden | Mit einem alten EP fehlt `sensor.energy_pilot_schnittstelle`; alle Geräte fallen auf die Nutzerwerte zurück (`ep_proposal_status` `missing_commit`) | Sicherer Rückfall, kein Fehlverhalten |
| Wallbox-Freigabe gilt für jedes regelbare Gerät, dessen Präfix in `sensor.wallbox_provider_schnittstelle` steht | Ein falsch vergebenes Präfix im Provider könnte einen Heizstab sperren | Präfixe im Provider eindeutig wählen |
| Die Flow-Card-Sensoren folgen dem Grundsatz nicht | Zwei Entitäten statt einer für die Karte | Dokumentierte Ausnahme |

## Grenzen des dynamischen Strompreises (D-065)

Alles reine Anzeige; die Grenzen betreffen die Aussagekraft, nicht die Regelung.

| Thema | Grenze | Folge |
|---|---|---|
| Verbrauchsprognose | Feiertage werden nicht erkannt, sie zählen als Werktag | Feiertage werden mit dem Werktagsprofil vorhergesagt |
| Verbrauchsprognose | Erst ab 7 Tagen Grundlast-Historie in Data Insight | Bis dahin keine Reichweite und keine Kennzahlen |
| Grundlast | Speicher mit getrennten Lade- und Entladesensoren fließen nicht ein | Für diese Anlagen fehlt die Grundlast, die Oberfläche zeigt einen Hinweis |
| Reichweite | Alle Speicher als ein Gesamtspeicher mit summierter Ladeleistung; die Entladeleistung wird nicht begrenzt | Bei hohen Lastspitzen etwas zu optimistisch |
| Netzlade-Freigabe | Das Kriterium „PV reicht nicht“ ist offen bis zur Entscheidung über die Steuerungslogik | Zulässig nur bei manueller Anforderung |
| Eigene Reihen | `hems.nutzbar_kwh`, `hems.reichweite_h`, `hems.netzladen_zulaessig*` werden nicht nachgerechnet | Nach einem Ausfall des HEMS bleiben Lücken |

## Bewusst nicht umgesetzt

| Thema | Warum nicht | Verweis |
|---|---|---|
| Englische Umbenennung der HA-Helfer und Statusfelder | Bräche jede bestehende Anlage und den Energy Pilot | D-034 |
| Node-Build im Add-on-Image | Schneidet `i386` und `armhf` von Updates ab und macht die Installation auf schwacher Hardware minutenlang | D-035 |
| `BrowserRouter` und absolute API-Pfade | Der Ingress-Pfad steht zur Bauzeit nicht fest | D-036 |
| Automatisierte Frontend-Tests | Die Seiten enthalten keine Fachlogik; abgesichert über `tsc --noEmit` und die Sichtprüfung | [test-strategie.md](test-strategie.md) |
| Zeitschutz bei Mehrfachabschaltung aushebeln | Geräteschutz schlägt Regelgüte — Mindestlaufzeit und Abschaltverzögerung gelten immer | [architektur.md](architektur.md), Invarianten |

---

Wird ein Punkt behoben, wird er hier **gelöscht** und im [CHANGELOG.md](../CHANGELOG.md) vermerkt.
Eine Liste voller erledigter Einträge liest niemand mehr.

## Wallbox-Ladeziele und EVMS (D-071)

Die neuen Watt-Wege sind ausschließlich auf HEMS-Seite implementiert.
EVMS läuft noch nicht; der bestehende Wallbox-Provider liefert noch nicht das neue
Rückmeldeformat und akzeptiert keine Wattbudgets. Aktivieren einer neuen Anbindung
führt deshalb bis zur Gegenstellenumsetzung zu einer Sperre.

**Ampere-Modus entfallen (D-074, 07.12.2026):** Ein Gerät mit `output_unit: ampere` wird als
ungültig gemeldet und nicht geregelt; der Betreiber löscht es und legt die Wallbox als Klasse
`wallbox` neu an. Beim Löschen setzt das HEMS den alten Ampere-Helfer einmal auf 0.

**Geräteklasse Wallbox (D-073), Stand 06.12.2026:** Regelkern, Fahrzeugwerte und Oberfläche
sind implementiert, ebenso Zuteilungsrang und Wallbox-Energie für Data Insight (Vertrag 0.5).
HEMS und Data Insight müssen gemeinsam aktualisiert werden: das HEMS verlangt genau Version 0.5.
Wallbox-Energie gibt es nur, wenn die Gegenstelle den Zählerstand `<prefix>_energie_wh` liefert;
EVMS und Wallbox-Provider tun das noch nicht. Der Zählerstand wird zur Zykluszeit des HEMS
gelesen, die Minutengrenzen sind deshalb nur so genau wie das Zyklusintervall. Mit einer
Die Grundlast rechnet seit D-075 mit Energie: Ohne Gesamtzähler oder ohne Zähler für ein als
„im Gesamtzähler“ gekennzeichnetes Gerät gibt es keine Grundlast. Wer bisher nur Leistungssensoren
gepflegt hat, muss im Bereich „Energie“ Zähler eintragen oder Geräte als nicht enthalten kennzeichnen. Die Darstellung bei 375 px
wurde nur bis etwa 500 px Breite geprüft (Headless-Grenze). Ein Neustart des Add-ons stoppt eine laufende Ladung einmal (erste
Rückmeldung ist kein Lebenszeichen); im Plan „Überschuss“ folgt dann die Mindestauszeit.
Die Fahrzeugpriorität ersetzt unter Energy Pilot den Prioritätsvorschlag; die Frage ist
vorerst zurückgestellt (EVMS F-08).
Für die Grundlast des dynamischen Strompreises fehlt bei Wallboxen ein Istleistungssensor.

Modell/Firmware der noch nicht gelieferten go-e, RFID-Verhalten, sichere Phasenwechsel
und systemweite Prüfung doppelter physischer Anschlüsse
sind offen. Gemeinsame Anschlusslimits liegen außerhalb des aktuellen Wallbox-Umfangs. Keine automatische Ampere-Migration.
[Details und Verträge](device_classes/charging.md).
