# SPDX-License-Identifier: Apache-2.0
"""Tests for neutrality_scan.py, each against a throwaway `git init` tree.

The term list is a secret in CI, so these tests supply their own SYNTHETIC terms through
NEUTRALITY_TERMS; none of them is a real entry.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCAN = Path(__file__).with_name("neutrality_scan.py")
TERM = "zzqstandin"


def _repo(tmp_path: Path, files: dict[str, str]) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir(exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    for rel, text in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    return repo


def _run(repo: Path, *args: str, **env: str) -> subprocess.CompletedProcess:
    """One scan of `repo`. CI's own variables are dropped, so a case sets what it means."""
    base = {
        k: v for k, v in os.environ.items()
        if not k.startswith("NEUTRALITY_") and k != "GITHUB_ACTIONS"
    }
    base["NEUTRALITY_TERMS"] = json.dumps({"substring": [TERM]})
    return subprocess.run(
        [sys.executable, str(SCAN), str(repo), *args],
        capture_output=True, text=True, env={**base, **env},
    )


# ---- redaction --------------------------------------------------------------------------------

@pytest.mark.parametrize("env", [
    {},
    {"NEUTRALITY_REVEAL": "false"},
    {"NEUTRALITY_REVEAL": "1", "GITHUB_ACTIONS": "true"},
])
def test_a_hit_prints_only_a_constant_verdict(tmp_path, env):
    repo = _repo(tmp_path, {"leaky-name.md": f"one {TERM} here\n"})
    first = _run(repo, **env)
    assert first.returncode == 1
    out = first.stdout + first.stderr
    assert TERM not in out and "leaky-name" not in out, out

    # Nothing in the output varies with how many hits there are, or where.
    _repo(tmp_path, {"other.md": f"{TERM}\n{TERM}\n"})
    second = _run(repo, **env)
    assert second.returncode == 1
    assert (second.stdout, second.stderr) == (first.stdout, first.stderr)


def test_the_local_opt_in_names_file_line_and_term(tmp_path):
    repo = _repo(tmp_path, {"a.md": f"clean\n{TERM}\n"})
    result = _run(repo, NEUTRALITY_REVEAL="1")
    assert result.returncode == 1
    assert f"a.md:2: '{TERM}'" in result.stdout
