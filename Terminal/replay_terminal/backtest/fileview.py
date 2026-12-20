"""Read-only file viewer for the findings tab: an evidence path in a finding opens here, inside the Terminal, instead of being a string to copy.

    GET /api/file?path=results/phase_9/REPORT.md       -> {"type": "text" | "table" | "dir" | "html" | "image" | "other", ...}
    GET /api/file/raw/results/phase_9/charts/x.html  -> the file itself (path-style, so a chart's relative plotly.min.js loads from beside it) (HTML is served sandboxed: scripts run, but with no access to this server's pages or APIs)

Only the repository's own work folders are readable (results, docs, research, config, prompts, tools, src, tests, Terminal minus its cache and user folders, and CLAUDE.md). Nothing under a dot-folder
(.git, .venv, .secrets, .claude), nothing under data/ (the quarantined archive), and nothing outside the repository: the path is resolved first and must stay inside. Nothing is ever written."""
from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from .. import config as C

ROOTS = ("results", "docs", "research", "config", "prompts", "tools", "src", "tests", "Terminal")
ROOT_FILES = ("CLAUDE.md",)
DENY_PARTS = {"cache", "user", "vendor", "node_modules"}
TEXT_EXT = {".md", ".txt", ".json", ".jsonl", ".csv", ".tsv", ".py", ".yml", ".yaml", ".toml", ".log", ".ini", ".cfg", ".js", ".css", ".sql", ".bat", ".sh", ".gitignore", ".html_src"}
RAW_EXT = {".html": "text/html", ".htm": "text/html", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".svg": "image/svg+xml", ".pdf": "application/pdf", ".js": "text/javascript", ".css": "text/css"}
MAX_TEXT = 600_000
MAX_ROWS = 200
MAX_ENTRIES = 500


class FileViewError(ValueError):
    """A path the viewer will not open; `status` is the HTTP code."""

    def __init__(self, msg: str, status: int = 400):
        super().__init__(msg)
        self.status = status


def _denied(parts) -> bool:
    """Dot-folders anywhere, __pycache__ anywhere, and the Terminal's own cache / user / vendor folders."""
    return any(x.startswith(".") and x != ".gitignore" for x in parts) or "__pycache__" in parts or (parts[0] == "Terminal" and any(x in DENY_PARTS for x in parts[1:]))


def resolve(path: str, root: Path | None = None) -> Path:
    """The real path for a repository-relative `path`, or FileViewError. Resolves symlinks and `..` BEFORE checking, so neither can escape."""
    root = (root or C.REPO).resolve()
    rel = str(path or "").replace("\\", "/").strip().strip("/")
    if not rel or "\0" in rel:
        raise FileViewError("give a repository path, for example results/phase_9/REPORT.md")
    if rel.startswith(("http:", "https:", "run:")) or (len(rel) > 1 and rel[1] == ":"):
        raise FileViewError("that is not a repository path")
    parts = Path(rel).parts
    if not (parts[0] in ROOTS or (len(parts) == 1 and parts[0] in ROOT_FILES)):
        raise FileViewError(f"{parts[0]!r} is not one of the folders this viewer opens ({', '.join(ROOTS)})", 403)
    if _denied(parts):
        raise FileViewError("that folder is not opened by the viewer", 403)
    p = (root / rel).resolve()
    try:
        inner = p.relative_to(root)
    except ValueError:
        raise FileViewError("the path leaves the repository", 403) from None
    if inner.parts and (inner.parts[0] not in ROOTS and inner.parts[0] not in ROOT_FILES):       # a symlink inside an allowed folder that points to another top-level folder
        raise FileViewError("the path leaves the folders the viewer opens", 403)
    if _denied(inner.parts):
        raise FileViewError("that folder is not opened by the viewer", 403)
    if not p.exists():
        raise FileViewError(f"no such file or folder: {rel}", 404)
    return p


def _table(p: Path) -> dict:
    import pyarrow.parquet as pq
    pf = pq.ParquetFile(p)
    cols = [str(c) for c in pf.schema_arrow.names]
    rows: list[list] = []
    for b in pf.iter_batches(batch_size=MAX_ROWS):
        d = b.to_pydict()
        rows = [[_cell(d[c][i]) for c in cols] for i in range(b.num_rows)]
        break
    return {"type": "table", "columns": cols, "types": [str(t) for t in pf.schema_arrow.types], "rows": rows, "n_rows": pf.metadata.num_rows, "shown": len(rows)}


def _cell(v):
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    return str(v)[:300]


def read(path: str, root: Path | None = None) -> dict:
    """What the viewer shows for `path`: a folder listing, a text file, the first rows of a parquet table, or a note that it is a chart or image to open raw."""
    root = (root or C.REPO).resolve()
    p = resolve(path, root)
    rel = p.relative_to(root).as_posix()
    if p.is_dir():
        ents = []
        for q in sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
            if q.name.startswith(".") and q.name != ".gitignore" or q.name in DENY_PARTS:
                continue
            ents.append({"name": q.name, "dir": q.is_dir(), "size": None if q.is_dir() else q.stat().st_size})
        return {"type": "dir", "path": rel, "entries": ents[:MAX_ENTRIES], "n_entries": len(ents), "parent": (Path(rel).parent.as_posix() if Path(rel).parent.as_posix() != "." else "")}
    ext, size = p.suffix.lower(), p.stat().st_size
    base = {"path": rel, "ext": ext, "size": size}
    if ext == ".parquet":
        try:
            return {**base, **_table(p)}
        except Exception as e:                                                       # an unreadable parquet is reported, not hidden
            return {**base, "type": "other", "note": f"could not read this parquet file: {e}"}
    if ext in RAW_EXT:
        out = {**base, "type": "html" if ext in (".html", ".htm") else ("pdf" if ext == ".pdf" else "image"), "raw": "/api/file/raw/" + quote(rel)}               # path-style, so a chart's relative plotly.min.js resolves next to it
        if out["type"] == "html":                                                    # an older chart that loads plotly.js from the internet stays blank offline (D14): say so
            with open(p, "rb") as f:
                out["needs_network"] = b"cdn.plot.ly" in f.read(20_000)
        return out
    if ext in TEXT_EXT or p.name == ".gitignore":
        with open(p, "rb") as f:
            data = f.read(MAX_TEXT + 1)
        return {**base, "type": "text", "text": data[:MAX_TEXT].decode("utf-8", errors="replace"), "truncated": len(data) > MAX_TEXT}
    return {**base, "type": "other", "note": "this file type is not shown in the Terminal"}


def raw_path(path: str, root: Path | None = None) -> tuple[Path, str]:
    """(file, content type) for the raw route: only charts, images and PDFs."""
    p = resolve(path, root)
    if not p.is_file() or p.suffix.lower() not in RAW_EXT:
        raise FileViewError("only charts, images, PDFs and a chart's own script are served raw", 400)
    return p, RAW_EXT[p.suffix.lower()]
