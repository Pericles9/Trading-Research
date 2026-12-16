"""tools/session_worktree.py against a throwaway git repo: the worktree is clean, the shared pieces are junctions, removal never reaches through a
junction into the main checkout, unmerged / uncommitted work blocks removal, and the guard hook warns, blocks or stays quiet as documented."""
import importlib.util
import json
import os
import subprocess
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location("session_worktree", Path(__file__).resolve().parents[1] / "tools" / "session_worktree.py")
SW = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SW)


def sh(*a, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    r = tmp_path / "repo"
    (r / "Terminal/replay_terminal/cache").mkdir(parents=True)
    (r / "Terminal/replay_terminal/user").mkdir(parents=True)
    (r / "Terminal/replay_terminal/cache/.gitignore").write_text("*\n!.gitignore\n")
    (r / "Terminal/replay_terminal/user/.gitignore").write_text("*\n!.gitignore\n")
    (r / ".gitignore").write_text(".venv/\n.claude/worktrees/\n")
    (r / "README.md").write_text("x\n")
    sh("init", "-q", "-b", "master", cwd=r)
    sh("add", ".", cwd=r)
    sh("commit", "-q", "-m", "init", cwd=r)
    (r / ".venv").mkdir()
    (r / ".venv/python.exe").write_text("venv")
    (r / "Terminal/replay_terminal/cache/big.npz").write_text("expensive cache")
    (r / "Terminal/replay_terminal/user/layout.json").write_text("{}")
    monkeypatch.chdir(r)
    return r


def test_new_makes_a_clean_worktree_with_shared_pieces_linked(repo, capsys):
    SW.cmd_new("topic", None, None)
    wt = repo / ".claude/worktrees/topic"
    assert wt.is_dir() and SW.git("branch", "--show-current", cwd=wt) == "agent/topic"
    for rel in SW.LINKS:
        assert SW.is_link(wt / rel), rel
    assert (wt / ".venv/python.exe").read_text() == "venv"                         # one venv
    assert (wt / "Terminal/replay_terminal/user/layout.json").exists()             # one set of layouts / datasets / models
    assert SW.git("status", "--porcelain", cwd=wt) == ""                           # the linked placeholders do not show as modified
    assert f"EnterWorktree with path={wt}" in capsys.readouterr().out
    SW.cmd_new("topic", None, None)                                                # again: reports it, does not fail or duplicate
    assert "already exists" in capsys.readouterr().out


def test_a_base_without_the_terminal_directory_gets_only_the_links_that_fit(repo):
    sh("checkout", "-q", "-b", "old", cwd=repo)
    sh("rm", "-q", "-r", "Terminal", cwd=repo)
    sh("commit", "-q", "-m", "an old base with no Terminal/", cwd=repo)
    sh("checkout", "-q", "master", cwd=repo)
    SW.cmd_new("topic", "old", None)
    wt = repo / ".claude/worktrees/topic"
    assert SW.is_link(wt / ".venv") and not (wt / "Terminal").exists()                # no Terminal/ created only to hold junctions
    assert SW.git("status", "--porcelain", cwd=wt) == ""


def test_remove_unlinks_before_deleting_and_never_touches_the_main_checkouts_files(repo):
    SW.cmd_new("topic", None, None)
    wt = repo / ".claude/worktrees/topic"
    (wt / "Terminal/replay_terminal/cache/made_in_worktree.npz").write_text("shared by design")
    SW.cmd_remove("topic", False)
    assert not wt.exists() and SW.git("branch", "--list", "agent/topic", cwd=repo)       # directory gone, branch kept
    assert (repo / ".venv/python.exe").read_text() == "venv"
    assert (repo / "Terminal/replay_terminal/cache/big.npz").read_text() == "expensive cache"
    assert (repo / "Terminal/replay_terminal/cache/made_in_worktree.npz").exists()
    assert (repo / "Terminal/replay_terminal/user/layout.json").exists()


def test_remove_refuses_uncommitted_and_unmerged_work_unless_forced(repo):
    SW.cmd_new("topic", None, None)
    wt = repo / ".claude/worktrees/topic"
    (wt / "scratch.txt").write_text("x")
    with pytest.raises(SystemExit, match="uncommitted"):
        SW.cmd_remove("topic", False)
    (wt / "scratch.txt").unlink()
    sh("commit", "-q", "--allow-empty", "-m", "unmerged", cwd=wt)
    with pytest.raises(SystemExit, match="no other branch"):
        SW.cmd_remove("topic", False)
    assert wt.exists()
    SW.cmd_remove("topic", True)                                                    # forced: still unlinks first, the main checkout is intact
    assert not wt.exists() and (repo / "Terminal/replay_terminal/cache/big.npz").exists()
    assert SW.git("rev-list", "--count", "master..agent/topic", cwd=repo) == "1"        # the commit survives on the kept branch


def test_new_validates_the_topic_and_reuses_an_existing_branch(repo):
    with pytest.raises(SystemExit, match="lower-case"):
        SW.cmd_new("Bad Name", None, None)
    sh("branch", "agent/old", cwd=repo)
    SW.cmd_new("again", None, "agent/old")
    assert SW.git("branch", "--show-current", cwd=repo / ".claude/worktrees/again") == "agent/old"
    with pytest.raises(SystemExit):                                                  # a branch checked out in one worktree cannot be in a second
        SW.cmd_new("second", None, "agent/old")


def test_list_and_status_describe_where_the_session_is(repo, capsys):
    SW.cmd_new("topic", None, None); capsys.readouterr()
    SW.cmd_list(); out = capsys.readouterr().out
    assert "main" in out and "topic" in out and "agent/topic" in out
    SW.cmd_status(str(repo)); out = capsys.readouterr().out
    assert "SHARED checkout" in out and "EnterWorktree" in out and "topic" in out
    SW.cmd_status(str(repo / ".claude/worktrees/topic")); out = capsys.readouterr().out
    assert "Isolated" in out and "worktree 'topic'" in out


def guard(monkeypatch, capsys, payload, mode=None):
    if mode:
        monkeypatch.setenv("CLAUDE_SESSION_GUARD", mode)
    else:
        monkeypatch.delenv("CLAUDE_SESSION_GUARD", raising=False)
    SW.cmd_guard(payload)
    out = capsys.readouterr().out
    return json.loads(out)["hookSpecificOutput"] if out else None


def test_guard_warns_once_blocks_on_request_and_is_quiet_where_it_should_be(repo, monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(SW.tempfile, "gettempdir", lambda: str(tmp_path))
    main = str(repo)
    commit = {"cwd": main, "session_id": "s1", "tool_name": "Bash", "tool_input": {"command": "git commit -m x"}}
    h = guard(monkeypatch, capsys, commit)
    assert h and "additionalContext" in h and "permissionDecision" not in h             # a reminder, not a block
    assert guard(monkeypatch, capsys, {**commit, "tool_input": {"command": "git add a"}}) is None     # once per session per 15 minutes
    h = guard(monkeypatch, capsys, {**commit, "session_id": "s2"}, mode="block")
    assert h["permissionDecision"] == "deny"
    edit = {"cwd": main, "session_id": "s3", "tool_name": "Edit", "tool_input": {"file_path": str(repo / "README.md")}}
    assert guard(monkeypatch, capsys, edit, mode="block")["permissionDecision"] == "deny"
    SW.cmd_new("topic", None, None); capsys.readouterr()
    quiet = [
        {"cwd": main, "session_id": "q1", "tool_name": "Bash", "tool_input": {"command": "git status && git log -3 && git diff"}},        # reads
        {"cwd": main, "session_id": "q2", "tool_name": "Edit", "tool_input": {"file_path": str(repo / ".claude/worktrees/topic/README.md")}},   # a file inside a worktree
        {"cwd": main, "session_id": "q3", "tool_name": "Bash", "tool_input": {"command": "cd .claude/worktrees/topic && git commit -m x"}},       # works in a worktree
        {"cwd": str(repo / ".claude/worktrees/topic"), "session_id": "q4", "tool_name": "Bash", "tool_input": {"command": "git commit -m x"}},   # the session IS in a worktree
        {"cwd": main, "session_id": "q5", "tool_name": "Edit", "tool_input": {"file_path": str(tmp_path / "outside.md")}},                      # a file outside the repo
    ]
    for p in quiet:
        assert guard(monkeypatch, capsys, p, mode="block") is None, p
    assert guard(monkeypatch, capsys, {**commit, "session_id": "s9"}, mode="off") is None


def test_hooks_never_fail_a_session(repo, capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", __import__("io").StringIO("not json"))
    assert SW.main(["guard"]) == 0 and SW.main(["status"]) == 0
