"""Shared pieces of the scale-space plug-ins (underscore: the loader does not treat this file as a plug-in).

Provenance: research/scale_field (the causal half-Gaussian field, D23) and the Phase 10 D9 lineage. These are MEASUREMENT DISPLAYS of
when and how finely the tape can be read. D22 / D23 / D26 stand: the concentration statistic saturates, its lead over a level test
was never separated from a faster-kernel effect, and the within-session timing line is closed. Nothing here is a signal, and nothing
in the terminal tests it against an outcome.

Everything is CAUSAL: a one-sided kernel, evaluated at the last bin edge at or before the clock (lag up to scale/16), from rows
stamped before that edge. The centred kernel of the research code needs future tape and is not offered.
"""
from .base import Choice, Number, Toggle

_SUFFIX = {"0": "", "1": "_1ms", "10": "_10ms", "100": "_100ms"}
_SCALE_DOC = "Width of the causal half-Gaussian kernel. The rate it reads is only meaningful where it holds >= 8 effective prints."


def collapse(default="0"):
    return Choice("collapse", "Collapse prints within", default, [("0", "same stamp only"), ("1", "1 ms"), ("10", "10 ms"), ("100", "100 ms")],
                  doc="One order often prints as several fills. 'Same stamp only' is the research reference; with a tolerance a print "
                      "within it of the last kept print is dropped. D26 found the interval channel agrees with a Poisson process at 10 ms.")


def scale(key="scale_s", label="Kernel width (seconds)", default=5.0):
    return Number(key, label, default, min=0.5, max=600, step=0.5, doc=_SCALE_DOC)


def blank(default=True):
    return Toggle("blank", "Blank where under-resolved (n_eff < 8)", default,
                  doc="The kernel holds fewer than 8 effective prints there: the value is noise, not a measurement (s >= 4.51 / rate).")


def cols(p):
    """(where, interval column) for the collapse choice."""
    s = _SUFFIX[p["collapse"]]
    return "distinct" + s, "log_gap" + s


def neff_min(p):
    return 8.0 if p.get("blank", True) else 0.0
