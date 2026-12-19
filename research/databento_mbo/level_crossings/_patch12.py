p = "research/databento_mbo/level_crossings/make_report.py"
s = open(p, encoding="utf-8").read()
def rep(old, new):
    global s
    assert old in s, old[:60]
    s = s.replace(old, new, 1)
rep("puts 24-31% stall in every non-empty cell;", "puts 20-31% stall in eight of the nine non-empty cells across slices (11.7% in one cell of 94 contacts);")
rep("(median activity ratio 0.2-0.46 in heavy cells against about 1.0 for empty-empty)", "(median activity ratio 0.20-0.46 in the non-empty cells against 0.97-0.98 for empty-empty)")
rep("Among resolved contacts the break share sits at 56-60% in every tercile of every pre-named condition (`tables_s12.md`, C-bins).", "Among resolved contacts the break share sits at 55-60% in every tercile of every pre-named condition over all levels (55-68% within H1 >= 0.5, where each tercile holds 850-1,250 samples) (`tables_s12.md`, C-bins).")
rep("Follow-through after a held break at 60 s is similar across groups (medians about 0.8-1.0 u).", "Follow-through after a held break at 60 s is similar across groups (medians about 0.8-1.1 u).")
rep("for heavy levels about 80-90% are between half and one times their contact size from 30 s to 2 s before contact;", "for heavy levels 93-97% hold at least half of their contact size at each of 30 s, 10 s and 2 s before contact;")
rep("Null-parameter sweep: the stall difference is positive at every threshold from 0.25 to 8 but is not monotone in the threshold; the 60 s cross-return difference drifts negative with the threshold in 2020-22 only.", "Null-parameter sweep: the stall difference has a positive point estimate at every threshold from 0.25 to 8 in all three slices but is not monotone in the threshold; the 60 s cross-return difference falls as the threshold rises in 2020-22 (+8.9 to -56 bp) and 2023 (+13 to -5 bp) and stays positive in 2024 (+37 to +15 bp), with intervals that mostly include zero (`D2` tables).")
rep("(p about 0.002)", "(p <= 0.008)")
rep('head4 = "| slice | tickers | stall share | reject share | held share | cross 60 s bp | cross 300 s bp |\\n|---|---|---|---|---|---|---|\\n"', 'head4 = "| slice | stall share | reject share | held share | cross 60 s bp | cross 300 s bp |\\n|---|---|---|---|---|---|\\n"')
rep("""    head4 += f"| {nm} | {len(J[t].get('ticker_equal', {})) and '' } | {te.get('p_stall', '-')}""", """    head4 += f"| {nm} | {te.get('p_stall', '-')}""")
rep("(dwell +55 to +76 s over empty)", "(dwell +57 to +76 s over empty)")
rep("Levels heavy relative to flow resolve more slowly (dwell +55 to +76 s over empty).", "Levels heavy relative to flow resolve more slowly (dwell +57 to +76 s over empty).") if "Levels heavy relative to flow resolve more slowly (dwell +55" in s else None
rep("- Built but not reported as findings: the pooled 2020-23 read (`tables_s12.md`, `charts/s12`) is the version the charts quote; the per-slice tables are the evidence.\n", "- The pooled 2020-23 read (`tables_s12.md`, `charts/s12`) is shown for the charts; the per-slice tables are the evidence.\n")
open(p, "w", encoding="utf-8").write(s)
print("ok")
