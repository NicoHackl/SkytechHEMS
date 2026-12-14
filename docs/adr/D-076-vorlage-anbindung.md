# D-076: Das Repo ist an die Vorlage angebunden, Arbeitsbranch ist `dev/dev`

- **Datum:** 14.12.2026
- **Status:** Aktiv
- **Betrifft:** `AGENTS.md`, `.skytech/vorlage.json`, `.github/workflows/ci.yaml`,
  `scripts/ci-fallback.sh`, `docs/git-workflow.md`, `LICENSE`, `README.md`

## Kontext

Das Repo ist aus der Projektvorlage (Git-Template) entstanden, hat sich danach aber eigenständig
weiterentwickelt: eigene Fassung der eisernen Regeln (1–12), ein eigener Arbeitsbranch der Agenten (Präfix `claude/`), Merge
nach `main` manuell auf Zuruf, keine Lizenz. Die Vorlage hat inzwischen einen Vorlagen-Abgleich
(`bin/vorlage-abgleich.py`): Ein angebundenes Repo führt `.skytech/vorlage.json` und die
verwalteten Abschnitte wortgleich in markierten Blöcken in `AGENTS.md`. Skytech X zeigt danach,
ob ein Repo aktuell ist, und allgemeine Verbesserungen fließen über die Vorlage in alle Repos.

Randbedingungen:

- Einige Regeln sind hier bewusst projektspezifisch: deutsche Namen der HA-Helfer (D-034), eine
  einzige `styles.css` statt `tokens.css`/`components.css`/`app.css` (D-003, D-038), Vertragsordner
  `contract/contract_<projektpaar>/`, deren Kopien in den Gegenstellen wortgleich bleiben müssen.
- Das Bundle in `app/static/` ist eingecheckt (D-035); die CI prüft es im Job `frontend`.
- `bump-version.yaml` hebt die Patch-Version bei jedem Merge nach `main` direkt auf `main` an.

## Betrachtete Optionen

### Option A — Basis wortgleich übernehmen, Sonderregeln außerhalb des Blocks

- Dafür: Der Abgleich meldet „Aktuell“; Änderungen der Vorlage kommen ohne Handarbeit an. Die
  Sonderregeln bleiben als repo-eigener Abschnitt „Projektspezifische Ergänzungen zu den eisernen
  Regeln“ sichtbar und begründet.
- Dagegen: Einige Basisregeln (8, 12, 16) beschreiben einen Stand, den das Repo noch nicht hat;
  die Abweichungen stehen in [bekannte-luecken.md](../bekannte-luecken.md).

### Option B — Basis als Ausnahme (`ausnahmen` in `.skytech/vorlage.json`)

- Dafür: Die bisherigen Regeln 1–12 blieben unverändert.
- Dagegen: Der wichtigste verwaltete Teil wäre dauerhaft vom Abgleich ausgenommen; neue
  Basisregeln (Lizenz, KI-Accounts, Lokal = CI) kämen nie an. **Verworfen.**

### Option C — Bisherigen Agenten-Branch als Arbeitsbranch beibehalten

- Dafür: Kein Umstellen für laufende Werkzeuge.
- Dagegen: Weicht vom Ablauf aller anderen Repos ab; kein geprüfter Zwischenstand und kein
  automatischer Freigabe-PR. **Verworfen.**

## Entscheidung

Option A, so vom Repo-Besitzer festgelegt (14.12.2026):

- Anbindung mit den Profilen `python`, `web` und `home-assistant` (ohne `skytech`; `fcr` und `java`
  passen nicht zum Repo).
- Arbeitsbranch `dev/dev`. Die CI ([ci.yaml](../../.github/workflows/ci.yaml)) prüft jeden Push mit
  `bash scripts/check.sh` und dem Job `frontend`, übernimmt grüne Stände per Fast-Forward nach
  `dev/main` und öffnet den Freigabe-PR `dev/main` → `main`. Bei Actions-Ausfall übernimmt
  `scripts/ci-fallback.sh`. Ablauf: [git-workflow.md](../git-workflow.md).
- MIT-Lizenz (`LICENSE`), README mit „Lizenz“ und „Unterstützen“.
- Basisblock und Prüfblock wortgleich aus der Vorlage; D-034, `styles.css` und die Vertragsdetails
  stehen als Ergänzungen unter dem Block.

## Folgen

- **Positiv:** Der Vorlagen-Abgleich meldet „Aktuell“; Regeln und Ablauf entsprechen den übrigen
  Repos. Die CI hat keine eigene Befehlsliste mehr (Regel 15).
- **Negativ:** Die MIT-Lizenz lässt sich für veröffentlichte Stände nicht zurücknehmen. Die CI
  prüft Python mit 3.12 statt 3.11; Unterschiede zur Version im Add-on-Image fallen dort nicht auf.
  Der Patch-Bump auf `main` kommt nie nach `dev/dev` zurück; ein von Hand angehobenes MINOR/MAJOR
  kann einen Konflikt im Freigabe-PR auslösen.
- **Aufwand:** Auf GitHub einmalig `dev/dev` anlegen, Schreibrechte für Workflows und „Allow GitHub
  Actions to create and approve pull requests“ aktivieren. Historische Pläne unter `erweiterungen/`
  und die geteilte Vertragskopie `contract/contract_powerflow_card_hems/plan-hems.md` nennen weiter
  den bisherigen Agenten-Branch und bleiben absichtlich unverändert.

## Rücknahmebedingung

Wenn die Projektergänzungen dauerhaft größer werden als der übernommene Block oder Basisregeln hier
regelmäßig nicht anwendbar sind, ist die Anbindung neu zu bewerten (Option B für einzelne Teile).
Scheitert der automatische Ablauf nach `dev/main` wiederholt am Patch-Bump auf `main`, wird der
Versions-Workflow an den Freigabe-PR angepasst.
