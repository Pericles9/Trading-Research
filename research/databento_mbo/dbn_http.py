"""Minimal Databento Historical REST client (stdlib only; the environment is offline and has no `databento` package).

Key is read from DATABENTO_API_KEY_FILE (default ~/.databento/api_key.txt); it is never printed or logged.
Metadata calls only (get_cost / get_record_count / get_billable_size). Purchases live in buy.py, not here.
"""
import base64
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

BASE = "https://hist.databento.com/v0"
ET = ZoneInfo("America/New_York")


def _key() -> str:
    p = os.environ.get("DATABENTO_API_KEY_FILE", os.path.join(os.path.expanduser("~"), ".databento", "api_key.txt"))
    k = open(p, encoding="utf-8").read().strip()
    if not k:
        raise RuntimeError(f"empty key file: {p}")
    return k


def window_utc(date: str, start_hh=4, end_hh=20) -> tuple[str, str]:
    """ET calendar date -> (start, end) as UTC ISO strings for a 04:00-20:00 ET window."""
    d = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=ET)
    f = lambda h: d.replace(hour=h).astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%S")
    return f(start_hh), f(end_hh)


def call(endpoint: str, **params):
    auth = base64.b64encode((_key() + ":").encode()).decode()
    req = urllib.request.Request(f"{BASE}/{endpoint}", data=urllib.parse.urlencode(params).encode(),
                                 headers={"Authorization": f"Basic {auth}", "User-Agent": "research-client"})
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code in (429, 502, 503, 504) and attempt < 5:      # free metadata call: safe to repeat
                time.sleep(2 ** attempt)
                continue
            return {"_http_error": e.code, "_body": e.read().decode()[:500]}


def quote(ticker: str, date: str, dataset="XNAS.ITCH", schema="mbo", start_hh=4, end_hh=20) -> dict:
    s, e = window_utc(date, start_hh, end_hh)
    kw = dict(dataset=dataset, symbols=ticker, schema=schema, start=s, end=e, stype_in="raw_symbol")
    return {"ticker": ticker, "date": date, "start": s, "end": e,
            "records": call("metadata.get_record_count", **kw),
            "bytes": call("metadata.get_billable_size", **kw),
            "usd": call("metadata.get_cost", **kw)}
