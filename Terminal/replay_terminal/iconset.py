"""The icon folder (static/icons/*.svg) as one JSON bundle for the front end.

Every `name.svg` in the folder is an icon called `name`. The page asks for the bundle once at start (`/api/icons`), so a file dropped in the folder shows up
on the next reload, with no restart and no code change; an icon whose file is missing or unusable is simply absent from the bundle and the page shows the
text instead (static/app/icons.js). Only the drawing is taken from a file (its viewBox and what is inside the <svg> element); anything that could run code is refused.
"""
from __future__ import annotations

import re
from pathlib import Path

_SVG = re.compile(r"<svg\b([^>]*)>(.*)</svg\s*>", re.S | re.I)
_VIEWBOX = re.compile(r'viewBox\s*=\s*["\']([^"\']+)["\']', re.I)
_UNSAFE = re.compile(r"<\s*(script|foreignObject|iframe|object|embed)\b|\son[a-z]+\s*=|javascript:|<!ENTITY", re.I)
_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
MAX_BYTES = 20_000


def parse(text: str) -> dict | None:
    """{'vb': viewBox, 'body': inner markup} for one icon file, or None when it is not a usable single-<svg> drawing."""
    if len(text) > MAX_BYTES or _UNSAFE.search(text):
        return None
    m = _SVG.search(text)
    if not m:
        return None
    v = _VIEWBOX.search(m.group(1))
    vb = v.group(1).strip() if v else "0 0 24 24"
    if len(vb.split()) != 4:
        return None
    body = re.sub(r"<!--.*?-->", "", m.group(2), flags=re.S).strip()
    return {"vb": vb, "body": body} if body else None


def bundle(folder: Path) -> dict:
    """{name: {'vb', 'body'}} for every usable icon in `folder`; unreadable or unsafe files are left out (their text shows instead)."""
    out: dict = {}
    if not folder.is_dir():
        return out
    for p in sorted(folder.glob("*.svg")):
        if not _NAME.match(p.stem):
            continue
        try:
            icon = parse(p.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            continue
        if icon:
            out[p.stem] = icon
    return out
