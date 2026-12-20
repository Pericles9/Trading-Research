p = "research/databento_mbo/level_crossings/run_tables.py"
s = open(p, encoding="utf-8").read()
s = s.replace('        pr = A.matched_perm  # noqa: F841\n        arrp = _PERM_CACHE[k]\n', '        arrp = perm[k]["perm"]\n')
a = s.index("    # permutation arrays are needed by chart 05")
b = s.index("    run(tag, sl, sub)")
s = s[:a] + s[b:]
s = s.replace("_PERM_CACHE = {}\n\n\n", "")
open(p, "w", encoding="utf-8").write(s)
print("ok")
