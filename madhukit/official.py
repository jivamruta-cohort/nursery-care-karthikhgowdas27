"""The official tests: the same pytest run GitHub does on the pull request, and an import check for what GitHub cannot install.

Customers are one check. The task's official tests are another, and GitHub runs both. Madhu runs them too, before you
commit, so a red check on GitHub is never a surprise ("Madhu said everyone is happy, GitHub said no", tester, 21 Nov).

The import check exists because a laptop can have packages that GitHub does not: VS Code sometimes adds an import
line by itself when you pick a word from its list (`text` became `from sqlalchemy import text`). That works on the
laptop and stops every test on GitHub, which installs only what requirements.txt names.
"""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
import sysconfig
import tempfile
import threading
import xml.etree.ElementTree as ET
from importlib import metadata
from pathlib import Path

TIMEOUT_S = 180
MAX_SHOWN = 3
_SKIP = {"madhukit", "venv", "env", "node_modules", "build", "dist", "__pycache__"}
_SPLIT = re.compile(r"[\s<>=!~;\[(@]")
_NO_MODULE = re.compile(r"No module named '([^'.]+)")
_ERROR_LINE = re.compile(r"^[A-Za-z_.]*(Error|Exception)\b")


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _py_files(root: Path) -> list[Path]:
    out = []
    for p in sorted(root.rglob("*.py")):
        parts = p.relative_to(root).parts[:-1]
        if not any(x in _SKIP or x.startswith(".") for x in parts):
            out.append(p)
    return out


def _guarded(tree: ast.AST) -> set[int]:
    """Imports inside `try: ... except ImportError` are optional on purpose: never flag those."""
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Try) and node.handlers:
            for inner in node.body:
                ids |= {id(n) for n in ast.walk(inner)}
    return ids


def _imports(path: Path) -> list[tuple[str, int]]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError, OSError, ValueError):
        return []
    skip, out = _guarded(tree), []
    for node in ast.walk(tree):
        if id(node) in skip:
            continue
        if isinstance(node, ast.Import):
            out += [(a.name.split(".")[0], node.lineno) for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            out.append((node.module.split(".")[0], node.lineno))
    return out


def _requirements(root: Path) -> dict[str, bool]:
    """Each package requirements.txt names, and whether it asks for extras (fastapi[standard])."""
    f = root / "requirements.txt"
    names = {}
    for raw in f.read_text(encoding="utf-8").splitlines() if f.is_file() else []:
        line = raw.split("#", 1)[0].strip()
        if line and not line.startswith("-"):
            names[_norm(_SPLIT.split(line, 1)[0])] = "[" in line
    return names


def _installed_with(reqs: dict[str, bool]) -> set[str]:
    """requirements.txt and everything those packages bring with them: what GitHub ends up with."""
    seen, todo = set(), list(reqs.items())
    while todo:
        name, extras = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        try:
            needs = metadata.requires(name) or []
        except metadata.PackageNotFoundError:
            continue
        todo += [(_norm(_SPLIT.split(r, 1)[0]), False) for r in needs if extras or "extra ==" not in r]
    return seen


_CACHE: dict = {}


def _what_github_has(reqs: dict[str, bool]) -> tuple[set[str], dict]:
    """Reading every installed package's details takes seconds, and Madhu checks on every save: so it is read again only
    when requirements.txt or the installed packages change (pip adds a folder, which changes the folder's time)."""
    try:
        stamp = os.stat(sysconfig.get_paths()["purelib"]).st_mtime
    except OSError:
        stamp = 0.0
    key = (tuple(sorted(reqs.items())), stamp)
    if _CACHE.get("key") != key:
        _CACHE.update(key=key, value=(_installed_with(reqs), metadata.packages_distributions()))
    return _CACHE["value"]


def missing_imports(root: Path) -> list[dict]:
    """Imports GitHub cannot satisfy: not Python's own, not a file in this repo, not from requirements.txt. [{file, line, module}]"""
    stdlib = getattr(sys, "stdlib_module_names", None)
    if stdlib is None:          # Python older than 3.10 cannot tell; say nothing rather than guess
        return []
    files = _py_files(root)
    local = {p.stem for p in files} | {d.name for d in root.iterdir() if d.is_dir()} | {"madhukit"}
    reqs = _requirements(root)
    found = [(path, module, line) for path in files for module, line in _imports(path)
             if module not in stdlib and module not in local and module != "__future__" and _norm(module) not in reqs]
    if not found:
        return []
    allowed, owners = _what_github_has(reqs)
    out = []
    for path, module, line in found:
        dists = {_norm(d) for d in owners.get(module, [])}
        if not (dists & allowed) and not (not dists and _norm(module) in allowed):
            out.append({"file": path.relative_to(root).as_posix(), "line": line, "module": module})
    return out


def import_sentence(m: dict) -> str:
    return (f"{m['file']}, line {m['line']} imports {m['module']}, which is not in requirements.txt, so GitHub cannot "
            f"install it and every test stops there. VS Code sometimes adds an import line by itself. If you did not "
            f"mean to use {m['module']}, delete that line.")


def _why(case: ET.Element) -> str:
    """One plain line for a failed test: the assertion's own message, or what stopped the file loading."""
    bad = case.find("failure")
    bad = bad if bad is not None else case.find("error")
    text = (bad.text or "") if bad is not None else ""
    module = _NO_MODULE.search(text)
    if module:
        return f"Python could not find a module called {module[1]}."
    said = [raw.strip()[1:].strip() for raw in text.splitlines() if raw.strip().startswith("E ")]
    named = [x for x in said if _ERROR_LINE.match(x)]      # "AssertionError: 90% off please", not a traceback line
    return ((named or said or [bad.get("message") if bad is not None else ""])[0] or "it failed")[:200]


def _parse(xml: Path) -> dict:
    root = ET.parse(xml).getroot()
    passed, failed = 0, []
    for case in root.iter("testcase"):
        if case.find("skipped") is not None:
            continue
        if case.find("failure") is None and case.find("error") is None:
            passed += 1
            continue
        name = case.get("name") or "a test"
        # A file that cannot even load has no class name: its name is the file's, as tests.test_s1_2_clean
        test = name if case.get("classname") else f"{name.rsplit('.', 1)[-1]}.py could not load"
        failed.append({"test": test, "why": _why(case)})
    return {"ran": True, "passed": passed, "total": passed + len(failed), "failed": failed}


def run_tests(root: Path, timeout: float = TIMEOUT_S) -> dict:
    """{ran, passed, total, failed: [{test, why}]}. Never raises, whatever the student's code does."""
    if not (root / "tests").is_dir():
        return {"ran": False, "passed": 0, "total": 0, "failed": []}
    env = {**os.environ, "ASKMATE_LLM": "fake", "APP_LLM": "fake", "PYTHONDONTWRITEBYTECODE": "1"}
    with tempfile.TemporaryDirectory() as tmp:
        xml = Path(tmp) / "result.xml"
        cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={xml}", "tests"]
        try:
            proc = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True, timeout=timeout, check=False)  # noqa: S603
        except subprocess.TimeoutExpired:
            return {"ran": True, "passed": 0, "total": 1, "failed": [{"test": "the official tests", "why": f"They were still running after {int(timeout)} seconds. A loop may never end."}]}
        try:
            return _parse(xml)
        except (ET.ParseError, OSError):
            tail = (proc.stdout + proc.stderr).strip().splitlines()[-1:] or ["pytest could not run"]
            return {"ran": True, "passed": 0, "total": 1, "failed": [{"test": "the official tests", "why": tail[0][:200]}]}


def check(root: Path) -> dict:
    """Everything GitHub will say about the code that is not a customer: {imports: [...], tests: {...}, ok}."""
    imports = missing_imports(root)
    tests = run_tests(root)
    return {"imports": imports, "tests": tests, "ok": not imports and not tests["failed"]}


class Watch:
    """Runs check() in the background, because the tests take seconds and the panel must never freeze. `want` starts a run
    when the code changed since the last one; `view` is what the panel shows, with busy while a run is going."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.key: tuple | None = None
        self.result: dict | None = None
        self.busy = False

    def want(self, key: tuple) -> None:
        if key == self.key:
            return
        self.key, self.busy = key, True
        threading.Thread(target=self._run, args=(key,), daemon=True).start()

    def _run(self, key: tuple) -> None:
        result = check(self.root)
        if key == self.key:            # a newer save started another run: this result is already old
            self.result, self.busy = result, False

    def view(self) -> dict:
        r = self.result or {}
        return {"busy": self.busy or self.result is None, "ok": r.get("ok", False), "tests": r.get("tests"),
                "imports": [import_sentence(m) for m in r.get("imports", [])[:MAX_SHOWN]],
                "failed": [f"{f['test']}: {f['why']}" for f in ((r.get("tests") or {}).get("failed") or [])[:MAX_SHOWN]]}
