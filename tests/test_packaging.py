"""test 打包和发布配置 - version, licences, pins, release notes"""

import importlib.util
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from viz_version import __version__

ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
SCRIPT = ROOT / "scripts" / "release_notes.py"

_spec = importlib.util.spec_from_file_location("release_notes", SCRIPT)
release_notes = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release_notes)


def test_build_backend_pins_match_the_dev_extra():
    dev = PYPROJECT["project"]["optional-dependencies"]["dev"]
    assert set(PYPROJECT["build-system"]["requires"]) <= set(dev)


def test_every_licence_file_exists():
    for pattern in PYPROJECT["project"]["license-files"]:
        assert list(ROOT.glob(pattern)), pattern


def test_documented_uv_version_matches_the_pin():
    pinned = PYPROJECT["tool"]["uv"]["required-version"].removeprefix("==")
    assert f"**{pinned}** first" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"(uv {pinned})" in (ROOT / "AGENTS.md").read_text(encoding="utf-8")


def test_actions_are_pinned_to_commits():
    for workflow in (ROOT / ".github" / "workflows").glob("*.yml"):
        for ref in re.findall(r"uses: ([^\s#]+)", workflow.read_text(encoding="utf-8")):
            assert ref.startswith("./") or re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", ref), ref


def test_readme_has_no_relative_links():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    links = re.findall(r"\]\(([^)]+)\)", readme) + re.findall(r'src="([^"]+)"', readme)
    assert [link for link in links if not link.startswith("https://")] == []


class TestReleaseNotes:
    def run(self, tag):
        return subprocess.run(
            [sys.executable, str(SCRIPT), tag], capture_output=True, encoding="utf-8"
        )

    def test_current_version_has_notes(self):
        result = self.run(f"v{__version__}")
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip()

    def test_other_tag_is_rejected(self):
        result = self.run("v0.0.1")
        assert result.returncode == 1
        assert "does not match" in result.stderr

    @pytest.mark.parametrize(
        "text, expected",
        [
            ("## 1.2.0 - 2026-01-01\n\n- a\n\n## 1.1.0\n\n- b\n", "- a"),
            ("## 1.3.0\n\n- c\n\n## 1.2.0\n\n- a\n", "- a"),
            ("## 1.2.0\n\n## 1.1.0\n\n- b\n", None),
            ("## 1.2.01\n\n- x\n", None),
            ("## Unreleased\n\n- x\n", None),
        ],
    )
    def test_section(self, text, expected):
        assert release_notes.changelog_section(text, "1.2.0") == expected
