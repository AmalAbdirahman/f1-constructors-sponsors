"""Every rule in RULES.md is tested, explicitly not implemented, or explicitly
checked by hand (data decisions recorded with sources). Stage 6 audit."""
import importlib
import re
from pathlib import Path

from f1fin import returns as rt

ROOT = Path(__file__).resolve().parents[1]

TESTED = {
    "R1": ["test_snapshots.test_picks_nearest_on_or_before_freeze",
           "test_snapshots.test_falls_back_to_nearest_later_and_flags",
           "test_sponsors_data.test_r1_r6_snapshots_on_or_before_freeze_except_flagged"],
    "R2": ["test_freeze.test_tier_from_label_only_highest_ranked_tier_is_top",
           "test_returns.test_team_lines_r5_a2",
           "test_returns.test_team_row_r8_threshold_and_unverified_tiers"],
    "R3": ["test_sponsors_data.test_r3_a5_owners_never_in_main_index"],
    "R5": ["test_returns.test_team_lines_r5_a2",
           "test_sponsors_data.test_r5_one_ticker_per_issuer_per_team"],
    "R6": ["test_sponsors_data.test_r1_r6_snapshots_on_or_before_freeze_except_flagged",
           "test_returns.test_buy_and_hold_drifts_weights_no_rebalancing"],
    "R7": ["test_returns.test_cash_takeover"],
    "R8": ["test_returns.test_team_row_r8_threshold_and_unverified_tiers"],
    "R9": ["test_sponsors_data.test_r9_series_state_and_pirelli_excluded"],
    "A2": ["test_returns.test_team_lines_r5_a2"],
    "A3": ["test_returns.test_cash_takeover",
           "test_returns.test_cash_in_usd_moves_with_fx_for_foreign_deal"],
    "A5": ["test_sponsors_data.test_r3_a5_owners_never_in_main_index"],
    "A6": ["test_sponsors_data.test_a6_cup_one_row_per_owner_ticker_ranked"],
    "A7": ["test_sponsors_data.test_a7_final_finish_is_last_close_on_or_before_7_december"],
    "A8": ["test_returns.test_hand_worked_portfolios"],
    "A9": ["test_returns.test_a9_stopped_trading_detected_and_carried"],
    # Returns section
    "Total return": ["test_returns.test_tr_from_dividends_provider_formula",
                     "test_returns.test_choose_tr_rebuilds_when_provider_underapplies"],
    "Currency": ["test_returns.test_hand_worked_stock_returns",
                 "test_returns.test_fx_asof_never_looks_forward_and_has_a_limit"],
    "Equal-weighted": ["test_returns.test_equal_weight_buy_and_hold_equals_mean"],
    "Tier-weighted": ["test_returns.test_tier_redistribution_empty_top",
                      "test_returns.test_tier_redistribution_empty_title"],
    "Window": ["test_returns.test_start_uses_last_close_on_or_before_and_r6"],
}

# Decisions about which company a sponsor maps to. They are made per row by a
# person, with a source in the note or in data/derived/freeze_resolution.csv,
# and cannot be checked by code.
HAND_CHECKED = {
    "R4": "look-through to majority parents or own brands (sponsors.csv issuer column)",
    "A1": "ADR-only issuers: Arm (ARM), Stage 1b ruling in sponsors.csv",
    "A4": "brand owner fixed at the freeze: Glasurit, CommScope rows",
    "A10": "licensed products: HUGO Eyewear (Safilo), PUBG MOBILE (Tencent) rows",
}

PARTLY_NOT_IMPLEMENTED = {"R7": "R7 (shares)", "A3": "A3 (mixed)", "A9": "A9 (cancelled)"}


def rule_ids() -> set[str]:
    text = (ROOT / "RULES.md").read_text(encoding="utf-8")
    return set(re.findall(r"^\*\*([RA]\d+)[. ]", text, flags=re.M))


def test_every_rule_is_tested_or_declared() -> None:
    ids = rule_ids()
    assert len(ids) == 19  # R1-R9, A1-A10
    covered = set(TESTED) | set(HAND_CHECKED)
    assert ids <= covered, sorted(ids - covered)


def test_named_tests_exist() -> None:
    for names in TESTED.values():
        for n in names:
            mod, fn = n.split(".")
            assert hasattr(importlib.import_module(mod), fn), n


def test_partial_rules_list_their_missing_part() -> None:
    for key in PARTLY_NOT_IMPLEMENTED.values():
        assert key in rt.NOT_IMPLEMENTED
