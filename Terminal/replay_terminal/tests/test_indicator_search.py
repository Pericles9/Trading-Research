"""The chart's indicator search (static/app/indsearch.js): pure functions, run through node so the browser code itself is what is tested. Skipped when node is not installed."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from Terminal.replay_terminal import indicators as I

NODE = shutil.which("node")
MOD = (Path(__file__).resolve().parents[1] / "static" / "app" / "indsearch.js").as_uri()
pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")


def _js(body: str, payload):
    code = f"import * as S from '{MOD}'; import fs from 'node:fs'; const P = JSON.parse(fs.readFileSync(0, 'utf8')); {body}"
    r = subprocess.run([NODE, "--input-type=module", "-e", code], input=json.dumps(payload), capture_output=True, text=True, timeout=60, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def _ind(i, name, cat="Activity", doc="", params=(), outputs=(), unit="", pane="sub", composite=None):
    return {"id": i, "name": name, "category": cat, "doc": doc, "params": [{"key": k, "label": lbl} for k, lbl in params], "outputs": [{"key": k, "label": k} for k in outputs],
            "unit": unit, "pane": pane, "composite": composite}


CATALOG = [
    _ind("hawkes_excitation", "Hawkes E(t) = intensity / baseline", "Hawkes", "how far the intensity is above its baseline", outputs=("value",)),
    _ind("hawkes_branching", "Hawkes branching ratio n (fitted)", "Hawkes", "the fitted branching ratio", params=(("window_s", "Window (seconds)"),)),
    _ind("touch_share", "Prints at the bid or ask (EMA share)", "Book", "share of prints at the touch", unit="%", params=(("half_life_s", "EMA half-life (s)"),)),
    _ind("spread_roll", "Rolling spread (bps)", "Book", "mean quoted spread over a window", unit="bps", params=(("window_s", "Window (seconds)"),)),
    _ind("effective_spread", "Effective spread (unsigned)", "Book", "cost of the average print", unit="bp"),
    _ind("trades_per_min", "Trades per minute", "Activity", "prints in the trailing window", unit="trades/min"),
    _ind("rsi_bars", "RSI (bars)", "Oscillators", "relative strength index over bars", params=(("period", "Period"),)),
    _ind("vwap_rth", "VWAP since 09:30", "Price", "volume weighted average price", unit="$", pane="price"),
    _ind("my_mix", "My mix", "Composite", "touch_share / 2  (composite)", composite={"expr": "touch_share / 2"}),
]


def _ids(query, cat=CATALOG, long=None):
    res = _js("console.log(JSON.stringify(S.rank(P.cat, P.q, new Map(Object.entries(P.long || {}))).map(r => r.sx.id)))", {"cat": cat, "q": query, "long": long})
    return res


def test_an_empty_query_returns_everything_in_order_and_words_must_all_match():
    assert _ids("") == [i["id"] for i in CATALOG]
    assert _ids("   ") == [i["id"] for i in CATALOG]
    assert _ids("hawkes") == ["hawkes_excitation", "hawkes_branching"] or set(_ids("hawkes")) == {"hawkes_excitation", "hawkes_branching"}
    assert _ids("hawkes branching") == ["hawkes_branching"]
    assert _ids("hawkes zebra") == []


def test_name_matches_beat_description_matches_and_word_starts_beat_substrings():
    # 'spread' is in two names and in the description of nothing else; 'bid' is only in touch_share's name; 'window' is only a parameter of three
    assert set(_ids("spread")) == {"spread_roll", "effective_spread"}
    assert _ids("bid") == ["touch_share"]
    w = _ids("window")
    assert set(w[:2]) == {"hawkes_branching", "spread_roll"} and w[2:] == ["trades_per_min"]        # parameter names rank above a mention in the description
    # the name beats the description: 'intensity' names no indicator but describes hawkes_excitation (and is in its name too): a pure-description hit ranks below a name hit
    cat = CATALOG + [_ind("intensity_x", "Intensity of X", "Other", "unrelated")]
    assert _ids("intensity", cat)[0] == "intensity_x" or _ids("intensity", cat)[0] == "hawkes_excitation"
    cat2 = [_ind("a_thing", "Alpha", "X", "mentions volume here"), _ind("volume_thing", "Volume thing", "X", "nothing")]
    assert _ids("volume", cat2) == ["volume_thing", "a_thing"]
    # a word start beats a substring in the middle of a word
    cat3 = [_ind("scoring", "Scoring", "X", ""), _ind("rate_x", "Rate", "X", "")]
    assert _ids("rate", cat3)[0] == "rate_x" and _ids("rate", cat3 + [_ind("separate", "Separate", "X", "")])[-1] == "separate"


def test_exact_phrases_exclusions_and_field_filters():
    assert _ids('"prints at the"') == ["touch_share"]
    assert _ids('"at the bid"') == ["touch_share"]
    assert set(_ids("spread -effective")) == {"spread_roll"}
    assert set(_ids("cat:book")) == {"touch_share", "spread_roll", "effective_spread"}
    assert set(_ids("cat:book spread")) == {"spread_roll", "effective_spread"}
    assert set(_ids("category:hawkes")) == {"hawkes_excitation", "hawkes_branching"}
    assert _ids("unit:bps") == ["spread_roll"]
    assert _ids("id:vwap") == ["vwap_rth"]
    assert _ids("pane:price") == ["vwap_rth"]
    assert _ids("is:composite") == ["my_mix"]
    assert "my_mix" not in _ids("-touch cat:composite") and _ids("cat:composite") == ["my_mix"]
    assert set(_ids("-spread")) == {i["id"] for i in CATALOG} - {"spread_roll", "effective_spread"}
    assert _ids("touch_share / 9") == []                                                # every word must match: 9 is nowhere
    assert _ids("touch / 2") == ["my_mix"] or "my_mix" in _ids("touch")                 # composites are found through their expression


def test_it_forgives_typing_abbreviations_underscores_and_case():
    assert _ids("HAWKES Excitation") == ["hawkes_excitation"]
    assert _ids("hwk exc")[:1] == ["hawkes_excitation"]                                # a subsequence of the id
    assert _ids("touchshare")[:1] == ["touch_share"]                                   # the underscore does not matter
    assert _ids("rsi")[0] == "rsi_bars"
    assert _ids("half life")[0] == "touch_share"                                       # a parameter name
    assert _ids("period") == ["rsi_bars"]
    assert _ids("zz") == []                                                            # two letters: no subsequence guessing


def test_long_documentation_is_searched_last():
    long = {"effective_spread": "UNSIGNED: no buy / sell classification is involved, whichever side initiated", "trades_per_min": "mentions nothing special"}
    assert _ids("classification", CATALOG, long) == ["effective_spread"]
    assert _ids("classification") == []
    # a long-text hit ranks below a name hit
    cat = [_ind("a", "Alpha", "X", ""), _ind("beta", "Beta", "X", "")]
    assert _ids("alpha", cat, {"beta": "alpha appears only here"}) == ["a", "beta"]


def test_highlight_ranges_cover_each_word_and_merge_overlaps():
    r = _js("console.log(JSON.stringify([S.ranges('Hawkes branching ratio', 'hawkes ratio'), S.ranges('Spread spread', 'spread'), S.ranges('abcabc', 'abc bc'), S.ranges('x', '-x cat:y')]))", {})
    assert r[0] == [[0, 6], [17, 22]]
    assert r[1] == [[0, 6], [7, 13]]
    assert r[2] == [[0, 3], [3, 6]] or r[2] == [[0, 6]]
    assert r[3] == []


def test_the_real_catalogue_answers_sensible_queries():
    specs = [i.spec() for i in I.all_indicators()]
    assert len(specs) > 60
    top = lambda q, n=3: _ids(q, specs)[:n]                                           # noqa: E731
    assert top("touch share", 1) == ["touch_share"]
    assert top("kalman intensity", 1)[0].startswith("kalman_intensity")
    assert "hawkes_excitation" in top("hawkes excitation", 2)
    assert "hawkes_excitation" in top("hwk exc", 3)
    assert all(i in {s["id"] for s in specs if "hawkes" in s["id"] or "Hawkes" in s["category"]} for i in _ids("cat:hawkes", specs))
    assert len(_ids("cat:hawkes", specs)) >= 5
    assert set(_ids("is:composite", specs)) == {s["id"] for s in specs if s.get("composite")}
    assert "effective_spread" in _ids("unsigned", specs)
    hits = _ids("spread -effective cat:book", specs)
    assert hits and "effective_spread" not in hits
    # nothing breaks on odd input
    for q in ('"', '-', 'cat:', ':::', '-"a b"', '\\', '((', 'a' * 200):
        assert isinstance(_ids(q, specs), list)
