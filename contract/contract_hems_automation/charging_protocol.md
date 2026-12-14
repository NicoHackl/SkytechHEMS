# Watt-Ladeprotokoll 1 — HEMS und Ladeempfänger

**Stand: 08.12.2026. Protokollversion: 1.**

**Status:** HEMS implementiert und softwaregetestet; die Watt-Umsetzung im
Wallbox-Provider ist implementiert und softwaregetestet (07.12.2026), EVMS ebenso (08.12.2026, Add-on 0.2.0). Eigene Automationen müssen den Vertrag selbst
implementieren. Kein Weg ist damit bereits an echter Wallbox abgenommen.

Diese Datei liegt identisch bei den Verträgen HEMS–EVMS, HEMS–Wallbox-Provider
und HEMS–Automation. Bilaterale Dateien benennen den Status der jeweiligen Gegenstelle.

## Konfiguration im HEMS

`class: wallbox` mit `charging_backend` genau eines aus `evms`, `wallbox_provider`,
`automation` (seit 06.12.2026; ein bisheriger Eintrag `class: controllable`,
`output_unit: watt` mit `charging_backend` wird beim Laden als `wallbox` gelesen). Das HEMS-Präfix identifiziert ein Ladeziel,
nicht zwangsläufig ein Fahrzeug oder einen physischen Anschluss.
`charging_feedback_timeout_s` ist eine positive endliche Zahl, voreingestellt 90 s.
Die Frist ist vor Inbetriebnahme passend zum Rückmeldetakt festzulegen.
`actual_power_entity` bleibt leer: Istleistung kommt aus dem Schnittstellen-Schnappschuss.

Die vorhandenen sechs Grenz-/Rampenfelder bleiben verpflichtend, ausschließlich in
Watt beziehungsweise Sekunden. Geräte ohne `charging_backend` sind regelbare Verbraucher in
Watt; den Ampere-Modus gibt es seit 07.12.2026 nicht mehr (HEMS D-074).

| Anbindung | Rückmeldung an HEMS |
|---|---|
| `evms` | `sensor.evms_schnittstelle` |
| `wallbox_provider` | `sensor.wallbox_provider_schnittstelle` |
| `automation` | `sensor.wallbox_automation_schnittstelle` |

## Rückmeldung

Der gewählte Empfänger veröffentlicht eine Schnittstellen-Entität für alle seine
Ladeziele. State: Präfixliste, durch Komma getrennt. Attribute eines Schnappschusses
werden zusammen geschrieben, nicht einzeln nachgetragen.

| Attribut | Typ / Einheit | Pflicht / Bedeutung |
|---|---|---|
| `ladevertrag_version` | Integer | Exakt `1`; unabhängig von älteren Provider-Vertragsversionen |
| `instanz_id` | nichtleerer String | Neue zufällige Prozesskennung bei jedem Start des Herausgebers |
| `<prefix>_rueckmeldung_zaehler` | Integer ≥ 0 | Ändert sich nach jeder neuen vollständigen Rückmeldung für dieses Ziel, auch bei gleichen Messwerten |
| `<prefix>_zuordnung_id` | nichtleerer String | Neue Kennung bei neuer Verbindung/Zuordnung, Fahrzeug- oder Anschlusswechsel; alte Vorgaben werden ungültig |
| `<prefix>_freigabe` | echter Bool | Nur `true` erlaubt die Zuteilung; fehlend/ungültig/false sperrt |
| `<prefix>_sperrgrund` | String oder null | Verständlicher Sperrgrund, optional |
| `<prefix>_istleistung_w` | endliche Zahl ≥ 0 | Tatsächlich gemessene Leistung, niemals ersatzweise geschätzte null |
| `<prefix>_minimum_w` | endliche Zahl ≥ 0 | Aktuell kleinste nutzbare positive Leistungszuteilung; null nur bei tatsächlich stufenlosem Verhalten |
| `<prefix>_maximum_w` | endliche Zahl ≥ Minimum | Aktuell nutzbare Obergrenze; 0 sperrt |
| `<prefix>_energie_wh` | endliche Zahl ≥ 0, optional | Gemessener Zählerstand der Ladeenergie am Messpunkt in Wh, fortlaufend über Ladevorgänge hinweg (seit 06.12.2026). Nie geschätzt oder aus der Leistung integriert; fehlt ein Messwert, fehlt das Attribut |

`<prefix>_energie_wh` dient nur der Datenhaltung, nicht der Regelung. Das HEMS bildet
daraus die Energie je Minute für Data Insight (Vertrag HEMS–Data Insight 0.5). Ein
Rücksprung (Zählerreset, Gerätetausch) oder eine neue `instanz_id` ergibt für die
betroffene Minute keinen Wert; das HEMS rechnet nichts hinzu. Fehlt das Attribut, gibt es
keine Wallbox-Energie. Im Weg über EVMS reicht EVMS die Gesamtenergie des Providers durch.

Die veröffentlichten Grenzen berücksichtigen Gerät, Kabel, Fahrzeug soweit bekannt,
Phasenbetrieb und aktuelle Einschränkungen. Gemeinsame Anschlusslimits mehrerer Geräte
sind gesondert zu lösen; die erste Implementierung garantiert sie nicht automatisch.

HEMS bildet das Maximum der konfigurierten und gemeldeten Untergrenzen und das Minimum
der Obergrenzen. Keine positive nutzbare Spanne, fehlende Leistung, falsche Version oder
fehlende Freigabe ⇒ Ziel inaktiv, bedingungslos null schreiben, auch unter Zwang.
Ein State `unknown`/`unavailable` bleibt trotz alter Attribute ungültig.

Frische wird über beobachtete Änderungen des Tupels Prozesskennung/Zuordnung/Zähler
und eine lokale monotone Uhr ermittelt. Der erste Schnappschuss nach Start oder
Zuordnungswechsel zählt nicht als Lebenszeichen. Erst eine weitere Probe derselben
Prozess-/Zuordnungskennung erlaubt Laden. Bleibt der Zähler bis zur Frist unverändert,
stoppt HEMS das Ziel. Ein Herausgeber darf seinen Zähler nicht allein aufgrund eines
Timers erhöhen, wenn die zugrunde liegende Messung oder der vorgelagerte Dienst ausgefallen ist.

## Wattvorgabe und Zuordnungsbestätigung

HEMS schreibt ausschließlich `input_number.ems_<prefix>_anforderung_leistung_w`.
0 bedeutet Stopp; positive Werte sind Leistungsbudgets, keine Garantie der tatsächlichen
Leistungsaufnahme. HEMS schreibt für diese Wege weder Ampere noch eine Phasenanzahl.
Der Helfer muss 0 sowie den konfigurierten Leistungsbereich darstellen können; vor
Inbetriebnahme passend anlegen. HEMS-interne Ersatzwerte sind keine Ausgabehelfer.

Zusätzlich veröffentlicht HEMS **nach** der Schreibcharge in `sensor.hems_schnittstelle`:

- `ladevertrag_version: 1`;
- `ladeziele`: Objekt mit Schlüssel `<prefix>` und den Feldern `anbindung`,
  `zuordnung_id`, `leistung_w`;
- das bestehende Lebenszeichen `zyklus_zaehler` und `zyklus_intervall_s`.

`leistung_w` bestätigt das Budget für genau diese Zuordnung; für Empfänger mit eigenem
Helfer zählt der Betrag im Helfer (Pflicht 4). Bei Schreibfehler,
inaktivem Ziel oder Notabschaltung steht dort 0. Auch bei unverändertem Helferwert
wird der Commit nach dem Zyklus veröffentlicht. Der bestehende State mit Speicherpräfixen
und `vertrag_version: 2` bleiben aus Kompatibilitätsgründen unverändert; `ladeziele`
ist eine ausdrücklich dokumentierte additive Erweiterung.

### Zusatzfelder der geplanten Wallbox-Klasse (HEMS implementiert)

Für Ladeziele der geplanten Klasse `wallbox` ergänzt HEMS `ladeziele.<prefix>` additiv
um die folgenden Felder. Die Protokollversion bleibt 1. Sie werden bei allen drei
Anbindungen veröffentlicht. Wallbox-Provider und Eigenautomation dürfen sie ignorieren;
EVMS wertet `zugang` für die Zulassung aus. Fehlen die Felder, gilt das Ziel als
Ladeziel ohne Wallbox-Klasse. Für die Ansteuerung bleibt allein `leistung_w` maßgeblich.

| Feld | Typ | Inhalt |
|---|---|---|
| `profil` | `ladepunkt` oder `fahrzeug` | Wirksames Profil; ohne EVMS-Anbindung immer `ladepunkt` |
| `profil_gewaehlt` | `ladepunkt` oder `fahrzeug` | Wert des Profilhelfers nach HEMS-Ersatz |
| `zugang` | `nur_bekannte`, `frei` oder null | Wirksamer Zugang; null bei Anbindungen ohne EVMS |
| `ladeplan` | `ueberschuss` oder `schnell` | Wirksamer Ladeplan |
| `prioritat` | Zahl | Wirksame Priorität, kleinere Zahl hat Vorrang |
| `minimum_w` | Zahl ≥ 0 | Wirksames technisches Minimum aus Ladepunkt und Rückmeldung |
| `maximum_w` | Zahl ≥ 0 | Wirksames technisches Maximum aus Ladepunkt und Rückmeldung |
| `freigabe` | Bool | Ladepunktfreigabe (`input_boolean.ems_<prefix>_freigabe`) |
| `grund` | String oder null | Grund, wenn `leistung_w` 0 ist (Werte siehe unten); sonst null |
| `quelle` | Objekt | Herkunft je Feld: `helfer`, `hems` (Ersatzwert D-061), `addon`, `intern` oder `evms` |

Beispiel für `quelle`: `{"profil": "helfer", "zugang": "hems", "ladeplan": "evms",
"prioritat": "evms", "minimum_w": "helfer", "maximum_w": "addon"}`. Die
Rückmeldegrenzen gehen in `minimum_w` und `maximum_w` ein, ändern aber die
Quellenangabe nicht.

Werte für `grund`, geprüft in dieser Reihenfolge: `notabschaltung`,
`schreiben_fehlgeschlagen`, ein Laufzeitgrund (`schreibziel_fehlt`,
`schreibziel_nicht_verfuegbar`, `schreibziel_ungueltig`, `laderueckmeldung_ungueltig`,
`laderueckmeldung_veraltet`, `wallbox_gesperrt`, `istleistung_ungueltig`,
`ladegrenzen_ungueltig`, `fahrzeugprofil_ungueltig`), `modus_aus`, `regelung_aus`,
`technische_freigabe`, `keine_freigabe`, `mindestauszeit`, `unter_startschwelle`
(nur „Schnell“), `kein_ueberschuss`. Empfänger zeigen unbekannte Werte unverändert an.

**Pflichten des Empfängers vor jeder positiven Geräteausgabe:**

1. Eigene aktuelle Zuordnung und aktiver Befehlsgeber müssen zum Commit passen.
2. `anbindung` muss zum gewählten Weg passen; Version 1 muss unterstützt sein.
3. HEMS-Lebenszeichen muss frisch sein. Erster restaurierter Stand ist kein Lebenszeichen.
   Standardfrist wie im bestehenden Provider: 3 × gültiges Zyklusintervall, sonst 90 s.
4. Der Helferwert muss gültig sein; er ist das wirksame Budget. `ladeziele.<prefix>`
   bestätigt Weg und Zuordnung (Pflichten 1 und 2), nicht den Betrag: Weicht
   `leistung_w` kurz vom Helfer ab (HEMS schreibt erst den Helfer, dann den Commit),
   gilt der Helfer, ohne Zwischenstopp (seit 08.12.2026, wie beim Battery-Provider).
   Ein Weg ohne eigenen Helfer (EVMS) übernimmt `leistung_w` als Budget.
5. Eigene Messung, Gerätefreigabe und technische Grenzen müssen gültig sein.

Fehlt eine Voraussetzung ⇒ Stopp. Null in Helfer oder Commit gilt sofort. Alte positive
Budgets dürfen niemals auf eine neue Zuordnung übertragen werden. Ein EVMS darf das
Lebenszeichen des HEMS nicht durch sein eigenes ersetzen.

Die technische Umsetzung wählt eine zulässige Strom-/Phasenkombination innerhalb des
Budgets und meldet die Istleistung zurück. Kein Aufrunden auf eine höhere Ladestufe.
Phasenumschaltung und deren Schutzzeiten liegen beim Provider beziehungsweise bei der
Eigenautomation. Verhalten und Messtoleranzen werden an Hardware geprüft.

## Betrieb und Migration

Genau ein Steuerungsweg pro physischem Anschluss; direkte und virtuelle Abbildung desselben
Anschlusses nicht parallel im HEMS eintragen. Konfigurationsprüfung über Repo-/Systemgrenzen
ist noch nicht implementiert. Kein automatischer Ausweichweg bei EVMS-Ausfall.

Den Ampere-Weg gibt es seit 07.12.2026 weder im HEMS noch im Provider (HEMS D-074).
Bestehende Ampere-Geräte werden nicht automatisch umgestellt: Das HEMS meldet sie als ungültig,
der Betreiber löscht sie und legt die Wallbox in der Klasse `wallbox` mit Watt-Helfern neu an.
Im Provider wählt er den Befehlsweg `hems_watt` (HEMS) oder `evms` (EVMS).

## Softwareprüfung

HEMS: `tests/test_charging.py` plus bestehende Konfigurations-, Controller-,
Notabschaltungs- und Publisher-Tests. Gegenstellen-/Hardwaretests stehen noch aus.
