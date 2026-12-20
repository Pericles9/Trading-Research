"""Scanner attention flow: is this name GAINING attention right now, and is it gaining faster than the other scanner names? Attention gain = ln of this name's share of
the panel's dollar flow over the short window against its share over the long window (0 = steady, +0.7 = its share doubled). Trade-frequency acceleration = ln of
its prints in the short window against its own pace over the long window. Each is also ranked (0-1) against every other panel name's same quantity, so 1 means the
fastest-gaining name on the scanner. The panel is the other momentum names of the day, each only from when its selection was knowable; conditional on the
archive's selection (A13). Panel values come from 1-second bars (lag <= 1 s)."""
import numpy as np

from .base import S, Number, Output, indicator


def _rank(own, mat, ok_cols):
    """Share of the eligible other names whose value is below own's (NaN where none is eligible or own is NaN)."""
    fin = np.isfinite(mat) & ok_cols
    k = fin.sum(axis=1).astype(np.float64)
    below = (fin & (np.where(fin, mat, np.inf) < own[:, None])).sum(axis=1).astype(np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = np.where(k > 0, below / np.maximum(k, 1.0), np.nan)
    r[~np.isfinite(own)] = np.nan
    return r


@indicator(id="agent_attention_flow", name="Agent attention gain and print acceleration (vs scanner)", pane="sub", unit="ln / rank",
           color="#e06c9f", category="Agent",
           outputs=(Output("gain", "ln(share of panel $, short / long window)"),
                    Output("gain_rank", "rank of the gain among panel names (0-1)"),
                    Output("tpm_accel", "ln(prints in short window / own long-window pace)"),
                    Output("tpm_rank", "rank of the print acceleration among panel names (0-1)")),
           params=(Number("short_s", "Short window (s)", 60, min=10, max=900, step=10),
                   Number("long_s", "Long window (s)", 900, min=60, max=3600, step=30),
                   Number("min_dpm", "Names below this $/min over the long window are not ranked", 5000, min=0, max=1e7)))
def compute(feed, grid, p):
    """Short- and long-window dollar and print counts for this name and every panel name, as of g - lag; gains, accelerations and their ranks."""
    m = feed.market
    ws, wl = p["short_s"] * S, p["long_s"] * S
    scale = p["long_s"] / p["short_s"]
    own_ds = feed.trades.sum("dollar", grid, window_ms=ws)
    own_dl = feed.trades.sum("dollar", grid, window_ms=wl)
    own_ns = feed.trades.count(grid, window_ms=ws)
    own_nl = feed.trades.count(grid, window_ms=wl)
    av = m.available(grid)
    ds = m.matrix("dollar", grid, window_ms=ws, include_self=False)
    dl = m.matrix("dollar", grid, window_ms=wl, include_self=False)
    ns = m.matrix("n", grid, window_ms=ws, include_self=False)
    nl = m.matrix("n", grid, window_ms=wl, include_self=False)
    tot_s = own_ds + (np.nansum(ds, axis=1) if ds.shape[1] else 0.0)
    tot_l = own_dl + (np.nansum(dl, axis=1) if dl.shape[1] else 0.0)
    eps = 1e-6
    with np.errstate(invalid="ignore", divide="ignore"):
        own_sh_s = np.where(tot_s > 0, own_ds / tot_s, np.nan)
        own_sh_l = np.where(tot_l > 0, own_dl / tot_l, np.nan)
        gain = np.log((own_sh_s + eps) / (own_sh_l + eps))
        gain[~(own_dl > 0)] = np.nan
        tpm = np.log((own_ns + 1.0) / (own_nl / scale + 1.0))
        tpm[~(own_nl > 0)] = np.nan
        if ds.shape[1]:
            sh_s = ds / np.where(tot_s > 0, tot_s, np.nan)[:, None]
            sh_l = dl / np.where(tot_l > 0, tot_l, np.nan)[:, None]
            g_all = np.log((sh_s + eps) / (sh_l + eps))
            t_all = np.log((ns + 1.0) / (nl / scale + 1.0))
            ok = np.isfinite(dl) & (dl / (p["long_s"] / 60.0) >= p["min_dpm"])
            g_rank = _rank(gain, g_all, ok)
            t_rank = _rank(tpm, t_all, ok)
        else:
            g_rank = np.full(len(grid), np.nan)
            t_rank = np.full(len(grid), np.nan)
    for a in (gain, g_rank, t_rank):
        a[~av] = np.nan
    return {"gain": gain, "gain_rank": g_rank, "tpm_accel": tpm, "tpm_rank": t_rank}
