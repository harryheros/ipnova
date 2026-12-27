#!/usr/bin/env python3
"""The weekly run's step that compares the global dataset with the last one.

Its script is taken from .github/workflows/update.yml and run with bash;
git, python3 and sleep are stand-ins."""

import os
import shutil
import subprocess
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def step(name: str) -> str:
    text = (ROOT / ".github/workflows/update.yml").read_text(encoding="utf-8")
    body = text.split(f"- name: {name}\n", 1)[1].split("run: |\n", 1)[1]
    lines = []
    for line in body.splitlines():
        if line.strip() and not line.startswith(" " * 10):
            break
        lines.append(line)
    return textwrap.dedent("\n".join(lines))


def run(ls_remote: str, fetch: str = "0", meta: str = "echo {}", allow: str = ""):
    """ls_remote, fetch: exit codes, one per attempt (the last one repeats).
    Returns (exit code, the build's arguments or None, attempts)."""
    if not shutil.which("bash"):
        return None
    with tempfile.TemporaryDirectory() as d:
        script = f"""
nth() {{ echo x >> "{d}/$1"; n=$(wc -l < "{d}/$1"); shift; [ "$n" -gt $# ] && n=$#; return "${{!n}}"; }}
git() {{ case "$1" in
  ls-remote) nth ls {ls_remote} ;;
  fetch) nth fetch {fetch} ;;
  show) {meta} ;;
esac; }}
sleep() {{ :; }}
python3() {{ echo "$*" > "{d}/built"; }}
""" + step("Build global dataset").replace("/tmp/ipnova", f"{d}/ipnova")
        r = subprocess.run(["bash", "-c", script], cwd=d, capture_output=True, text=True,
                           env={**os.environ, "ALLOW_SHRINK": allow})
        built = Path(d) / "built"
        tries = Path(d) / "ls"
        return (r.returncode,
                built.read_text().strip().replace(d, "") if built.exists() else None,
                len(tries.read_text().split()))


BUILD = "scripts/build_global.py --output dist-global"
PREVIOUS = " --previous /ipnova/prev_global_meta.json"


def test_compared_with_the_last_build():
    if not shutil.which("bash"):
        return
    assert run("0") == (0, BUILD + PREVIOUS, 1)
    # a short outage of GitHub, at either request
    assert run("128 0") == (0, BUILD + PREVIOUS, 2)
    assert run("0", fetch="1 0") == (0, BUILD + PREVIOUS, 2)
    # a branch without meta.json: the build itself refuses (see
    # test_last_build_must_be_readable) unless told otherwise
    assert run("0", meta="return 128") == (0, BUILD + PREVIOUS, 1)
    assert run("0", allow="yes") == (0, BUILD + " --allow-shrink" + PREVIOUS, 1)


def test_only_a_missing_branch_is_a_first_build():
    if not shutil.which("bash"):
        return
    assert run("2") == (0, BUILD, 1)
    assert run("128") == (1, None, 3)
    assert run("0", fetch="1") == (1, None, 3)
