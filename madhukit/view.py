"""What the panel and the terminal show: one dict, built from the engine. Nothing here moves a step.

Two things here only look: `past()` lets a student read a step they already finished, because a Continue clicked too
fast must never lose what that step said (tester, 21 Nov). And the official tests, from the Commit step on, so what
GitHub will say is never a surprise.
"""

from __future__ import annotations

from madhukit import examples, nextup, state

_FIELDS = ("id", "kind", "title", "body", "cmd", "file", "at", "options", "goal", "prompt", "count", "ask", "gets", "gives", "approach", "where", "done")
_LOOK = ("kind", "title", "body", "cmd", "file", "at", "ask", "gets", "gives", "approach", "where", "done")


def official_key(e) -> tuple | None:  # noqa: ANN001
    """When the official tests should run, and on what: once the code steps are behind the student (a Git step, or every
    step done), again after each save. None before that. Madhu's loop starts the run; building the view never does."""
    s = e.step
    if e.pack and (e.finished or (s and s["kind"] == "git")):
        return (e.pack["code"], -1 if e.finished else e.p.step, e._saves)
    return None


def official_now(e) -> dict | None:  # noqa: ANN001
    return e.official.view() if official_key(e) else None


def build(e) -> dict:  # noqa: ANN001
    base = {"branch": e.branch, "msg": e.msg, "tone": e.tone, "flash": e.flash, "welcome": e.welcome, "mentor": e.mentor}
    if not e.pack:
        return {**base, **nextup.arrive(e)}
    out = {**base, "mode": "pack", "code": e.pack["code"], "title": e.pack["title"], "total": e.total,
           "index": min(e.p.step + 1, e.total), "line": e.line, "best": e.p.best, "rescue": e.rescue_msg,
           "where": e.pack.get("where", ""), "mission": e.pack["title"], "shown": len(e.p.shown),
           "outline": [{"t": s.get("title", ""), "k": s["kind"]} for s in e.pack["steps"]], "official": official_now(e)}
    s = e.step
    if s is None:
        # A finished mission must never be a dead end: once the next mission exists, say how to get to it.
        return {**out, "mode": "finished", "next": e.pack.get("next", "Go back to the portal."), "next_cmd": nextup.after(e)}
    step = {k: s[k] for k in _FIELDS if k in s}
    step["hints"] = s.get("hints", [])[: e.p.hints]
    step["hints_left"] = max(0, len(s.get("hints", [])) - e.p.hints)
    step["answered"] = e.p.answered
    step["reveal"] = e.reveal
    step["phase"] = e.p.phase
    step["chat"] = e.p.chat
    step["examples"] = try_table(e, s)
    step.update(_help(e, s, step["hints_left"]))
    step["can_show"] = bool(s.get("answer"))
    step["answer"] = s["answer"] if s.get("id") in e.p.shown else None
    return {**out, "step": step}


AFTER_LAST_HINT = "That was the last hint. Try once more with it and save. If it still does not work, Madhu shows you the answer."


def _help(e, s: dict, hints_left: int) -> dict:  # noqa: ANN001
    """After the last hint, one more save, then the way out: the answer, Madhu or a mentor (JDT-126). Until that save,
    `next_help` says so in words, so a greyed-out "No more hints" is never all the student sees. And for a code step,
    what changed since it last worked, so one wrong word is found and fixed, not fifteen lines thrown away (JDT-127)."""
    code = s["kind"] in ("write", "break")
    n = len(s.get("hints", []))
    stuck = code and hints_left == 0 and (e.p.attempts > e.p.hint_at if n else e.p.attempts >= 2)
    out = {"stuck": stuck, "next_help": AFTER_LAST_HINT if code and n and not hints_left and not stuck else ""}
    if code:
        watch = e.pack.get("watch", [])
        out["syntax"] = _syntax(e.root, watch)
        out["changes"] = _mark_error(state.changes(e.root, watch), (e.line or {}).get("error") or out["syntax"])
        out["can_unrestore"] = bool(state.undo_files(e.root))
    return out


def _syntax(root, watch: list[str]) -> dict | None:  # noqa: ANN001
    """A file Python cannot read, found without running it. On a Try it step there are no customers to report it, so
    the table only said "your code did not run"; now the line is named and marked (JDT-127)."""
    for name in watch:
        try:
            compile((root / name).read_text(encoding="utf-8", errors="replace"), name, "exec")
        except SyntaxError as err:
            return {"title": "SyntaxError", "plain": "Python could not read this line. Look for a missing colon, bracket or quote.",
                    "file": name, "line": err.lineno or 1}
        except (OSError, ValueError):
            continue
    return None


def _mark_error(pieces: list[dict], err: dict | None) -> list[dict]:
    """Say which changed piece holds the line Python stopped at."""
    if not err or not err.get("line"):
        return pieces
    name = str(err.get("file") or "").replace("\\", "/").rsplit("/", 1)[-1]
    for p in pieces:
        last = p["line"] + max(len(p["added"]), 1) - 1
        if p["file"].rsplit("/", 1)[-1] == name and p["line"] <= int(err["line"]) <= last:
            p["error"] = True
    return pieces


def try_table(e, s: dict) -> list[dict]:  # noqa: ANN001
    """The Try it table, worked out again only when the step changes or the student saves: it runs their code."""
    if not s.get("examples"):
        return []
    key = (e.pack["code"], e.p.step, e._saves)
    if key != e._ex_key:
        e._ex_key, e.examples = key, examples.run(e.root, s["examples"])
    return e.examples


def past(e, n: int) -> dict | None:  # noqa: ANN001
    """Step n (1 = the first) to read again, if the student already finished it. Read-only: progress never moves.
    A prediction shows its right answer, which the student has already seen; a code step shows the answer only if
    Madhu showed it before. None for a step not reached yet, so looking back never peeks ahead."""
    if not e.pack or not 1 <= n <= min(e.p.step, e.total):
        return None
    s = e.pack["steps"][n - 1]
    out = {k: s[k] for k in _LOOK if k in s}
    if s["kind"] == "predict":
        out["right"], out["explain"] = s.get("answer", ""), s.get("explain", "")
    if s.get("id") in e.p.shown and s.get("answer"):
        out["answer"] = s["answer"]
    return {"n": n, "total": e.total, "current": min(e.p.step + 1, e.total), "finished": e.finished, "step": out}
