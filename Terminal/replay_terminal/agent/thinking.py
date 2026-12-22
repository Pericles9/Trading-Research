"""What the agents of a run thought, learned and dropped (shown first on /backtest#agents; agent/runs.py holds what they did).

Claude Code's transcripts do not keep an agent's private reasoning, so this page has three sources and says which one each line comes from:

    recorded   the agent said it as it worked, with the `record_thought` tool: a line in user/agent_runs/thoughts.jsonl, matched to the agent whose transcript shows the id the tool returned
    own        its findings and its strategy-log notes, matched to the step that wrote them (collected when the transcript is imported)
    account    written up afterwards from the transcript: agent_accounts/<run id>.json, tracked in git. NOT the agent's words; each thought names the steps (0-based) it rests on

    {"run": "<8 hex>", "written": "YYYY-MM-DD", "question": "...", "answer": "...", "lessons": [{"text", "agents": [agent id]}], "open": ["..."], "lines": {"<the part of the agents' labels after the colon>": "a plain name for that line of inquiry"} (optional),
     "agents": {"<agent id>": {"idea": "what it went after", "ended": "where it came out", "thoughts": [{"kind": one of KINDS, "text": "...", "steps": [int]}]}}}"""
from __future__ import annotations

import json
import re
import threading
import time
import uuid

from .. import config as C

ACCOUNTS = C.APP_DIR / "agent_accounts"
KINDS = ("question", "hunch", "tried", "learned", "surprise", "changed_mind", "dropped", "decision", "open")
MAX_THOUGHT = 2_000
_TID = re.compile(r"\bth-[0-9a-f]{10}\b")
_MACHINE = re.compile(r"^(?:\[agent\] )?(?:wrote|replaced) \S*(?:strategies|indicators|models)/")      # log lines a tool writes by itself
_lock = threading.Lock()


class ThoughtError(ValueError):
    """A thought the log will not store (unknown kind, empty, too long)."""


def _log():
    from . import runs
    return runs.DIR / "thoughts.jsonl"


def record(kind: str, text: str) -> dict:
    text = str(text or "").strip()
    if kind not in KINDS:
        raise ThoughtError(f"kind must be one of {list(KINDS)}")
    if not text or len(text) > MAX_THOUGHT:
        raise ThoughtError(f"text is required, at most {MAX_THOUGHT} characters")
    from .runs import hide
    d = {"id": f"th-{uuid.uuid4().hex[:10]}", "t": time.time(), "kind": kind, "text": hide(text)}
    with _lock:
        _log().parent.mkdir(parents=True, exist_ok=True)
        with open(_log(), "a", encoding="utf-8") as f:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    return d


def _recorded() -> dict[str, dict]:
    out = {}
    try:
        lines = _log().read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            d = json.loads(line)
            out[d["id"]] = d
        except (ValueError, KeyError, TypeError):
            continue
    return out


def _flat(s: str) -> str:
    """Text without the escapes and spacing that a JSON argument, a shell quote or a line break adds, so a note can be found in the command that wrote it."""
    return re.sub(r"[\s\\\"'`]+", "", re.sub(r"\\[nrt]", " ", s or ""))


def own_words(agents: dict[str, dict]) -> dict[str, list[dict]]:
    """{agent id: what it wrote down itself, in time order}, for an import. A finding or note belongs to the agent whose step was running when it was made."""
    from ..backtest import findings as F, library as LIB
    out = {a: [] for a in agents}
    said = {a: [f"{s.get('title', '')}\n{s.get('in', '')}\n{s.get('out', '')}" for s in d["steps"]] for a, d in agents.items()}
    flat = {a: [_flat(x) for x in v] for a, v in said.items()}

    def owner(t, needles, hay):
        """(agent, step): the step that was running when it was made and names it; else the nearest one within half an hour that names it (it was made in the background); else (the text was in a
        script file) the shortest recording step running then."""
        named, by, near = [], [], []
        for a, d in agents.items():
            for i, s in enumerate(d["steps"]):
                if not s["t"] or abs(s["t"] - t) > 7200:
                    continue
                secs = s.get("secs") or 0
                running, names = s["t"] - 2 <= t <= s["t"] + secs + 2, any(n in hay[a][i] for n in needles)
                if running and names:
                    named.append((secs, a, i))
                elif names and abs(s["t"] - t) <= 1800:
                    by.append((abs(s["t"] - t), a, i))
                elif running and s["k"] == "recorded":
                    near.append((secs, a, i))
        return min(named or by or near, default=(0, None, None))[1:]

    for f in F.all_findings():
        a, i = owner(f.get("created") or 0, (f["id"], f["title"]), said) if f.get("author") == "agent" else (None, None)
        if a:
            out[a].append({"src": "finding", "id": f["id"], "t": f["created"], "steps": [i], **{k: f.get(k) for k in ("title", "status", "found", "not_tried")}})
    seen = set()
    for sid, s in LIB.load()["strategies"].items():
        for e in sorted(s.get("entries") or [], key=lambda e: e["t"]):
            text = re.sub(r"^\[agent\] ", "", e["text"])
            key = _flat(text)[:60]
            if _MACHINE.match(text) or not key or key in seen:
                continue
            a, i = owner(e["t"], (key,), flat)
            if a:
                seen.add(key)
                out[a].append({"src": "note", "strategy": sid, "t": e["t"], "steps": [i], "text": text})
    log = _recorded()
    for a, d in agents.items():
        got = set()
        for i, s in enumerate(d["steps"]):
            for tid in _TID.findall(s.get("out") or ""):
                th = log.get(tid)
                if th and tid not in got and abs(th["t"] - (s["t"] or 0)) <= (s.get("secs") or 0) + 5:      # the step that made it, not one that read it back later
                    got.add(tid)
                    out[a].append({"src": "recorded", "id": tid, "t": th["t"], "kind": th["kind"], "text": th["text"], "steps": [i]})
    return {a: sorted(v, key=lambda x: x["t"]) for a, v in out.items()}


def account(rid: str) -> dict:
    try:
        return json.loads((ACCOUNTS / f"{rid}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def attach(run: dict) -> dict:
    """The run with `account` (question, answer, lessons, open, written) and, on each agent, `idea`, `ended` and `thoughts` [{kind, text, t, steps, src}] in the order to read them."""
    from ..backtest import findings as F
    acc = account(run["id"])
    run["account"] = {k: acc[k] for k in ("question", "answer", "lessons", "open", "lines", "written") if acc.get(k)} or None
    now = {f["id"]: f for f in F.all_findings()} if any(o["src"] == "finding" for a in run["agents"] for o in a.get("own") or []) else {}
    for a in run["agents"]:
        w, marks = (acc.get("agents") or {}).get(a["id"]) or {}, a.get("marks") or []
        own = a["own"] = [{**o, **{k: now[o["id"]].get(k) for k in ("title", "status", "found", "not_tried")}} if o.get("id") in now else o for o in a.get("own") or []]      # as the finding reads today
        ths = []
        for x in w.get("thoughts") or []:
            st = [i for i in x.get("steps") or [] if 0 <= i < len(marks)]
            at = (min(st) if x["kind"] == "question" else max(st)) if st else None
            ths.append({"kind": x["kind"], "text": x["text"], "steps": st, "src": "account", "t": (marks[at][0] if at is not None else None) or a["start"]})
        ths += [{k: o[k] for k in ("kind", "text", "steps", "src", "t")} for o in own if o["src"] == "recorded"]
        if not ths:                                                  # nobody wrote it up and it recorded no thoughts: its findings are what it learned, its notes what it had in mind
            ths = [{"kind": "learned" if o["src"] == "finding" else "note", "text": o["title"] if o["src"] == "finding" else o["text"], "steps": o["steps"], "src": "own", "t": o["t"]} for o in own]
        a.update({"idea": w.get("idea"), "ended": w.get("ended"), "thoughts": ths})
    return run
