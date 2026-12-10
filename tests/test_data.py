import pandas as pd

from f1fin import data as dt


def test_major_currency_handles_minor_units() -> None:
    assert dt.major_currency("GBp") == ("GBP", 100.0)
    assert dt.major_currency("EUR") == ("EUR", 1.0)


def test_fx_symbol_direction() -> None:
    assert dt.fx_symbol("EUR") == ("EURUSD=X", False)
    assert dt.fx_symbol("JPY") == ("USDJPY=X", True)


def test_stale_runs() -> None:
    idx = pd.bdate_range("2026-03-02", periods=9)
    close = pd.Series([1, 2, 2, 2, 2, 2, 3, 3, 4], index=idx, dtype=float)
    assert dt.stale_runs(close, 5) == ["2026-03-03..2026-03-09 (5d)"]
    assert dt.stale_runs(close, 6) == []


def test_expected_days_weekmasks() -> None:
    a, b = pd.Timestamp("2026-03-02"), pd.Timestamp("2026-03-08")  # Mon..Sun
    assert dt.expected_days(a, b, "1111100") == 5
    assert dt.expected_days(a, b, "1111001") == 5  # Tadawul: Mon-Thu + Sun


def test_load_universe_groups(tmp_path) -> None:
    p = tmp_path / "s.csv"
    p.write_text(
        "team,source_tier,tier,sponsor,status,issuer,ticker,note,snapshot_url\n"
        "A,x,other,S1,listed,Iss1,AAA,,\n"
        "B,x,owner_pu,O1,owner,Own,BBB,,\n"
        "C,x,other,S2,listed,Own,BBB,,\n"
        "A,x,other,P,series,Pirelli,PIRC.MI,,\n"
        "A,x,other,Q,private,Priv,,,\n", encoding="utf-8")
    u = dt.load_universe(p).set_index("ticker")
    assert u.loc["AAA", "group"] == "main"
    assert u.loc["BBB", "group"] == "main+cup"
    assert "PIRC.MI" not in u.index  # R9
    assert u.loc["ACWI", "group"] == "benchmark"


def test_check_prices_flags() -> None:
    idx = pd.bdate_range("2026-01-02", "2026-12-04")
    close = pd.Series(100.0, index=idx) + range(len(idx))
    hist = pd.DataFrame({"Close": close, "Adj Close": close, "Volume": 1000.0,
                         "Dividends": 0.0, "Stock Splits": 0.0})
    hist.loc[idx[100], "Adj Close"] *= 1.5  # one-day spike, reversed the next day
    q = dt.check_prices(dt.Quality("X", "main"), {"currency": "USD"}, hist)
    assert q.has_start and q.has_provisional and not q.gaps
    assert len(q.moves_unconfirmed) == 2 and not q.moves_confirmed


def test_stockanalysis_to_frame_layout() -> None:
    payload = {"data": [{"t": "2026-03-09", "o": 1, "h": 2, "l": 0.5, "c": 1.5, "a": 1.5, "v": 10},
                        {"t": "2026-03-06", "o": 1, "h": 2, "l": 0.5, "c": 1.4, "a": 1.4, "v": 10},
                        {"t": "2025-12-31", "o": 1, "h": 1, "l": 1, "c": 1, "a": 1, "v": 1}]}
    df = dt.stockanalysis_to_frame(payload)
    assert list(df.index.strftime("%Y-%m-%d")) == ["2026-03-06", "2026-03-09"]  # sorted, 2026 only
    assert {"Close", "Adj Close", "Dividends", "Stock Splits"} <= set(df.columns)


def test_placeholder_tail_detected() -> None:
    h = pd.DataFrame({"Close": [1.0, float("nan")]})
    assert dt.has_placeholder_tail(h)
    assert not dt.has_placeholder_tail(pd.DataFrame({"Close": [float("nan"), 1.0]}))


def test_fx_crosscheck_hand_example() -> None:
    idx = pd.to_datetime(["2026-03-05", "2026-03-06", "2026-03-09"])
    ecb = pd.DataFrame({"USD": [1.10, 1.10, 1.10], "BRL": [5.5, 5.5, 5.5]}, index=idx)
    # ECB: 1.10 / 5.5 = 0.2 USD per BRL. Yahoo: 0.2, 0.202 (+1%), 0.21 (+5%)
    y = pd.Series([0.2, 0.202, 0.21], index=idx)
    x = dt.fx_crosscheck("BRL", y, ecb)
    assert abs(x["start_diff"] - 0.01) < 1e-9
    assert abs(x["max_abs"] - 0.05) < 1e-9 and x["max_date"] == "2026-03-09"
    assert x["days_over_tol"] == 1
    assert dt.fx_crosscheck("SAR", y, ecb)["ecb"] == "not published by the ECB"


def test_pending_close_is_not_counted_as_missing() -> None:
    idx = pd.bdate_range("2026-01-02", "2026-12-04")
    close = pd.Series(100.0, index=idx)
    close.iloc[-1] = float("nan")
    hist = pd.DataFrame({"Close": close, "Adj Close": close, "Volume": 1000.0,
                         "Dividends": 0.0, "Stock Splits": 0.0})
    q = dt.check_prices(dt.Quality("X", "main"), {"currency": "JPY"}, hist)
    assert q.pending_close == "2026-12-04" and q.nan_closes == 0


def test_fx_crosscheck_eur_uses_usd_column() -> None:
    idx = pd.to_datetime(["2026-03-06"])
    ecb = pd.DataFrame({"USD": [1.10]}, index=idx)
    assert dt.fx_crosscheck("EUR", pd.Series([1.10], index=idx), ecb)["max_abs"] == 0.0


def test_off_peg_flags_a_wandering_pegged_rate() -> None:
    idx = pd.bdate_range("2026-03-02", periods=4)
    assert dt.off_peg("USDSAR=X", pd.Series([3.75, 3.751, 3.749, 3.75], index=idx)) == ""
    assert "2 of 4 days" in dt.off_peg("USDSAR=X", pd.Series([3.75, 3.64, 3.79, 3.75], index=idx))
    assert dt.off_peg("EURUSD=X", pd.Series([1.0, 2.0, 3.0, 4.0], index=idx)) == ""


# ---------- finish-day settlement (Stage 6 audit) ----------

def test_settle_time_is_next_day_0200_utc() -> None:
    assert dt.settle_time(pd.Timestamp("2026-12-04")) == pd.Timestamp("2026-12-05 02:00", tz="UTC")


def test_cache_written_before_settlement_is_refetched_once_settled() -> None:
    d = (pd.Timestamp("2026-12-04"),)
    early = pd.Timestamp("2026-12-04 21:46", tz="UTC")  # the Stage 5 build
    assert not dt.cache_predates_settlement(early, pd.Timestamp("2026-12-04 23:00", tz="UTC"), d)
    assert dt.cache_predates_settlement(early, pd.Timestamp("2026-12-05 03:00", tz="UTC"), d)
    late = pd.Timestamp("2026-12-05 02:30", tz="UTC")
    assert not dt.cache_predates_settlement(late, pd.Timestamp("2026-12-06", tz="UTC"), d)
