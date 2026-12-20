"""The evidence viewer opens repository files read-only and nothing else: no path escape, no dot-folders, no archive data."""
import os

import pytest

from Terminal.replay_terminal.backtest import fileview as FV


@pytest.fixture()
def repo(tmp_path):
    (tmp_path / "results" / "p").mkdir(parents=True)
    (tmp_path / "results" / "p" / "REPORT.md").write_text("# Title\n\ntext é", encoding="utf-8")
    (tmp_path / "results" / "p" / "chart.html").write_text("<html></html>")
    (tmp_path / "results" / "p" / "a.bin").write_bytes(b"\x00\x01")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "d.md").write_text("doc")
    (tmp_path / "CLAUDE.md").write_text("rules")
    (tmp_path / ".secrets").mkdir()
    (tmp_path / ".secrets" / "key.txt").write_text("secret")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "x.parquet").write_text("x")
    (tmp_path / "results" / ".hidden").mkdir()
    (tmp_path / "Terminal" / "replay_terminal" / "cache").mkdir(parents=True)
    (tmp_path / "Terminal" / "replay_terminal" / "cache" / "c.json").write_text("{}")
    (tmp_path / "Terminal" / "replay_terminal" / "findings").mkdir()
    (tmp_path / "Terminal" / "replay_terminal" / "findings" / "f.json").write_text("{}")
    return tmp_path


def test_reads_text_dir_and_root_file(repo):
    r = FV.read("results/p/REPORT.md", repo)
    assert r["type"] == "text" and "é" in r["text"] and not r["truncated"] and r["path"] == "results/p/REPORT.md"
    d = FV.read("results/p/", repo)
    assert d["type"] == "dir" and {e["name"] for e in d["entries"]} == {"chart.html", "a.bin", "REPORT.md"}
    assert FV.read("CLAUDE.md", repo)["text"] == "rules"
    assert FV.read("results\\p\\REPORT.md", repo)["type"] == "text"             # backslashes from a Windows path
    assert FV.read("results/p/chart.html", repo)["type"] == "html"
    assert FV.read("results/p/a.bin", repo)["type"] == "other"
    assert FV.read("Terminal/replay_terminal/findings/f.json", repo)["type"] == "text"


@pytest.mark.parametrize("p", ["../outside.txt", "results/../../outside.txt", "results/p/../../../x", ".secrets/key.txt", "data/x.parquet", "/etc/passwd", "C:/Windows/win.ini",
                               "results/.hidden", "Terminal/replay_terminal/cache/c.json", "http://example.com/x", "run:abc123", "", "   ", "bin/x"])
def test_refuses_escapes_and_private_folders(repo, p):
    with pytest.raises(FV.FileViewError) as e:
        FV.read(p, repo)
    assert e.value.status in (400, 403, 404)


def test_missing_is_404_and_symlink_cannot_escape(repo, tmp_path_factory):
    with pytest.raises(FV.FileViewError) as e:
        FV.read("results/p/none.md", repo)
    assert e.value.status == 404
    outside = tmp_path_factory.mktemp("outside")
    (outside / "o.txt").write_text("o")
    try:
        os.symlink(outside, repo / "results" / "link", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not permitted here")
    with pytest.raises(FV.FileViewError):
        FV.read("results/link/o.txt", repo)


def test_raw_only_charts_images_pdf(repo):
    p, ctype = FV.raw_path("results/p/chart.html", repo)
    assert ctype == "text/html" and p.name == "chart.html"
    with pytest.raises(FV.FileViewError):
        FV.raw_path("results/p/REPORT.md", repo)
    (repo / "results" / "p" / "plotly.min.js").write_text("x")
    assert FV.raw_path("results/p/plotly.min.js", repo)[1] == "text/javascript"
    assert FV.read("results/p/chart.html", repo)["raw"] == "/api/file/raw/results/p/chart.html"


def test_parquet_head(repo):
    import pyarrow as pa
    import pyarrow.parquet as pq
    pq.write_table(pa.table({"a": list(range(500)), "b": [str(i) for i in range(500)]}), repo / "results" / "p" / "t.parquet")
    r = FV.read("results/p/t.parquet", repo)
    assert r["type"] == "table" and r["columns"] == ["a", "b"] and r["n_rows"] == 500 and r["shown"] == FV.MAX_ROWS and r["rows"][1] == [1, "1"]


def test_real_repo_evidence_paths_all_open():
    """Every evidence path stored in the findings library resolves in this repository (the links on the page would otherwise be dead)."""
    from Terminal.replay_terminal.backtest import findings as F
    bad = []
    for d in F.all_findings():
        for ev in d.get("evidence", []):
            tok = ev.strip()                                                 # the whole string is the path (some have spaces)
            if not tok or tok.startswith("run:"):
                continue
            try:
                FV.resolve(tok)
            except FV.FileViewError as e:
                bad.append((d["id"], tok, str(e)))
    assert not bad, bad[:10]
