#!/usr/bin/env python3
"""
发布说明 - Release notes

检查 tag 和版本号一致，并输出 CHANGELOG.md 里对应版本的内容。
Check that a tag matches the package version and print that version's
CHANGELOG.md section.

Usage:

    python scripts/release_notes.py v0.9.0
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from viz_version import __version__


def changelog_section(text, version):
    """取出某个版本的内容 - Extract one version's section, None if missing or empty"""
    match = re.search(
        rf"^## {re.escape(version)}(?: [^\n]*)?\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL
    )
    return (match.group(1).strip() or None) if match else None


def main(argv):
    """CLI 入口 - CLI entry point"""
    if len(argv) != 1:
        sys.exit("usage: release_notes.py TAG")
    tag = argv[0]
    if tag != f"v{__version__}":
        sys.exit(f"tag {tag} does not match viz_version.py ({__version__})")
    section = changelog_section((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), __version__)
    if section is None:
        sys.exit(f"CHANGELOG.md has no entry for {__version__}")
    sys.stdout.reconfigure(encoding="utf-8")
    print(section)


if __name__ == "__main__":
    main(sys.argv[1:])
