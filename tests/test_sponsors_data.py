"""Data-level rules, checked on the real data/ref/sponsors.csv."""
import re
from pathlib import Path

import pandas as pd
import pytest

from f1fin import returns as rt

ROOT = Path(__file__).resolve().parents[1]
FREEZE_TS = "20260306235959"


@pytest.fixture(scope="module")
def sponsors() -> pd.DataFrame:
    return pd.read_csv(ROOT / "data" / "ref" / "sponsors.csv", dtype=str, keep_default_na=False)


def test_status_and_tier_vocabulary(sponsors) -> None:
    assert set(sponsors.status) <= {"listed", "private", "owner", "series", "state", "check"}
    assert set(sponsors.tier) <= {"title", "top", "other", "supplier", "owner_pu"}
    assert not (sponsors.status == "check").any()  # every check row resolved


def test_r3_a5_owners_never_in_main_index(sponsors) -> None:
    owner_tickers = set(sponsors[sponsors.status == "owner"].ticker) - {""}
    lines = rt.team_lines(sponsors)
    assert not owner_tickers & set(lines.ticker)


def test_r9_series_state_and_pirelli_excluded(sponsors) -> None:
    lines = rt.team_lines(sponsors)
    keep = sponsors[sponsors.status.isin(["series", "state", "private"])]
    assert not set(zip(keep.team, keep.issuer)) & set(zip(lines.team, lines.issuer)) - {("", "")}
    assert not lines.sponsors.str.contains("Pirelli", case=False).any()


def test_r5_one_ticker_per_issuer_per_team(sponsors) -> None:
    lines = rt.team_lines(sponsors)  # raises if an issuer has two tickers in one team
    assert not lines.duplicated(["team", "issuer"]).any()


def test_r1_r6_snapshots_on_or_before_freeze_except_flagged(sponsors) -> None:
    snaps = pd.read_csv(ROOT / "data" / "derived" / "snapshots.csv", dtype=str, keep_default_na=False)
    flagged = set(snaps[snaps.flag != ""].team)
    for r in sponsors[sponsors.snapshot_url != ""].itertuples():
        ts = re.search(r"web\.archive\.org/web/(\d{14})/", r.snapshot_url).group(1)
        assert ts <= FREEZE_TS or r.team in flagged, (r.team, r.sponsor, ts)
    # R1-unverified teams are exactly those R2 tiers are withheld for
    assert rt.r1_unverified_teams(sponsors) == rt.TIERS_UNVERIFIED


def test_a6_cup_one_row_per_owner_ticker_ranked(sponsors) -> None:
    cup = pd.read_csv(ROOT / "data" / "derived" / "manufacturers_cup.csv", keep_default_na=False)
    owners = set(sponsors[(sponsors.status == "owner") & (sponsors.ticker != "")].ticker)
    assert sorted(cup.ticker) == sorted(owners)
    assert list(cup.tr_usd) == sorted(cup.tr_usd, reverse=True)
    assert list(cup.position) == list(range(1, len(cup) + 1))
    owner_issuers = set(sponsors[(sponsors.status == "owner") & (sponsors.ticker != "")].issuer)
    assert owner_issuers <= set(rt.CUP_ROLE)  # every Cup row says why it is there
    assert (cup.why_in_cup != "").all()


def test_a7_final_finish_is_last_close_on_or_before_7_december() -> None:
    assert rt.FINISH["final"] == pd.Timestamp("2026-12-07")
    s = pd.Series([1.0, 1.1], index=pd.to_datetime(["2026-03-05", "2026-12-03"]))  # Tadawul
    r, _, d1 = rt.window_return(s, rt.START, rt.FINISH["final"])
    assert d1 == pd.Timestamp("2026-12-03") and r == pytest.approx(0.1)
