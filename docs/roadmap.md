# Roadmap

Meilensteine und **ehrlicher** Umsetzungsstand. Der Status wird gegen den tatsächlichen Code
geprüft, nicht gegen die Absicht. Was hier „fertig" heißt, muss laufen.

## Status-Werte

`offen` · `in Arbeit` · `fertig` · `zurückgestellt`

## Meilensteine

### M1 — Regelbetrieb

**Ziel:** PV-Überschuss wird zyklisch und prioritätsbasiert auf regelbare und binäre Verbraucher
verteilt.

| Punkt | Status | Verweis |
|---|---|---|
| Pool-Verteilung nach Priorität, Kaskade, One-Change-Limit | fertig | [architektur.md](architektur.md) |
| Zeitschutz binärer Geräte (Mindestlauf-/Auszeit, Abschaltverzögerung) | fertig | [datenmodell.md](datenmodell.md) |
| Rampenbegrenzung und Totband regelbarer Geräte | fertig | |
| Ampere-Ausgabe und automatische Phasenumschaltung | entfallen (D-074, 07.12.2026) | Strom und Phasen wählt der Wallbox-Provider |
| Hard-Lockout bei ungültigem Überschuss-Sensor | fertig | |
| Konfigurationsgetriebene Geräteliste ohne Codeänderung | fertig | [konfiguration.md](konfiguration.md) |
| Zwangsbetrieb je Gerät über `_force`-Helfer, regelbar mit Leistungsvorgabe | fertig | D-053 |
| Notabschaltung mit Zielzuständen, Merker über Neustarts und Quittierung | fertig | D-059 |

### M2 — Energy-Pilot-Anbindung

**Ziel:** Die KI-Vorschläge des Energy Pilot wirken auf die Regelung, ohne dass ein Ausfall die
Anlage blockiert.

| Punkt | Status | Verweis |
|---|---|---|
| Übernahme von Priorität, Freigabe und geschützter Mindestleistung je Regelmodus | fertig | D-033 |
| Anzeige der Vorschläge und des Plan-Status in der Oberfläche | fertig | [frontend.md](frontend.md) |
| Ausblenden verwaister Vorschläge | fertig | [datenmodell.md](datenmodell.md) |

### M3 — Projektstandards

**Ziel:** Das Repository erfüllt die eisernen Regeln aus [`AGENTS.md`](../AGENTS.md).

| Punkt | Status | Verweis |
|---|---|---|
| Regelwerk, `docs/`, Changelog- und Doku-Pflicht | fertig | [README.md](README.md) |
| Add-on-Optionen aus dem Ingress-Panel pflegbar | fertig | D-042, [api-referenz.md](api-referenz.md) |
| Diagnostizierbare Entitäts-Fallbacks (Ursache und Quelle je Wert) | fertig | [device_classes/global.md](device_classes/global.md) |
| Schreibziel-Prüfung und Write-Fehler je Gerät | fertig | [architektur.md](architektur.md) |
| Oberfläche als React + TypeScript + Vite mit Design-System | fertig | D-035, D-036 |
| Hell/Dunkel-Schalter mit gespeicherter Wahl | fertig | [design-system.md](design-system.md) |
| Frontend-Build und Drift-Check in der Prüfung | fertig | [git-workflow.md](git-workflow.md) |

### M4 — AC-gekoppelte Speicher (1…n)

**Ziel:** Speicher werden vom HEMS geladen und entladen — Laden aus PV-Überschuss, Entladen zur
Deckung des Hausverbrauchs. Entwurf v5:
[`erweiterungen/erweiterung_ac_speicher_1.md`](../erweiterungen/erweiterung_ac_speicher_1.md).

| Punkt | Status | Verweis |
|---|---|---|
| Phase 1 — Pool-Bereinigung, getrennte Hausleistungsbilanz, `hausdefizit_w`, Anzeige | fertig | D-040, D-044 |
| Phase 2 — Ladepfad mit SoC-Grenzen und konfiguriertem Leistungslimit | fertig | D-040, D-041, D-043 |
| Phase 3 — Entladepfad, Rampe, sicherer Zustand | fertig | D-040, D-041 |
| Phase 4 — Mehrspeicher, getrennte Lade-/Entladepriorität | fertig | D-040 |
| Phase 5 — Energy-Pilot-Vorschlagsfelder für Speicher | offen | Entwurf, Abschnitt 13 |
| Phase 6 — Netzladen mit dynamischen Tarifen | ersetzt durch M6 | D-064, D-065 |
| Inbetriebnahme am realen Gerät | in Arbeit | F-14 |
| Zweiter Speicher: E3DC als HEMS-Gerät über den Battery-Provider | in Arbeit | D-063 |

Seit 03.09.2026 ist ein echter AC-Speicher angeschlossen: ein Marstek Venus E 3.0, Präfix
`acspeicher1`, aktuell über die bestehende Modbus-Automation angebunden. F-13 damit beantwortet —
F-14 bleibt offen. Seit D-043 sind die physischen Grenzen die direkt konfigurierten Wattwerte
`available_charge_power_w` und `available_discharge_power_w`. Die im laufenden Betrieb noch zu
bestätigenden Regelverhalten-Details (Vorzeichen, Sensor-Skew) stehen weiterhin in
[bekannte-luecken.md](bekannte-luecken.md) — „in Arbeit" heißt hier: angeschlossen und aktiv
gesteuert, nicht: jeder Punkt der Inbetriebnahme abgeschlossen.

Seit Ende September 2026 ist auch der E3DC ein HEMS-Speicher (`e3dc_speicher`, D-063),
angebunden über den E3DC-RSCP-Adapter des Battery-Providers. Er ist damit nicht mehr Teil der
Hausleistungsbilanz; beide Speicher werden gemeinsam nach Priorität verteilt. Die
Inbetriebnahme-Punkte des Adapters führt der Battery-Provider in seiner Roadmap.

### M5 — Power Flow Card

**Ziel:** Eine Lovelace-Karte zeichnet den Leistungsfluss der Anlage und holt sich Geräteliste
und Anlagenwerte selbst aus dem HEMS — im Dashboard genügt
`type: custom:skytech-power-flow-card`.

| Punkt | Status | Verweis |
|---|---|---|
| Datenvertrag zwischen HEMS und Karte | fertig | [kontrakt.md](../contract/contract_powerflow_card_hems/kontrakt.md), D-047 |
| `flow_*`-Optionen und Prüfregeln | fertig | [konfiguration.md](konfiguration.md#flow-card-flow_) |
| Publisher: zwei Anzeige-Sensoren je Zyklus | fertig | D-046, [architektur.md](architektur.md#datenfluss) |
| Diagnoseendpunkt `GET api/flow/preview` | fertig | [api-referenz.md](api-referenz.md) |
| Panel-Bereich „Flow Card" | fertig | [frontend.md](frontend.md#seiten-und-ihr-bereich) |
| Die Lovelace-Karte selbst | offen | eigenes Repository `Skytech-Powerflow-Card` |
| Erprobung an der realen Anlage | offen | verlangt eine laufende HA-Instanz |

Die Karte entsteht in einem **eigenen** Repository. Gekoppelt sind beide allein über den
Datenvertrag, nicht über die Versionsnummer (D-047).

### M6 — Dynamischer Strompreis

**Ziel:** Speicher laden bei wenig PV in günstigen Zeitfenstern aus dem Netz und liefern die
Energie in teuren Zeitfenstern ans Haus. Zuerst werden Preis, PV- und Verbrauchsprognose erhoben,
in Data-Insight gespeichert und auf ihre Güte geprüft; erst danach entsteht die Steuerung.
Grundsatzentscheidung: [D-065](adr/D-065-preis-und-prognosemodul.md).

| Punkt | Status | Verweis |
|---|---|---|
| P0 — Alte Netzlade-Helfer entfernt (B-4 behoben), Grundsatzentscheidung festgehalten | fertig | D-064, D-065 |
| P1 — Vertrag HEMS ↔ Data-Insight (Entwurf) in beiden Repos | fertig (heute Version 0.2) | [Vertrag](../contract/contract_hems_data_insight/contract_hems_data_insight.md) |
| P2 — Data-Insight: Tabellen, Sichten, Rolle `skytech_hems`, verwaltete Sensoren | fertig (Vertrag 0.2) | Repo Skytech-Data-Insight, D-027 |
| P3 — Preis- und PV-Quelle, eigener Takt, Anzeige-Sensoren, Tab „Dynamischer Strompreis“ | fertig | D-065, [konfiguration.md](konfiguration.md#dynamischer-strompreis-tariff_-pv_) |
| P4 — Data-Insight-Client: Sensoren anlegen und austauschen, Prognosen schreiben | fertig | D-065, [Vertrag](../contract/contract_hems_data_insight/contract_hems_data_insight.md) |
| P5 — Verbrauchsprognose, Reichweite, Kennzahlen, Schalter (nur Anzeige) | fertig | D-065; Grenzen in [bekannte-luecken.md](bekannte-luecken.md) |
| P6 — Grafana-Dashboard „Dynamischer Strompreis“ | fertig (13.10.2026, uid `skytech-dynamischer-strompreis`) | Repo Skytech-Data-Insight, `grafana/dashboards/` |
| Vertrag 0.3 — Grundlast je Minute (Fehler: nur ein Wert geschrieben), Netzanschluss, Energiezähler | fertig (13.10.2026) | [Vertrag](../contract/contract_hems_data_insight/contract_hems_data_insight.md) |
| Vertrag 0.4/0.5 — Zuteilungsrang `hems.rang_<geraet>` und Wallbox-Energie `hems.energie_<geraet>` je Minute für die Herkunftssicht | fertig (06.12.2026), Integrationstest gegen Data Insight bestanden | [Vertrag](../contract/contract_hems_data_insight/contract_hems_data_insight.md), D-073 |
| P7 — Beobachtung ≥ 14 Tage, Abnahme der Prognosegüte | offen | D-065 |
| Steuerung (Netzladen, Entladesperre) | offen | eigener Plan, Logik noch zu besprechen |

## Zurückgestellt

| Thema | Warum zurückgestellt | Bedingung für Wiederaufnahme |
|---|---|---|
| Feiertage im Verbrauchsprofil (M6) | In v1 nicht erforderlich; Tagtyp nur Werktag/Samstag/Sonntag | Prognosegüte an Feiertagen reicht nachweislich nicht |

---

Beschlossen, aber noch nicht gebaut → hier mit Status `offen`.
Gebaut, aber abweichend von der Doku → [bekannte-luecken.md](bekannte-luecken.md).
Warum so entschieden → [design-entscheidungen.md](design-entscheidungen.md).

## Wallbox-Ladeziele und EVMS (D-071)

HEMS-Vorbereitung implementiert: drei auswählbare Watt-Wege, Rückmeldung und
Zuordnungsbestätigung, Softwaretests und Formular. Noch offen: EVMS-Laufzeit,
Provider-Wattumsetzung, RFID, Data-Insight-Migration und gemeinsame Hardwareabnahme.
[Migration und Grenzen](device_classes/charging.md). Bis zur Abnahme Bestandswege beibehalten.
