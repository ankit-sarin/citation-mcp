"""v1.2.0 (CI-03): the server's former name stays out of the repository.

Every tracked file, and its path, is searched for the former name in any spelling. A match is
allowed only in the files below, and only in the number stated, so a new one fails there too.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FORMER_NAME = re.compile(r"citation[-_ .]?mcp", re.IGNORECASE)

# File -> number of matches.
ALLOWED = {
    # History: earlier releases carry the former name, and the 1.2.0 entry says what it was.
    "CHANGELOG.md": 15,
    "docs/READOUT_CM112A.md": 1,
    "docs/READOUT_CM112B.md": 1,
    "docs/READOUT_CM112C.md": 1,
    "docs/RELEASE_1.1.0_STEPS.md": 27,
    "docs/RELEASE_1.2.0_STEPS.md": 92,
    "docs/WINDOW_RECORD_1.2.0.md": 3,
    # "Formerly" lines.
    "CITATION.cff": 1,
    "README.md": 1,
    # The refusal of old setting names, and its test.
    "src/citeidentity/config.py": 1,
    "tests/test_old_settings.py": 1,
}


def matches_by_file(root: Path, names: list[str]) -> dict[str, int]:
    found = {}
    for name in names:
        text = name + "\n" + (root / name).read_text(encoding="utf-8", errors="replace")
        if n := len(FORMER_NAME.findall(text)):
            found[name] = n
    return found


def test_former_name_appears_only_where_allowed():
    if not (ROOT / ".git").exists():
        pytest.skip("not a git checkout, so the tracked files cannot be listed")
    listing = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, check=True)
    names = [n for n in listing.stdout.split("\0") if n]
    assert "pyproject.toml" in names
    assert matches_by_file(ROOT, names) == ALLOWED


@pytest.mark.parametrize("spelling", ["-", "_", " ", ".", ""])
def test_guard_sees_every_spelling_in_text_and_in_paths(tmp_path, spelling):
    former = f"Citation{spelling}MCP"
    (tmp_path / "text.md").write_text(f"about {former} and {former.lower()}")
    (tmp_path / f"{former}.md").write_text("nothing here")
    (tmp_path / "clean.md").write_text("a citation, and MCP")
    names = ["text.md", f"{former}.md", "clean.md"]
    assert matches_by_file(tmp_path, names) == {"text.md": 2, f"{former}.md": 1}
