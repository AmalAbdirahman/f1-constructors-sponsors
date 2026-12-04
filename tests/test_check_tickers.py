import pandas as pd
import pytest

from f1fin import check_tickers as ct


def test_name_score_matches_legal_form_variants() -> None:
    assert ct.name_score("HP Inc.", "HP Inc.") == 1.0
    assert ct.name_score("Banco Bradesco", "Banco Bradesco S.A.") == 1.0
    assert ct.name_score("HP Inc.", "Hewlett Packard Enterprise Company") < ct.NAME_MIN


def test_name_score_uses_best_alternative() -> None:
    assert ct.name_score("Versant / Comcast", "Comcast Corporation") == 1.0


def test_find_gaps_counts_missing_weekdays() -> None:
    # Fri 6 Mar -> Mon 16 Mar: 5 missing weekdays (9-13 Mar), not over the limit
    assert ct.find_gaps(pd.DatetimeIndex(["2026-03-06", "2026-03-16"]), "1111100") == []
    # Fri 6 Mar -> Tue 17 Mar: 6 missing weekdays
    gaps = ct.find_gaps(pd.DatetimeIndex(["2026-03-06", "2026-03-17"]), "1111100")
    assert len(gaps) == 1 and "(6d)" in gaps[0]


def test_tadawul_weekmask_treats_friday_as_closed() -> None:
    # Thu 5 Mar -> Sun 8 Mar: no missing Sun-Thu days
    assert ct.find_gaps(pd.DatetimeIndex(["2026-03-05", "2026-03-08"]), "1111001", 0) == []
    assert ct.weekmask_for("2222.SR") == ct.WEEKMASK_TADAWUL


def test_big_moves_flags_only_beyond_limit() -> None:
    idx = pd.date_range("2026-03-02", periods=4, freq="B")
    adj = pd.Series([100.0, 120.0, 80.0, 81.0], index=idx)
    moves = ct.big_moves(adj)
    assert moves == ["2026-03-04:-33.3%"]


def test_adjustment_check_hand_example() -> None:
    # Close 100, 100, 98 with a 2.0 dividend going ex on day 3.
    # Expected factor: 1 - 2/100 = 0.98. Provider adjusts days 1-2 by 0.98.
    idx = pd.date_range("2026-03-02", periods=3, freq="B")
    close = pd.Series([100.0, 100.0, 98.0], index=idx)
    adj = pd.Series([98.0, 98.0, 98.0], index=idx)
    divs = pd.Series([0.0, 0.0, 2.0], index=idx)
    assert ct.expected_adj_factor(close, divs) == pytest.approx(0.98)
    assert ct.implied_adj_factor(close, adj) == pytest.approx(0.98)
    assert ct.adj_mismatch_bp(close, adj, divs) == pytest.approx(0.0)


def test_last_on_or_before() -> None:
    idx = pd.DatetimeIndex(["2026-03-05", "2026-03-09"])
    assert ct.last_on_or_before(idx, ct.START) == pd.Timestamp("2026-03-05")
    assert ct.last_on_or_before(idx, pd.Timestamp("2026-03-01")) is None


def test_adr_detection() -> None:
    assert ct.looks_like_adr("Arm Holdings plc American Depositary Shares")
    assert not ct.looks_like_adr("Adobe Inc.")


def test_stooq_symbol_mapping() -> None:
    assert ct.stooq_symbol("BRK-B") == "brk-b.us"
    assert ct.stooq_symbol("SAP.DE") == "sap.de"
    assert ct.stooq_symbol("2222.SR") is None


def test_load_targets_dedupes_by_ticker(tmp_path) -> None:
    csv = tmp_path / "s.csv"
    csv.write_text(
        "team,source_tier,tier,sponsor,status,issuer,ticker,note\n"
        "A,x,other,Mobil 1,listed,ExxonMobil,XOM,\n"
        "B,x,other,Esso,listed,ExxonMobil,XOM,\n"
        "A,x,other,Foo,private,,,\n"
        "A,x,other,Bar,check,Bar,,\n",
        encoding="utf-8",
    )
    targets = ct.load_targets(csv)
    assert [t.ticker for t in targets] == ["XOM"]
    assert targets[0].teams == "A, B"


def test_acronyms_match_but_hp_is_not_hpe() -> None:
    assert ct.name_score("AMD", "Advanced Micro Devices, Inc.") == 1.0
    assert ct.name_score("IBM", "International Business Machines Corporation") == 1.0
    assert ct.name_score("BAT", "British American Tobacco p.l.c.") == 1.0
    assert ct.name_score("HPE", "Hewlett Packard Enterprise Company") == 1.0
    assert ct.name_score("HP Inc.", "Hewlett Packard Enterprise Company") < ct.NAME_MIN


def test_move_confirmed_by_volume_and_no_reversal() -> None:
    idx = pd.date_range("2026-03-02", periods=6, freq="B")
    adj = pd.Series([100, 100, 100, 70, 71, 70.0], index=idx)
    heavy = pd.Series([1, 1, 1, 10, 1, 1.0], index=idx)
    light = pd.Series([1.0] * 6, index=idx)
    assert ct.move_is_confirmed(adj, heavy, idx[3])
    assert not ct.move_is_confirmed(adj, light, idx[3])
    bounce = pd.Series([100, 100, 100, 70, 98, 98.0], index=idx)
    assert not ct.move_is_confirmed(bounce, heavy, idx[3])


def test_short_forms_and_parentheticals() -> None:
    assert ct.name_score("BNY", "The Bank of New York Mellon Corporation") == 1.0
    assert ct.name_score("Allwyn AG (formerly OPAP)", "Allwyn AG") == 1.0
    assert ct.name_score("HP Inc.", "Hewlett Packard Enterprise Company") < ct.NAME_MIN


def test_local_dates_keep_the_exchange_date() -> None:
    idx = pd.Index(["2026-03-06 00:00:00+01:00", "2026-03-06 00:00:00+09:00",
                    "2026-03-06 00:00:00-05:00"])
    assert list(ct.local_dates(idx)) == [pd.Timestamp("2026-03-06")] * 3
