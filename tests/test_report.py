import pandas as pd

from f1fin import report as rp


def test_pct_signs_and_no_signed_zero() -> None:
    assert rp.pct(0.3075) == "+30.8%"
    assert rp.pct(-0.1871) == "\u221218.7%"
    assert rp.pct(-0.0004) == "0.0%"
    assert rp.pct(float("nan")) == ""


def test_race_weekends_inside_window_and_no_cancelled() -> None:
    w = rp.race_weekends(pd.Timestamp("2026-03-06"), pd.Timestamp("2026-12-04"))
    names = [n for _, _, n in w]
    assert "Saudi Arabian Grand Prix" not in names
    assert w[0][0] == "2026-03-06" and w[-1][1] == "2026-12-04"  # clipped to the window
