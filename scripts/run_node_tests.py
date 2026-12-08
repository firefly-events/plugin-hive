#!/usr/bin/env python3
"""Root Node test runner (`npm test`).

Runs the files a bare `node --test` would pick up (Node's default patterns),
minus the ones written for vitest. Those import from 'vitest' and fail under
node:test; hive/lib's own `npm test` runs them with vitest instead, and its
`vitest run` file list is the source of truth for which files to skip here.

Usage: python3 scripts/run_node_tests.py [--list] [extra node --test flags]
Concurrency defaults to 4 (override with --test-concurrency=N or
HIVE_TEST_CONCURRENCY), because os.cpu_count() reports the host, not this
process's CPU share.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {"node_modules", ".git"}


def _typescript_enabled() -> bool:
    result = subprocess.run(
        ["node", "-p", "process.features && process.features.typescript ? 1 : 0"],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    return result.returncode == 0 and result.stdout.strip() == "1"


def _js_ext() -> re.Pattern[str]:
    ext = r"(c|m)?[jt]s" if _typescript_enabled() else r"(c|m)?js"
    return re.compile(rf"\.{ext}$")


def _name_patterns(ext_re: re.Pattern[str]) -> list[re.Pattern[str]]:
    ext = ext_re.pattern[2:-1]  # strip leading \. and trailing $
    return [
        re.compile(rf"\.test\.{ext}$"),
        re.compile(rf"-test\.{ext}$"),
        re.compile(rf"_test\.{ext}$"),
        re.compile(rf"^test-.*\.{ext}$"),
        re.compile(rf"^test\.{ext}$"),
    ]


def vitest_owned_files(ext_re: re.Pattern[str]) -> set[str]:
    pkg = json.loads((ROOT / "hive" / "lib" / "package.json").read_text())
    test_script = pkg.get("scripts", {}).get("test", "")
    vitest_run = next((cmd for cmd in test_script.split("&&") if "vitest run" in cmd), None)
    if vitest_run is None:
        raise SystemExit("hive/lib/package.json test script has no `vitest run` step")
    return {
        tok
        for tok in vitest_run.strip().split()
        if not tok.startswith("-") and ext_re.search(tok)
    }


def walk(directory: Path, in_test_dir: bool, ext_re: re.Pattern[str], name_patterns: list[re.Pattern[str]], out: list[Path]) -> list[Path]:
    for entry in directory.iterdir():
        if entry.name.startswith("."):
            continue
        if entry.is_dir():
            if entry.name in SKIP_DIRS:
                continue
            walk(entry, in_test_dir or entry.name == "test", ext_re, name_patterns, out)
        elif entry.is_file() and ext_re.search(entry.name):
            if in_test_dir or any(pattern.search(entry.name) for pattern in name_patterns):
                out.append(entry)
    return out


def collect_files() -> list[str]:
    ext_re = _js_ext()
    owned = vitest_owned_files(ext_re)
    files = walk(ROOT, False, ext_re, _name_patterns(ext_re), [])
    relative = [path.relative_to(ROOT).as_posix() for path in files]
    return sorted(path for path in relative if path not in owned)


def main(argv: list[str]) -> int:
    files = collect_files()
    if "--list" in argv:
        print("\n".join(files))
        return 0
    concurrency = os.environ.get("HIVE_TEST_CONCURRENCY", "4")
    if any(arg.startswith("--test-concurrency") for arg in argv):
        flags = argv
    else:
        flags = [f"--test-concurrency={concurrency}", *argv]
    result = subprocess.run(["node", "--test", *flags, *files], cwd=ROOT, check=False)
    return result.returncode if result.returncode is not None else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
