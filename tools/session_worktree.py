#!/usr/bin/env python
"""One git worktree per Claude Code session, so sessions stop sharing a branch, an index and each other's uncommitted files.

WHY THIS EXISTS. Several sessions work in E:\\Trading Research at once. In one afternoon a peer session switched the shared checkout's branch
under another, committed that session's files inside its own commit, and held a large staged set in the one shared index (a plain `git commit`
by anyone would have swept it in). CLAUDE.md's explicit-path commit rule limits the damage; it cannot stop another session from moving the
branch or committing your edits. A worktree per session removes the shared state itself.

    python tools/session_worktree.py new <topic> [--base REF] [--branch NAME]    create .claude/worktrees/<topic> and link the untracked pieces
    python tools/session_worktree.py list                                        every worktree: branch, uncommitted / staged counts, last commit
    python tools/session_worktree.py remove <topic> [--force]                    unlink, then remove; refuses uncommitted or unmerged work
    python tools/session_worktree.py status                                      SessionStart hook: where this session is, what to do (stdout = context)
    python tools/session_worktree.py guard                                       PreToolUse hook: reminder (or block) for edits / git writes in the shared checkout

What a worktree does NOT get by itself, and what `new` does about it:
  .venv, Terminal/replay_terminal/cache, Terminal/replay_terminal/user are git-ignored, so a fresh worktree has none of them. They are directory
  JUNCTIONS to the main checkout's (one venv; one cache; the layouts / datasets / models / backtests every session already shared). The data root
  needs nothing: src/data/paths.py defaults to the absolute E:\\Trading Research\\data.
  REMOVING A WORKTREE THAT CONTAINS JUNCTIONS WITH A RECURSIVE DELETE CAN FOLLOW THEM INTO THE TARGET. `remove` unlinks them first (os.rmdir removes
  the link only); never `rm -rf` or `Remove-Item -Recurse` a worktree directory by hand -- run `remove`.
Known costs: numba caches by source path, so the first run of each numba module in a new worktree recompiles (about 3 minutes for the MBO tests);
  `.mcp.json` pins PYTHONPATH to the main checkout, so the replay-terminal MCP tools run the MAIN checkout's code, not the worktree's.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

LINKS = (".venv", "Terminal/replay_terminal/cache", "Terminal/replay_terminal/user")      # git-ignored, shared with the main checkout by junction
PLACEHOLDERS = ("Terminal/replay_terminal/cache/.gitignore", "Terminal/replay_terminal/user/.gitignore")   # tracked files that live inside those directories
WT_DIR = ".claude/worktrees"
SLUG = re.compile(r"^[a-z0-9][a-z0-9._-]{0,40}$")
GIT_WRITE = re.compile(r"\bgit\s+(?:-C\s+\S+\s+)?(add|commit|checkout|switch|reset|restore|stash|merge|rebase|cherry-pick|revert|pull|push|tag|branch\s+-[dDmM]|worktree\s+(?:remove|prune)|update-index|rm|mv|clean)\b")
FILE_ATTRIBUTE_REPARSE_POINT = 0x400


# ---------------------------------------------------------------- git helpers
def git(*args: str, cwd: str | Path | None = None, check: bool = True) -> str:
    r = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode:
        raise SystemExit(f"git {' '.join(args)}: {r.stderr.strip() or r.stdout.strip()}")
    return r.stdout.strip()


def _abs(p: str, cwd: str | Path) -> Path:
    q = Path(p)
    return (q if q.is_absolute() else Path(cwd) / q).resolve()


def main_root(cwd: str | Path = ".") -> Path:
    """The main checkout (the directory holding the real .git), from anywhere inside it or any of its worktrees."""
    return _abs(git("rev-parse", "--git-common-dir", cwd=cwd), cwd).parent


def top_of(cwd: str | Path) -> Path | None:
    try:
        out = git("rev-parse", "--show-toplevel", cwd=cwd, check=False)
        return Path(out).resolve() if out else None
    except OSError:
        return None


def in_main_checkout(cwd: str | Path) -> bool:
    top = top_of(cwd)
    return top is not None and top == main_root(cwd)


def worktrees(cwd: str | Path = ".") -> list[dict]:
    out, cur = [], {}
    for line in git("worktree", "list", "--porcelain", cwd=cwd).splitlines() + [""]:
        if not line:
            if cur:
                out.append(cur)
            cur = {}
            continue
        k, _, v = line.partition(" ")
        cur[k] = v
    for w in out:
        w["path"] = str(Path(w["worktree"]).resolve())
        w["branch_name"] = w.get("branch", "").removeprefix("refs/heads/") or "(detached)"
    return out


def counts(path: str | Path) -> tuple[int, int]:
    """(uncommitted incl. untracked, staged) for a checkout."""
    lines = [l for l in git("status", "--porcelain", cwd=path).splitlines() if l]
    return len(lines), sum(1 for l in lines if l[0] not in " ?")


# ---------------------------------------------------------------- junctions
def is_link(p: str | Path) -> bool:
    try:
        st = os.lstat(p)
    except OSError:
        return False
    return bool(getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT) or os.path.islink(p)


def make_link(src: Path, dst: Path) -> None:
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(src), str(dst))
    else:
        os.symlink(src, dst, target_is_directory=True)


def unlink(p: Path) -> None:
    """Remove a junction / symlink itself. os.rmdir on a junction removes the link, never the target's contents."""
    if os.name == "nt":
        os.rmdir(p)
    else:
        os.unlink(p)


def link_shared(main: Path, wt: Path) -> list[str]:
    made = []
    for rel in LINKS:
        src, dst = main / rel, wt / rel
        if not src.exists() or is_link(dst) or not dst.parent.exists():       # a base branch without Terminal/ (master) gets no Terminal/ made just to hold a junction
            continue
        if dst.exists():                                   # the tracked placeholder directory a checkout creates: only its .gitignore, supplied again by the link
            for f in dst.rglob("*"):
                if f.is_file() and not f.name == ".gitignore":
                    raise SystemExit(f"refusing to replace {dst}: it holds {f.name}")
            for f in sorted(dst.rglob("*"), reverse=True):
                f.rmdir() if f.is_dir() else f.unlink()
            dst.rmdir()
        make_link(src, dst)
        made.append(rel)
    tracked = set(git("ls-files", *PLACEHOLDERS, cwd=wt).splitlines())
    if tracked:                                            # the link supplies the same file with the main checkout's line endings: keep git status clean
        git("update-index", "--skip-worktree", *sorted(tracked), cwd=wt)
    return made


def unlink_shared(wt: Path) -> None:
    for rel in LINKS:
        p = wt / rel
        if is_link(p):
            unlink(p)


# ---------------------------------------------------------------- commands
def cmd_new(slug: str, base: str | None, branch: str | None) -> None:
    if not SLUG.match(slug):
        raise SystemExit(f"topic {slug!r}: lower-case letters, digits, . _ - ; at most 41 characters; start with a letter or digit")
    main = main_root()
    wt = main / WT_DIR / slug
    if any(w["path"] == str(wt.resolve()) for w in worktrees(main)):
        print(f"worktree already exists: {wt}\nnext: EnterWorktree with path={wt}")
        return
    if wt.exists():
        raise SystemExit(f"{wt} exists but is not a registered worktree; remove it by hand after checking what is in it")
    branch = branch or f"agent/{slug}"
    exists = bool(git("branch", "--list", branch, cwd=main))
    if exists:
        base_used = f"existing branch {branch}"
        git("worktree", "add", str(wt), branch, cwd=main)
    else:
        base = base or ("master" if git("rev-parse", "--verify", "-q", "master", cwd=main, check=False) else "HEAD")
        git("worktree", "add", "-b", branch, str(wt), base, cwd=main)
        base_used = f"{base} ({git('rev-parse', '--short', base, cwd=main)})"
    made = link_shared(main, wt)
    dirty, staged = counts(main)
    print(f"worktree: {wt}\nbranch:   {branch}\nbase:     {base_used}\nlinked:   {', '.join(made) or 'nothing new'}")
    if dirty:
        print(f"note:     the main checkout has {dirty} uncommitted path(s) ({staged} staged); a worktree starts from commits only, so none of them are here")
    print(f"next:     EnterWorktree with path={wt}")


def cmd_list() -> None:
    main = main_root()
    rows = []
    for w in worktrees(main):
        dirty, staged = counts(w["path"])
        age = int(time.time()) - int(git("log", "-1", "--format=%ct", cwd=w["path"]) or 0)
        subj = git("log", "-1", "--format=%s", cwd=w["path"])[:60]
        kind = "main" if Path(w["path"]) == main else Path(w["path"]).name
        rows.append((kind, w["branch_name"], f"{dirty} dirty / {staged} staged", f"{age // 3600}h ago", subj))
    widths = [max(len(r[i]) for r in rows) for i in range(4)]
    for r in rows:
        print("  ".join(r[i].ljust(widths[i]) for i in range(4)) + "  " + r[4])


def cmd_remove(slug: str, force: bool) -> None:
    main = main_root()
    wt = (main / WT_DIR / slug).resolve()
    w = next((x for x in worktrees(main) if x["path"] == str(wt)), None)
    if w is None:
        raise SystemExit(f"{slug}: not a registered worktree under {WT_DIR}")
    dirty, staged = counts(wt)
    if dirty and not force:
        raise SystemExit(f"{slug}: {dirty} uncommitted path(s) ({staged} staged). Commit or stash them, or pass --force to discard.")
    br = w["branch_name"]
    others = [r for r in git("for-each-ref", "--format=%(refname)", "refs/heads", "refs/remotes", cwd=main).splitlines() if r != f"refs/heads/{br}"]
    unique = int(git("rev-list", "--count", br, "--not", *others, cwd=main)) if others and br != "(detached)" else 0
    if unique and not force:
        raise SystemExit(f"{slug}: branch {br} has {unique} commit(s) that are on no other branch. Merge or push it first, or pass --force.")
    unlink_shared(wt)                                      # BEFORE git touches the directory: a recursive delete must not follow a junction
    git("worktree", "remove", *(["--force"] if force else []), str(wt), cwd=main)
    print(f"removed worktree {slug}; branch {br} kept ({unique} commit(s) only on it)")


def _short(p: Path, main: Path) -> str:
    return "main checkout" if p == main else f"worktree '{p.name}'"


def cmd_status(cwd: str) -> None:
    top = top_of(cwd)
    if top is None:
        return
    main = main_root(cwd)
    me = [w for w in worktrees(main) if w["path"] == str(top)]
    branch = me[0]["branch_name"] if me else "?"
    others = [w for w in worktrees(main) if w["path"] != str(top)]
    lines = [f"[session isolation] this session: {_short(top, main)}, branch {branch}."]
    if top == main:
        dirty, staged = counts(main)
        lines.append(f"This is the SHARED checkout: {dirty} uncommitted path(s), {staged} staged, and every session started here sees and can change them. "
                     f"Other worktrees: {len(others)}." + (" " + "; ".join(f"{Path(w['path']).name} [{w['branch_name']}]" for w in others) if others else ""))
        lines.append("CLAUDE.md rule: a session that will edit files or commit does NOT work here. First run "
                     "`.venv/Scripts/python.exe tools/session_worktree.py new <topic> [--base <ref>]` (topic = a short slug of the task), "
                     "then call EnterWorktree with path=<the printed path>. Read-only work (questions, reading results) may stay here. "
                     "Never switch branches in this checkout.")
    else:
        dirty, staged = counts(main)
        lines.append(f"Isolated: commits and the index here are yours alone. The main checkout has {dirty} uncommitted path(s) ({staged} staged) that belong to other sessions; leave them. "
                     "`.venv`, Terminal cache/ and user/ are shared junctions with the main checkout. To finish: commit with explicit paths, push/merge per CLAUDE.md, then "
                     "`tools/session_worktree.py remove <topic>` (never delete the directory by hand).")
    print("\n".join(lines))


def cmd_guard(payload: dict) -> None:
    mode = os.environ.get("CLAUDE_SESSION_GUARD", "warn").lower()
    cwd = payload.get("cwd") or os.getcwd()
    if mode == "off" or not in_main_checkout(cwd):
        return
    main = main_root(cwd)
    tool, inp = payload.get("tool_name", ""), payload.get("tool_input") or {}
    why = None
    if tool in ("Edit", "Write", "NotebookEdit", "MultiEdit"):
        fp = inp.get("file_path") or inp.get("notebook_path")
        if fp:
            p = _abs(fp, cwd)
            wt_root = (main / WT_DIR).resolve()
            if main in p.parents and wt_root not in p.parents:
                why = f"editing {p.relative_to(main)}"
    elif tool == "Bash":
        cmd = inp.get("command", "")
        if WT_DIR in cmd.replace("\\", "/"):
            return                                          # the command works inside a worktree
        m = GIT_WRITE.search(cmd)
        if m:
            why = f"`git {m.group(1)}`"
    if not why:
        return
    state = Path(tempfile.gettempdir()) / "claude_session_guard"
    state.mkdir(exist_ok=True)
    mark = state / re.sub(r"\W", "_", payload.get("session_id", "nosession"))
    if mode != "block" and mark.exists() and time.time() - mark.stat().st_mtime < 900:
        return                                              # one reminder per 15 minutes per session
    mark.touch()
    msg = (f"Session isolation: {why} in the SHARED main checkout. Other sessions share this working tree, branch and index; their staged files and branch moves "
           f"collide with yours. Per CLAUDE.md run `tools/session_worktree.py new <topic>` and EnterWorktree first"
           f"{' (blocked: CLAUDE_SESSION_GUARD=block)' if mode == 'block' else ' (a reminder, not a block; CLAUDE_SESSION_GUARD=block makes it one)'}.")
    ev = "PreToolUse"
    out = ({"hookSpecificOutput": {"hookEventName": ev, "permissionDecision": "deny", "permissionDecisionReason": msg}} if mode == "block"
           else {"hookSpecificOutput": {"hookEventName": ev, "additionalContext": msg}})
    print(json.dumps(out))


def main(argv: list[str]) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new"); n.add_argument("topic"); n.add_argument("--base"); n.add_argument("--branch")
    sub.add_parser("list")
    r = sub.add_parser("remove"); r.add_argument("topic"); r.add_argument("--force", action="store_true")
    sub.add_parser("status"); sub.add_parser("guard")
    a = ap.parse_args(argv)
    if a.cmd in ("status", "guard"):                        # hooks: never fail a session over a bookkeeping problem
        try:
            raw = sys.stdin.read() if not sys.stdin.isatty() else ""
            payload = json.loads(raw) if raw.strip() else {}
            cmd_status(payload.get("cwd") or os.getcwd()) if a.cmd == "status" else cmd_guard(payload)
        except Exception as e:                              # noqa: BLE001
            print(f"[session isolation] hook skipped: {e}", file=sys.stderr)
        return 0
    {"new": lambda: cmd_new(a.topic, a.base, a.branch), "list": cmd_list, "remove": lambda: cmd_remove(a.topic, a.force)}[a.cmd]()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
