# D-073 — Geräteklasse Wallbox

- Datum: 06.12.2026
- Status: Aktiv (Regelkern und EVMS-Fahrzeugwerte); Oberfläche und Zuteilungsrang folgen.

## Entscheidung

Watt-Ladeziele sind eine eigene Klasse `wallbox` (`WallboxDevice`, abgeleitet vom
Watt-Ladeziel aus D-071). Einträge `controllable` mit `output_unit: watt` und
`charging_backend` werden beim Laden als `wallbox` gelesen; Ampere-Geräte bleiben unverändert.

- Ladepläne „Überschuss“ und „Schnell“. „Schnell“ reserviert den Sollwert (wirksames
  Maximum) vor Schritt 6 der Zuteilung; Fehlendes liefert das Netz.
- Planwechsel springen ohne Rampe; der Rückwechsel ignoriert die Mindestlaufzeit.
- Mindestlaufzeit und Mindestauszeit am Ladepunkt; nach einem Neustart aus `last_changed`
  des Anforderungshelfers übernommen, wie beim Binärgerät aus dem Schalter.
- Kein Zwang. Regelmodus, Freigaben und Notabschaltung haben Vorrang vor „Schnell“.
- Speicherdeckung je Plan über einen eigenen Schalter.
- Profil „Fahrzeug“ übernimmt Ladeplan und Priorität vom EVMS; die Fahrzeugpriorität
  gilt auch unter Energy Pilot.

## Begründung

Vom User am 06.12.2026 festgelegt (EVMS F-12, F-13 und Wallbox-Plan). Der Zwang entfällt,
weil „Schnell“ dieselbe Aufgabe mit Rückmeldung und Zuordnungsbindung erfüllt. Für den
Zeitschutz nach einem Neustart hat der User am 06.12.2026 dasselbe Verfahren wie beim
Binärgerät gewählt (Zeitstempel aus Home Assistant, keine eigene Datei). Die Übernahme der
Fahrzeugpriorität unter Energy Pilot ist vorerst zurückgestellt (EVMS F-08).

[Geräteklasse](../device_classes/wallbox.md) ·
[Plan](../../erweiterungen/wallbox_klasse/plan.md) ·
[HEMS–EVMS-Vertrag](../../contract/contract_hems_evms/contract_hems_evms.md)
