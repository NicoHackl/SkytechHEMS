# Geräteklasse Wallbox (`class: wallbox`)

**Stand: 06.12.2026. Regelkern, Fahrzeugwerte vom EVMS und Oberfläche implementiert
und Zuteilungsrang (Plan-Schritte 1a bis 1d), noch nicht veröffentlicht. Gegenstellen und
Hardware stehen aus.**

Ein Ladepunkt in Watt mit Ladeplan, Profil und Zeitschutz. Das HEMS schreibt nur
`input_number.ems_<prefix>_anforderung_leistung_w`; Strom und Phasen wählt der Empfänger
(Provider oder eigene Automation). Grundlagen der Anbindung: [Watt-Ladeziele](charging.md).

Verbindlich für gemeinsame Felder:
[Watt-Ladeprotokoll 1](../../contract/contract_hems_evms/charging_protocol.md) und
[Vertrag HEMS–EVMS](../../contract/contract_hems_evms/contract_hems_evms.md).
Umsetzungsplan: [erweiterungen/wallbox_klasse/plan.md](../../erweiterungen/wallbox_klasse/plan.md).

## Felder in der Add-on-Konfiguration

| Feld | Pflicht | Bedeutung |
|---|---|---|
| `charging_backend` | ja | `evms`, `wallbox_provider` oder `automation` |
| `charging_feedback_timeout_s` | nein, 90 | Höchstalter einer unveränderten Rückmeldung |
| `technical_minimum`, `technical_maximum` | ja | Ersatzwerte für `min_technisch_w` / `max_technisch_w` in W |
| `increase_delay_s`, `decrease_delay_s` | ja | Ersatzwerte der Regelzeiten |
| `maximum_step_change`, `minimum_step_change` | ja | Ersatzwerte für Schrittweite und Totband in W |
| `min_runtime_s`, `min_offtime_s` | nein, 0 | Ersatzwerte für Mindestlaufzeit und Mindestauszeit |
| `energy_in_house` | nein, `true` | Steckt die Wallbox im Gesamtzähler des Hausverbrauchs? Für Grundlast und Herkunftssicht (D-075) |

Kein `actual_power_entity`, keine Phasen und Spannungen: die Istleistung kommt aus der
Rückmeldung der Gegenstelle. Ein bisheriger Eintrag `class: controllable` mit
`output_unit: watt` und `charging_backend` wird beim Laden als `wallbox` gelesen und beim
nächsten Speichern so geschrieben. Ampere-Geräte bleiben `controllable` und werden seit D-074
als ungültig gemeldet.

## HA-Helfer am Ladepunkt

Ersatzwerte nach D-061 (Helfer → im HEMS eingegebener Wert → Add-on-Feld → interner Wert).
Freigaben werden nie ersetzt.

| Helfer | Werte | Ersatz | Wirkung |
|---|---|---|---|
| `input_select.ems_<prefix>_ladeplan` | `Überschuss`, `Schnell` | `Überschuss` | Ladeplan des Ladepunktprofils |
| `input_select.ems_<prefix>_profil` | `Ladepunkt`, `Fahrzeug` | `Ladepunkt` | Quelle von Ladeplan und Priorität; `Fahrzeug` wirkt nur mit `evms` und zugeordnetem Fahrzeug |
| `input_select.ems_<prefix>_zugang` | `Nur bekannte Fahrzeuge`, `Frei` | `Nur bekannte Fahrzeuge` | Nur bei `evms`; EVMS entscheidet die Zulassung |
| `input_number.ems_<prefix>_prioritat` | Zahl | 99 | Priorität des Ladepunktprofils |
| `input_number.ems_<prefix>_min_technisch_w`, `_max_technisch_w` | W | Add-on-Feld | Technische Grenzen, gelten immer |
| `input_number.ems_<prefix>_mindestlaufzeit_s`, `_mindestauszeit_s` | s | Add-on-Feld | Zeitschutz |
| `input_boolean.ems_<prefix>_freigabe`, `_technische_freigabe` | on/off | nie ersetzt | Freigaben wie bei allen Geräten |
| `input_select.ems_<prefix>_modus` | `auto`, `manuell`, `aus` | `manuell` | `aus` ergibt auch bei „Schnell“ 0 W |
| `input_boolean.ems_<prefix>_aus_speicher_decken` | on/off | aus | Speicherüberbrückung im Plan „Überschuss“ (D-060) |
| `input_boolean.ems_<prefix>_schnell_aus_speicher_decken` | on/off | aus | Speicherdeckung im Plan „Schnell“ |
| `reserve_w`, `geschutzte_mindestleistung_w`, Regelzeiten, Schrittweiten | wie `controllable` | | nur im Plan „Überschuss“ |

Entfallen gegenüber `controllable`: `force`, `force_leistung_w`, `anzahl_phase`,
`min_umschaltzeit_s`.

## Regelverhalten

**Überschuss.** Zuteilung aus dem Pool nach Priorität wie beim regelbaren Verbraucher,
mit Regelzeiten, Schrittweiten und Totband. Während der Mindestlaufzeit wird höchstens bis
zum technischen Minimum abgeregelt. Während der Mindestauszeit startet die Ladung nicht.

**Schnell.** Der Sollwert ist das wirksame Maximum (kleinste Obergrenze aus Helfer und
Rückmeldung). Vor allen anderen Verbrauchern wird dieser Sollwert reserviert, nicht die
Istleistung (Statusfeld `schnell_reserviert_w`). Mehrere Wallboxen auf „Schnell“ werden nach
Priorität und Geräteliste bedient, jede mit ihrem Maximum. Fehlendes liefert das Netz, ein
Speicher nur mit `schnell_aus_speicher_decken` an der Wallbox und
`uberschussverbraucher_versorgen` am Speicher, nach dem Hausdefizit und bis zum SoC-Minimum.
Bei Defizit wird eine Ladung auf „Schnell“ nicht abgeregelt.

**Planwechsel.** Im nächsten Zyklus springt der Sollwert ohne Regelzeit und Schrittweite:
auf das Maximum („Schnell“) oder auf die Überschusszuteilung. Der Rückwechsel ignoriert die
Mindestlaufzeit; unter der Startschwelle gilt 0 W, und die Mindestauszeit beginnt. Ein
Wechsel auf „Schnell“ startet auch während der Mindestauszeit.

**Zeitschutz.** Die Mindestlaufzeit beginnt beim Schreiben eines positiven Sollwerts aus 0 W,
die Mindestauszeit beim Schreiben von 0 W. Nach einem Neustart des Add-ons übernimmt das
HEMS den Startpunkt einmalig aus `last_changed` des Anforderungshelfers, wie das Binärgerät
aus seinem Schalter: bei 0 W ist das genau der Stopp, bei laufender Ladung höchstens ein
späterer Zeitpunkt (Schutz eher länger als kürzer). Weil die erste Rückmeldung nach dem
Neustart kein Lebenszeichen ist, stoppt eine laufende Ladung dabei einmal; danach gilt die
Mindestauszeit, im Plan „Schnell“ nicht.

**Sofort 0 W** bei Notabschaltung, entzogener Freigabe, ungültiger oder veralteter
Rückmeldung und Zuordnungswechsel. Die Klasse hat keinen Zwang.

## Werte vom EVMS

Nur bei `charging_backend: evms`. Das EVMS rechnet Fahrzeuggrenzen und Fahrzeugfreigabe in
`<prefix>_minimum_w`, `_maximum_w` und `_freigabe` ein. Zusätzlich liest das HEMS
`<prefix>_zuordnung_art`, `_fahrzeugplatz`, `_fahrzeug_name`, `_fahrzeug_ladeplan` und
`_fahrzeug_prioritat` ([Vertrag](../../contract/contract_hems_evms/contract_hems_evms.md#profilhelfer-und-übergabe-v1-entwurf)).
Bei Gast oder ohne Fahrzeug gilt das Ladepunktprofil. Ist beim Fahrzeugprofil Ladeplan
oder Priorität ungültig oder fehlt die Zuordnungsart, gibt das HEMS 0 W vor
(`fahrzeugprofil_ungueltig`). Die Fahrzeugpriorität ersetzt auch unter Energy Pilot den
Prioritätsvorschlag.

## Veröffentlichung

`sensor.hems_schnittstelle` → `ladeziele.<prefix>` enthält neben `anbindung`, `zuordnung_id`
und `leistung_w` die Zusatzfelder `profil`, `profil_gewaehlt`, `zugang`, `ladeplan`,
`prioritat`, `minimum_w`, `maximum_w`, `freigabe`, `grund` und `quelle`
([Protokoll](../../contract/contract_hems_evms/charging_protocol.md#zusatzfelder-der-geplanten-wallbox-klasse-hems-implementiert)).
Für Data Insight schreibt das HEMS je Minute den Zuteilungsrang `hems.rang_<geraet>` und, wenn
die Gegenstelle den Zählerstand `<prefix>_energie_wh` liefert, die gemessene Energie
`hems.energie_<geraet>` in Wh (Vertrag HEMS–Data Insight 0.5). Data Insight rechnet daraus
Herkunft und Kosten der Ladeenergie.
Im Status (`/api/status`) hat das Gerät `type: wallbox` und zusätzlich Fahrzeugangaben und
Restzeiten des Zeitschutzes. Die Flow Card erhält `class: wallbox` mit `power_kind: watt`.
