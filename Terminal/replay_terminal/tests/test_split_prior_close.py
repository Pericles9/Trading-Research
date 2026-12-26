"""An overnight split must not read as a price move (meta.split_adjusted)."""
import numpy as np
import pandas as pd

from Terminal.replay_terminal.meta import split_adjusted

NS = lambda d: pd.Timestamp(d).value


def test_only_a_split_that_took_effect_overnight_changes_the_prior_close():
    cat = pd.DataFrame(dict(ticker=list("ABCDE"), date="2024-10-09", mk="x", prior_session_date=["2024-10-08"] * 4 + [None], prior_close_exact=[0.25, 0.25, 0.25, 0.25, np.nan]))
    fund = pd.DataFrame(dict(ticker=list("ABCE"), date="2024-10-09", mk="x", spl_last_split_ratio=0.05, spl_last_split_ns=[NS("2024-10-09"), NS("2024-10-08"), NS("2024-10-10"), NS("2024-10-09")]))
    out = split_adjusted(cat, fund)                                 # today; the prior session itself (its close is already new); not yet; no split known; no prior close
    assert out.prior_close_exact.tolist()[:4] == [5.0, 0.25, 0.25, 0.25] and np.isnan(out.prior_close_exact[4])
    assert out.prior_close_traded.tolist()[:4] == [0.25] * 4 and out.prior_split.notna().tolist() == [True, False, False, False, False]
    assert cat.prior_close_exact[0] == 0.25                          # the input is left alone


def test_without_company_data_nothing_changes():
    cat = pd.DataFrame(dict(prior_close_exact=[1.0]))
    assert split_adjusted(cat, None).prior_close_exact.tolist() == [1.0]
