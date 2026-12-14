# Konfiguration

Das Add-on kennt zwei Konfigurationsebenen: die **Add-on-Optionen** in Home Assistant
(`config.yaml` → `options`, zur Laufzeit unter `/data/options.json`) und die **HA-Helfer**, über
die im Betrieb geregelt wird.

Die Add-on-Optionen lassen sich an zwei Stellen bearbeiten — der nativen Add-on-Seite von Home
Assistant und dem Bereich **Konfiguration** im Ingress-Panel. Beide schreiben über die
Supervisor-API **dieselbe** Quelle; es gibt keine zweite Konfigurationsdatei und kein direktes
Schreiben nach `/data/options.json`. Ein Revisions-Hash über die rohen gespeicherten Optionen
erkennt eine zwischenzeitliche Änderung an der jeweils anderen Stelle und verhindert, dass sie
überschrieben wird. Eine gespeicherte Änderung wird erst nach einem **Neustart** des Add-ons
wirksam; die Endpunkte dazu stehen in [api-referenz.md](api-referenz.md#konfigurations-endpunkte). Die vollständigen Felder, Pflichtangaben, Entitäten und Fallbacks
stehen in der Referenz [Geräteklassen](device_classes/global.md).

## Umgebungsvariablen

| Variable | Pflicht | Default | Bedeutung |
|---|---|---|---|
| `SUPERVISOR_TOKEN` | ja (im Add-on) | — | Wird vom Supervisor automatisch injiziert. Keine weitere Authentifizierung nötig. |
| `HA_URL` | nein | `http://supervisor/core` | Nur für die lokale Entwicklung außerhalb des Add-on-Containers. |
| `HA_TOKEN` | nein | Wert von `SUPERVISOR_TOKEN` | Long-Lived Access Token für die lokale Entwicklung. |
| `SUPERVISOR_URL` | nein | `http://supervisor` | Nur für Tests und lokale Entwicklung. |
| `HEMS_OPTIONS_PATH` | nein | `/data/options.json` | Nur für die lokale Entwicklung: von wo die Add-on-Optionen **gelesen** werden. |
| `HEMS_DATA_DIR` | nein | `/data` | Nur für die lokale Entwicklung: Verzeichnis des Merkers der Notabschaltung (`notabschaltung.json`, D-059), der internen Ersatzwerte (`interne_werte.json`, D-061) und der Speicher-Sperre (`speicher_sperre.json`, D-066). |

Gelesen werden sie in [`app/ha_client.py`](../app/ha_client.py) (HA-Zugriff),
[`app/supervisor_client.py`](../app/supervisor_client.py) (`SUPERVISOR_TOKEN`, `SUPERVISOR_URL`) und
[`app/main.py`](../app/main.py) (`HEMS_OPTIONS_PATH`). Eine `.env` gibt es nicht — im Add-on-Betrieb
kommt alles vom Supervisor, lokal werden die Variablen exportiert.

Fehlt `SUPERVISOR_TOKEN`, läuft das Add-on außerhalb von Home Assistant: die Konfigurationsseite
schaltet dann sichtbar in einen **Nur-Lese-Modus**. Es wird niemals vorgetäuscht, ein
Supervisor-Schreibvorgang sei erfolgreich gewesen.

Das Add-on-Manifest fordert für die drei Schreibaktionen `hassio_role: manager` an. Eine bereits
installierte ältere Version mit `hassio_role: default` kann die Optionen zwar lesen, bekommt beim
Speichern aber `HTTP 403`. In diesem Fall muss das Add-on auf den korrigierten Stand aktualisiert
oder neu gebaut und danach neu gestartet werden; ein bloßes Neuladen der Ingress-Seite ändert die
vom Supervisor vergebene Rolle nicht.

## Add-on-Optionen

Die kanonische Tabelle aller globalen Optionen und Laufzeit-Defaults steht unter
[Globale Add-on-Optionen](device_classes/global.md#globale-add-on-optionen). Die
klassenspezifischen Felder stehen hier:

| Geräteklasse | Referenz |
|---|---|
| `controllable` | [Regelbares Gerät](device_classes/controllable.md#felder-in-der-add-on-konfiguration) |
| `binary` | [Binäres Gerät](device_classes/binary.md#felder-in-der-add-on-konfiguration) |
| `battery` | [AC-Speicher](device_classes/battery.md#felder-in-der-add-on-konfiguration) |
| `wallbox` | [Wallbox](device_classes/wallbox.md#felder-in-der-add-on-konfiguration) |

Die globale Auswahl `protected_minimum_scope` steht im Ingress-Panel unter „Konfiguration →
Globale Einstellungen“. `binary_only` ist der rückwärtskompatible Standard; der erweiterte Modus
`binary_and_controllable` bindet geschützte Mindestleistungen auch in die Zuteilung regelbarer
Verbraucher ein. Die vollständige Kaskade steht bei den
[globalen Gerätefeldern](device_classes/global.md#geltungsbereich-der-geschützten-mindestleistung).

### Semantik des Überschuss-Sensors

Der Pool wird als `residual_w + Σ current_w` der aktuell vom EMS angeforderten Geräte berechnet.
Der Sensor muss deshalb den **Netz-Überschuss liefern, in dem die bereits vom EMS geschalteten
Lasten noch enthalten (also abgezogen) sind**: positiver Wert = Einspeisung, negativer =
Netzbezug. Liefert er stattdessen den bereits um die EMS-Lasten bereinigten freien Überschuss,
kommt es zu Doppelzählung und Aufschwingen.

`unavailable`, `unknown` oder ein Wert ≤ −50 000 W lösen den Hard-Lockout aus: alle Verbraucher
werden abgeschaltet. Der Lockout prüft bewusst den **Rohwert** — er ist eine
Sensor-Plausibilitätsprüfung, keine Regelgröße, und eine Bereinigung würde einen defekten Sensor
kaschieren.

### Hausleistungsbilanz für AC-Speicher

Sobald mindestens ein AC-Speicher (`class: battery`) konfiguriert ist, ist
`battery_residual_power_entity` ein Pflichtfeld. Dieser zweite Sensor steuert ausschließlich die
**Entladung** der AC-Speicher. Das Laden und die Verteilung an alle Verbraucher verwenden weiterhin
`residual_power_entity`.

Sein Vorzeichenvertrag ist:

- **negativ:** Netzbezug beziehungsweise Unterdeckung;
- **positiv:** Netzeinspeisung.

Die Bilanz enthält die Leistung am Netzübergabepunkt und die Leistung von Speichern, die das HEMS
**nicht** regelt. Vom HEMS geregelte Speicher (`class: battery`) gehören nicht hinein, ihre
Leistung rechnet das HEMS über `netz_support_w` selbst heraus; stünden sie zusätzlich in der
Bilanz, zählte ihre Entladung doppelt (D-063).

**Referenzanlage seit D-063:** Der E3DC ist HEMS-Speicher `e3dc_speicher`. Bilanz und
Überschuss-Sensor sind dort die negierte Netzleistung (`−sensor.e3dc_leistung_netz_modbus`,
geprüft am 12.10.2026).

**Anlage mit selbstregelndem Speicher (Stand der Referenzanlage vor D-063):** Für einen E3DC,
der sich selbst regelt, lautet die Template-Formel:

```text
hausleistungsbilanz_w = −e3dc_leistung_netz
                        + e3dc_leistung_batterie_laden
                        − e3dc_leistung_batterie_entladen
```

Dabei liefert `sensor.e3dc_leistung_netz` positiv den Netzbezug. Die vollständige, mit
`availability` abgesicherte Vorlage steht in
[`erweiterungen/zusatz_sensor_für_speicher_null_einspeisung/ueberschusssensor_von_ha.yaml`](../erweiterungen/zusatz_sensor_für_speicher_null_einspeisung/ueberschusssensor_von_ha.yaml).

Kontrollfälle für diese Variante (E3DC selbstregelnd, AC-Speicher vom HEMS geregelt):

| Situation bei PV `0 W` | Hausleistungsbilanz | HEMS-Entladeziel vor Abschlag |
|---|---:|---:|
| Hauslast `700 W`, E3DC entlädt `700 W`, AC-Speicher steht | `−700 W` | `700 W` |
| Hauslast `700 W`, AC-Speicher entlädt bereits `700 W` | `0 W` | `700 W` |
| Hauslast `700 W`, AC-Speicher lädt bereits `700 W` | `−1400 W` | `700 W` |

Das HEMS rechnet die eigene AC-Entladung heraus und die gemessenen HEMS-Lasten zurück:

```text
battery_residual_bereinigt_w = battery_residual_w − Σ netz_support_w
entlade_basis_w               = battery_residual_bereinigt_w + Σ gemessene_last_w
hausdefizit_w                 = max(−entlade_basis_w, 0)
```

Danach zieht es `input_number.ems_ac_speicher_entlade_abschlag_w` **einmal systemweit** vom
gesamten Entladeziel ab und verteilt den Rest nach `entlade_prioritat`. Der Abschlag ist kein Wert
pro Speicher.

Optional überbrückt ein Speicher bei einem PV-Einbruch die Last eines Überschussverbrauchers, bis
dieser abgeregelt hat (D-060). Dazu müssen am Verbraucher
`input_boolean.ems_<prefix>_aus_speicher_decken` und am Speicher
`input_boolean.ems_<prefix>_uberschussverbraucher_versorgen` auf `on` stehen. Dieser Anteil kommt
nach dem Hausdefizit, und den Abschlag bekommt zuerst das Hausdefizit.

Bei einem selbstregelnden Speicher gilt: Erkennt das HEMS bei dessen Entladung einen negativen
Bilanzwert, fordert es den eigenen Speicher an; der fremde Speicher regelt anschließend selbst
zurück. Die frühere Betriebsannahme der Referenzanlage war eine E3DC-Reaktion in unter zwei
Sekunden bei einem HEMS-Zyklus von drei Sekunden. Reagiert eine Anlage langsamer oder oszilliert
sie, müssen `hoch_regelzeit_s` und die Schrittbegrenzung entsprechend größer gewählt werden.

Ein ausgefallener Bilanzsensor löst **keinen** Hard-Lockout der gesamten Anlage aus. Stattdessen
schreibt das HEMS für alle AC-Speicher aktiv `0 W` und `standby`; die Überschussverbraucher laufen
weiter über den primären Überschuss-Sensor. `speicher_in_residual_enthalten` betrifft nur diesen
primären Sensor und hat auf die Hausleistungsbilanz keine Wirkung.

### Formel statt Einzel-Entität

Wer Rohsensoren erst kombinieren muss (wie in der obigen Hausleistungsbilanz-Formel), muss das
nicht zwingend außerhalb des Add-ons als HA-Template pflegen: Der Bereich **Sensoren** im
Ingress-Panel (Tabs „Überschuss" und „Hausbilanz") erlaubt dieselbe Kombination direkt im Add-on
(D-045, [ADR](adr/D-045-formel-basierte-sensorwerte.md)).

Pro Tab werden beliebig viele Zeilen aus Variablenname und HA-Entität gepflegt
(`residual_formula_variables` bzw. `battery_residual_formula_variables`), darunter ein
eingeschränkter Python-Ausdruck (`residual_formula_code` bzw. `battery_residual_formula_code`), der
diese Namen verwendet und der Variable `ueberschuss` bzw. `hausbilanz` einen Wert zuweisen muss. Für
jede Zeile `<name>` stehen im Code sowohl `<name>` (der Wert, oder `None` wenn die Entität gerade
nichts Brauchbares liefert) als auch `<name>_valid` (`True`/`False`) zur Verfügung — eine Formel
sollte `_valid` prüfen, bevor sie mit dem Wert rechnet, z. B. `ueberschuss = pv if pv_valid else 0`.

**Vorrang:** Die Formel wird vor der oben konfigurierten Einzel-Entität ausgewertet. Liefert sie
einen gültigen, endlichen Wert, ersetzt dieser die Entität vollständig — für den gesamten
restlichen Regelzyklus verhält sich das exakt so, als stünde der berechnete Wert im Sensor. Ist der
Code leer, syntaktisch ungültig, verwendet ein nicht erlaubtes Konstrukt oder wirft zur Laufzeit
einen Fehler (z. B. Division durch 0, oder eine ungeprüfte `_valid`-Referenz), greift **unverändert**
der bisherige Pfad über die konfigurierte Entität — ein Zyklus bricht an einer kaputten Formel nie
ab. Welche Quelle gerade wirkt, steht als `residual_source`/`battery_residual_source`
(`"ha"`/`"formula"`/…) in `/api/status` und wird im Sensoren-Formular sowie auf der Status-Seite
angezeigt (Lehre aus D-041: ein zweiter Mechanismus für denselben Wert muss sichtbar sein, welcher
gerade greift).

Der Code läuft über einen selbstgebauten, eingeschränkten Interpreter (`app/formula.py`) — keine
Schleifen, Funktionsdefinitionen, Imports oder Attributzugriffe, siehe
[sicherheit-datenschutz.md](sicherheit-datenschutz.md#nutzerdefinierte-sensor-formeln-d-045). Ein
„Testen"-Knopf im Formular (`POST /api/config/sensors/test`,
[api-referenz.md](api-referenz.md#post-apiconfigsensorstest)) führt den Entwurf live gegen den
aktuellen HA-Schnappschuss aus, bevor gespeichert wird.

Beide Formel-Felder sind vollständig optional und standardmäßig leer — ohne gepflegte Formel ist das
Verhalten jeder Bestandsanlage unverändert.

### `available_modes`

Legt fest, welche der drei normalen Regelmodi (`manuell`, `nur_heizen`, `nur_laden`) in dieser
Anlage überhaupt verwendet werden; Default sind alle drei. `devices[].allowed_modes` muss eine
Teilmenge davon sein. Die Sondermodi `auto` (Energy Pilot) und `aus` gehören nicht in die Liste und
bleiben immer unterstützt.

Meldet `input_select.ems_regelmodus` einen normalen Modus, der hier nicht aktiviert ist, bleibt der
Zyklus sicher inaktiv — Einzelheiten in
[Normale Modi und Sondermodi](device_classes/global.md#normale-modi-und-sondermodi).

### `speicher_in_residual_enthalten`

Ein AC-gekoppelter Speicher hängt mit eigenem Wechselrichter am Hausnetz; seine Lade- und
Entladeleistung erscheint am Netzübergabepunkt und damit im Überschuss-Sensor. Genau daraus
entsteht die Hauptgefahr: entlädt der Speicher mit 3 kW, steigt der Sensorwert um 3 kW, das HEMS
liest das als Überschuss und schaltet zu — der Netzbezug steigt, der Speicher entlädt mehr.

- `true` (Default) → `residual_bereinigt_w = residual_w − Σ gemessene Entladung`
- `false` → der Sensor rechnet den Speicher bereits heraus, es wird nichts abgezogen

**Vor der Inbetriebnahme prüfen** — ein Fehler hier *ist* die Aufschaukelung. Prüfrezept: HEMS
deaktivieren, den Speicher von Hand auf 1 kW Entladung zwingen, beobachten ob der Sensor um 1 kW
steigt. Steigt er → `true`.

> Speicher, die **nicht** vom HEMS geregelt werden und sich selbst auf Eigenverbrauch fahren,
> sind davon nicht betroffen: ihre Leistung steckt schon im Sensor, und weil sie kein HEMS-Gerät
> sind, wird sie auch nicht abgezogen. Wer sie als `battery` einträgt, zieht sie zweimal ab.

### Geräteliste (`devices`)

Die Felder `name`, `class`, `label`, `entity_prefix` und `allowed_modes` gelten für jede Klasse und
sind unter [Gemeinsame Felder in `devices[]`](device_classes/global.md#gemeinsame-felder-in-devices)
beschrieben. Vollständige Beispiele stehen auf den drei Klassenseiten.

Geräte werden ausschließlich hier verwaltet — für ein neues Gerät genügen ein Eintrag, die
zugehörigen HA-Helfer und ein Add-on-Neustart.

Ungültige Einträge werden beim Start **nicht instanziiert**, verschwinden aber nicht mehr im Log:
sie erscheinen als `inactive_devices` in `/api/status`, mit Geräte-ID, Klasse, Label und den
konkreten Feldfehlern. Die übrigen Geräte bleiben aktiv. Welche Felder je Klasse Pflicht sind,
steht auf den drei Klassenseiten; geprüft wird in
[`app/configuration.py`](../app/configuration.py).

„Beim Start übersprungen“ beschreibt dabei immer den Stand des **laufenden Prozesses**. Ein im
Entwurf korrigiertes Gerät wird erst nach erfolgreichem Speichern und Neustart instanziiert. In der
Geräteliste trägt ein fehlerfreier, noch nicht gespeicherter Eintrag deshalb „Gültiger Entwurf“;
die Statusseite bleibt bis zum Neustart beim tatsächlichen Laufzeitstand.

> Das Schema in `config.yaml` markiert die klassenspezifischen Felder bewusst als **optional**.
> Eine gemischte Objektliste kann keine bedingten Pflichtfelder ausdrücken — eine Pflichtmarkierung
> für `switch_entity` machte jedes `controllable`-Gerät ungültig. Autoritativ ist deshalb die
> Anwendung, und sie liefert Oberfläche und Regelung dieselbe Antwort.

> Da das Schema eine Objektliste enthält, zeigt Home Assistant die Optionen als YAML-Editor an.
> Die Feldbeschreibungen aus `translations/*.yaml` erscheinen in diesem Modus nicht — maßgeblich
> ist die Referenz unter [`device_classes/`](device_classes/global.md).

### Notabschaltung (`emergency_*`)

Quittierpflichtige Notabschaltung (D-059). Gepflegt wird sie im Panel unter „Notabschaltung“;
wirksam wird sie wie alle Optionen nach „Speichern und neu starten“. Keiner der Schlüssel steht in
`GLOBAL_KEYS_FORCING_SHUTDOWN`.

| Schlüssel | Typ | Default | Bedeutung |
|---|---|---|---|
| `emergency_condition_entity` | str | `""` | Bedingungs-Entität, jede Sekunde geprüft. Leer = Notabschaltung aus |
| `emergency_condition_operator` | str | `"=="` | `==`, `!=`, `>`, `>=`, `<`, `<=` (Anzeige `=`, `≠`, `>`, `≥`, `<`, `≤`) |
| `emergency_condition_value` | str | `""` | Sollwert. Pflicht, sobald eine Entität eingetragen ist |
| `emergency_targets` | `[{entity, value}]` | `[]` | Zielzeilen, nach dem Abwurf in eingetragener Reihenfolge geschrieben |

**Vergleich.** `>`, `≥`, `<` und `≤` vergleichen nur Zahlen; ein nicht numerischer Zustand oder
Sollwert gilt als „nicht prüfbar“. `=` und `≠` vergleichen numerisch, wenn beide Seiten Zahlen
sind (`1.0` = `1`), sonst als Text ohne Groß-/Kleinschreibung. Ein Dezimalkomma wird akzeptiert.
`unavailable`, `unknown` und eine fehlende Entität lösen **nie** aus.

**Zielzeilen.** Was `value` bedeutet, entscheidet die Domain der Entität:

| Domain | `value` | Service |
|---|---|---|
| `switch`, `input_boolean`, `light`, `fan` | `on` oder `off` | `turn_on` / `turn_off` |
| `select`, `input_select` | Option, genau wie in HA | `select_option` |
| `number`, `input_number` | Zahl | `set_value` |
| `button`, `input_button` | leer | `press` |
| `script` | leer | `script.turn_on` |

Eine ungültige Bedingung schaltet die Überwachung ab und steht als `config_error` im Status, im
Panel und im Log. Eine ungültige Zielzeile wird beim Auslösen übersprungen und geloggt.

### Flow Card (`flow_*`)

Anzeigeoptionen der **Skytech Power Flow Card** (D-046). Sie beeinflussen die Regelung nicht:
keiner der Schlüssel steht in `GLOBAL_KEYS_FORCING_SHUTDOWN`, und die drei Gerätefelder sind
zusätzlich vom Abschaltvergleich ausgenommen (D-048) — ein geändertes Icon schaltet keinen
Heizstab ab.

Gepflegt wird das im Panel unter „Flow Card". Die Geräte kennt die Karte bereits aus der
Geräteliste; hier stehen nur die Anlagenwerte, die das HEMS sonst nirgends braucht.

| Schlüssel | Typ | Default | Bedeutung |
|---|---|---|---|
| `flow_publish` | bool | `false` | Veröffentlichung ein/aus. Aus heißt: es wird keine einzige Entität geschrieben |
| `flow_title` | str | `"Leistungsfluss"` | Überschrift der Karte. Leer = keine Überschrift |
| `flow_watt_threshold` | int (0…100000) | `1000` | Ab diesem Betrag zeigt die Karte kW statt W |
| `flow_animation` | bool | `true` | Wandernde Punkte auf den Flusslinien |
| `flow_house_node` | bool | `true` | Hausknoten zeichnen |
| `flow_freigabe_ring_farbe` | str | `""` | CSS-Farbe des Rings um ein freigegebenes Gerät. Leer = weißer Standardwert der Karte |
| `flow_pv_power_entities` | `[{entity, in_summe}]` | `[]` | PV-Leistungssensoren. Leer = kein Erzeugungsknoten |
| `flow_pv_label` | str | `"Photovoltaik"` | Anzeigename des Erzeugungsknotens |
| `flow_grid_power_entity` | str | `""` | Signierter Netzsensor |
| `flow_grid_power_sign` | list | `"positiv_bezug"` | `positiv_bezug` \| `positiv_einspeisung` |
| `flow_grid_import_entity` | str | `""` | Alternative: getrennter Bezugssensor |
| `flow_grid_export_entity` | str | `""` | Alternative: getrennter Einspeisesensor |
| `flow_grid_label` | str | `"Netz"` | Anzeigename des Netzknotens |
| `flow_house_power_entity` | str | `""` | Hausleistung. Leer = die Karte rechnet die Bilanz |
| `flow_house_label` | str | `"Haus"` | Anzeigename des Hausknotens |
| `flow_battery_label` | str | `""` | Anzeigename des Batterieknotens. Leer und ohne SoC = kein Knoten |
| `flow_battery_soc_entity` | str | `""` | Ladestand in Prozent |

Eine Kapazität wird **nicht** gepflegt. Der Vertrag kennt das Feld
`standard.batterie.capacity_kwh` weiterhin, das HEMS befüllt es aber nicht: es braucht die
Kapazität für nichts. Als Option mit dem Default `null` hatte sie den Add-on-Start blockiert —
die Schemaprüfung des Supervisors sieht einen Schlüssel ohne Wert und verlangt eine Eingabe,
obwohl das Feld als optional markiert ist. **Keine Option unter `options:` darf deshalb `null`
sein**; ein Test wacht darüber.
| `flow_battery_power_entity` | str | `""` | Variante A: ein signierter Sensor |
| `flow_battery_power_sign` | list | `"positiv_laden"` | `positiv_laden` \| `positiv_entladen` |
| `flow_battery_charge_power_entity` | str | `""` | Variante B: Ladesensor |
| `flow_battery_discharge_power_entity` | str | `""` | Variante B: Entladesensor |
| `flow_nav_pv`, `flow_nav_grid`, `flow_nav_house`, `flow_nav_battery`, `flow_nav_rest` | str | `""` | Navigationsziel je Knoten, z. B. `/dashboard-pv/pv` |

Je Gerät kommen drei Felder dazu — sie gehören zum Gerät, damit sie ein Umsortieren der Liste
überleben: `flow_show` (bool, Default `true`), `flow_icon` (Icon-Name der Form `satz:name`, leer = die Karte wählt
nach Geräteklasse) und `flow_color` (CSS-Farbe als Override, leer = Skytech-Akzent). Siehe
[Gemeinsame Felder in `devices[]`](device_classes/global.md#gemeinsame-felder-in-devices).

**Erzeugung: Summe oder Aufschlüsselung.** Eine Anlage hat oft einen Sensor für die
Systemleistung **und** je einen für die einzelnen Strings. Beides zu summieren verdoppelte die
Erzeugung. Je Zeile legt `in_summe` deshalb fest, ob sie zählt (Default `true`, damit
Bestandskonfigurationen sich unverändert verhalten) oder nur als Aufschlüsselung unter dem
Erzeugungsknoten erscheint. Der Publisher trennt beides in `standard.pv_power_entities` und
`standard.pv_detail_entities` — die Karte summiert die zweite Gruppe **nie**.

**Navigationsziele.** Je Knoten lässt sich eine Dashboard-Ansicht hinterlegen, auf die ein Klick
springt: `flow_nav_pv`, `flow_nav_grid`, `flow_nav_house`, `flow_nav_battery`, `flow_nav_rest` und
je Gerät `flow_navigation`. Leer heißt: der Klick öffnet wie bisher den More-Info-Dialog. Im Panel
unter „Flow Card" steht dafür ein Auswahlfeld; die Liste holt das Add-on über
`GET api/flow/dashboards` (D-049).

Zulässig ist ausschließlich ein Pfad innerhalb dieser Instanz — beginnend mit `/`, nicht mit `//`,
ohne Doppelpunkt und ohne Leerraum. Das schließt `http://…` und `javascript:…` aus. Geprüft wird
die **Form**, nicht die Existenz: eine gelöschte Ansicht darf die Konfiguration nicht ungültig
machen.

Wie die drei Anzeigefelder ist auch `flow_navigation` vom Abschaltvergleich ausgenommen (D-048).

**Prüfregeln.** Beim Netz gilt entweder der signierte Sensor **oder** das Paar aus Bezug und
Einspeisung, nie beides; analog bei der Batterie. Wird die Batterie überhaupt gezeichnet (Label
oder SoC gesetzt), ist genau eine Leistungsvariante Pflicht. `flow_publish: true` verlangt
mindestens einen Anlagenwert. Jede PV-Zeile braucht eine Entität, Duplikate sind ein Feldfehler.
`flow_icon` muss die Form `satz:name` haben (`mdi:radiator`, `cli:beispiel`) — das Icon-Set ist
frei, nur ein fehlendes Präfix ist ein Fehler. Eine Entität, die bereits als Netzsensor eingetragen ist,
darf nicht zusätzlich als Erzeugung dienen — Netzleistung ist keine Erzeugung, und die Karte
rechnet die Hausbilanz daraus. Leere Werte sind sonst überall gültig — die Karte kommt mit
fehlenden Knoten zurecht.

**Empfehlung `recorder`.** Beide veröffentlichten Entitäten gehören in die Ausschlussliste,
solange keine Historie gewünscht ist: `sensor.skytech_hems_flow_status` ändert sich jeden Zyklus.

```yaml
recorder:
  exclude:
    entities:
      - sensor.skytech_hems_flow_config
      - sensor.skytech_hems_flow_status
```

### Dynamischer Strompreis (`tariff_*`, `pv_*`)

Preis- und Prognosemodul (D-065, Phase P3). Es erhebt nur Daten und zeigt sie an – es schaltet
nichts und gehört deshalb nicht zu den Optionen, deren Änderung Geräte vorsorglich abschaltet.
Gepflegt im Bereich **Dynamischer Strompreis** der Oberfläche.

| Option | Typ | Default | Bedeutung |
|---|---|---|---|
| `tariff_enabled` | bool | `false` | Modul an/aus. Aus = keine Auswertung, keine Anzeige-Sensoren |
| `tariff_price_entity` | Entity-ID (`sensor.*`) | leer | Preissensor mit dem tatsächlich zu zahlenden Endpreis in €/kWh; Pflicht bei `tariff_enabled` |
| `tariff_price_interval` | `auto` · `15` · `60` | `auto` | Raster der Preiskurve. `auto` = aus `end_time − start_time` ermittelt; ein fest gewähltes Raster, das der Sensor nicht hat, macht die Kurve ungültig |
| `tariff_tomorrow_warning_time` | `hh:mm` | `15:00` | Ab dieser Uhrzeit (Berliner Zeit) Warnung, wenn die Kurve noch nicht bis Ende morgen reicht |
| `pv_today_entity`, `pv_tomorrow_entity`, `pv_today_remaining_entity` | Entity-ID (`sensor.*`) | leer | PV-Prognose heute, morgen und Rest heute in kWh (Helios, z. B. `sensor.helios_hausdach_energy_day_1`/`_day_2`/`_today_remaining`) |
| `pv_curve_entity` | Entity-ID (`sensor.*`) | leer | Sensor mit der PV-Prognosekurve im Attribut, z. B. `sensor.helios_hausdach_power_now` |
| `pv_curve_attribute` | Attributname | `forecast` | Attribut mit der Kurve: Liste von `{datetime, watts, p10, p90}` |

**Format des Preissensors** (Vorbild `sensor.epex_spot_data_total_price_2`): Einheit `€/kWh`
oder `EUR/kWh`, Attribut `data` als Liste von `{start_time, end_time, price_per_kwh}` mit
Zeitstempeln samt Zonenangabe. Die Kurve gilt nur, wenn alle Einträge dasselbe Raster (15 oder
60 min) haben, lückenlos aufsteigen, endliche Preise tragen (negative sind gültig) und der aktuelle
Zeitpunkt darin liegt. Sonst steht der Grund im Status, es gibt keinen Ersatzwert. Gerechnet wird
über Zeitstempel, deshalb sind Tage mit 92 oder 100 Viertelstunden kein Sonderfall.

Das Modul liest im eigenen Minutentakt den Zustand, den der Regelzyklus ohnehin holt; es löst
keine eigene HA-Abfrage aus. Ist dieser Zustand älter als 5 min, gilt nichts als aktuell.

**Speicherung in Skytech Data Insight (Phase P4).** Schnittstelle:
[Vertrag](../contract/contract_hems_data_insight/contract_hems_data_insight.md) Version 0.5
(seit 06.12.2026 zusätzlich der Zuteilungsrang `hems.rang_<geraet>` je Gerät und die gemessene
Energie `hems.energie_<geraet>` je Wallbox).

| Option | Typ | Default | Bedeutung |
|---|---|---|---|
| `tariff_house_load_entity` | Entity-ID (`sensor.*`) | leer | Gesamter Hausverbrauch in W, seit D-075 nur Aufzeichnung |
| `pv_actual_entity` | Entity-ID (`sensor.*`) | leer | Gemessene PV-Leistung in W, Ist-Wert zur PV-Prognose |
| `insight_host` | `auto` oder Hostname | `auto` | `auto` sucht das Add-on `*_skytech_data_insight` über den Supervisor |
| `insight_port` | Port | `5432` | PostgreSQL-Port im Add-on-Netz |
| `insight_password` | Passwort (Secret) | leer | Passwort von `skytech_hems`; in Data Insight auf der Seite „Zugänge“ erzeugen. Leer = Speicherung aus |
| `devices[].tariff_in_house_load` | bool, nur `battery` | `false` | Steckt der Speicher im Gesamtzähler des Hausverbrauchs? Dann braucht er Lade- und Entladezähler. Nur Grundlast, kein Regelpfad |
| `devices[].energy_entity` | Entity-ID, nur `controllable`, `binary` | leer | Energiezähler des Geräts in kWh oder Wh (Rolle `geraet_energie:<geraet>`) |
| `devices[].energy_in_house` | bool, `controllable`, `binary`, `wallbox` | `true` | Steckt das Gerät im Gesamtzähler des Hausverbrauchs? Dann wird seine Energie von der Grundlast abgezogen |
| `tariff_grid_power_entity` | Entity-ID (`sensor.*`) | leer | Leistung am Netzanschluss in W, **positiv = Bezug** (Rolle `netz_leistung`) |
| `tariff_grid_import_energy_entity`, `tariff_grid_export_energy_entity` | Entity-ID (`sensor.*`) | leer | Zähler für Netzbezug und Einspeisung in kWh oder Wh |
| `pv_actual_energy_entity` | Entity-ID (`sensor.*`) | leer | Zähler des PV-Ertrags in kWh oder Wh |
| `tariff_house_load_energy_entity` | Entity-ID (`sensor.*`) | leer | Gesamtzähler des Hausverbrauchs in kWh oder Wh. Ohne ihn keine Grundlast |
| `devices[].tariff_charge_energy_entity`, `devices[].tariff_discharge_energy_entity` | Entity-ID, nur `battery` | leer | Zähler der geladenen bzw. entladenen Energie in kWh oder Wh |

Netzanschluss und Zähler sind optional und reine Datenerhebung (Vertrag 0.3). Leistungsrollen
brauchen die Einheit `W`, Zähler `kWh` oder `Wh`; sonst ordnet das HEMS die Rolle nicht zu und zeigt
einen Hinweis in der Karte „Speicherung in Data Insight“.

Alle Zähler werden im Bereich **„Energie“** gepflegt (D-075). Grundlast = Zuwachs des
Gesamtzählers − Energie aller Geräte mit `energy_in_house` (Gerätezähler bzw. bei Wallboxen
`hems.energie_<geraet>` aus der Laderückmeldung) − Ladeenergie + Entladeenergie der Speicher mit
`tariff_in_house_load`. Gerechnet wird je abgeschlossenem 15-min-Slot, sobald sein Ende 2 min
zurückliegt; der Wert steht in jeder Minute des Slots. Nur echte Zähler zählen: fehlt einem
enthaltenen Gerät der Zähler, gibt es keine Grundlast (Hinweis in „Speicherung in Data Insight“);
fehlt in einer Minute ein Zählerwert, entfällt der Slot. Nach einem Ausfall wird bis zu 10 Tage
nachgerechnet, je Takt höchstens 2 Tage; alle 15 min prüft das HEMS zusätzlich die letzten 24 h. Zu Data Insight verbindet sich das HEMS nur über
IPv4 (Data Insight lässt `skytech_hems` nur aus dem IPv4-Add-on-Netz zu).

**Verbrauchsprognose, Reichweite und Netzlade-Freigabe (Phase P5).** Reine Anzeige, schaltet nichts.

- Verbrauchsprognose `profil_v1`: aus `hems.grundlast_w` der letzten 28 Tage, je Berliner Uhrzeit
  und Tagtyp (Werktag, Samstag, Sonntag; Feiertage noch nicht), gewichteter Median mit p10/p90,
  jüngere Tage zählen mehr (Halbwertszeit 7 Tage). Unter 7 Tagen Historie gibt es keine Prognose.
  Neu gerechnet und in Data Insight gespeichert wird stündlich; ohne Data Insight entfällt sie.
- Reichweite: alle Speicher mit `capacity_kwh` > 0 als ein Gesamtspeicher. Nutzbar = (SoC − `soc_min`)
  × Kapazität × Entladewirkungsgrad. Vorausgerechnet je Viertelstunde mit Verbrauchs- und
  PV-Prognose; Überschuss lädt bis `soc_max`, höchstens mit der Summe der Ladeleistungen. Dreifach: Median, vorsichtig (Verbrauch p90, PV p10)
  und zuversichtlich (Verbrauch p10, PV p90).
- Neue Optionen je Speicher: `tariff_efficiency_charge`, `tariff_efficiency_discharge`
  (0,5–1,0, Default 0,92).
- Netzlade-Schalter sind HA-Helfer, die der Nutzer selbst anlegt; das HEMS liest sie nur:
  `input_boolean.ems_netzladen_freigabe`, `input_boolean.ems_netzladen_manuell` und je Speicher
  `input_boolean.ems_<prefix>_netzladen_erlaubt`. Zulässig = Freigabe UND (Manuell ODER PV reicht
  nicht); je Speicher zusätzlich dessen Schalter. Das PV-Kriterium kommt mit der Steuerungslogik und
  gilt bis dahin als nicht erfüllt. Das HEMS lädt weiterhin nie aus dem Netz.

## Konfigurationsdateien

| Datei | Zweck | Eingecheckt |
|---|---|---|
| `config.yaml` | Add-on-Manifest: Version, Optionen, Schema, Ingress | ja |
| `repository.yaml` | Manifest des Custom-Repositories | ja |
| `translations/de.yaml`, `translations/en.yaml` | Feldbeschreibungen der Optionen | ja |
| `/data/options.json` | Vom Supervisor erzeugte Laufzeitkonfiguration; wird nur **gelesen** | nein (nicht im Repo) |
| `/data/notabschaltung.json` | Merker der Notabschaltung (D-059), vom Add-on atomar geschrieben. Fehlt = nicht aktiv, unlesbar = aktiv | nein (nicht im Repo) |
| `/data/interne_werte.json` | HEMS-interne Ersatzwerte für fehlende HA-Helfer (D-061), atomar geschrieben. Fehlt = leer, unlesbar = wirkt nicht und wird nicht überschrieben | nein (nicht im Repo) |
| `/data/speicher_sperre.json` | Sperre der Speicher am SoC-Maximum (D-066), atomar und nur bei Änderung geschrieben. Fehlt oder unlesbar = keine Sperre, wird beim nächsten Wechsel neu geschrieben | nein (nicht im Repo) |

## Secrets

- Zugangsdaten kommen ausschließlich aus Umgebungsvariablen oder Passwort-Optionen des Add-ons —
  nie aus dem Code, nie aus einer eingecheckten Datei.
- `insight_password` (D-065) ist eine Passwort-Option. `GET /api/config` liefert sie immer leer,
  dazu `secrets_set.insight_password` als Ja/Nein. Beim Speichern heißt ein leerer Wert
  „unverändert“, `null` heißt „entfernen“.
- Der Token taucht nie in Logs, Fehlermeldungen oder Commit-Messages auf.
- Fehlt der Token, schlägt der erste HA-Aufruf mit einer Fehlermeldung im Log fehl und der Zyklus
  wird als fehlerhaft markiert; geschaltet wird nichts.
- Weitergehende Regeln: [sicherheit-datenschutz.md](sicherheit-datenschutz.md).

## Wallbox-Ladeziele und EVMS (D-071)

Ein Ladepunkt in Watt ist ein Gerät der Klasse `wallbox` (D-073); im Formular
„Wallbox (Ladepunkt in Watt)“. Dort wird `charging_backend` gewählt: `evms`,
`wallbox_provider` oder `automation`. `charging_feedback_timeout_s` begrenzt das Alter der
Rückmeldung (Standard 90 Sekunden). Ein alter Eintrag `controllable` mit `charging_backend`
wird als `wallbox` gelesen. Felder: [Wallbox](device_classes/wallbox.md).
[Grenzen, Beispiel und Migration](device_classes/charging.md). Gegenstellen noch nicht freigegeben.
