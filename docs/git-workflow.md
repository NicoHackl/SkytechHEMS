# Git-Workflow

> Die Grundregel — Commit und Push ausschließlich im Branch `dev/dev` — steht in
> [`AGENTS.md`](../AGENTS.md). Hier steht der ausführliche Ablauf.

## Branch-Modell

| Branch | Zweck |
|---|---|
| `main` | Freigegebener Stand. **Kein direkter Commit** — nur der Repo-Besitzer übernimmt dorthin. |
| `dev/main` | Mit allen Tests grün geprüfter Stand. Dorthin schiebt nur Skytech X. |
| `dev/dev` | Arbeitsbranch für KI-Agenten und laufende Entwicklung. Hier wird committet; der Stand kann rot sein. |

```text
dev/dev ──push──▶ Skytech X: alle Tests grün? ──ja──▶ dev/main ──Freigabe──▶ main
                                                      (automatisch)        (Repo-Besitzer)
```

## Prüfung und Freigabe

GitHub Actions entscheidet nichts: Die Prüfung läuft auf dem Server von Skytech X und verbraucht kein
Kontingent.

1. Push auf `dev/dev`. Skytech X bemerkt neue Stände selbst, spätestens nach 15 Minuten; sofort
   geht es mit „Jetzt prüfen“ in Skytech X.
2. Skytech X führt `bash scripts/check.sh` aus — dieselbe Prüfung wie lokal (eiserne Regel 15,
   [test-strategie.md](test-strategie.md)).
3. Grün → der Stand kommt per Fast-Forward nach `dev/main`. Rot → `dev/main` bleibt stehen, der
   Repo-Besitzer bekommt eine Meldung, und der Fehler wird im Arbeitsbranch behoben.
4. **Der Repo-Besitzer gibt frei:** mit „Nach main übernehmen“ in Skytech X oder mit einem Merge von
   `dev/main` auf GitHub. Ein Agent tut das nie. Es entsteht ein **Merge-Commit** — nicht Squash, nicht
   Rebase —, damit die Historie des zweiten Elternteils erhalten bleibt (ein Release-Job liest daraus,
   was neu ist).
5. Danach zieht Skytech X `dev/dev` und `dev/main` auf den Stand von `main` nach, auch wenn ein
   Release-Job dort die Version erhöht hat. Lokale Klone holen den Stand mit `git pull --ff-only`.

### Eigener Inhalt auf main

Hat `main` Inhalte, die im Arbeitsbranch fehlen (Version, Changelog, Dependabot), prüft Skytech X das
zusammengeführte Ergebnis und übernimmt es bei Grün nach `dev/dev` und `dev/main`. Bei einem
Konflikt passiert nichts: `main` im Arbeitsbranch mergen, den Konflikt dort lösen, pushen; nie rebasen.
Von `main` gestempelte Werte (Version) bleiben dabei, wie `main` sie hat.

**Vorbeugen:** Zeilen neben Werten, die ein Release-Job ändert (z. B. Kommentare direkt über
`version:`), im Arbeitsbranch möglichst nicht anfassen.

### Version auf main

Die Freigabe nach `main` löst [`bump-version.yaml`](../.github/workflows/bump-version.yaml) aus: Der Workflow hebt
die Patch-Stelle in `config.yaml` an und pusht sie auf `main` (siehe [Versionierung](#versionierung)). Er bleibt auf
GitHub, sonst bietet Home Assistant kein Update an. Skytech X zieht `dev/dev` und `dev/main` danach nach. Unter
*Settings → Actions → General → Workflow permissions* braucht er **Read and write permissions**. Einen Schutz von
`main` per Ruleset gibt es bewusst nicht, der Workflow würde daran scheitern.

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
   — das erzeugte Bundle in `app/static/` gehört **in denselben Commit**. Die Prüfung
   bricht sonst mit einem Drift-Fehler ab.
4. [CHANGELOG.md](../CHANGELOG.md) ergänzen
5. Betroffene `docs/`-Dateien aktualisieren
6. `git add` gezielt — **nie** `git add -A` ohne vorherige Prüfung von `git status`
7. Vor dem Push `bash scripts/check.sh` ausführen (dieselbe Prüfung wie in Skytech X, Regel 15), dann
   committen und pushen auf `dev/dev` — beim allerersten Push `git push -u origin dev/dev`, danach
   reicht `git push`

Meldet Skytech X den Stand rot, hat das Vorrang vor der nächsten Aufgabe (Regel 15): lokal
nachstellen, beheben, erneut pushen.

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
werden nur `MINOR` und `MAJOR`. Der Bump-Commit entsteht auf `main`; Skytech X zieht ihn nach
`dev/dev` und `dev/main` nach.

## Release

1. Bei neuer Funktion oder brechender Änderung: `MINOR` bzw. `MAJOR` in `config.yaml` anheben
2. `CHANGELOG.md`: Abschnitt `Unreleased` in die neue Versionsnummer mit Datum (`TT.MM.JJJJ`)
   umbenennen
3. Commit `chore(release): Version X.Y.Z` auf `dev/dev`, pushen
4. Der User übernimmt `dev/main` nach `main` — der Bump-Workflow erhöht die Patch-Stelle
   und pusht sie auf `main`
5. Tag setzen: `git tag -a vX.Y.Z -m "Version X.Y.Z"` und pushen: `git push --tags`

## Was nie passiert

- Kein `git push --force` auf gemeinsam genutzte Branches
- Kein Commit direkt auf `main` oder `dev/main` (außer dem automatischen Patch-Bump auf `main`)
- Kein Push nach `dev/main` außer durch Skytech X
- Kein Squash- oder Rebase-Merge nach `main`
- Kein Merge nach `main` durch einen Agenten
- Kein `Co-Authored-By`-Trailer und keine KI-Namensnennung in Commits oder Pull Requests
  (eiserne Regel 13)
- Keine Secrets im Commit — vor dem Commit `git diff --staged` prüfen
- Keine generierten Artefakte (`node_modules/`, `.venv/`, Caches) im Repo. **Ausnahme mit
  Begründung:** das SPA-Bundle unter `app/static/` (D-035) — ohne es ließe sich das Add-on auf
  Architekturen ohne Node.js nicht bauen.
