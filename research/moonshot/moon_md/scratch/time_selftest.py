import sys, os, time, faulthandler, importlib.util
sys.path.insert(0, os.getcwd())
faulthandler.dump_traceback_later(240, repeat=True, file=sys.stderr)
t0 = time.time()
from Terminal.replay_terminal import backtest as B
from Terminal.replay_terminal.backtest import selftest
print("import", time.time() - t0, flush=True)
spec = importlib.util.spec_from_file_location("Terminal.replay_terminal.strategies._t_gapfade", "research/moonshot/moon_md/scratch/moon_md_gapfade.py")
mod = importlib.util.module_from_spec(spec); sys.modules[spec.name] = mod; spec.loader.exec_module(mod)
s = B._collect(mod)[0]; s._file, s.version, s.source_sha = "moon_md_gapfade", 0, "x"
print("collected", time.time() - t0, flush=True)
pr, info = selftest.check(s)
print("check", time.time() - t0, pr, flush=True)
