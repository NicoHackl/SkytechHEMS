# Git-Workflow

> Die Grundregel — Commit und Push ausschließlich im Branch `dev/dev` — steht in
> [`AGENTS.md`](../AGENTS.md). Hier steht der ausführliche Ablauf.

## Branch-Modell

| Branch | Zweck |
|---|---|
| `main` | Freigegebener Stand. **Kein direkter Commit** — nur über den freigegebenen Pull Request. Einzige Ausnahme ist der automatische Patch-Bump von [`bump-version.yaml`](../.github/workflows/bump-version.yaml). |
| `dev/main` | Geprüfter Zwischenstand. Wird regulär von der CI befüllt; bei Actions-Ausfall ausschließlich über den lokalen Fallback. |
| `dev/dev` | Arbeitsbranch für KI-Agenten und laufende Entwicklung. Hier wird committet. |

```text
dev/dev ──push──▶ CI: Prüfung grün? ──ja──▶ dev/main ──Pull Request──▶ main
                                             (automatisch,          (Freigabe
                                              regulärer Weg)        durch den User)
```

Die Richtung ist **einseitig**: von `dev/dev` nach `dev/main`, nie zurück. Entsteht auf
`dev/main` ein Stand, der nicht aus dem Arbeitsbranch stammt, bricht die CI ab, statt zu
überschreiben.

## CI/CD-Ablauf

1. Push auf `dev/dev` startet [`.github/workflows/ci.yaml`](../.github/workflows/ci.yaml).
2. Der Job `pruefen` führt `bash scripts/check.sh` aus — Installation, Linting
   (`.venv/bin/ruff check app tests`) und Tests (`.venv/bin/pytest -q`) aus der Tabelle „Befehle“
   in `AGENTS.md`, also dieselben Befehle wie lokal (eiserne Regel 15,
   [test-strategie.md](test-strategie.md)). Parallel baut der Job `frontend` die Oberfläche
   (`npm ci`, `npm run build`, inklusive Typprüfung) und prüft, dass das eingecheckte Bundle in
   `app/static/` dem frischen Build entspricht (D-035).
3. Sind beide Jobs grün, übernimmt der Job `nach-dev-main` den Stand per Fast-Forward nach
   `dev/main`. Rot → nichts passiert, der Fehler wird im Arbeitsbranch behoben.
4. Besteht ein Vorhaben aus mehreren Abschnitten, entstehen mehrere Pushes und damit mehrere
   automatische Übernahmen nach `dev/main`. Das ist gewollt.
5. Nach der Übernahme **öffnet die CI selbsttätig** den Pull Request `dev/main` → `main` und weist
   ihn dem Repo-Besitzer zu — aber nur, wenn es neue Commits gibt und noch keiner offen ist. Es gibt
   also immer **höchstens einen** offenen Pull Request; weitere Pushes aktualisieren ihn. Fehlt die
   nötige Einstellung (siehe unten), warnt der Lauf, und der Pull Request wird von Hand angelegt:
   `gh pr create --base main --head dev/main --assignee "$(gh repo view --json owner --jq .owner.login)"`.
6. **Der User gibt den Pull Request frei.** Ein Agent merged ihn nie. Gemergt wird mit
   **Merge-Commit** — nicht Squash, nicht Rebase.
7. Der Merge nach `main` löst [`bump-version.yaml`](../.github/workflows/bump-version.yaml) aus;
   er hebt die Patch-Stelle in `config.yaml` an und pusht sie direkt auf `main` (siehe
   [Versionierung](#versionierung)).

### Einmalig auf GitHub einrichten

Was sich im Repo selbst nicht speichern lässt, richtet der Besitzer einmalig von Hand ein:

- *Settings → Actions → General → Workflow permissions*: **Read and write permissions** (Schreibrechte
  für Workflows) — sonst kann `nach-dev-main` nicht nach `dev/main` pushen und `bump-version.yaml`
  nicht auf `main`.
- Dort ebenfalls **Allow GitHub Actions to create and approve pull requests** aktivieren — ohne das
  kann die CI den Pull Request nicht öffnen.
- Den Branch `dev/dev` auf dem Remote anlegen (erster Push mit `git push -u origin dev/dev`).

Einen Schutz von `main` per Ruleset gibt es hier bewusst nicht: `bump-version.yaml` pusht direkt
auf `main` und würde daran scheitern. Der Schutz besteht aus der Konvention (eiserne Regel 1).

### Konflikt im Pull Request

Ein Konflikt entsteht, wenn `dev/main` und `main` dieselbe oder eine **angrenzende** Zeile geändert
haben — hier typisch in `config.yaml`, deren Patch-Stelle `bump-version.yaml` auf `main` stempelt,
etwa wenn im Arbeitsbranch `MINOR` oder `MAJOR` von Hand angehoben wird. Auflösen, ohne den Ablauf
zu beschädigen:

1. `main` nach `dev/main` mergen und den Konflikt dort lösen (Weboberfläche oder lokal). Die
   Seite von `dev/main` gilt; von `main` gestempelte Werte (Patch-Version) werden nicht übernommen,
   außer die Version im Arbeitsbranch wäre sonst niedriger als auf `main`.
2. Pull Request wie gewohnt mergen.
3. Danach **einmalig** `dev/dev` nachziehen, weil `dev/main` jetzt den Merge-Commit hat
   und der nächste Push sonst nicht mehr per Fast-Forward übernommen werden kann:
   `git fetch && git checkout dev/dev && git merge --ff-only origin/dev/main && git push`.
   Das ist die einzige zulässige Richtung `dev/main` → `dev/dev`; nie rebasen.

**Vorbeugen:** Zeilen neben `version:` in `config.yaml` im Arbeitsbranch möglichst nicht anfassen.

## Lokaler CI-Fallback

Bei aufgebrauchtem Actions-Kontingent oder einer bestätigten Actions-Störung darf nach dem
Commit und Push auf den Arbeitsbranch der lokale Fallback verwendet werden:

```bash
scripts/ci-fallback.sh --reason "Actions-Kontingent aufgebraucht"
```

Mit `--dry-run` läuft dieselbe lokale Prüfung, ohne den Zwischenbranch oder einen Pull Request
zu verändern. Voraussetzung sind Git, eine angemeldete GitHub CLI (`gh`), ein sauberer Arbeitsbaum
und alle Voraussetzungen des lokalen Prüfbefehls aus der Teststrategie.

Der Fallback prüft den veröffentlichten Arbeitsstand vollständig über `scripts/check.sh`, liest
anschließend die Remote-Stände erneut und übernimmt genau den geprüften Commit per Fast-Forward
nach `dev/main`. Er erstellt keinen Merge-Commit und erzwingt keinen Push. Weicht die Historie ab,
ändert sich der Arbeitsstand oder schlägt die Prüfung fehl, bricht er ab. Ein noch nicht angelegter
Zwischenbranch wird angelegt. Nach einem Fehler beim Anlegen des PR kann derselbe Befehl erneut
laufen; die bereits erfolgte Übernahme wird nicht zurückgesetzt.

**Frontend:** `scripts/check.sh` baut die Oberfläche nicht, der Fallback ersetzt also den CI-Job
`frontend` nicht. Wurde an `web/` gearbeitet, vor dem Fallback `cd web && npm ci && npm run build`
ausführen und prüfen, dass `git status` sauber bleibt — sonst fehlt ein Bundle-Commit (D-035).
Siehe die Projektergänzung zu Regel 15 in [`AGENTS.md`](../AGENTS.md).

Anschließend öffnet er höchstens einen PR `dev/main` → `main` und weist ihn dem Repo-Besitzer zu.
Ein bestehender PR behält seine Beschreibung und bekommt einen aktualisierten Prüfnachweis mit
Grund, Zeitpunkt, Prüfbefehl und Commit. Der Nachweis gilt nur für diesen Commit und die tatsächlich
lokal ausgeführten Prüfungen; zusätzliche CI-Jobs (hier `frontend`) werden damit nicht bestätigt.
Ein späterer Push erfordert eine erneute Prüfung. Ein grüner GitHub-Status wird nicht vorgetäuscht.

**Reguläre Testfehler sind kein Ausfallgrund.** Fehlende lokale Werkzeuge, fehlgeschlagene Tests
oder zusätzliche verpflichtende Prüfungen werden behoben, nicht übergangen. Der Repo-Besitzer gibt
den PR weiterhin selbst als Merge-Commit frei.

**Release:** Der Fallback endet beim PR. Nach dessen Merge kann `bump-version.yaml` wegen desselben
Kontingents ausstehen; die Patch-Version ist dann noch nicht angehoben. Nach Wiederherstellung von
Actions den Lauf prüfen und bei Bedarf erneut ausführen.

## Git-Identität

Autor und Committer sind das GitHub-Konto **`NicoHackl`** mit der Adresse
`113907470+NicoHackl@users.noreply.github.com`. Eine andere Adresse taucht in der
Contributor-Liste als eigener Mitwirkender auf und wird nicht verwendet. Das Urheberrecht in der
[`LICENSE`](../LICENSE) lautet `Nico Hackl`.

## Commit-Format

[Conventional Commits](https://www.conventionalcommits.org/), Betreffzeile deutsch, max. 72 Zeichen:

```text
<typ>(<bereich>): <was sich ändert, Imperativ>

<optionaler Rumpf: warum, nicht was>
```

Typen: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `perf`, `build`, `ci`.

```text
feat(planer): Vorschlagswerte je Gerät berechnen
fix(api): Zeitzone bei Tageswechsel korrigiert
docs(architektur): Datenfluss aktualisiert
```

Es steht **kein** `Co-Authored-By` und keine KI-Signatur im Rumpf (eiserne Regel 13).
Der Rumpf ist nur nötig, wenn das „warum" nicht aus der Betreffzeile hervorgeht.

## Ablauf je Arbeitspaket

1. Auf `dev/dev` wechseln — existiert er weder lokal noch remote, wird er neu angelegt:
   `git checkout dev/dev 2>/dev/null || git checkout -b dev/dev`; existiert er bereits, aktuellen
   Stand holen: `git pull --rebase`
2. Ändern, Tests (`.venv/bin/pytest -q`) und Linting (`.venv/bin/ruff check app tests`) grün
   bekommen
3. **Bundle bauen und mitcommitten (D-035):** Wurde an `web/` gearbeitet: `cd web && npm run build`
   — das erzeugte Bundle in `app/static/` gehört **in denselben Commit**. Die CI bricht sonst mit
   einem Drift-Fehler ab.
4. [CHANGELOG.md](../CHANGELOG.md) ergänzen
5. Betroffene `docs/`-Dateien aktualisieren
6. `git add` gezielt — **nie** `git add -A` ohne vorherige Prüfung von `git status`
7. Vor dem Push `bash scripts/check.sh` ausführen (dieselben Befehle wie die CI, Regel 15), dann
   committen und pushen auf `dev/dev` — beim allerersten Push `git push -u origin dev/dev`, danach
   reicht `git push`

Nach dem Push das CI-Ergebnis abwarten (`gh run watch`) und erst danach die nächste Aufgabe
beginnen. Rot → Regel 15: lokal nachstellen, beheben, erneut pushen.

Ein Commit bildet **eine** abgeschlossene Änderung ab. Sammelcommits über mehrere unabhängige
Themen sind nicht zulässig — sie machen ein späteres `git revert` unmöglich.

## Versionierung

[Semantic Versioning](https://semver.org/lang/de/): `MAJOR.MINOR.PATCH`

| Teil | Wann erhöhen |
|---|---|
| `PATCH` | Fehlerbehebung, keine Schnittstellenänderung |
| `MINOR` | Neue Funktion, abwärtskompatibel |
| `MAJOR` | Bricht bestehende Schnittstellen oder Datenformate |

Versionsstand wird gepflegt in: `config.yaml` (Feld `version`). Home Assistant erkennt ein Update
des Add-ons ausschließlich an diesem Feld.

**Die Patch-Stelle hebt der Workflow [`bump-version.yaml`](../.github/workflows/bump-version.yaml)
bei jedem Merge nach `main` automatisch an** — sie wird nicht von Hand gepflegt. Von Hand angehoben
werden nur `MINOR` und `MAJOR`. Der Bump-Commit entsteht auf `main` und kommt nicht nach `dev/dev`
oder `dev/main` zurück; das ist gewollt (siehe [Konflikt im Pull Request](#konflikt-im-pull-request)).

## Release

1. Bei neuer Funktion oder brechender Änderung: `MINOR` bzw. `MAJOR` in `config.yaml` anheben
2. `CHANGELOG.md`: Abschnitt `Unreleased` in die neue Versionsnummer mit Datum (`TT.MM.JJJJ`)
   umbenennen
3. Commit `chore(release): Version X.Y.Z` auf `dev/dev`, pushen
4. Der User merged den Freigabe-PR `dev/main` → `main` — der Bump-Workflow erhöht die Patch-Stelle
   und pusht sie auf `main`
5. Tag setzen: `git tag -a vX.Y.Z -m "Version X.Y.Z"` und pushen: `git push --tags`

## Was nie passiert

- Kein `git push --force` auf gemeinsam genutzte Branches
- Kein Commit direkt auf `main` oder `dev/main` (außer dem automatischen Patch-Bump auf `main`)
- Kein Merge von `dev/main` zurück in `dev/dev` (außer dem einmaligen Fast-Forward nach einem
  Konflikt, siehe oben)
- Kein zweiter Pull Request nach `main`, solange der erste offen ist
- Kein Pull Request ohne Zuweisung an den Repo-Besitzer (die CI weist ihn beim Öffnen zu)
- Kein Squash- oder Rebase-Merge nach `main`
- Kein Merge nach `main` durch einen Agenten
- Kein `Co-Authored-By`-Trailer und keine KI-Namensnennung in Commits oder Pull Requests
  (eiserne Regel 13)
- Keine Secrets im Commit — vor dem Commit `git diff --staged` prüfen
- Keine generierten Artefakte (`node_modules/`, `.venv/`, Caches) im Repo. **Ausnahme mit
  Begründung:** das SPA-Bundle unter `app/static/` (D-035) — ohne es ließe sich das Add-on auf
  Architekturen ohne Node.js nicht bauen.
