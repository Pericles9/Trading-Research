"""Does the fault test notice broken order code? `orders_broken.py COUNT`: four bugs planted one at a time, the same afternoons each."""
import os
import sys

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import orders_faults as T

from Terminal.replay_terminal.live import orders as O

real = {k: getattr(O.Orders, k) for k in ("_cancel", "_read", "_send", "_refused")}


def no_cancel(self, o, now):                                   # believes the stop is gone without cancelling it
    o.s.status = "cancelled"


def no_reading(self, now):                                     # never looks at the broker's books
    self._polled = now


def no_attached(self, *a, **k):                                # the buy goes out without its stop, and ours is never placed
    k.pop("attached", None)
    if a[1] != "stop":
        real["_send"](self, *a, **k)


def give_up(self, p, o, now):                                  # a rejected sale is not tried again
    p.not_before = float("inf")
    p.stop_after = float("inf")


for name, f in (("_cancel", no_cancel), ("_read", no_reading), ("_send", no_attached), ("_refused", give_up)):
    setattr(O.Orders, name, f)
    bad = [b for s in range(int(sys.argv[1])) for b in [T.afternoon(s)[1]] if b]
    setattr(O.Orders, name, real[name])
    print(f"{f.__name__}: {len(bad)} of {sys.argv[1]} afternoons fail, first: {bad[:2]}")
