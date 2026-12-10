"""Returns engine tests. Numbers in the hand-worked cases are worked out in
the comments, so each assertion can be checked with pen and paper."""
import numpy as np
import pandas as pd
import pytest

from f1fin import returns as rt

D0, D1 = pd.Timestamp("2026-03-06"), pd.Timestamp("2026-12-04")


def two_point(a: float, b: float) -> pd.Series:
    return pd.Series([a, b], index=[D0, D1])


# ---------- hand-worked 3-stock, 2-currency example ----------
#   A (USD): 100 -> 110          local +10%, USD +10%
#   B (USD):  50 ->  45          local -10%, USD -10%
#   C (EUR):  20 ->  22          local +10%
#       EURUSD 1.10 -> 1.21      FX +10%
#       USD value 22.00 -> 26.62 USD +21% = 1.10 x 1.10 - 1
#   Equal weight, USD:   (0.10 - 0.10 + 0.21) / 3 = 0.07
#   Equal weight, local: (0.10 - 0.10 + 0.10) / 3 = 0.0333...
#   Tiers A title, B top, C other (all present):
#       USD: 0.4 x 0.10 + 0.4 x (-0.10) + 0.2 x 0.21 = 0.042

@pytest.fixture
def three_stocks():
    eurusd = two_point(1.10, 1.21)
    local = {"A": two_point(100, 110), "B": two_point(50, 45), "C": two_point(20, 22)}
    usd = {"A": rt.to_usd(local["A"], None), "B": rt.to_usd(local["B"], None),
           "C": rt.to_usd(local["C"], eurusd)}
    return local, usd


def test_hand_worked_stock_returns(three_stocks) -> None:
    local, usd = three_stocks
    r_loc = {k: rt.window_return(v, D0, D1)[0] for k, v in local.items()}
    r_usd = {k: rt.window_return(v, D0, D1)[0] for k, v in usd.items()}
    assert r_loc == pytest.approx({"A": 0.10, "B": -0.10, "C": 0.10})
    assert r_usd == pytest.approx({"A": 0.10, "B": -0.10, "C": 0.21})
    # (1 + local)(1 + FX) - 1, never local + FX
    assert r_usd["C"] == pytest.approx((1 + 0.10) * (1 + 0.10) - 1)
    assert r_usd["C"] != pytest.approx(0.10 + 0.10)


def test_hand_worked_portfolios(three_stocks) -> None:
    local, usd = three_stocks
    r_loc = {k: rt.window_return(v, D0, D1)[0] for k, v in local.items()}
    r_usd = {k: rt.window_return(v, D0, D1)[0] for k, v in usd.items()}
    ew = rt.equal_weights(["A", "B", "C"])
    assert rt.portfolio_return(r_usd, ew) == pytest.approx(0.07)
    assert rt.portfolio_return(r_loc, ew) == pytest.approx(0.1 / 3)  # A8: same weights, no FX
    tw = rt.tier_weights({"A": "title", "B": "top", "C": "other"})
    assert tw == pytest.approx({"A": 0.4, "B": 0.4, "C": 0.2})
    assert rt.portfolio_return(r_usd, tw) == pytest.approx(0.042)


# ---------- equal-weight buy-and-hold = mean of constituent returns ----------

def test_equal_weight_buy_and_hold_equals_mean() -> None:
    rng = np.random.default_rng(7)
    idx = pd.bdate_range(D0, D1)
    indexes = {k: pd.Series(np.cumprod(1 + rng.normal(0, 0.02, len(idx))), index=idx)
               for k in "PQRST"}
    rets = {k: rt.window_return(s, D0, D1)[0] for k, s in indexes.items()}
    daily = rt.portfolio_daily(indexes, rt.equal_weights(list(indexes)), D0, D1)
    assert daily.iloc[-1] == pytest.approx(np.mean(list(rets.values())))
    assert daily.loc[D0] == 0.0  # starts at zero on the start date


def test_buy_and_hold_drifts_weights_no_rebalancing() -> None:
    # X doubles, Y flat; 50/50 at the start -> +50%. Rebalancing would differ path-wise,
    # but the end value of buy-and-hold is fixed by the start weights.
    idx = pd.to_datetime(["2026-03-06", "2026-06-01", "2026-12-04"])
    x = pd.Series([1.0, 2.0, 2.0], index=idx)
    y = pd.Series([1.0, 1.0, 1.0], index=idx)
    daily = rt.portfolio_daily({"x": x, "y": y}, {"x": 0.5, "y": 0.5}, D0, D1)
    assert list(daily.round(6)) == [0.0, 0.5, 0.5]


# ---------- tier redistribution when a tier is empty ----------

def test_tier_redistribution_empty_top() -> None:
    # No top tier: title 40 and other 20 are scaled to 40/60 and 20/60.
    # Title line gets 2/3; the two other lines get 1/6 each.
    w = rt.tier_weights({"a": "title", "b": "other", "c": "other"})
    assert w == pytest.approx({"a": 2 / 3, "b": 1 / 6, "c": 1 / 6})


def test_tier_redistribution_empty_title() -> None:
    # No listed title partner: top 40 and other 20 -> 2/3 and 1/3.
    w = rt.tier_weights({"a": "top", "b": "top", "c": "other"})
    assert w == pytest.approx({"a": 1 / 3, "b": 1 / 3, "c": 1 / 3})
    assert sum(w.values()) == pytest.approx(1.0)


def test_tier_only_other() -> None:
    w = rt.tier_weights({"a": "other", "b": "other"})
    assert w == pytest.approx({"a": 0.5, "b": 0.5})


# ---------- R7 / A3 cash after a takeover ----------

def test_cash_takeover() -> None:
    # Close 30.00 (start), 30.50, then last trading day 16 Mar; deal price 31.
    # No dividends, so shares = 1/30 per unit of start value.
    # From 16 Mar the holding is 31/30 = 1.0333...; it stays flat (0% local).
    idx = pd.to_datetime(["2026-03-06", "2026-03-13", "2026-03-16"])
    close = pd.Series([30.0, 30.5, 30.99], index=idx)
    tr = close / 30.0
    v = rt.apply_cash_takeover(tr, close, pd.Timestamp("2026-03-16"), 31.0, D1)
    assert v.loc["2026-03-13"] == pytest.approx(30.5 / 30)
    assert v.loc["2026-03-16"] == pytest.approx(31 / 30)  # deal price, not the 30.99 close
    assert v.iloc[-1] == pytest.approx(31 / 30) and v.index[-1] == D1
    r, d0, d1 = rt.window_return(v, D0, D1)
    assert r == pytest.approx(31 / 30 - 1) and d1 == D1


def test_cash_in_usd_moves_with_fx_for_foreign_deal() -> None:
    # A3: cash in the deal currency, 0% local; its USD value still moves with FX.
    cash_local = two_point(1.0, 1.0)
    fx = two_point(1.10, 1.21)
    assert rt.window_return(cash_local, D0, D1)[0] == 0.0
    assert rt.window_return(rt.to_usd(cash_local, fx), D0, D1)[0] == pytest.approx(0.10)


# ---------- dividend adjustment and data rules ----------

def test_tr_from_dividends_provider_formula() -> None:
    # Ex-date: close 100 -> 98 with a 2.00 dividend: 98 / (100 - 2) - 1 = 0.
    idx = pd.to_datetime(["2026-03-05", "2026-03-06", "2026-03-09"])
    close = pd.Series([100.0, 98.0, 107.8], index=idx)
    div = pd.Series([0.0, 2.0, 0.0], index=idx)
    tr = rt.tr_from_dividends(close, div)
    assert list(tr.round(10)) == [1.0, 1.0, 1.1]


def test_choose_tr_rebuilds_when_provider_underapplies() -> None:
    idx = pd.to_datetime(["2026-03-05", "2026-03-06"])
    close = pd.Series([100.0, 98.0], index=idx)
    div = pd.Series([0.0, 2.0], index=idx)
    bad_adj = pd.Series([99.98, 98.0], index=idx)  # pence applied as pounds
    tr, method, gap = rt.choose_tr(close, bad_adj, div)
    assert method.startswith("rebuilt") and gap > rt.ADJ_TOL
    good_adj = pd.Series([98.0, 98.0], index=idx)
    assert rt.choose_tr(close, good_adj, div)[1] == "provider Adj Close"


def test_start_uses_last_close_on_or_before_and_r6() -> None:
    s = pd.Series([1.0, 1.2], index=pd.to_datetime(["2026-03-05", "2026-12-03"]))  # Tadawul
    r, d0, d1 = rt.window_return(s, D0, D1)
    assert d0 == pd.Timestamp("2026-03-05") and d1 == pd.Timestamp("2026-12-03")
    late = pd.Series([1.0], index=pd.to_datetime(["2026-04-01"]))
    with pytest.raises(ValueError, match="R6"):
        rt.window_return(late, D0, D1)


def test_fx_asof_never_looks_forward_and_has_a_limit() -> None:
    fx = pd.Series([1.1, 1.2], index=pd.to_datetime(["2026-03-05", "2026-03-10"]))
    assert rt.fx_on(fx, pd.Timestamp("2026-03-08")) == 1.1  # Sunday: Thursday's close
    with pytest.raises(ValueError):
        rt.fx_on(fx, pd.Timestamp("2026-03-04"))


def test_team_lines_r5_a2() -> None:
    sp = pd.DataFrame({
        "team": ["T", "T", "T", "T"], "issuer": ["Aramco", "Aramco", "X", "Y"],
        "ticker": ["2222.SR", "2222.SR", "XX", ""], "tier": ["title", "other", "supplier", "top"],
        "status": ["listed", "listed", "listed", "private"], "sponsor": ["Aramco", "Valvoline", "Xs", "Y"]})
    lines = rt.team_lines(sp).set_index("issuer")
    assert list(lines.index) == ["Aramco", "X"]  # one line per issuer, private excluded
    assert lines.loc["Aramco", "tier"] == "title"  # A2: highest tier
    assert lines.loc["X", "tier"] == "other"  # R2: supplier counts as other


# ---------- R8, R2 verification, A9, early ends, sensitivity (Stage 6 audit) ----------

def test_team_row_r8_threshold_and_unverified_tiers() -> None:
    two = rt.team_row("T", ["a", "b"], ["title", "other"], [0.1, 0.3], [0.1, 0.3], True)
    three = rt.team_row("T", ["a", "b", "c"], ["title", "top", "other"], [0.1, 0.2, 0.3],
                        [0.0, 0.0, 0.0], True)
    assert not two["qualified"] and three["qualified"]  # R8: fewer than 3 -> did not qualify
    assert two["ew_usd"] == pytest.approx(0.2)
    # title 0.4/(0.4+0.2) = 2/3, other 1/3 (tier redistribution)
    assert two["tw_usd"] == pytest.approx(2 / 3 * 0.1 + 1 / 3 * 0.3)
    unver = rt.team_row("F", ["a", "b", "c"], ["title", "top", "other"], [0.1, 0.2, 0.3],
                        [0.1, 0.2, 0.3], False)
    assert np.isnan(unver["tw_usd"]) and np.isnan(unver["tw_local"])  # R2: no tier figure
    assert unver["ew_usd"] == pytest.approx(0.2)


def test_r1_unverified_teams_are_those_without_snapshot_urls() -> None:
    sp = pd.DataFrame({"team": ["A", "A", "B", "C"], "status": ["listed", "private", "listed", "listed"],
                       "snapshot_url": ["u", "", "", "u"]})
    assert rt.r1_unverified_teams(sp) == {"B"}


def test_expected_last_session_uses_market_weekmask() -> None:
    fri = pd.Timestamp("2026-12-04")
    assert rt.expected_last_session("MSFT", fri) == fri
    assert rt.expected_last_session("2222.SR", fri) == pd.Timestamp("2026-12-03")  # Tadawul Sun-Thu
    assert rt.expected_last_session("MSFT", pd.Timestamp("2026-12-06")) == fri  # Sunday


def test_a9_stopped_trading_detected_and_carried() -> None:
    idx = pd.bdate_range("2026-11-02", "2026-12-04")
    close = pd.Series(1.0, index=idx)
    close.loc["2026-11-19"] = 0.5
    close.loc["2026-11-20":] = 0.5
    vol = pd.Series(100.0, index=idx)
    vol.loc["2026-11-20":] = 0  # 11 sessions without a trade
    last = rt.last_traded_if_stopped(close, vol, "X", idx[-1], min_sessions=10)
    assert last == pd.Timestamp("2026-11-19")
    assert rt.last_traded_if_stopped(close, vol, "X", idx[-1], min_sessions=12) is None
    vol.loc["2026-12-01"] = 5  # a trade inside the last 10 sessions: still trading
    assert rt.last_traded_if_stopped(close, vol, "X", idx[-1], min_sessions=10) is None
    tr = pd.Series(range(len(idx)), index=idx, dtype=float)
    carried = rt.carry_from(tr, pd.Timestamp("2026-11-19"))
    assert (carried.loc["2026-11-19":] == tr.loc["2026-11-19"]).all()
    assert (carried.loc[:"2026-11-19"] == tr.loc[:"2026-11-19"]).all()


def test_drop_one_positions_hand_example() -> None:
    # A: 0.30, 0.00 -> 0.15; B: 0.10, 0.10 -> 0.10; C: 0.12 (one stock)
    # Drop A's 0.30: A = 0.00 -> 3rd. Drop A's 0.00: A = 0.30 -> 1st. Max change 0.15.
    st = pd.DataFrame({"team": ["A", "A", "B", "B", "C"], "tr_usd": [0.30, 0.0, 0.10, 0.10, 0.12]})
    d = rt.drop_one_positions(st).set_index("team")
    assert (d.loc["A", "pos_drop_one_best"], d.loc["A", "pos_drop_one_worst"]) == (1, 3)
    assert d.loc["A", "max_change_drop_one"] == pytest.approx(0.15)
    assert (d.loc["B", "pos_drop_one_best"], d.loc["B", "pos_drop_one_worst"]) == (3, 3)
    assert d.loc["C", "max_change_drop_one"] == 0.0  # one stock: nothing to drop


# ---------- settlement: clock AND every close published ----------

def test_unsettled_until_clock_passes_and_every_close_is_published() -> None:
    fri = pd.Timestamp("2026-12-04")
    before = pd.Timestamp("2026-12-04 21:46", tz="UTC")  # Stage 5 build time
    after = pd.Timestamp("2026-12-05 07:09", tz="UTC")  # Stage 6 rebuild time
    pending = [f"close for 2026-12-04 {rt.PENDING_FLAG}; return runs to 2026-12-03"]
    clean = {"MSFT": [], "PMNT": ["A9: delisted from NYSE American"]}
    assert rt.unsettled_reasons(after, fri, clean) == []  # past the clock, all published
    # Past the clock but closes still unpublished: the 5 Dec 07:09 build. Not settled.
    r = rt.unsettled_reasons(after, fri, {**clean, "SAP.DE": pending, "MC.PA": pending})
    assert len(r) == 1 and "2 tickers: MC.PA, SAP.DE" in r[0]
    # Before the clock: not settled even with every close present.
    assert len(rt.unsettled_reasons(before, fri, clean)) == 1
    assert len(rt.unsettled_reasons(before, fri, {"SAP.DE": pending})) == 2
    # Other flags (e.g. a holiday with no row) do not block settlement.
    hol = {"X": ["no close for 2026-12-04 in the data; return runs to 2026-12-03"]}
    assert rt.unsettled_reasons(after, fri, hol) == []
