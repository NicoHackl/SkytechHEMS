# Vertrag: SkytechHEMS ↔ Skytech EVMS

**Version: 0.15 — 08.12.2026.**

| Seite | Status |
|---|---|
| HEMS | Watt-Anbindung und Geräteklasse Wallbox (Ladepläne, Profilwahl, Fahrzeugwerte vom EVMS, Zusatzfelder in `ladeziele`) implementiert und softwaregetestet, noch nicht veröffentlicht. Oberfläche und Zuteilungsrang folgen. |
| EVMS | Implementiert und softwaregetestet gegen simulierten Provider und simuliertes HEMS (Add-on 0.2.0, 08.12.2026): Rückmeldung je Präfix mit Zuordnungsart und Fahrzeugwerten, Zulassung, RFID-Erkennung, Fahrzeugplatz-Helfer mit EVMS-Ersatzwerten, Wiederanlauf |
| Gemeinsamer Betrieb | Nicht abgenommen; Hardware fehlt |

Autoritatives Austauschformat: [Watt-Ladeprotokoll 1](charging_protocol.md).
Beide Dateien liegen unter demselben relativen Pfad wortgleich in beiden Repositories.

## Ladepunkt und Regelungsquelle

Im HEMS richtet der Betreiber je unabhängig steuerbarem Anschluss einen dauerhaften
virtuellen Ladepunkt ein. Im EVMS verknüpft er diesen mit dem physischen Anschluss
des Providers. Beim Anstecken ordnet EVMS das erkannte Fahrzeug diesem Anschluss
für den laufenden Vorgang zu.

Für den Weg über EVMS wird am Ladepunkt gewählt, welche betrieblichen Einstellungen
gelten. Bei Ladepunktregelung stammt etwa die Priorität aus
`input_number.ems_<prefix>_prioritat`, bei Fahrzeugregelung aus dem Helfer des
zugeordneten virtuellen Fahrzeugplatzes, etwa `input_number.evms_fahrzeug1_prioritat`.
Eine kleinere Zahl hat in beiden Fällen Vorrang. Die gewählte Quelle bestimmt
auch den Ladeplan. Technische Grenzen hängen nicht von der Profilwahl ab.

## Profilhelfer und Übergabe (V1, Entwurf)

Ladepunkt und Fahrzeugplatz haben gleich aufgebaute Helfer. Nur Ladeplan und
Priorität folgen der Profilwahl. Technische Grenzen und Freigabe gelten immer.

| Einstellung | Wirkung | Ladepunkt (HEMS) | Fahrzeugplatz (EVMS) |
|---|---|---|---|
| Ladeplan „Überschuss“ / „Schnell“ | aktives Profil | `input_select.ems_<prefix>_ladeplan` | `input_select.evms_fahrzeugN_ladeplan` |
| Priorität, kleinere Zahl hat Vorrang | aktives Profil | `input_number.ems_<prefix>_prioritat` | `input_number.evms_fahrzeugN_prioritat` |
| Technisches Minimum in W, 0 = kein Minimum | immer | `input_number.ems_<prefix>_min_technisch_w` | `input_number.evms_fahrzeugN_min_technisch_w` |
| Technisches Maximum in W, 0 = keine Leistung | immer | `input_number.ems_<prefix>_max_technisch_w` | `input_number.evms_fahrzeugN_max_technisch_w` |
| Ladefreigabe | immer | `input_boolean.ems_<prefix>_freigabe` | `input_boolean.evms_fahrzeugN_freigabe` |

Profilwahl und Zugang sind Helfer des HEMS-Ladepunkts:
`input_select.ems_<prefix>_profil` mit „Ladepunkt“ oder „Fahrzeug“ und
`input_select.ems_<prefix>_zugang` mit „Nur bekannte Fahrzeuge“ oder „Frei“.
Ersatzwerte nach HEMS D-061 sind „Ladepunkt“ und „Nur bekannte Fahrzeuge“.
EVMS liest den wirksamen Zugang aus `sensor.hems_schnittstelle` und entscheidet
danach über die Zulassung.

Die technischen Ladepunkthelfer entsprechen denen des regelbaren Verbrauchers
(Heizstab) mit den Add-on-Feldern `technical_minimum` und `technical_maximum` als
Ersatzwert. Die Fahrzeughelfer gelten, solange ein Fahrzeug zugeordnet ist. Ein
Gast hat keine Fahrzeuggrenzen. Optionale fachliche Mindest- und Höchstwerte je
Profil sind für eine spätere Version vorgesehen.

Die Ladepunkthelfer gehören dem HEMS. Für sie gelten die HEMS-internen
Ersatzwerte (HEMS D-061). Eine Freigabe wird nie ersetzt. Die Fahrzeugplatzhelfer
gehören dem EVMS. EVMS liest sie, setzt bei fehlendem oder ungültigem Helfer einen
im EVMS hinterlegten Ersatzwert ein und veröffentlicht die wirksamen Werte je
HEMS-Präfix in `sensor.evms_schnittstelle`. Technische Fahrzeuggrenzen verrechnet
EVMS mit den Provider-Grenzen in `<prefix>_minimum_w` und `<prefix>_maximum_w`,
die Fahrzeugfreigabe in `<prefix>_freigabe` samt `<prefix>_sperrgrund` des
Watt-Ladeprotokolls. Zusätzlich übergibt EVMS je HEMS-Präfix nur die folgenden
Attribute. Auch EVMS ersetzt nie eine Freigabe.

| Attribut in `sensor.evms_schnittstelle` | Typ | Inhalt |
|---|---|---|
| `<prefix>_zuordnung_art` | `fahrzeug`, `gast` oder `keine` | Art der aktuellen Zuordnung |
| `<prefix>_fahrzeugplatz` | String oder null | Virtueller Fahrzeugplatz, etwa `fahrzeug1`; null bei Gast oder ohne Fahrzeug |
| `<prefix>_fahrzeug_name` | String oder null | Anzeigename des realen Fahrzeugs; null bei Gast oder ohne Fahrzeug |
| `<prefix>_fahrzeug_ladeplan` | `ueberschuss`, `schnell` oder null | Wirksamer Ladeplan des Fahrzeugplatzes nach EVMS-Ersatz; null heißt ungültig |
| `<prefix>_fahrzeug_prioritat` | Zahl oder null | Wirksame Priorität des Fahrzeugplatzes nach EVMS-Ersatz; null heißt ungültig |

Ein erkanntes Fahrzeug ohne Fahrzeugplatz meldet EVMS als `gast` (seit 0.15): Es lädt mit dem
Ladepunktprofil und nur mit der Ladepunktfreigabe, auch bei „Nur bekannte Fahrzeuge“; in der
Ladehistorie steht der Vorgang beim Fahrzeug.

Die Attribute gehören zum selben Schnappschuss wie `<prefix>_zuordnung_id`. Bei
`zuordnung_art` `gast` oder `keine` sind die vier Fahrzeugattribute null, und HEMS
wendet das Ladepunktprofil an. Bei `fahrzeug` und aktivem Fahrzeugprofil ergibt ein
null-Wert bei Ladeplan oder Priorität 0 W mit Grund `fahrzeugprofil_ungueltig`.
HEMS liest die Fahrzeughelfer nicht selbst. Ist ein Fahrzeugwert ohne Ersatz
ungültig, meldet EVMS ihn als ungültig. Bei einer technischen Grenze oder der
Freigabe gibt HEMS dann immer 0 W vor, bei Ladeplan oder Priorität nur bei
aktivem Fahrzeugprofil.

Die Ladepunktfreigabe gilt immer. Ist ein Fahrzeug zugeordnet, muss zusätzlich
dessen Freigabe aktiv sein, unabhängig vom aktiven Profil. Ein Gast benötigt nur
die Ladepunktfreigabe.

HEMS zeigt in `sensor.hems_schnittstelle` je Ladepunkt das aktive Profil, die
wirksamen Werte und deren Quelle an; die Felder stehen im Abschnitt „Zusatzfelder der
geplanten Wallbox-Klasse“ des [Watt-Ladeprotokolls](charging_protocol.md). EVMS zeigt
in `sensor.evms_schnittstelle` Zuordnungsart, Fahrzeugplatz und reales Fahrzeug
(Tabelle oben). Beide Ingress-Oberflächen stellen dies ebenfalls dar. Eine
Übersteuerung je Vorgang ist in V1 nicht vorgesehen.

HEMS verteilt die Wattbudgets anhand der wirksamen Einstellungen. Der Befehlsweg
bleibt HEMS → EVMS → Provider. Fahrzeug- und Hardwaregrenzen gelten bei beiden
Regelungsquellen. Strom, Phasen und Gerätefreigabe setzt der Provider um.

## Ladepläne der geplanten Wallbox-Klasse (V1)

**Überschuss.** HEMS teilt den verfügbaren PV-Überschuss nach der Priorität des
aktiven Profils zu. Der Plan benötigt weder Energiemenge noch Reichweite oder
Abfahrtszeit. Sinkt die PV-Leistung, können Zeitschutz und Abregelrampe bis zum
nächsten zulässigen Abregeln oder Pausieren vorübergehend Netzbezug bewirken.

**Schnell.** Das wirksame Maximum ist die angeforderte Zielleistung. HEMS
reserviert sie vorrangig für den freigegebenen Ladepunkt. Fehlende PV-Leistung
darf das Netz liefern. Nur der verbleibende Überschuss steht für die Verteilung
an weitere Verbraucher zur Verfügung. Der Prioritätshelfer behält seinen Wert.
Bei 13 kW verfügbarem Überschuss und 11 kW wirksamem Soll bleiben 2 kW für
andere Verbraucher, auch wenn der Provider nur 7 kW Istleistung meldet.

Beim Wechsel von „Überschuss“ auf „Schnell“ entfällt die Wartezeit auf das Ende
der HEMS-Mindestauszeit.

**Planwechsel (V1).** Beim Wechsel auf „Schnell“ springt der Sollwert im nächsten
Zyklus ohne Hochregelzeit und Schrittweite auf das wirksame Maximum, etwa bei
laufender Ladung von 3 auf 8 kW. Beim Rückwechsel auf „Überschuss“ springt er im
nächsten Zyklus ohne Runterregelzeit, Schrittweite und Mindestlaufzeit auf die
Überschusszuteilung. Liegt diese unter der wirksamen Startschwelle, gibt HEMS
sofort 0 W vor, und die Mindestauszeit beginnt. Bei 8 kW Soll und 2 kW Überschuss
wird bei einer Startschwelle von 1,4 kW 2 kW vorgegeben, bei 2,3 kW pausiert die
Ladung. Danach gelten wieder die Hoch- und Runterregelzeiten und Schrittweiten
des Überschussladens. Bei der Verteilung an weitere Verbraucher zählt der jeweils
vorgegebene Sollwert des Ladepunkts als belegt, nicht die gemeldete Istleistung.
Technische Schutzzeiten der Wallbox und des Providers bleiben unberührt.

**Vorrang und Speicher bei „Schnell“.** Regelmodus `aus`, deaktivierte Regelung,
ein Modus außerhalb der erlaubten Modi des Ladepunkts und Notabschaltung ergeben
auch bei „Schnell“ 0 W. Den Fehlbetrag einer Wallbox auf „Schnell“ deckt ein
Speicher nur, wenn am Ladepunkt `input_boolean.ems_<prefix>_schnell_aus_speicher_decken`
und am Speicher `input_boolean.ems_<prefix>_uberschussverbraucher_versorgen` aktiv
sind, nach dem Hausdefizit und bis zum SoC-Minimum. Sonst liefert das Netz. Im Plan
„Überschuss“ gilt die bestehende Überbrückung mit `ems_<prefix>_aus_speicher_decken`.
Die Wallbox-Klasse hat keinen Zwang; „Schnell“ ersetzt ihn.

„Optimiert“ mit Energie-, Reichweiten- und Zeitvorgaben sowie dynamischen
Tarifen ist für eine spätere Version zurückgestellt.

## Startschwelle und Zeitschutz der geplanten Wallbox-Klasse (V1)

Für einen Ladestart muss das zugeteilte Wattbudget alle geltenden technischen
Untergrenzen erreichen. Das technische Minimum ist der höchste Wert aus den
anwendbaren Grenzen von Ladepunkt, Fahrzeug und aktueller Rückmeldung,
unabhängig vom aktiven Profil. Freigabe, gültige Rückmeldung und nutzbare Obergrenze bleiben
Voraussetzungen gemäß [Watt-Ladeprotokoll](charging_protocol.md).

Beispiel: 1,4 kW technisches Minimum am Ladepunkt und 2,3 kW am Fahrzeug
ergeben bei beiden Profilen einen Start ab 2,3 kW. Ein Gast startet ab 1,4 kW,
sofern die Rückmeldung nicht mehr verlangt.

Mindestlaufzeit und Mindestauszeit gehören zum HEMS-Ladepunkt. Beim Wechsel
des Sollwerts von 0 W auf eine zulässige Ladeleistung beginnt die Mindestlaufzeit.
Während dieser Zeit darf HEMS bis zum technischen Minimum herunterregeln.
Reguläres Pausieren ist nach Ablauf der Mindestlaufzeit möglich. Beim Wechsel
auf 0 W beginnt die Mindestauszeit. Im Ladeplan „Überschuss“ darf die Ladung
nach ihrem Ablauf erneut starten. Beim Umschalten von „Überschuss“ auf „Schnell“
darf HEMS den Start bereits während der laufenden Mindestauszeit anfordern.
Ladefreigabe, gültige Rückmeldung, Leistungsgrenzen und technische Schutzzeiten
der Wallbox gelten auch bei diesem Start. Ein Profilwechsel oder eine Änderung zwischen positiven
Sollwerten startet die Zeiten nicht neu. Beim Überschussladen gelten auch die
Hoch- und Runterregelzeiten sowie die Schrittweiten. Notabschaltung, entzogene
Freigabe und ungültige Rückmeldung führen unmittelbar zu einer Vorgabe von 0 W.

## Maximale Ladeleistung (V1)

Die kleinste gültige technische Obergrenze von Ladepunkt, Fahrzeug und aktueller
Provider-Rückmeldung bestimmt das wirksame Maximum, unabhängig vom aktiven Profil.
Ein fachliches Maximum je Profil ist für eine spätere Version vorgesehen.

Bei 11 kW an der Wallbox und 8 kW am Auto beträgt das wirksame Maximum 8 kW,
sofern die Rückmeldung diese Leistung erlaubt. Das Budget für „Schnell“ richtet sich nach diesem
wirksamen Maximum. Liegt es unter der wirksamen Startschwelle, bleibt die
Startvorgabe bei 0 W. Die Anforderungen des Watt-Ladeprotokolls an eine gültige
Rückmeldung gelten bei beiden Profilen.

## Zulassung am Ladepunkt

Unabhängig von der Regelungsquelle sind zwei Zugangsarten vorgesehen. Bei
„Nur bekannte Fahrzeuge“ setzt die Zulassung eine eindeutige Fahrzeugzuordnung
voraus. Im freien Modus darf auch ein Gast nach dem wirksamen Plan laden.
Fehlt das Fahrzeugprofil, gelten die Einstellungen des Ladepunkts.
Der Plan „Überschuss“ kann auch bei zugelassenem Fahrzeug ein Budget von 0 W ergeben.

Auch ein Gast braucht eine frische, für den aktuellen Anschlussvorgang gültige
Zuordnungskennung nach dem Watt-Ladeprotokoll. Eine Fahrzeug- oder RFID-Kennung
ist dafür im freien Modus entbehrlich. Ein Wechsel entwertet die vorherige
Bestätigung. Nach einem Neustart muss die aktuelle Verbindung erneut feststehen.

Wird ein als Gast ladendes Auto während derselben Sitzung erkannt, veröffentlicht
EVMS eine neue `zuordnung_id`. Ab dann gelten Profil und Freigabe des Fahrzeugs.
HEMS behandelt das wie jeden Zuordnungswechsel: Die alte Bestätigung verfällt, und
das Budget beginnt nach frischer Rückmeldung neu. Eine weitere bekannte Karte in
einer bereits zugeordneten Sitzung ändert die Zuordnung nicht.

## Abgrenzung und offene Punkte

Die direkte HEMS-Anbindung an den Wallbox-Provider und die eigene HA-Automation
kommen ohne EVMS aus. Pro Anschluss gilt genau ein Befehlsweg. Die technische
Höchstleistung wird je Wallbox berücksichtigt. Eine gemeinsame Leistungsbegrenzung
mehrerer Ladepunkte liegt außerhalb dieses Arbeitspakets.

Wiederanlauf (08.12.2026): Nach einem EVMS-Neustart mit unveränderter Provider-Zuordnung und
gestecktem Fahrzeug setzt EVMS den Vorgang mit derselben Fahrzeugzuordnung fort, meldet aber eine
neue `zuordnung_id`; das Budget beginnt nach frischer Rückmeldung neu. Sonst endet der Vorgang
zum letzten gesicherten Zeitpunkt.

Offen sind unter anderem die Erkennung am konkreten Gerät, das Scan-Zuordnungsfenster an der
Hardware und Abfahrtszeiten. Data Insight liegt außerhalb
der Echtzeitfreigabe.
