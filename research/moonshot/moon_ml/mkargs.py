import json, sys
# usage: mkargs.py kind id path [extra-json]
kind, id_, path = sys.argv[1:4]
extra = json.loads(sys.argv[4]) if len(sys.argv) > 4 else {}
src = open(path, encoding="utf-8").read()
key = {"indicator": "indicator", "strategy": "strategy", "model": "model"}[kind]
d = {key: id_, "source": src, "overwrite": True}
d.update(extra)
sys.stdout.write(json.dumps(d))
