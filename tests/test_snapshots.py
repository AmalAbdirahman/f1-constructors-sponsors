from datetime import datetime

from f1fin import snapshots as sn

FREEZE = datetime(2026, 3, 6, 23, 59, 59)


def test_picks_nearest_on_or_before_freeze() -> None:
    ts = ["20260201000000", "20260305120000", "20260307000000"]
    assert sn.choose_snapshot(ts, FREEZE) == ("20260305120000", "")


def test_snapshot_on_freeze_day_counts_as_before() -> None:
    assert sn.choose_snapshot(["20260306180000", "20260310000000"], FREEZE)[0] == "20260306180000"


def test_falls_back_to_nearest_later_and_flags() -> None:
    ts, flag = sn.choose_snapshot(["20260102000000", "20260309000000", "20260320000000"], FREEZE)
    assert ts == "20260309000000"
    assert flag.startswith("R1 flag")


def test_old_snapshot_only_is_flagged() -> None:
    ts, flag = sn.choose_snapshot(["20260102000000"], FREEZE)
    assert ts == "20260102000000" and flag.startswith("R1 flag")


def test_thirty_days_is_inside_the_window() -> None:
    # 5 Feb 2026 is 29 days before 6 Mar; 4 Feb is 30 days
    assert sn.choose_snapshot(["20260204000000"], FREEZE) == ("20260204000000", "")


def test_no_snapshot() -> None:
    assert sn.choose_snapshot([], FREEZE) == (None, "no snapshot found")


def test_days_from_freeze() -> None:
    assert sn.days_from_freeze("20260309030358") == 3
    assert sn.days_from_freeze("20260204084953") == -30


def test_decode_body_handles_gzip_and_plain() -> None:
    import gzip
    assert sn.decode_body(gzip.compress("Ferrari HP".encode())) == "Ferrari HP"
    assert sn.decode_body(b"plain") == "plain"
