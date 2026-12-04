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

## Amendments (v1.1)

Each amendment fills a gap or settles an ambiguity in the rule it names,
where the v1.0 wording above could not be applied as written. Where an
amendment and the v1.0 text differ, the amendment applies. They were decided
after the ticker checks (Stages 1 and 1b) and before any window or portfolio
return was computed. They are not blind: the author had seen ticker-level
data checks (including some large one-day moves) and knew which sponsors each
choice affects. The multiverse analysis can vary them.

**A1 (R5). ADR-only issuers.** If an issuer's only equity listing is a
depositary receipt, that receipt is used. *Reason:* Arm Holdings trades only
as Nasdaq ADSs; v1.0 would have dropped it on a listing technicality.

**A2 (R2, R5). One issuer in several tiers.** When R5 merges several brands
of one issuer into one line, the line takes the highest tier any of them
holds. *Reason:* Aramco (title) and Valvoline (other) at Aston Martin; Cisco
(top) and Splunk (other) at McLaren.

**A3 (R7). Cash after a takeover.** A sponsor taken over for cash keeps its
market price while its shares still trade, and becomes cash at the deal price
from its last trading day. The cash stays in the deal currency: 0% return in
local currency, while its USD return still moves with FX. A deal paid partly
in cash and partly in shares is split by value at the deal terms. *Reason:*
v1.0 did not say what "completion" means when control passes before
delisting (Iveco), or how cash behaves in USD.

**A4 (R1, R4). Brand ownership is fixed at the freeze.** A sponsoring brand
maps to the company that owned it on the start date. If the brand is sold
during the season, the sponsor stays with that company (buy-and-hold, as for
R6 leavers). *Reason:* Glasurit (BASF Coatings sold to Carlyle on 30 June
2026) and CommScope (name sold to Amphenol in January 2026).

**A5 (R3). Affiliates of owners.** An affiliate of an owner is a company that
holds at least 20% of the owner, is at least 20% held by the owner, or shares
with the owner a shareholder holding at least 20% of each. *Reason:* v1.0
set no threshold. *Effect:* Iveco (27% held by Exor, Ferrari's largest
shareholder, at the freeze) moves to the Manufacturers' Cup.

**A6 (R3). Manufacturers' Cup.** One row per listed owner or power-unit
manufacturer, ranked by its own total return over the window, with the teams
it owns or supplies shown beside it. *Reason:* v1.0 named the table without
defining it.

**A7 (Scoring window). Final finish.** The final finish is each market's last
close on or before Monday 7 December 2026. *Reason:* same wording as the
start and provisional finish, for markets closed that day.

**A8 (Returns). Local-currency version.** The local-currency team return
applies the same weights to each stock's local-currency total return, with no
FX. *Reason:* "local currency" is undefined for a mixed-currency portfolio.

**A9 (R7). Delisting without a takeover.** A sponsor removed from its
exchange for any other reason keeps the price of the venue where it still
trades (for example OTC). If it stops trading altogether it is carried at its
last traded price and flagged; if its shares are cancelled in insolvency its
return is -100%. *Reason:* Perfect Moment (moved to OTC in June 2026) and
Ambipar (in judicial recovery).

**A10 (R4). Licensed products.** When the sponsoring product is made or
published under licence, the sponsor is the company that makes or publishes
it, not the owner of the brand. *Reason:* HUGO Eyewear (made by Safilo under
licence from Hugo Boss) and PUBG MOBILE (published by Tencent; IP owned by
Krafton).

## Changelog

- v1.0 (2026-12-04): first version.
- v1.1 (2026-12-04): amendments A1-A10 added, approved by the author after
  Stage 1b and before any returns were computed; the reason is given with
  each. The v1.0 wording above is unchanged.
