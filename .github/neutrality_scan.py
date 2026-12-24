#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Neutrality gate — fail the build if reserved vocabulary appears in this repo.

This repository is a neutral public surface (the agentactioncapsule.org standard
site for the Agent Action Capsule specification). A small set of concepts is reserved
and must not appear here. The reserved list is deliberately NOT stored in this
repository — a public gate that enumerated the terms would itself disclose them.
Instead the list is supplied at run time via the ``NEUTRALITY_TERMS`` repository
secret, and this script is pure matching logic parameterized by that secret.

Fail-closed: if the secret is absent/empty the gate errors (exit 2) rather than
passing silently — a missing list must never read as "clean".

Secret schema (JSON):
    {"substring": [...], "word": [...], "allow_phrases": [...]}
  - substring   : matched case-insensitively anywhere
  - word        : matched case-insensitively at word boundaries (low-collision
                  short names that must not false-positive inside other words)
  - allow_phrases: already-public sentences that legitimately carry a token; a
                  match is exempt ONLY when it falls inside the span of such a
                  phrase on the same line — not every occurrence of the token on
                  the line (two-occurrence fix: track spans, not just presence).

Output redaction: a failing run prints one constant verdict -- no term, path,
line or count -- unless ``NEUTRALITY_REVEAL`` is truthy (``1``, ``true``,
``yes``, ``on``). The repository and its Actions logs are public, so CI never
opts in, and under GitHub Actions (``GITHUB_ACTIONS=true``) the opt-in is
refused. For the detail behind a red run, run the scanner locally with
``NEUTRALITY_REVEAL=1`` and the term list in ``NEUTRALITY_TERMS``.

Reading: tracked files only, and only regular files inside ROOT: no symbolic
link is followed, because the root is untrusted content on a pull request.

Page folders: ``--page-dir DIR`` (repeatable, relative to ROOT) makes the gate
fail (exit 2) unless the scan read page text (a non-blank ``.mdx`` or ``.tsx``
file) under DIR, so a page folder that moved or stopped being read cannot pass
as clean.

Usage: python .github/neutrality_scan.py [ROOT=.] [--page-dir DIR]...
       python .github/neutrality_scan.py --self-test
Exit 0 = clean; 1 = reserved vocabulary found; 2 = misconfig.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

SCAN_SUFFIXES = (
    ".html", ".py", ".go", ".md", ".rst", ".txt", ".xml", ".toml", ".cfg",
    ".yml", ".yaml", ".json", ".mdx", ".tsx", ".js", ".svg",
    ".ts", ".mjs", ".css", ".sh", ".conf",
)

# The site's page text: what --page-dir requires the scan to have read.
PAGE_SUFFIXES = (".mdx", ".tsx")

# Well-known extensionless text files that must also be scanned.
SCAN_NAMES = frozenset({"NOTICE", "COPYING", "README"})

VERDICT = (
    "neutrality: content check failed. Details are withheld on this run; a maintainer "
    "can run the scanner locally with NEUTRALITY_REVEAL=1 to find the match."
)


def _reveal_matches() -> bool:
    """Whether matches may be printed. Redaction is the default, and this is the
    whole output boundary: a term, or the file and line holding it, in a public
    log republishes the list this gate keeps out of the repository."""
    if os.environ.get("GITHUB_ACTIONS", "").strip().lower() == "true":
        return False
    return os.environ.get("NEUTRALITY_REVEAL", "").strip().lower() in ("1", "true", "yes", "on")


def _load_config() -> tuple[re.Pattern[str], tuple[str, ...]]:
    raw = os.environ.get("NEUTRALITY_TERMS", "").strip()
    if not raw:
        print(
            "error: NEUTRALITY_TERMS secret is empty or unset. The neutrality "
            "gate is fail-closed — configure the repository secret. (On fork PRs "
            "secrets are withheld by design; run this gate on same-repo PRs.)",
            file=sys.stderr,
        )
        raise SystemExit(2)
    try:
        cfg = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"error: NEUTRALITY_TERMS is not valid JSON: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc
    substring = tuple(cfg.get("substring", ()))
    word = tuple(cfg.get("word", ()))
    allow = tuple(p.lower() for p in cfg.get("allow_phrases", ()))
    if not substring and not word:
        print("error: NEUTRALITY_TERMS carries no terms.", file=sys.stderr)
        raise SystemExit(2)
    parts = [re.escape(t) for t in substring]
    parts += [r"\b" + re.escape(t) + r"\b" for t in word]
    return re.compile("|".join(parts), re.IGNORECASE), allow


def _line_offenders(line: str, pattern: re.Pattern[str], allow: tuple[str, ...]) -> list[str]:
    """Return reserved-vocabulary hits in *line* that are NOT inside an allow-phrase span.

    Each allow-phrase match creates a character span [start, end) over the
    lowercased line.  A vocabulary hit is exempt only when its entire span falls
    inside one of those allow-phrase spans.  Two occurrences of the same term on
    one line are therefore handled correctly: one inside a phrase → exempt, one
    outside → flagged.
    """
    line_lower = line.lower()

    # Collect all allow-phrase spans (case-insensitive, over lowercased line).
    allow_spans: list[tuple[int, int]] = []
    for phrase in allow:
        start = 0
        while True:
            pos = line_lower.find(phrase, start)
            if pos < 0:
                break
            allow_spans.append((pos, pos + len(phrase)))
            start = pos + 1  # allow overlapping phrase matches

    hits: list[str] = []
    for m in pattern.finditer(line):
        ms, me = m.start(), m.end()
        # Exempt only if this hit's span is fully contained within an allow span.
        if any(s <= ms and me <= e for s, e in allow_spans):
            continue
        hits.append(m.group(0))
    return hits


def _git_tracked_files(root: Path) -> list[Path]:
    """Every tracked path, exactly. ``-z`` never quotes a name: without it a name
    holding a non-ASCII character comes back quoted, names no file, and is skipped."""
    r = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True)
    if r.returncode != 0:
        # No walk of the folder instead: it would read untracked files, which could
        # stand in for a page folder's text.
        print("error: git ls-files failed; the scan reads tracked files only.", file=sys.stderr)
        raise SystemExit(2)
    return [root / os.fsdecode(f) for f in r.stdout.split(b"\0") if f]


def _read_regular_file(root: Path, path: Path) -> str | None:
    """The text of *path* when it is safe to read, else ``None``: no component from
    *root* down is a symbolic link, it resolves inside *root*, and it is a regular
    file (checked again after opening without following a final link)."""
    try:
        rel = path.relative_to(root)
    except ValueError:
        return None
    current = root
    for part in rel.parts:
        current = current / part
        if current.is_symlink():
            return None
    try:
        if not path.resolve().is_relative_to(root.resolve()):
            return None
        if not stat.S_ISREG(path.lstat().st_mode):
            return None
        fd = os.open(
            path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        )
    except OSError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        with os.fdopen(fd, "rb") as fh:
            fd = -1
            return fh.read().decode("utf-8", errors="replace")
    except OSError:
        return None
    finally:
        if fd >= 0:
            os.close(fd)


def scan(
    root: Path,
    pattern: re.Pattern[str],
    allow: tuple[str, ...],
    pages: set[Path] | None = None,
) -> list[str]:
    """``path:line: term`` for each hit. *pages*, when given, collects the page files
    (relative to *root*) that were read and hold text."""
    offenders: list[str] = []
    for path in _git_tracked_files(root):
        if path.suffix.lower() not in SCAN_SUFFIXES and path.name not in SCAN_NAMES:
            continue
        if ".git/" in str(path):
            continue
        text = _read_regular_file(root, path)
        if text is None:
            continue
        if pages is not None and path.suffix.lower() in PAGE_SUFFIXES and text.strip():
            pages.add(path.relative_to(root))
        for i, line in enumerate(text.splitlines(), 1):
            for token in _line_offenders(line, pattern, allow):
                offenders.append(f"{path.relative_to(root)}:{i}: {token!r}")
    return offenders


def _run_self_tests() -> None:
    """Anton two-occurrence test: span-based allow-phrase exemption.

    One occurrence of the term inside the allow-phrase span → exempt.
    One occurrence outside → flagged.  Both on the same line.
    """
    errors: list[str] = []
    pattern = re.compile(r"reserved", re.IGNORECASE)
    allow: tuple[str, ...] = ("use of reserved keyword",)

    # Occurrence entirely outside any allow-phrase → must be flagged.
    line1 = "reserved word found here"
    hits1 = _line_offenders(line1, pattern, allow)
    if hits1 != ["reserved"]:
        errors.append(
            f"two-occurrence test 1 failed: expected ['reserved'], got {hits1!r}"
        )

    # Occurrence inside the allow-phrase → must be exempt.
    line2 = "see use of reserved keyword in docs"
    hits2 = _line_offenders(line2, pattern, allow)
    if hits2 != []:
        errors.append(
            f"two-occurrence test 2 failed: expected [], got {hits2!r}"
        )

    # Two occurrences on the same line: one inside the phrase (exempt), one outside (flagged).
    line3 = "reserved is bad but use of reserved keyword is documented"
    hits3 = _line_offenders(line3, pattern, allow)
    if len(hits3) != 1 or hits3[0].lower() != "reserved":
        errors.append(
            f"two-occurrence test 3 failed: expected exactly one 'reserved', got {hits3!r}"
        )

    if errors:
        print("NEUTRALITY SELF-TEST FAILURES:")
        for e in errors:
            print(f"  {e}")
        raise SystemExit(1)

    print("neutrality self-test: OK (span-based allow-phrase exemption)")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv

    if argv and argv[0] == "--self-test":
        _run_self_tests()
        return 0

    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default=".")
    parser.add_argument("--page-dir", action="append", default=[])
    args = parser.parse_args(argv)
    pattern, allow = _load_config()
    pages: set[Path] = set()
    offenders = scan(Path(args.root), pattern, allow, pages)
    empty = [d for d in args.page_dir if not any(p.is_relative_to(d) for p in pages)]
    if empty:
        print(f"error: no page text read under: {', '.join(empty)}", file=sys.stderr)
        return 2
    if offenders:
        if not _reveal_matches():
            print(VERDICT)
            return 1
        print(f"NEUTRALITY VIOLATION: reserved vocabulary present ({len(offenders)} hit(s)):")
        for o in offenders:
            print(f"  {o}")
        print("\nThis public repo must carry none of the reserved vocabulary. "
              "Remove the flagged content.")
        return 1
    print("OK: no reserved vocabulary found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
