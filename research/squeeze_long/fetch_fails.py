"""Download the SEC's fails-to-deliver files for 2020-2024 (2025 is sealed and refused). The SEC requires a contact in the User-Agent: it is read from
the environment variable SEC_CONTACT, set by the person running this, and is never stored or printed. Reruns skip files already verified."""
import json, os, re, sys, time, urllib.request, zipfile, gzip, hashlib
from pathlib import Path
PAGE = "https://www.sec.gov/data-research/sec-markets-data/fails-deliver-data"
OUT = Path(r"E:/Trading Research/data/raw/sec_fails"); CAP = 2 * 10**9; WAIT = 0.4   # 2 GB total, under 3 requests a second
def links(html):
    out = {}
    for h in re.findall(r'href="([^"]*cnsfails(?:202[0-4])\d{2}[ab][^"/]*\.zip)"', html):
        u = h if h.startswith("https://www.sec.gov/") else "https://www.sec.gov" + h if h.startswith("/") else None
        if u: out.setdefault(re.search(r"cnsfails(\d{6}[ab])", u)[1], u)
    return dict(sorted(out.items()))
def get(url, method="GET"):
    time.sleep(WAIT)
    r = urllib.request.urlopen(urllib.request.Request(url, method=method, headers={"User-Agent": "research-script " + os.environ["SEC_CONTACT"].strip()}), timeout=60)
    if not r.geturl().startswith("https://www.sec.gov/"): sys.exit("redirected away from sec.gov, stopped")
    return r
def main():
    if "@" not in os.environ.get("SEC_CONTACT", ""): sys.exit("SEC_CONTACT is not set to an email address; nothing was requested")
    try: r = get(PAGE); b = r.read()
    except urllib.error.HTTPError as e: sys.exit(f"SEC refused the list page: HTTP {e.code}; nothing downloaded")
    L = links((gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b).decode("utf8", "replace"))
    want = [f"{y}{m:02d}{h}" for y in range(2020, 2025) for m in range(1, 13) for h in "ab"]; print("files listed:", len(L), "of", len(want), "missing:", [w for w in want if w not in L])
    if not L: sys.exit("no files found on the page")
    todo = {k: u for k, u in L.items() if not (OUT / f"cnsfails{k}.zip").exists()}
    size = sum(int(get(u, "HEAD").headers.get("Content-Length") or 0) for u in todo.values()); print(f"to download: {len(todo)} files, {size / 1e6:.0f} MB")
    if size > CAP: sys.exit("over the 2 GB cap, stopped")
    OUT.mkdir(parents=True, exist_ok=True); got = 0; bad = []
    for k, u in todo.items():
        try:
            data = get(u).read(); got += len(data); tmp = OUT / f"cnsfails{k}.part"; tmp.write_bytes(data)
            with zipfile.ZipFile(tmp) as z: ok = z.testzip() is None and len(z.namelist()) == 1
            if ok: tmp.replace(OUT / f"cnsfails{k}.zip")
            else: bad.append(k)
        except Exception as e: bad.append(f"{k}: {type(e).__name__} {getattr(e, 'code', '')}")
        if got > CAP: sys.exit("over the 2 GB cap, stopped")
    have = sorted(OUT.glob("cnsfails*.zip")); (OUT / "manifest.json").write_text(json.dumps({p.name: dict(url=L.get(p.stem[8:]), bytes=p.stat().st_size, sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in have}, indent=1))
    print(f"done: {len(have)} verified files, {sum(p.stat().st_size for p in have) / 1e6:.0f} MB in {OUT}; failed: {bad}")
if __name__ == "__main__": main()
