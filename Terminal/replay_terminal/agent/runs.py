"""Agent runs: what every agent did, not only what it produced (/backtest#agents). What they thought and learned, which the page shows first, is in thinking.py.

A RUN is one Claude Code session on this repository that started other agents: the session itself (the coordinator), its workflow agents and its subagents. Claude Code keeps a transcript of each under
~/.claude/projects and may clean old ones up; `sync()` reads them and keeps a trimmed copy under `user/agent_runs/<id>/` (git-ignored, shared by every worktree), so the record outlives the transcript:

    run.json              the run: title, the request, times, one summary row per agent, the charts copied
    <agent id>.json       one agent: its brief, its report, and its steps in order (what it said, every command / file / tool call with the output, errors, usage-limit stops)
    files/<agent>__<name> the charts it drew, copied

Transcripts are only read. An imported run is never deleted here, and an agent whose transcript has gone keeps its last import. What is cut is said: `cut` on a step is the number of characters left out.
Backtests are matched, not declared: a saved batch run counts as an agent's when it was created while the agent was working and the agent's transcript names its hash (or, failing that, its strategy); when
several agents qualify, the one naming it most gets it. `reported` says whether the agent's final report names that hash: a backtest that was run and left out of the report shows as such.
The step kinds are keyword guesses from the command and its description, for filtering only."""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import shutil
import threading
from pathlib import Path

from .. import config as C
from . import thinking

DIR = C.USER_DIR / "agent_runs"
VERSION = 3                                                     # raise it when the import changes: every run whose transcripts are still there is read again
MAX_IN, MAX_OUT, MAX_TEXT, MAX_CHART = 20_000, 8_000, 40_000, 25_000_000
_RID = re.compile(r"^[0-9a-f]{8}$")
_AID = re.compile(r"^(main|a[0-9a-f]{8,24})$")
_FNAME = re.compile(r"^[A-Za-z0-9_.-]{1,200}$")
_HASH = re.compile(r"(?<![0-9a-f])[0-9a-f]{12}(?![0-9a-f])")
_CHART = re.compile(r"[A-Za-z0-9_.-]+\.(?:html|png)\b")
_REMIND = re.compile(r"<system-reminder.*?</system-reminder>", re.S)
_LIMIT = re.compile(r"^You've hit your .*limit", re.I)
_SECRET = [re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16}|db-[A-Za-z0-9]{20,}|xox[abp]-[\w-]{10,})"),
           re.compile(r"(?i)((?:api[_-]?key|access[_-]?token|auth[_-]?token|secret|password)[\"']?\s*[:=]\s*[\"']?)([A-Za-z0-9_\-]{16,})")]
KINDS = ("said", "looked", "wrote", "screened", "built", "backtest", "recorded", "tested", "waited", "limit", "user")
_KIND_RULES = (("recorded", r"record_finding|record_note|record_thought|\brecord(?:ing)? (?:the |a )?(?:finding|note|plan|verdict)"), ("tested", r"\bpytest\b|\bself-?test"),
               ("built", r"write_strategy|write_indicator|write_model|save_composite|\binstall\w* (?:the )?[\w ]*(?:indicator|strategy|model)"),
               ("backtest", r"start_batch|start_sweep|start_grid|walk_forward|run_event|\brobustness\b|\bbatch(?:es)?\b|\bconfirmation run|\bengine runs?\b|\bbacktests?\b|\bsweeps?\b"),
               ("waited", r"^\s*(?:wait|poll|sleep)\b|\bcheck \w* ?(?:progress|status)|\bwait for\b"),
               ("screened", r"\bscreen|build_dataset|fit_model|research/moonshot/\S+\.py|\bpython(?:\.exe)?\"? (?:-u )?(?:-|research/)"))
_HARNESS = re.compile(r"^\[Workflow harness[^\n]*\n\s*\n?")            # the line Claude Code puts before a workflow agent's task
_lock = threading.Lock()


class RunError(ValueError):
    """An agent run or agent that is not in the store, or a malformed id."""


# ---------------------------------------------------------------- where the transcripts are
def projects_dir() -> Path:
    return Path(os.environ.get("RT_CLAUDE_PROJECTS") or Path.home() / ".claude" / "projects")


def _main_checkout(repo: Path) -> Path:
    """The main checkout of a worktree at <main>/.claude/worktrees/<name>, or the path itself."""
    parts = repo.parts
    return Path(*parts[:parts.index(".claude")]) if ".claude" in parts else repo


def _slug(repo: Path) -> str:
    """Claude Code's folder name for a checkout."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(repo))


def sources(repo: Path | None = None, projects: Path | None = None) -> list[list[Path]]:
    """Every session on this repository (any worktree of it) that started agents, as its main transcripts: a session that moved between worktrees has one file per folder."""
    slug = _slug(_main_checkout(repo or C.REPO))
    root = projects or projects_dir()
    by: dict[str, list[Path]] = {}
    for d in sorted(root.iterdir()) if root.is_dir() else []:
        if d.name == slug or d.name.startswith(slug + "--claude-worktrees-"):
            for p in sorted(d.glob("*.jsonl")):
                by.setdefault(p.stem, []).append(p)
    return [ps for ps in by.values() if _agent_files(ps)]


# ---------------------------------------------------------------- reading one transcript
def hide(s: str) -> str:
    s = _SECRET[0].sub("[hidden]", s)
    return _SECRET[1].sub(lambda m: m.group(1) + "[hidden]", s)


def _cut(s: str, n: int) -> tuple[str, int]:
    """The first two thirds and the last third of a long text, and how many characters were left out."""
    s = hide(s)
    if len(s) <= n:
        return s, 0
    a, b = n * 2 // 3, n // 3
    return s[:a] + "\n\n[... cut ...]\n\n" + s[-b:], len(s) - a - b


def _ts(o: dict):
    try:
        return _dt.datetime.fromisoformat(str(o["timestamp"]).replace("Z", "+00:00")).timestamp()
    except (KeyError, ValueError):
        return None


def _plain(content) -> str:
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") if b.get("type") == "text" else f"[{b.get('type')}]" for b in content or [] if isinstance(b, dict))


def rel(path: str) -> str:
    """A path as it is in the repository, whichever checkout or worktree the agent worked in."""
    p = str(path).replace("\\", "/")
    m = re.search(r"/\.claude/worktrees/[^/]+/(.*)$", p)
    if m:
        return m.group(1)
    base = _main_checkout(C.REPO).as_posix()
    return p[len(base) + 1:] if p.lower().startswith(base.lower() + "/") else p


def kind_of(tool: str, title: str, body: str) -> str:
    if tool in ("Write", "Edit", "NotebookEdit"):
        return "wrote"
    if tool in ("Read", "Glob", "Grep", "ToolSearch", "WebSearch", "WebFetch"):
        return "looked"
    name = tool.split("__")[-1]
    for text in (f"{name} {title}", body):                       # the description is the better guess; the command only when it says nothing
        for k, rx in _KIND_RULES:
            if re.search(rx, text, re.I):
                return k
    return "looked"


def _step_input(tool: str, inp: dict) -> tuple[str, str]:
    """(title, body) of a tool call: what the agent said it was doing, and what it ran."""
    inp = inp if isinstance(inp, dict) else {"input": inp}
    if tool in ("Write", "Edit"):
        body = inp.get("content") if tool == "Write" else f"--- before\n{inp.get('old_string', '')}\n+++ after\n{inp.get('new_string', '')}"
        return rel(inp.get("file_path", "")), str(body or "")
    if tool in ("Bash", "PowerShell"):
        return str(inp.get("description") or str(inp.get("command", "")).split("\n")[0][:120]), str(inp.get("command", ""))
    if tool == "Read":
        return rel(inp.get("file_path", "")), ""
    return str(inp.get("description") or inp.get("title") or inp.get("pattern") or tool.split("__")[-1]), json.dumps(inp, indent=1, ensure_ascii=False)


def _lines(paths):
    """The records of a transcript (or of its parts), in time order, once each: a part can repeat what an earlier one holds."""
    recs, seen = [], set()
    for path in paths:
        t = 0.0
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    o = json.loads(line)
                except ValueError:                               # the last line of a transcript still being written
                    continue
                if o.get("type") not in ("assistant", "user", "custom-title") or (o.get("uuid") and o["uuid"] in seen):
                    continue
                seen.add(o.get("uuid"))
                t = _ts(o) or t
                recs.append((t, o))
    return [o for _, o in sorted(recs, key=lambda x: x[0])] if len(paths) > 1 else [o for _, o in recs]


def parse(paths, main: bool = False) -> dict:
    """One transcript as {brief, steps, start, end, final, model, structured, text}. `text` (everything, for matching) is not stored."""
    steps, by_id = [], {}
    brief = title = model = None
    start = end = structured = handback = None
    blob, cwds = [], set()
    for o in _lines([paths] if isinstance(paths, Path) else paths):
        typ = o.get("type")
        if typ == "custom-title":
            title = o.get("customTitle") or title
            continue
        if o.get("cwd"):
            cwds.add(o["cwd"])
        t = _ts(o)
        if t:
            start, end = min(start or t, t), max(end or t, t)
        msg = o.get("message") or {}
        content = msg.get("content")
        if typ == "assistant":
            model = model or (msg.get("model") if msg.get("model") != "<synthetic>" else None)
            for b in content if isinstance(content, list) else []:
                if b.get("type") == "text" and str(b.get("text", "")).strip():
                    txt, cut = _cut(b["text"].strip(), MAX_TEXT)
                    blob.append(b["text"])
                    steps.append({"k": "limit" if _LIMIT.match(txt) else "said", "t": t, "text": txt, "cut": cut})
                elif b.get("type") == "tool_use":
                    tool, inp = str(b.get("name")), b.get("input") or {}
                    ttl, body = _step_input(tool, inp)
                    blob.append(ttl + "\n" + (body or ""))
                    if tool == "StructuredOutput":
                        structured = inp
                    elif tool == "SubagentHandback" and isinstance(inp, dict) and str(inp.get("message") or "").strip():      # how a plain subagent hands in its report
                        handback = str(inp["message"]).strip()
                    small, cut = _cut(body, MAX_IN)
                    s = {"k": kind_of(tool, ttl, body), "t": t, "tool": tool, "title": hide(ttl)[:300], "in": small, "cut": cut}
                    steps.append(s)
                    by_id[b.get("id")] = s
            continue
        results = [b for b in content if isinstance(b, dict) and b.get("type") == "tool_result"] if isinstance(content, list) else []
        for b in results:
            s = by_id.get(b.get("tool_use_id"))
            txt = _REMIND.sub("", _plain(b.get("content"))).strip()
            blob.append(txt)
            if s is not None:
                s["out"], c = _cut(txt, MAX_OUT)
                s["cut"] += c
                s["err"] = bool(b.get("is_error"))
                if t and s["t"]:
                    s["secs"] = round(t - s["t"], 1)
        if results:
            continue
        txt = _REMIND.sub("", _plain(content)).strip()
        if not txt or txt.startswith(("<task-notification", "<command-", "<local-command", "[Subagent hand-back]")) or (o.get("origin") or {}).get("kind") in ("task-notification", "peer"):
            continue
        if brief is None or (not main and not steps):               # a workflow agent first gets the user's request (stamped with the session's start), then its own task
            brief, start = _HARNESS.sub("", txt), (start if main else t)
        elif main and not o.get("isMeta"):
            small, cut = _cut(txt, MAX_TEXT)
            steps.append({"k": "user", "t": t, "text": small, "cut": cut})
    final = hide(handback) if handback else next((s["text"] for s in reversed(steps) if s["k"] == "said"), "")
    return {"brief": hide(brief or ""), "steps": steps, "start": start, "end": end, "final": final, "title": title, "model": model, "structured": structured, "text": "\n".join(blob), "cwds": cwds}


# ---------------------------------------------------------------- one run
def _signature(files) -> list:
    return [VERSION, *sorted([p.parent.name + "/" + p.name, p.stat().st_size, int(p.stat().st_mtime)] for p in files)]


def _write(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def _read(p: Path, default=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def parent_of(aid: str, agents: dict[str, dict]) -> str:
    """The agent this one follows on from: in a workflow, the finished agent of an earlier phase with the same topic (verify:fade follows hunt:fade), else the coordinator that started it."""
    a = agents[aid]
    topic = a["label"].split(":", 1)[1] if ":" in a["label"] else None
    before = [b for k, b in agents.items() if k not in (aid, "main") and topic and b["workflow"] == a["workflow"] and b["phase"] != a["phase"] and b["label"].endswith(":" + topic)
              and b["state"] == "finished" and b["end"] <= a["start"] + 60]
    return max(before, key=lambda b: b["end"])["id"] if before else "main"


def match_backtests(agents: dict[str, dict], listing: list[dict]) -> dict[str, list[dict]]:
    """Which agent ran which saved batch run (the rule is in the module docstring)."""
    out = {a: [] for a in agents}
    hashes = {a: {} for a in agents}
    for a, d in agents.items():
        for h in _HASH.findall(d["text"]):
            hashes[a][h] = hashes[a].get(h, 0) + 1
    for r in listing:
        c, h, sid = r.get("created") or 0, r["hash"], r.get("strategy") or ""
        live = [a for a, d in agents.items() if d["start"] and d["start"] <= c <= d["end"]]
        score = {a: (hashes[a].get(h, 0), agents[a]["text"].count(sid) if sid else 0) for a in live}
        best = max(live, key=lambda a: score[a], default=None)
        if best is None or not any(score[best]):
            continue
        keep = ("hash", "strategy", "strategy_name", "tier", "events_desc", "n_events", "created", "n", "ci_clusters", "mean_net_bp", "mean_net_cents", "control_p_ge", "win_share", "label", "ci_lo", "ci_hi", "params", "total_pnl_usd")
        row = {k: r[k] for k in keep if r.get(k) is not None}
        rep = agents[best].get("report_text")
        row["reported"] = (h in rep) if rep else None            # None: this agent has no final report to check
        out[best].append(row)
    return out


def _charts(agents: dict[str, dict], cwds: list[Path], rd: Path) -> dict[str, list[dict]]:
    """Copy the charts drawn while the agents worked (by file time) and named in a transcript, to files/."""
    out = {a: [] for a in agents}
    names = {a: {} for a in agents}
    for a, d in agents.items():
        for n in _CHART.findall(d["text"]):
            names[a][n] = names[a].get(n, 0) + 1
    wanted, found = set().union(*names.values()), {}
    for cwd in cwds:
        for base in (cwd / "research", cwd / "results", C.USER_DIR / "agent" / "charts"):
            for top, dirs, files in os.walk(base):                # os.walk, not rglob: this runs on every import and results/ is large
                dirs[:] = [x for x in dirs if not x.startswith((".", "__"))]
                for n in files:
                    if n in wanted:
                        found.setdefault(os.path.realpath(os.path.join(top, n)), Path(top, n))
    for p in found.values():
        st = p.stat()
        live = [a for a, d in agents.items() if d["start"] and d["start"] <= st.st_mtime <= d["end"] + 5 and p.name in names[a]]
        if not live or st.st_size > MAX_CHART:
            continue
        a = max(live, key=lambda x: names[x][p.name])
        dst = rd / "files" / f"{a}__{p.name}"
        if not dst.is_file() or dst.stat().st_size != st.st_size:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, dst)
        if not any(c["file"] == dst.name for c in out[a]):
            out[a].append({"file": dst.name, "name": p.name, "path": rel(p), "size": st.st_size, "t": st.st_mtime})
    return out


def _agent_files(mains: list[Path]) -> list[Path]:
    return sorted(p for m in mains for p in (m.parent / m.stem / "subagents").rglob("agent-*.jsonl"))


def _workflows(mains: list[Path]) -> dict[str, dict]:
    """{agent id: {label, phase, result, workflow}} from the workflow journals of a session."""
    out = {}
    for j in [j for m in mains for j in (m.parent / m.stem / "subagents" / "workflows").glob("*/journal.jsonl")]:
        wf = _read(j.parents[3] / "workflows" / f"{j.parent.name}.json", {}) or {}
        for line in j.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                o = json.loads(line)
            except ValueError:
                continue
            if o.get("agentId"):
                a = out.setdefault(o["agentId"], {"workflow": wf.get("workflowName") or j.parent.name, "about": wf.get("summary")})
                a.update({k: o[k] for k in ("label", "phase", "result") if k in o})
    return out


def _import(mains: list[Path], listing: list[dict]) -> dict:
    rid = mains[0].stem[:8]
    rd = DIR / rid
    old = _read(rd / "run.json", {}) or {}
    wfs = _workflows(mains)
    agents: dict[str, dict] = {}
    for p in [None, *_agent_files(mains)]:
        aid = "main" if p is None else p.stem[len("agent-"):]
        if not _AID.match(aid):
            continue
        d = parse(mains if p is None else p, main=p is None)
        meta = {} if aid == "main" else (_read(p.with_name(p.stem + ".meta.json"), {}) or {})
        w = wfs.get(aid, {})
        res = w.get("result") if w.get("result") is not None else d["structured"]
        d.update({"id": aid, "label": "coordinator" if aid == "main" else (w.get("label") or meta.get("description") or aid), "phase": w.get("phase"), "workflow": w.get("workflow"), "about": w.get("about"),
                  "result": res if res is not None else (d["final"] if aid != "main" else None)})
        limited = bool(d["steps"]) and d["steps"][-1]["k"] == "limit"
        d["state"] = ("session" if aid == "main" else "finished" if (res is not None or (not w and not limited)) else "stopped by the usage limit" if limited else "no result")
        d["report_text"] = "" if d["state"] != "finished" else res if isinstance(res, str) else json.dumps(res) if res is not None else d["final"]
        agents[aid] = d
    cwds = set().union(*(d["cwds"] for d in agents.values()))
    roots = {(Path(*c.parts[:c.parts.index("worktrees") + 2]) if "worktrees" in c.parts else _main_checkout(c)) for c in map(Path, cwds)}
    bts, charts, own = match_backtests(agents, listing), _charts(agents, sorted(roots), rd), thinking.own_words(agents)
    rows = []
    for aid, d in agents.items():
        counts = {}
        for s in d["steps"]:
            counts[s["k"]] = counts.get(s["k"], 0) + 1
        files = list(dict.fromkeys(s["title"] for s in d["steps"] if s["k"] == "wrote"))
        row = {k: d[k] for k in ("id", "label", "phase", "workflow", "about", "state", "start", "end", "model")}
        res = d["result"] if isinstance(d["result"], dict) else {}
        row["parent"] = None if aid == "main" else parent_of(aid, agents)
        row["marks"] = [[s["t"], s["k"], int(bool(s.get("err"))), s.get("secs") or 0] for s in d["steps"]]      # for the lanes: one per step, in step order
        row.update({"n_steps": len(d["steps"]), "n_errors": sum(bool(s.get("err")) for s in d["steps"]), "counts": counts, "backtests": bts[aid], "charts": charts[aid], "files": files, "own": own[aid],
                    "candidates": [c for c in res.get("candidates") or [] if isinstance(c, dict)], "verdicts": [v for v in res.get("verdicts") or [] if isinstance(v, dict)],
                    "summary": str(res.get("summary") or res.get("overall") or (d["result"] if isinstance(d["result"], str) else ""))[:20_000]})
        rows.append(json.loads(hide(json.dumps(row, ensure_ascii=False))))
        _write(rd / f"{aid}.json", {"id": aid, "label": d["label"], "brief": d["brief"], "result": json.loads(hide(json.dumps(d["result"], ensure_ascii=False))), "steps": d["steps"]})
    rows += [{**r, "gone": True} for r in old.get("agents", []) if r["id"] not in agents]      # its transcript was cleaned up: the last import stays
    m = agents["main"]
    run = {"id": rid, "session": mains[0].stem, "title": m["title"] or m["brief"][:80] or rid, "request": m["brief"], "start": m["start"], "end": max([d["end"] for d in agents.values() if d["end"]], default=None),
           "agents": rows, "signature": _signature([*mains, *_agent_files(mains)]), "n_saved": len(listing)}
    _write(rd / "run.json", run)
    return run


def sync(repo: Path | None = None, projects: Path | None = None, listing: list[dict] | None = None) -> dict:
    """Read every session whose transcripts changed since its last import. {imported: [ids], failed: {id: why}}; one bad transcript does not stop the others."""
    out = {"imported": [], "failed": {}}
    with _lock:
        for mains in sources(repo, projects):
            rid = mains[0].stem[:8]
            old = _read(DIR / rid / "run.json", {}) or {}
            if old.get("signature") == _signature([*mains, *_agent_files(mains)]):
                continue
            if listing is None:
                from ..backtest import store
                listing = store.listing()
            try:
                _import(mains, listing)
                out["imported"].append(rid)
            except Exception as e:                               # noqa: BLE001  (reported on the page)
                out["failed"][rid] = f"{type(e).__name__}: {e}"
    return out


# ---------------------------------------------------------------- reading the store
def listing_rows() -> list[dict]:
    """Every imported run, newest first."""
    out = []
    for p in DIR.glob("*/run.json") if DIR.is_dir() else []:
        d = _read(p)
        if not d:
            continue
        ag, acc = thinking.attach(d)["agents"], d["account"] or {}
        out.append({"id": d["id"], "title": d["title"], "question": acc.get("question"), "answer": acc.get("answer"), "start": d["start"], "end": d["end"], "n_agents": sum(a["id"] != "main" for a in ag), "n_steps": sum(a["n_steps"] for a in ag),
                    "n_backtests": sum(len(a["backtests"]) for a in ag), "n_candidates": sum(len(a["candidates"]) for a in ag),
                    "agents": [{**{k: a.get(k) for k in ("id", "label", "phase", "state", "n_steps", "start")}, "n_thoughts": len(a["thoughts"])} for a in ag]})
    return sorted(out, key=lambda r: r["start"] or 0, reverse=True)


def get(rid: str) -> dict:
    d = _read(DIR / rid / "run.json") if _RID.match(rid or "") else None
    if not d:
        raise RunError(f"no agent run '{rid}'")
    d.pop("signature", None)
    return thinking.attach(d)


def get_agent(rid: str, aid: str) -> dict:
    run = get(rid)
    d = _read(DIR / rid / f"{aid}.json") if _AID.match(aid or "") else None
    row = next((a for a in run["agents"] if a["id"] == aid), None)
    if not d or not row:
        raise RunError(f"no agent '{aid}' in run '{rid}'")
    return {**row, **d, "run": {"id": rid, "title": run["title"], "written": (run["account"] or {}).get("written")}}


def chart_path(rid: str, name: str) -> Path:
    p = DIR / rid / "files" / name if _RID.match(rid or "") and _FNAME.match(name or "") else None
    if p is None or p.suffix not in (".html", ".png") or not p.is_file():
        raise RunError(f"no chart '{name}' in run '{rid}'")
    return p
