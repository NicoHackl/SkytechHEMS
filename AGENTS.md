# AGENTS.md — Skytech HEMS

> **Diese Datei ist die einzige Quelle der Wahrheit für Projektregeln.**
> `CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md` und `.cursor/rules/` sind reine
> Verweise hierher und enthalten selbst **keine** Regeln. Regeln werden ausschließlich hier gepflegt.

## Projektzweck

PV-Überschuss-Energiemanagementsystem als Home-Assistant-Add-on. Verteilt den Solarüberschuss
zyklisch und prioritätsbasiert auf regelbare Verbraucher (Heizstab, Wallbox) und binäre
Verbraucher (Heizlüfter) — mit Zeitschutz, Hysterese, Rampenbegrenzung, Mehrfachabschaltung bei
Defizit und quittierpflichtiger Notabschaltung.
Bedienung über ein Ingress-Panel und Home-Assistant-Helfer-Entitäten; eigene Persistenz gibt es
nicht, gelesen und geschrieben wird ausschließlich der HA-State. Ausnahmen sind der Merker der
Notabschaltung in `/data/notabschaltung.json` (D-059), die HEMS-internen Ersatzwerte für
fehlende HA-Helfer in `/data/interne_werte.json` (D-061) und die Sperre der Speicher am
SoC-Maximum in `/data/speicher_sperre.json` (D-066).

Tech-Stack: Python 3.11 mit aiohttp (Add-on-Dienst), React 18 + TypeScript + Vite (Oberfläche),
Docker-Image als Home-Assistant-Add-on mit Ingress.

<!-- vorlage:basis:start -->
> Abschnitte zwischen `<!-- vorlage:…:start -->` und `<!-- vorlage:…:end -->` stammen aus der
> Vorlage (Git-Template) und werden per Vorlagen-Abgleich gepflegt. Allgemeine Änderungen daran gehören
> in die Vorlage, nicht nur in dieses Repo. Alles außerhalb gehört dem Repo. Siehe `.skytech/vorlage.json`.

## Präzedenz bei Widersprüchen

1. **Direkte Anweisung des Users im Gespräch** — schlägt alles.
2. **Diese Datei (`AGENTS.md`)** — die eisernen Regeln.
3. **`docs/`** — ausführliche technische Referenz.

Wenn `docs/` dieser Datei widerspricht, ist `docs/` falsch und wird korrigiert — nicht umgekehrt.

## Eiserne Regeln (nicht verhandelbar)

1. **Git:** Commit und Push erfolgen ausschließlich im Arbeitsbranch `dev/dev` — nie
   direkt auf `dev/main` oder `main`. Existiert der Branch weder lokal noch remote, wird er beim
   ersten Arbeitspaket neu angelegt, nicht auf einen anderen Branch ausgewichen. Nach jeder
   abgeschlossenen Aufgabe wird committet und gepusht. Danach prüft die CI und führt bei grünen
   Tests selbsttätig nach `dev/main` zusammen (nur in diese Richtung). Nach `main` geht
   **ein** Pull Request von `dev/main`, den die CI selbsttätig öffnet und dem Repo-Besitzer zuweist
   und den der User freigibt — nie ein Agent. Details:
   [docs/git-workflow.md](docs/git-workflow.md).
   **Ausnahme bei Actions-Ausfall:** Nach erfolgreicher vollständiger lokaler Prüfung darf
   [scripts/ci-fallback.sh](scripts/ci-fallback.sh) den veröffentlichten Arbeitsstand per
   Fast-Forward nach `dev/main` übernehmen und den PR öffnen oder aktualisieren. Nur bei
   Kontingentmangel oder bestätigter Actions-Störung, nie zum Umgehen roter Tests. Nach `main`
   merged weiterhin nur der User. Ablauf: [lokaler CI-Fallback](docs/git-workflow.md#lokaler-ci-fallback).
2. **Sprache Code:** Variablen, Funktionen, Klassen, Dateinamen **englisch**.
3. **Sprache Text:** Kommentare, Commit-Messages, Log-Meldungen, UI-Texte, Labels und
   User-Hinweise **deutsch**.
4. **Changelog-Pflicht:** Jede funktionale oder gestalterische Änderung bekommt im selben
   Arbeitspaket einen Eintrag in [CHANGELOG.md](CHANGELOG.md).
5. **Doku-Pflicht:** Ändert sich Verhalten, das in `docs/` beschrieben ist, wird die betroffene
   `docs/`-Datei im selben Arbeitspaket mitgeändert. Keine Nachreichung.
6. **Keine Secrets:** Keine API-Keys, Tokens oder Zugangsdaten im Code, in Logs, in Pfaden oder in
   Commit-Messages. Ausschließlich über Umgebungsvariablen, siehe
   [docs/konfiguration.md](docs/konfiguration.md).
7. **Nicht raten:** Ist eine Anforderung unklar, wird gefragt statt geraten. Getroffene Annahmen
   werden explizit genannt.
8. **Oberfläche:** Web-Oberflächen folgen dem festgelegten Stack und Design-System — React +
   TypeScript (`strict`) + Vite, `tokens.css` + `components.css` als **unveränderte** Kopien der
   Vorlage, projekteigene Klassen ausschließlich in `app.css` und nur mit Tokens, eigenes Icon-Set.
   **Keine** UI-Bibliothek, kein CSS-Framework, kein State- oder Data-Fetching-Paket, keine
   Literalfarben und keine gestaltenden Inline-Styles. In der Seitenleiste stehen Einstellungen
   links unten; ausschließlich deren Unterseiten öffnen sich am Desktop darüber und im mobilen
   „Mehr“-Dialog darunter. Der ganze Eintrag ist anklickbar und trägt keinen Aufklapppfeil.
   Er führt zur ersten Einstellungsseite; der Zweig ist ausschließlich auf Einstellungsrouten geöffnet.
   Jede Web-Seitenleiste zeigt oben und unten den Produktnamen mit Markenmarkierung, auch ohne
   Einstellungsziele. Oben steht eine Kurzbeschreibung (1–3 Wörter), unten nur bei tatsächlicher
   Funktion ein Zusatztext; Links entstehen ausschließlich für vorhandene Ziele.
   Vor der ersten Zeile Frontend-Code
   [docs/frontend.md](docs/frontend.md), [docs/design-system.md](docs/design-system.md) und
   [docs/nutzertexte.md](docs/nutzertexte.md) lesen.
9. **Datum und Uhrzeit:** Datumsangaben ausnahmslos als `TT.MM.JJJJ` (z. B. `13.08.2026`).
   Uhrzeiten ausnahmslos in Berliner Zeit (`Europe/Berlin`, Sommer- wie Winterzeit) als `hh:mm`,
   bei Bedarf auf die Sekunde genau als `hh:mm:ss`. **Nie** ein Zeitzonen-Kürzel oder einen Offset
   anhängen — weder als Zeichen noch als Wort: kein `+02:00`, kein `Z`, kein `MESZ`, kein `UTC`,
   und ebenso wenig „Berliner Zeit", „Ortszeit" oder `(Europe/Berlin)` als Zusatz. Die Zeitzone ist
   eine **Umrechnungsvorschrift, kein Anzeigetext**; der Leser sieht `21:03`. Gilt für alle für
   Menschen lesbaren Ausgaben: Doku, `CHANGELOG.md`, ADRs, Commit-Messages, Log-Meldungen,
   UI-Texte und Fehlermeldungen. Maschinenformate (Datenbankspalten, API-Nutzlasten, Dateinamen)
   dürfen intern abweichen; bei der Ausgabe an den User wird nach Berliner Zeit in dieses Format
   umgesetzt. Wie viel davon überhaupt angezeigt wird, regelt Regel 12 und
   [docs/nutzertexte.md](docs/nutzertexte.md).
10. **Designsprache:** Es gibt vier festgelegte, **einen Default gibt es nicht**, und geraten wird
    nie:
    - **FCR** (`data-design="fcr"`) — Vereinsfarben des FC Ruderting — für Aufgaben und Projekte
      mit Bezug zum **FC Ruderting**.
    - **Home Assistant** (`data-design="ha"`) — Weiß bzw. Schwarz je nach Hell-/Dunkel-Modus,
      Akzentfarbe **`#18BCF2`** an Stelle des Rots — für Aufgaben und Projekte mit Bezug zu
      **Home Assistant**.
    - **Skytech** (`data-design="skytech"`) — Markenblau `#007ACC` (hell) / `#3AA0E8` (dunkel) —
      für Web-Oberflächen der **Skytech**-Projekte.
    - **Skytech iOS** (`skytech-ios`) — dieselbe Markenfarbe als natives SwiftUI-Theme, ohne
      `data-design` — für **iOS-Apps** der Skytech-Projekte.

    Für **jedes andere Projekt** und immer dann, wenn die Zuordnung nicht zweifelsfrei ist, wird
    die Farbwahl **erfragt, bevor die erste Zeile Oberfläche entsteht**. Die Frage entfällt nur,
    wenn der User die Designsprache bereits genannt hat — dann gilt ohne Rückfrage genau diese.
    Verlangt er ausdrücklich eine Rückfrage, wird **immer** gefragt, auch wenn die Zuordnung
    offensichtlich scheint. Fehlt `data-design`, bleibt der Akzent grau: eine Oberfläche ohne
    entschiedene Designsprache soll unfertig aussehen, nicht nach einem fremden Projekt.
    Für dieses Projekt gilt: **Home Assistant — Akzent `#18BCF2` (`data-design="ha"`)**.
    Details: [docs/design-system.md](docs/design-system.md).
11. **Hell und Dunkel:** Jede Oberfläche bietet einen sichtbaren Schalter zwischen Hell- und
    Dunkel-Modus. Beide Modi sind vollständig ausgestaltet — kein Modus ist ein nachträglich
    invertierter Notbehelf. Die Wahl bleibt über Neuladen hinweg erhalten, die Voreinstellung
    kommt vom Betriebssystem.
12. **Nur zeigen, was den Nutzer betrifft:** Eine Vorgabe an die Umsetzung ist **kein
    Anzeigetext**. Was der Nutzer sieht, beantwortet eine Frage, die er hat — alles andere gehört
    ins Log. Nie sichtbar sind deshalb: Zeitzonen und Offsets (Regel 9), HTTP-Statuscodes,
    Ausnahme- und Klassennamen, Stacktraces, Dateipfade, SQL, technische IDs, interne
    Zustands- und Feldnamen, Werkzeug- und Framework-Namen, `null`/`undefined`/`NaN` sowie
    Genauigkeit, die die Daten nicht hergeben. Prüffrage vor jeder Angabe: *Kann der Nutzer
    deswegen etwas anderes tun?* Nein → weglassen. Maßstab ist das **Publikum**: Was der
    Endnutzer liest, bleibt frei von Technik; was der Betreiber liest (Startabbruch,
    Konfigurationsfehler, Admin-CLI), nennt Pfad und Variablenname weiterhin — er soll es
    reparieren. Muss Technisches in einer Oberfläche doch erreichbar sein (Support,
    Administration), steht es aufgeklappt oder auf einer eigenen Seite, nie in der Hauptzeile.
    Details und Beispiele: [docs/nutzertexte.md](docs/nutzertexte.md).
13. **Keine KI-Accounts als Contributor:** Weder Commits noch Pull Requests tragen einen
    `Co-Authored-By`-Trailer, ein „Generated with"-Zeichen oder sonst eine Namensnennung von
    Claude, Codex, Gemini, Copilot oder einem anderen KI-Account. Auch Git-Autor und -Committer
    sind der Mensch hinter dem Repo: `NicoHackl <113907470+NicoHackl@users.noreply.github.com>`. Eine Voreinstellung des Werkzeugs, die eine solche Zeile
    anhängt, wird überstimmt.
14. **Lizenz und Unterstützung:** Jedes Repo hat eine `LICENSE` (MIT, Standard dieser Vorlage) im
    Wurzelverzeichnis, und die `README.md` nennt sie im Abschnitt „Lizenz". Dieselbe `README.md`
    verlinkt im Abschnitt „Unterstützen" den BuyMeACoffee-Link. Fehlt eines von beidem, ist das
    Repo nicht fertig eingerichtet.
15. **Lokal = CI:** Die Befehle in der Tabelle „Befehle" sind die **einzige** Definition der
    Prüfung. Die CI führt exakt diese Befehle aus — keine zweite, abweichende Befehlsliste in
    `.github/workflows/`. Vor jedem Push läuft die **vollständige** Prüfung lokal, nicht nur der
    gerade betroffene Test. Ein roter CI-Lauf nach dem Push hat Vorrang vor jeder neuen Aufgabe
    und wird in der Reihenfolge behoben: Ursache finden, **lokal nachstellen**, beheben, erneut
    pushen. Details: [docs/test-strategie.md](docs/test-strategie.md).
16. **Projektübergreifende Verträge:** Hat das Projekt eine Schnittstelle zu einem anderen Repo,
    steht sie in `contract/contract_<master-besitzer>_<gegenstelle>/` mit einem Index in
    `contract/README.md`. Der Besitzer des Masters (bei HTTP-Schnittstellen die OpenAPI-Datei) steht
    im Namen vorn und wird zuerst geändert; die Kopie in der Gegenstelle liegt unter demselben
    relativen Pfad, bleibt **wortgleich** und wird im **selben Arbeitspaket** nachgezogen. Änderungen
    innerhalb einer Version bleiben additiv. Projekte ohne solche Schnittstelle führen keinen
    `contract/`-Ordner.
<!-- vorlage:basis:end -->

## Projektspezifische Ergänzungen zu den eisernen Regeln

Diese Ergänzungen gehören dem Repo und stehen bewusst außerhalb des Vorlagenblocks. Sie
präzisieren die eisernen Regeln für dieses Projekt, heben sie aber nicht auf.

- **Zu Regel 2 (Sprache Code):** Ausnahme mit Begründung sind die deutschen Namen der
  HA-Helfer-Entitäten und der davon abgeleiteten Statusfelder (D-034) — sie sind Datenvertrag zu
  bestehenden Anlagen, siehe [docs/datenmodell.md](docs/datenmodell.md).
- **Zu Regel 8 (Oberfläche):** Hier gilt eine einzige `web/src/styles.css` mit Design-Tokens und
  Klassenkatalog statt `tokens.css` + `components.css` + `app.css` (D-003, D-038, siehe
  [docs/design-system.md](docs/design-system.md)). Das Verbot von Literalfarben und gestaltenden
  Inline-Styles gilt unverändert.
- **Zu Regel 15 (Lokal = CI):** Zusätzlich zu `scripts/check.sh` läuft in der CI der Job
  `frontend` (Build und Drift-Prüfung von `app/static/`, D-035). Wer den lokalen CI-Fallback
  nutzt, baut nach einer Änderung an `web/` vorher mit `cd web && npm ci && npm run build` und
  prüft, dass `git status` danach sauber bleibt — der Fallback prüft den Drift nicht selbst.
- **Zu Regel 16 (Projektübergreifende Verträge):** Schnittstellen zu anderen Skytech-Projekten
  stehen in [`contract/`](contract/README.md). Die vorhandenen Ordner folgen der Form
  `contract/contract_<projektpaar>/`; sie bleiben als Bestand so benannt, weil die Kopien in den
  Gegenstellen wortgleich bleiben müssen. Wer eine solche Schnittstelle ändert (Felder, Entitäten,
  Topics, Services, Semantik), liest zuerst `contract/README.md` und den betreffenden Vertrag und
  zieht **beide Kopien** (dieses Repo und die Gegenstelle, gleicher relativer Pfad, wortgleich) im
  **selben Arbeitspaket** nach, samt Changelog-Eintrag in beiden Repos. Lokale Doku verlinkt den
  Vertrag, statt die gemeinsamen Felder abweichend zu beschreiben. Ein Plan oder eine
  Doku-Änderung allein implementiert keine Schnittstelle — der Status im Vertrag (implementiert /
  Grenze / Entwurf) wird gepflegt. Ist die Gegenstelle nicht ausgecheckt oder unklar: fragen,
  nicht raten.

<!-- vorlage:profil:home-assistant:start -->
### Profil home-assistant

- Für Oberflächen mit Home-Assistant-Bezug gilt die ausdrücklich gewählte Home-Assistant-Designsprache mit Markenakzent #18BCF2. Eine andere Projektzuordnung wird nicht geraten.
- Integration, Add-on und Frontendkarte sind unterschiedliche Produktarten. Den vorhandenen jeweils eigenen Versions-/Veröffentlichungsweg verwenden; neue Store- oder Releaseaktionen nicht aus einem Regelprofil ableiten.
<!-- vorlage:profil:home-assistant:end -->

<!-- vorlage:profil:python:start -->
### Profil python

- Python-Version, Abhängigkeiten und Prüfbefehle kommen aus der gebundenen Projektkonfiguration. Bestehende virtuelle Umgebung und festgelegten Prüfeinstieg verwenden; keine Paketinstallation aus Regeltexten ausführen.
- Fehlerfälle und beobachtbare Zustandsübergänge mit den vorhandenen Testwerkzeugen prüfen; echte Anbieter-/Betriebsaufrufe von synthetischen Tests unterscheiden.
<!-- vorlage:profil:python:end -->

<!-- vorlage:profil:web:start -->
### Profil web

- Die festgelegten Webtechnologien und das vorhandene Design-System weiterverwenden. Fachlogik und Berechtigungsentscheidungen bleiben bei der zuständigen Backendgrenze.
- Echte Interaktionsregressionen verwenden, wenn Zustand oder Bedienverhalten betroffen sind. Statische Komponentenprüfungen nicht als Browserabnahme ausgeben.
- Hell-/Dunkelmodus, schmale Darstellung, Tastaturbedienung sowie Lade-/Fehler-/Leerzustände berücksichtigen. Fremde Inhalte nur über sichere Textdarstellung ausgeben.
<!-- vorlage:profil:web:end -->

## Befehle

| Zweck | Befehl |
|---|---|
| Fallback bei Actions-Ausfall | `scripts/ci-fallback.sh --reason "Actions-Kontingent aufgebraucht"` |
| Abhängigkeiten installieren | `python3.12 -m venv .venv && .venv/bin/pip install -q --only-binary=:all: -r requirements-dev.txt -r app/requirements.txt` |
| Tests | `.venv/bin/pytest -q` |
| Linting / Formatierung | `.venv/bin/ruff check app tests` |
| Build | `cd web && npm install && npm run build` (schreibt das Bundle nach `app/static/`) |

Vor jedem Commit läuft `bash scripts/check.sh` fehlerfrei durch. Der Einstieg liest Installation,
Linting und Tests aus dieser Tabelle; Skytech X prüft das Repo mit genau diesem Befehl, und die CI
und der Fallback rufen ihn ebenfalls auf (Regel 15). Python-Pakete landen ausschließlich in
`.venv/`, nie systemweit; das Frontend (Build) gehört nicht zu `scripts/check.sh`, sondern zum
CI-Job `frontend`. Wurde an `web/` gearbeitet, wird zusätzlich gebaut und das erzeugte Bundle
**mit** committet — es ist bewusst eingecheckt (D-035).

<!-- vorlage:basis:pruefung:start -->
### Prüfung durch Skytech X

Skytech X prüft jedes Repo mit genau einem Befehl: `bash scripts/check.sh` — diese Norm gilt
für alle Projekte, eigene Prüfskripte daneben werden nicht aufgerufen.

- **Umgebung:** abgeschotteter Benutzer `_skytechcheck`, `CI=1`, eigenes `HOME`,
  `PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin`, Netzzugriff ja,
  **keine Geheimnisse**. Tests, die Zugangsdaten brauchen, überspringen sich ohne sie.
- **Zeitlimit:** 30 Minuten für Installation, Linting und Tests zusammen.
- **Befehle nur in der Tabelle oben pflegen** — nicht im Skript, nicht in der Prüfung selbst.
- **Nie systemweit installieren:** Python mit uv
  (`UV_PYTHON_DOWNLOADS=never uv sync --frozen --python 3.13`, danach `uv run --frozen …`) oder mit
  eigenem venv (`python3.12 -m venv .venv && .venv/bin/pip install …`). `.venv/` steht in
  `.gitignore`. Den Interpreter liefert die Prüfumgebung; geladen wird keiner.
<!-- vorlage:basis:pruefung:end -->

## Wo steht was

Diese Datei enthält bewusst **keine** technischen Details. Vor der Arbeit an einem Thema die
passende Datei lesen, statt zu raten:

| Datei | Inhalt |
|---|---|
| [docs/README.md](docs/README.md) | Einstieg und Index der gesamten Doku |
| [contract/README.md](contract/README.md) | Projektübergreifende Verträge: Struktur, Regeln, Index der Gegenstellen |
| [docs/architektur.md](docs/architektur.md) | Komponenten, Datenfluss, Grenzen, Tech-Stack |
| [docs/entwicklerrichtlinien.md](docs/entwicklerrichtlinien.md) | Naming, Struktur, Fehlerbehandlung, Kommentarstil |
| [docs/frontend.md](docs/frontend.md) | Frontend-Stack, Ordnerstruktur, Routing, API-Client, Seiten- und Formularmuster |
| [docs/design-system.md](docs/design-system.md) | Design-Tokens, Klassenkatalog, Zustände, Responsiv, Icons, Barrierefreiheit |
| [docs/git-workflow.md](docs/git-workflow.md) | Branches, Commit-Format, Versionierung, Release |
| [docs/test-strategie.md](docs/test-strategie.md) | Testarten, Pflicht-Testfälle, Coverage-Ziel |
| [docs/design-entscheidungen.md](docs/design-entscheidungen.md) | Entscheidungs-Log — Quelle der Wahrheit fürs „warum" |
| [docs/konfiguration.md](docs/konfiguration.md) | Env-Variablen, Config-Optionen, Secrets-Handhabung |
| [docs/datenmodell.md](docs/datenmodell.md) | Schema, Migrationen, Datenverträge |
| [docs/device_classes/](docs/device_classes/) | Pflichtfelder, HA-Entitäten, Add-on-Zuordnungen und Fallbacks je Geräteklasse sowie global |
| [docs/api-referenz.md](docs/api-referenz.md) | Endpunkte und öffentliche Schnittstellen |
| [docs/sicherheit-datenschutz.md](docs/sicherheit-datenschutz.md) | Secrets, personenbezogene Daten, externe Dienste |
| [docs/bekannte-luecken.md](docs/bekannte-luecken.md) | Abweichungen Spec ↔ Code, Stolpersteine, offene Bugs |
| [docs/roadmap.md](docs/roadmap.md) | Meilensteine und Umsetzungsstand |

## Arbeitsablauf

1. Passende `docs/`-Datei lesen, bevor Code entsteht.
2. [docs/bekannte-luecken.md](docs/bekannte-luecken.md) prüfen, bevor angenommen wird, eine in der
   Doku beschriebene Funktion sei tatsächlich implementiert.
3. Implementieren, Tests und Linting laufen lassen.
4. Changelog- und Doku-Einträge im selben Arbeitspaket nachziehen.
   Betrifft die Änderung eine Gegenstelle: Vertrag unter `contract/` in beiden Repos nachziehen (Regel 16).
5. Committen und pushen auf `dev/dev`. Grüne CI führt nach `dev/main` zusammen; die CI öffnet den
   Pull Request `dev/main` → `main` zur Freigabe durch den Repo-Besitzer (Merge-Commit).
6. Neue Grundsatzentscheidung? → Eintrag in
   [docs/design-entscheidungen.md](docs/design-entscheidungen.md), ausführlich als ADR unter
   [docs/adr/](docs/adr/).

Bei einem Actions-Ausfall den [lokalen CI-Fallback](docs/git-workflow.md#lokaler-ci-fallback)
verwenden; ein blockierter Runner gilt nicht als bestandene Prüfung.
