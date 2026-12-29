"""Anbindung an die Vorlage (D-076): Form der verwalteten Teile im Repo.

Den inhaltlichen Vergleich mit der Vorlage macht `bin/vorlage-abgleich.py` der Vorlage; diese
Tests sichern ab, was ohne die Vorlage prüfbar ist und bei Handarbeit leicht verrutscht.
"""

import json
import os
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
AGENTS = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
BLOCKS = ["basis", "basis:pruefung", "profil:home-assistant", "profil:python", "profil:web"]


def test_template_json_lists_profiles_without_exceptions():
    data = json.loads((ROOT / ".skytech" / "vorlage.json").read_text(encoding="utf-8"))
    assert data["schema"] == 1
    assert re.fullmatch(r"[0-9a-f]{40}", data["fassung"])
    assert sorted(data["profile"]) == ["home-assistant", "python", "web"]
    assert "ausnahmen" not in data


def test_agents_has_each_block_exactly_once_in_order():
    for name in BLOCKS:
        start = f"<!-- vorlage:{name}:start -->"
        end = f"<!-- vorlage:{name}:end -->"
        assert AGENTS.count(start) == 1, name
        assert AGENTS.count(end) == 1, name
        assert AGENTS.index(start) < AGENTS.index(end), name


def test_no_unreplaced_placeholders():
    for rel in ["AGENTS.md", "docs/git-workflow.md"]:
        assert "{{" not in (ROOT / rel).read_text(encoding="utf-8"), rel


def test_project_additions_stay_outside_managed_block():
    basis_end = AGENTS.index("<!-- vorlage:basis:end -->")
    section = AGENTS.index("## Projektspezifische Ergänzungen zu den eisernen Regeln")
    assert section > basis_end
    for needle in ["D-034", "styles.css", "contract_<projektpaar>"]:
        positions = [m.start() for m in re.finditer(re.escape(needle), AGENTS)]
        assert positions and all(p > basis_end for p in positions), needle


def test_commands_table_rows_readable_by_check_script():
    for purpose in ["Abhängigkeiten installieren", "Tests", "Linting / Formatierung"]:
        assert re.search(rf"^\| {re.escape(purpose)} \| `[^`]+` \|$", AGENTS, re.M), purpose


def test_old_working_branch_is_gone_from_rules_docs_and_ci():
    paths = [ROOT / "AGENTS.md"] + list((ROOT / "docs").rglob("*.md")) + [
        p for p in (ROOT / ".github").rglob("*") if p.is_file()
    ]
    hits = [str(p.relative_to(ROOT)) for p in paths if "claude/main" in p.read_text(encoding="utf-8")]
    assert hits == []


def test_github_only_bumps_the_version():
    workflows = {p.name for p in (ROOT / ".github" / "workflows").iterdir()}
    assert workflows == {"bump-version.yaml"}
    workflow = yaml.safe_load((ROOT / ".github" / "workflows" / "bump-version.yaml").read_text(encoding="utf-8"))
    # PyYAML liest den Schlüssel `on` als True.
    assert workflow[True]["push"]["branches"] == ["main"]
    assert not (ROOT / "scripts" / "ci-fallback.sh").exists()


def test_check_covers_frontend_bundle():
    assert re.search(r"^\| Tests \| `.*bash scripts/check-frontend\.sh` \|$", AGENTS, re.M)
    assert os.access(ROOT / "scripts" / "check-frontend.sh", os.X_OK)


def test_license_and_readme_sections():
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert license_text.startswith("MIT License")
    assert "Copyright (c) 2026 Nico Hackl" in license_text
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "## Lizenz\n\nMIT — siehe [LICENSE](LICENSE)." in readme
    assert "## Unterstützen" in readme
    assert "https://buymeacoffee.com/nicohackl" in readme
    assert "keine Lizenz erteilt" not in readme
