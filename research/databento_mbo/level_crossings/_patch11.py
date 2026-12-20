r = "research/databento_mbo/level_crossings/run_tables.py"
s = open(r, encoding="utf-8").read()
old = '''    f = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08, subplot_titles=("light 0<H1<1", "heavy H1>=1"))'''
new = '''    n_l, n_h = int((grp(pc) == "light").sum()), int((grp(pc) == "heavy").sum())
    f = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08, subplot_titles=(f"light 0<H1<1 (n={n_l} samples)", f"heavy H1>=1 (n={n_h} samples)"))'''
assert old in s
s = s.replace(old, new, 1)
old = '''x=[f"{o:+d} s<br>n={len(d)}" for o in offs6]'''
new = '''x=[f"{o:+d} s" for o in offs6]'''
assert old in s
s = s.replace(old, new, 1)
s = s.replace('height=460, legend=dict(orientation="h", y=-0.12))', 'height=460, legend=dict(orientation="h", y=1.18, x=0))')
open(r, "w", encoding="utf-8").write(s)
print("ok")
