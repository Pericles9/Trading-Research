"""Download the SEC's fails-to-deliver files for 2020-2024 (2025 is sealed and refused). The SEC requires a contact in the User-Agent: it is read from
the environment variable SEC_CONTACT, set by the person running this, and is never stored or printed. Reruns skip files already verified."""
import gzip, hashlib, http.client, json, os, re, sys, time, urllib.error, urllib.request, zipfile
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
    """One request, body read. Dropped connections and 'slow down' answers are retried after 5, 20 and 60 s; a refusal (403 and the like) is not."""
    for pause in (5, 20, 60, None):
        time.sleep(WAIT)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method=method, headers={"User-Agent": "research-script " + os.environ["SEC_CONTACT"].strip()}), timeout=60) as r:
                if not r.geturl().startswith("https://www.sec.gov/"): sys.exit("redirected away from sec.gov, stopped")
                return r.headers, r.read()
        except (OSError, http.client.HTTPException) as e:
            code = getattr(e, "code", None)
            if pause is None or (code is not None and code not in (429, 500, 502, 503, 504)): raise
            print(f"  connection problem ({code or type(e).__name__}), waiting {pause} s", flush=True); time.sleep(pause)
def main():
    if not os.environ.get("SEC_CONTACT") and sys.stdin.isatty(): os.environ["SEC_CONTACT"] = input("Type your contact email for the SEC, then press Enter: ").strip()   # this process only
    if "@" not in os.environ.get("SEC_CONTACT", ""): sys.exit("SEC_CONTACT is not set to an email address; nothing was requested")
    try: _, b = get(PAGE)
    except OSError as e: sys.exit(f"could not read the SEC list page ({getattr(e, 'code', None) or type(e).__name__}); nothing downloaded")
    L = links((gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b).decode("utf8", "replace"))
    want = [f"{y}{m:02d}{h}" for y in range(2020, 2025) for m in range(1, 13) for h in "ab"]; print("files listed:", len(L), "of", len(want), "missing:", [w for w in want if w not in L])
    if not L: sys.exit("no files found on the page")
    todo = {k: u for k, u in L.items() if not (OUT / f"cnsfails{k}.zip").exists()}
    pick = list(todo.values())[::12]; sizes = [int(get(u, "HEAD")[0].get("Content-Length") or 0) for u in pick]   # a sample; the cap is also enforced while downloading
    size = sum(sizes) / max(len(sizes), 1) * len(todo); print(f"to download: {len(todo)} files, about {size / 1e6:.0f} MB", flush=True)
    if size > CAP: sys.exit("over the 2 GB cap, stopped")
    OUT.mkdir(parents=True, exist_ok=True); got = 0; bad = []
    for k, u in todo.items():
        try:
            data = get(u)[1]; got += len(data); tmp = OUT / f"cnsfails{k}.part"; tmp.write_bytes(data)
            with zipfile.ZipFile(tmp) as z: ok = z.testzip() is None and len(z.namelist()) == 1
            if ok: tmp.replace(OUT / f"cnsfails{k}.zip")
            else: bad.append(k)
        except Exception as e: bad.append(f"{k}: {type(e).__name__} {getattr(e, 'code', '')}")
        if (len(bad) >= 5): sys.exit(f"five failures, stopped: {bad}")
        if len(list(OUT.glob("*.zip"))) % 20 == 0: print(f"  {len(list(OUT.glob('*.zip')))} files so far", flush=True)
        if got > CAP: sys.exit("over the 2 GB cap, stopped")
    have = sorted(OUT.glob("cnsfails*.zip")); (OUT / "manifest.json").write_text(json.dumps({p.name: dict(url=L.get(p.stem[8:]), bytes=p.stat().st_size, sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in have}, indent=1))
    print(f"done: {len(have)} verified files, {sum(p.stat().st_size for p in have) / 1e6:.0f} MB in {OUT}; failed: {bad}")
if __name__ == "__main__": main()
