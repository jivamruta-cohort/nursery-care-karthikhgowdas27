"""The official check, run by GitHub Actions on the student's pull request.

The result reaches the portal as GitHub annotations, which the portal reads from the check run, so no secret lives in
the student's repo. GitHub keeps only 10 errors per step, so this sends one summary of each kind and the first failures:
the official tests first, because a student cannot see those in the Customer Line.
"""

from __future__ import annotations

import sys
from pathlib import Path

from madhukit import customers, gitstate, official, packs

MAX_ERRORS = 10
MAX_TESTS = 3
_ESC = {"%": "%25", "\r": "%0D", "\n": "%0A"}


def _clean(text: str) -> str:
    return "".join(_ESC.get(c, c) for c in str(text))[:240]


def _official(root: Path) -> tuple[list[str], bool]:
    """The task's official tests and the import check, as annotations. Each message starts "Official test", which is how
    the portal tells them from unhappy customers."""
    res = official.check(root)
    tests, lines = res["tests"], []
    if tests["ran"]:
        lines.append(f"::notice title=MADHU_TESTS::{tests['passed']} of {tests['total']}")
    for m in res["imports"][:2]:
        lines.append(f"::error title=MADHU_TEST::{_clean('Official tests cannot start: ' + official.import_sentence(m))}")
    for f in tests["failed"][:MAX_TESTS]:
        lines.append(f"::error title=MADHU_TEST::{_clean('Official test ' + f['test'] + ' failed. ' + f['why'])}")
    return lines, res["ok"]


def _error_text(e: dict) -> str:
    where = f" in {e['file']}, line {e['line']}" if e.get("file") else ""
    return f"{e['title']}{where}: {e['plain']}" + (f" ({e['detail']})" if e.get("detail") else "")


def report(root: Path, code: str) -> int:
    """Prints annotations and returns the process exit code: 0 only when every customer is happy and every test passes."""
    pack = packs.load(root, code) if code else None
    if not pack or not pack.get("line"):
        print(f"::notice title=MADHU_SCORE::none {code or 'no-ticket'}")
        return 0
    lines, tests_ok = _official(root)
    required = [c for c in pack["line"]["customers"] if not c.get("stretch")]
    stretch = [c for c in pack["line"]["customers"] if c.get("stretch")]
    res = customers.run_line(root, {**pack["line"], "customers": required})
    lines.append(f"::notice title=MADHU_SCORE::{res['happy']} of {res['total']}")
    if stretch:
        extra = customers.run_line(root, {**pack["line"], "customers": stretch})
        lines.append(f"::notice title=MADHU_STRETCH::{extra['happy']} of {extra['total']}")
    if res["error"]:
        lines.append(f"::error title=MADHU_ERROR::{_clean(_error_text(res['error']))}")
    for c in res["unhappy"]:
        lines.append(f"::error title=MADHU_CUSTOMER::{_clean(c['name'] + ' asked: ' + c['ask'].replace(chr(183), ' ') + '. Wanted: ' + c['wanted'] + '. Your bot: ' + c['said'])}")
    errors = 0
    for line in lines:
        errors += line.startswith("::error")
        if errors <= MAX_ERRORS or not line.startswith("::error"):
            print(line)
    return 0 if tests_ok and res["happy"] == res["total"] else 1


def main() -> int:
    import os

    root = Path.cwd()
    head = os.environ.get("GITHUB_HEAD_REF") or gitstate.branch(root)
    return report(root, packs.code_for_branch(head))


if __name__ == "__main__":
    sys.exit(main())
