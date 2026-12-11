import pytest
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


def test_rules_version_reads_changelog_and_amendments() -> None:
    text = "\n".join(["**A1 (R5). x** y", "**A10 (R4). z** w", "- v1.0 (2026): a",
                      "- v1.1 (2026): b"])
    assert rp.rules_version(text) == ("1.1", "A1&ndash;A10")


def test_overlapping_neighbours() -> None:
    st = pd.DataFrame({"pos_drop_one_best": [1, 1, 4], "pos_drop_one_worst": [2, 3, 4]})
    assert rp.overlapping_neighbours(st) == 1


def test_page_has_required_notices_and_no_images() -> None:
    page = rp.build_page()
    assert rp.NFA in page
    assert any(b in page for b in ("Final, as of the", "Provisional, as of the",
                                   "Preview, not yet the"))
    assert "<img" not in page
    st = pd.read_csv(rp.DERIVED / "standings.csv", keep_default_na=False)
    for team in st[st.list_verified_r1.astype(str) == "False"].team:
        assert f"{team}&Dagger;" in page  # R1-unverified teams are marked in the table


def test_published_csvs_hold_no_price_columns() -> None:
    price_like = ("open", "high", "low", "close", "adj", "price", "volume", "dividend")
    for f in rp.DOWNLOADS:
        cols = pd.read_csv(rp.DERIVED / f, nrows=0).columns
        assert not [c for c in cols if any(w in c.lower() for w in price_like)], f


def test_script_json_cannot_close_its_script_tag() -> None:
    out = rp.script_json({"a": "x</script><b>", "n": None})
    assert "</" not in out and '"n":null' in out


def test_page_data_is_complete_json() -> None:
    import json
    page = rp.build_page()
    start = page.index('id="f1fin-data">') + len('id="f1fin-data">')
    data = json.loads(page[start:page.index("</script>", start)])
    assert len(data["teams"]) == 11 and set(data["series"]) == {t["team"] for t in data["teams"]}
    assert len(data["dates"]) == len(data["bench"])
    assert all(len(v) == len(data["dates"]) for v in data["series"].values())
    assert sum(len(v) for v in data["lines"].values()) == len(pd.read_csv(rp.DERIVED / "stock_returns.csv"))


def test_page_never_says_provisional_while_a_close_is_pending() -> None:
    page = rp.build_page()
    stocks = pd.read_csv(rp.DERIVED / "stock_returns.csv", keep_default_na=False)
    if stocks["flags"].str.contains(rp.rt.PENDING_FLAG, regex=False).any():
        assert "Preview, not yet the" in page
        assert "Provisional, as of the" not in page and "Final, as of the" not in page


# ---------- Stage 7: rank changes since the provisional table ----------

def test_ordinal() -> None:
    assert [rp.ordinal(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22, 111)] ==         ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "111th"]


def test_rank_moves_hand_example() -> None:
    prov = pd.DataFrame({"team": ["A", "B", "C"], "position": [1, 2, 3]})
    final = pd.DataFrame({"team": ["B", "A", "C"], "position": [1, 2, 3]})
    assert rp.rank_moves(prov, final, "team") == ["B 2nd to 1st", "A 1st to 2nd"]
    assert rp.rank_moves(prov, prov, "team") == []
    other = pd.DataFrame({"team": ["A", "B", "D"], "position": [1, 2, 3]})
    with pytest.raises(ValueError):
        rp.rank_moves(prov, other, "team")  # different entries: refuse, don't guess


def test_rank_change_note() -> None:
    fri = pd.Timestamp("2026-12-04")
    assert rp.rank_change_note([], [], fri) == (
        "No team and no Manufacturers' Cup entry changed position since the provisional "
        "table (4 December close).")
    assert rp.rank_change_note(["B 2nd to 1st", "A 1st to 2nd"], [], fri) == (
        "Position changes since the provisional table (4 December close): teams: "
        "B 2nd to 1st, A 1st to 2nd; Manufacturers' Cup: none.")
