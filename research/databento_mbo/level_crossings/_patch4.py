p = "research/databento_mbo/level_crossings/lc_lib.py"
s = open(p, encoding="utf-8").read()
s = s.replace("VERSION = 2\nOUT", "VERSION = 3\nOUT")
old = "REPO = Path(__file__).resolve().parents[3]\n"
new = ('REPO = Path(__file__).resolve().parents[3]\n'
       'for _p in (str(REPO), str(REPO / "Terminal")):          # the day cache pickles refer to the package as `replay_terminal` as well\n'
       '    if _p not in sys.path:\n        sys.path.insert(0, _p)\n')
assert old in s
s = s.replace(old, new, 1)
s = s.replace("import json\nimport math\nimport os\nimport zlib", "import json\nimport math\nimport os\nimport sys\nimport zlib", 1)
old = '''    tcv = np.where(c, df.t_c.values, np.nan)'''
new = '''    tcv = np.where(c, df.t_c.values, np.nan)
    # signed mid path around contact, in u (up = toward and through the level): for the event-time charts
    sg_all = np.where(df.side.values == 1, 1.0, -1.0)
    mc0 = D.mid_at(np.where(c, tcv, 0.0))
    for off in PATH_OFFS:
        mo = D.mid_at(np.where(c, tcv + off * 1000.0, 0.0))
        with np.errstate(invalid="ignore", divide="ignore"):
            df[f"path{off:+d}"] = np.where(c, sg_all * np.log(mo / mc0) / df.u.values, np.nan)'''
assert old in s
s = s.replace(old, new, 1)
s = s.replace("LAT_SETS = (0.0, 0.5, 2.0)", "LAT_SETS = (0.0, 0.5, 2.0)\nPATH_OFFS = (-60, -30, -10, -5, 0, 5, 10, 20, 30, 60, 120, 180, 300)")
open(p, "w", encoding="utf-8").write(s)
q = "research/databento_mbo/level_crossings/select_events.py"
t = open(q, encoding="utf-8").read()
t = t.replace('    ev = pd.concat([d, x])\n', '    ev = pd.concat([d, x]).drop_duplicates(["ticker", "date"])\n')
t = t.replace('print(name, len(ev), "dev", len(d), "random", len(x)', 'print(name, len(ev), "dev", int((ev.src == "dev").sum()), "random", int((ev.src == "random").sum())')
open(q, "w", encoding="utf-8").write(t)
print("patched4")
