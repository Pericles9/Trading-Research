r = "research/databento_mbo/level_crossings/run_tables.py"
s = open(r, encoding="utf-8").read()
# chart 06 replacement
a = s.index("    # 06 size trajectory")
b = s.index("    # 07 arrival")
new06 = '''    # 06 size trajectory: what happens to the level's size around contact (categories, so a size of zero is drawable)
    pc = P[P.S_c_05 > 0]
    f = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08, subplot_titles=("light 0<H1<1", "heavy H1>=1"))
    offs6 = (-30, -10, -2, 2, 10, 60)
    cats = (("size gone (0)", COL["empty"], lambda r_: r_ <= 0), ("under half of S_c", COL["light"], lambda r_: (r_ > 0) & (r_ < 0.5)), ("half to 1.0 x S_c", COL["stall"], lambda r_: (r_ >= 0.5) & (r_ <= 1.0)), ("larger than S_c", COL["held"], lambda r_: r_ > 1.0))
    for i, (g, nm) in enumerate((("light", "light"), ("heavy", "heavy")), 1):
        d = pc[grp(pc) == g]
        if len(d) == 0:
            continue
        for cn, cc, fn in cats:
            f.add_bar(x=[f"{o:+d} s<br>n={len(d)}" for o in offs6], y=[float(fn((d[f"S_t{o:+d}"] / d.S_c_05).values).mean()) for o in offs6], name=cn, marker_color=cc, showlegend=(i == 1), row=i, col=1)
    f.update_layout(barmode="stack", height=800, title="06 What happens to the level's resting size around contact (S(t) relative to its size 0.5 s before contact; occupied ask levels)")
    f.update_yaxes(title_text="share of levels", row=1, col=1)
    f.update_yaxes(title_text="share of levels", row=2, col=1)
    write(f, tag, "06_level_size_trajectory", cap + " Replaces a log-axis box plot, which cannot draw levels whose size is zero. Offsets before contact show how the level changed on the way in (relative to S_c).")
'''
s = s[:a] + new06 + s[b:]
# chart 08 rebuild
a = s.index("    # 08 controls forest")
b = s.index('if __name__ == "__main__":')
new08 = '''    # 08 controls forest
    ks = ["p_held", "p_reject", "p_stall", "yx10_bp", "yx60_bp", "yx300_bp", "t_res_s"]
    f = make_subplots(rows=1, cols=len(ks), subplot_titles=ks, horizontal_spacing=0.05)
    for i, k in enumerate(ks, 1):
        for nm, rr, c, yy in (("real heaviness", real, COL["heavy"], 1.0), ("placebo: heaviness of the same level 900 s earlier", plc, COL["empty"], 0.0)):
            f.add_trace(go.Scatter(x=[rr[k][0]], y=[yy], mode="markers", marker_color=c, showlegend=(i == 1), name=nm, error_x=dict(type="data", symmetric=False, array=[rr[k][2] - rr[k][0]], arrayminus=[rr[k][0] - rr[k][1]])), row=1, col=i)
        f.add_vline(x=0, line_dash="dot", line_color="#555", row=1, col=i)
        f.update_yaxes(range=[-0.6, 1.6], showticklabels=False, row=1, col=i)
    f.update_layout(title="08 Heavy minus empty: real heaviness vs the same level's heaviness 900 s earlier (matched within strata)", height=460, legend=dict(orientation="h", y=-0.12))
    write(f, tag, "08_controls_forest", cap + f" n heavy {real['n_heavy']} / empty {real['n_empty']} (real); {plc['n_heavy']} / {plc['n_empty']} (placebo). Points are differences (share, bp or s); bars are 95% ticker-clustered intervals; dotted line = no difference.")


'''
s = s[:a] + new08 + s[b:]
open(r, "w", encoding="utf-8").write(s)
print("patched10")
