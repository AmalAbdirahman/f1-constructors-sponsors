# Rulebook: F1 Financial Constructors' Championship 2026

Version 1.0. **Commit this file before any price data is downloaded.** The commit
timestamp records that the rules came before the numbers. They are not fully
blind: the author already knew roughly how markets moved in 2026. The
multiverse analysis (see PROMPTS.md) exists to show how much the results
depend on these choices.

Any change after the first commit goes in the changelog at the bottom, with
the date and the reason. The original wording is never deleted.

## Scoring window

- **Start:** the last close on or before Friday 6 March 2026, the trading day
  before the first race of the season (Australian GP). Each stock uses its own
  market's last close on or before that date. This matters for Tadawul, which
  trades Sunday to Thursday.
- **Provisional finish:** the last close on or before Friday 4 December 2026,
  the final close before the Abu Dhabi GP.
- **Final finish ("chequered flag"):** the close on Monday 7 December 2026.

## Who counts as a sponsor

**R1. Source and freeze date.** A team's partners are the ones on its own
partner page in the Wayback Machine snapshot nearest to the start date, on or
before it. If there is no snapshot within 30 days, use the nearest later one
and flag the team. Every sponsor row records its snapshot URL.

**R2. Tiers come from the team's own labels.** The title partner is the
company named in the FIA entry name. "Top tier" is the highest tier below
title on the team's page (Principal, Premium, Major, etc.). Everything else is
"other". Technical suppliers and licensees count as "other". If the team page
has no separate top tier, the team has no top tier, and nobody's judgement
replaces it.

**R3. Owners and power-unit suppliers are excluded from the main index.**
These are companies that own the team (any stake, including affiliates of the
owners) and power-unit manufacturers. They appear in a separate
"Manufacturers' Cup" table. The constructor's own name in the entry name is
not a sponsor. A *different* company named in the entry name is the title
partner, even if it is a carmaker (Toyota at Haas).

**R4. Look-through to parent companies goes upwards only.** A private sponsor
counts through a listed parent only if the parent owns a majority of it, or
the sponsoring brand is the parent's own brand. Listed subsidiaries or
affiliates of a private or state-owned sponsor are never used. Co-title
partners with separate listed parents share the title weight equally.

**R5. One issuer, one line.** Use each issuer's primary listing, in local
currency, once per team, even if several of its brands sponsor the team. For
companies with several share classes, use the most liquid class. ADRs are not
used.

**R6. Joiners and leavers.** Sponsors that join after the freeze are excluded
from the main index. Sponsors that leave stay in (buy-and-hold). Sponsors that
were private at the freeze and listed later are excluded.

**R7. Takeovers and delistings.** A sponsor taken over for cash becomes cash
at the deal price from the completion date (0% return afterwards). One taken
over for shares follows the acquirer's shares at the exchange ratio.

**R8. Thin teams.** A team with fewer than 3 listed issuers in the main index
is shown with an asterisk and the label "Did not qualify". Its list is never
padded.

**R9. Exclusions.** F1-level partners (series sponsors, the tyre supplier,
race-title sponsors) are excluded unless the team itself lists them. Pirelli
is always excluded. Government bodies, universities, non-profits and law or
accounting partnerships are not investable and are excluded.

## Returns

- **Total return** includes dividends, using dividend-adjusted closes (the
  same adjustment as the provider's adjusted close). Dividends are gross. The
  benchmark ETF is net of fees and withholding tax, which is a small,
  documented mismatch.
- **Currency:** every price is converted to USD at that day's FX close before
  computing returns. A local-currency version is also reported.
- **Equal-weighted (headline):** buy-and-hold from equal weights at the start,
  with no rebalancing. Over the window this equals the mean of the
  constituents' total returns.
- **Tier-weighted:** buy-and-hold from budget shares at the start: title 40%,
  top tier 40%, other 20%, each split equally within the tier. If a tier is
  empty, its share is redistributed to the other tiers in proportion to their
  shares. Only for teams whose tiers are verified under R2.
- **Benchmark ("Safety Car"):** the iShares MSCI ACWI ETF (ACWI), total
  return in USD. Rankings are on raw total return. Subtracting one shared
  benchmark doesn't change the order, so excess return is a display
  convenience only.

## What this is not

This is a light-hearted index. It makes no causal claims about sponsorship and
race results, and it is not financial advice. It publishes derived returns
only: no raw price data, team logos or liveries.

## Changelog

- v1.0 (2026-12-04): first version.
