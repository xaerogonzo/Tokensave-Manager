"""release_bump -- the file edits a release needs: the version everywhere it is written, and the changelog.

Pure file work inside whatever folder it is given (the release's own temporary checkout). No git,
no network, no UI. A version is replaced only where the file holds the CURRENT one, so an unrelated
number that happens to live in a `version` field is left alone.
"""

from __future__ import annotations

import re
from pathlib import Path

from helpers import changelog_fragments as cf

VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
MARKER = "<!-- release-notes-end -->"
_UNRELEASED = re.compile(r"(?m)^## \[Unreleased\][^\n]*\n")


class ReleaseEditError(ValueError):
    """The release's files cannot be prepared."""


def _read(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def _write(path: Path, text: str) -> None:
    path.write_bytes(text.encode("utf-8"))


def parse_version(text: str) -> "tuple[int, int, int]":
    if not VERSION_RE.match(text or ""):
        raise ReleaseEditError(f"{text!r} is not a version like 1.2.3")
    major, minor, patch = text.split(".")
    return int(major), int(minor), int(patch)


def next_version(current: str) -> str:
    """The suggestion: the next minor version."""
    major, minor, _patch = parse_version(current)
    return f"{major}.{minor + 1}.0"


# ── version ──────────────────────────────────────────────────────────────

def _rules(root: Path, current: str) -> "list[tuple[str, str, int]]":
    """(relative file, pattern with groups before/after the version, how many matches to replace)."""
    cur = re.escape(current)
    rules = [("src/constants.py", rf'(?m)^(APP_VERSION = "){cur}(")', 1),
             ("pyproject.toml", rf'(?ms)^(\[project\][^\[]*?^version = "){cur}(")', 1),
             ("CITATION.cff", rf"(?m)^(version: ){cur}(\s*)$", 1)]
    try:
        name = re.search(r'(?ms)^\[project\][^\[]*?^name = "([^"]+)"', _read(root / "pyproject.toml"))
    except OSError:
        name = None
    if name:
        rules.append(("uv.lock", rf'(?m)^(name = "{re.escape(name.group(1))}"\r?\nversion = "){cur}(")', 1))
    for folder in ["", *sorted(p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith("."))]:
        prefix = f"{folder}/" if folder else ""
        rules.append((prefix + "package.json", rf'("version": "){cur}(")', 1))
        rules.append((prefix + "package-lock.json", rf'("version": "){cur}(")', 2))
    return rules


def bump_versions(root: Path, current: str, new: str, date: str,
                  version_file: str = "", version_regex: str = "") -> "list[str]":
    """Write `new` everywhere `current` is written. Returns the changed files."""
    if parse_version(new) <= parse_version(current):
        raise ReleaseEditError(f"{new} is not newer than the current {current}")
    changed: "list[str]" = []
    for rel, pattern, count in _rules(root, current):
        path = root / rel
        if not path.is_file():
            continue
        text = _read(path)
        out, hits = re.subn(pattern, lambda m: m.group(1) + new + m.group(2), text, count=count)
        if rel == "CITATION.cff" and hits:
            out = re.sub(r'(?m)^(date-released: ")[^"]*(")', lambda m: m.group(1) + date + m.group(2), out)
        if hits:
            _write(path, out)
            changed.append(rel)
    if version_file and version_regex and version_file not in changed:
        path = root / version_file
        text = _read(path)
        match = re.search(version_regex, text)
        if match and match.group(1) == current:
            _write(path, text[:match.start(1)] + new + text[match.end(1):])
            changed.append(version_file)
    if not changed:
        raise ReleaseEditError(f"found no file holding version {current}")
    return changed


# ── changelog ────────────────────────────────────────────────────────────

def fold_leftovers(root: Path) -> "list[str]":
    """Fold every remaining `changelog.d/*.md` (README apart) into [Unreleased] and delete it.

    Covers a project with no build script, and files whose NAME a project's tool does not match
    and therefore skips without a word. Returns the file names folded.
    """
    folder = root / cf.FRAGMENT_DIR
    if not folder.is_dir():
        return []
    files = sorted((p for p in folder.glob("*.md") if p.name.lower() != "readme.md"), reverse=True)
    if not files:
        return []
    path = root / "CHANGELOG.md"
    text = _read(path)
    eol = "\r\n" if "\r\n" in text else "\n"
    head = _UNRELEASED.search(text)
    if not head:
        raise ReleaseEditError("CHANGELOG.md has no '## [Unreleased]' heading")
    body = "".join(_read(f).replace("\r\n", "\n").strip() + "\n\n" for f in files).replace("\n", eol)
    _write(path, text[:head.end()] + eol + body + text[head.end():].lstrip("\r\n"))
    for f in files:
        f.unlink()
    return [f.name for f in files]


def cut_section(root: Path, version: str, date: str) -> str:
    """Move what is under [Unreleased] to `## [version]`. Returns that section's entries.

    A section for `version` that already exists is returned as it is (it was prepared before).
    """
    path = root / "CHANGELOG.md"
    text = _read(path)
    existing = section(text, version)
    if existing is not None:
        return existing
    eol = "\r\n" if "\r\n" in text else "\n"
    head = _UNRELEASED.search(text)
    if not head:
        raise ReleaseEditError("CHANGELOG.md has no '## [Unreleased]' heading")
    following = re.compile(r"(?m)^## \[").search(text, head.end())
    end = following.start() if following else len(text)
    entries = text[head.end():end].strip()
    if not entries:
        raise ReleaseEditError("there is nothing under [Unreleased] to release")
    block = f"## [{version}] — {date}{eol}{eol}{entries}{eol}{eol}"
    _write(path, text[:head.end()] + eol + block + text[end:])
    return entries


def section(changelog: str, version: str) -> "str | None":
    head = re.search(rf"(?m)^## \[{re.escape(version)}\][^\n]*\n", changelog)
    if not head:
        return None
    following = re.compile(r"(?m)^## \[").search(changelog, head.end())
    return changelog[head.end():following.start() if following else len(changelog)].strip()


def uses_marker(root: Path) -> bool:
    """Does the project's release script cut the notes at `release-notes-end`?"""
    for rel in ("tools/release_info.py", "scripts/release_info.py"):
        path = root / rel
        if path.is_file() and "release-notes-end" in _read(path):
            return True
    return False


def add_summary(root: Path, version: str, summary: str) -> None:
    """Put the approved summary at the top of the version's section: it is the release page text.

    A project whose script reads the marker gets `summary, marker, entries`. Otherwise the notes
    are the whole section, so the entries move under a heading that is not a version and ends it.
    """
    path = root / "CHANGELOG.md"
    text = _read(path)
    eol = "\r\n" if "\r\n" in text else "\n"
    head = re.search(rf"(?m)^## \[{re.escape(version)}\][^\n]*\n", text)
    if not head:
        raise ReleaseEditError(f"CHANGELOG.md has no section for {version}")
    body = summary.replace("\r\n", "\n").strip()
    if not body:
        raise ReleaseEditError("the summary is empty")
    if re.search(r"(?m)^## ", body):
        raise ReleaseEditError("the summary cannot contain '## ' headings")
    divider = MARKER if uses_marker(root) else f"## [Details of {version}]"
    block = f"{eol}{body.replace(chr(10), eol)}{eol}{eol}{divider}{eol}{eol}"
    _write(path, text[:head.end()] + block + text[head.end():].lstrip("\r\n"))
