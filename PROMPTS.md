# PROMPTS.md: staged prompts for Claude Code

Run them in order, one per session or one at a time. Each ends with a
checkpoint: read the summary, look at the files, commit, then move on.
Stages 0–7 are the version to publish before the race. Stages 8+ come after.

---

## Stage 0: Repo setup

> Set up the repository as described in CLAUDE.md: the folder layout,
> `.gitignore` (including `data/raw/`), `pyproject.toml` with pandas, numpy,
> yfinance, plotly and pytest, an empty `src/f1fin` package, and a `Makefile`
> with the targets listed in CLAUDE.md (they can be stubs for now). Move
> `sponsors_draft.csv` to `data/ref/sponsors.csv`. Don't download any data.
> Checkpoint: show me the tree and stop.

**You:** commit RULES.md in this first commit, before any prices exist.

---

## Stage 1: Validate the tickers  ← run this next

> Read CLAUDE.md and RULES.md. Write `src/f1fin/check_tickers.py` and run it on
> `data/ref/sponsors.csv`, for every row where `status` is `listed` or
> `check` and `ticker` is not empty. Deduplicate by ticker first. For each
> ticker, using yfinance (cache raw responses in `data/raw/`):
>
> 1. Does it resolve? Record the long name, exchange, currency and quote type.
> 2. Does the long name plausibly match the `issuer` column? Use a fuzzy match
>    plus your judgement, and flag anything doubtful. Watch especially for
>    HP Inc. vs Hewlett Packard Enterprise, share classes, and ADRs where we
>    want the primary listing (R5).
> 3. Is there a price on or before the start date (6 March 2026), and up to
>    4 December 2026? Report the first and last available dates.
> 4. Gaps: any run of more than 5 trading days with no price.
> 5. Any one-day move in the adjusted close beyond ±25%, with the date. These
>    are probably corporate actions or data errors.
> 6. Splits and dividends in the window, as yfinance reports them.
> 7. Does the adjusted close differ from the close by an amount that matches
>    the dividends? Report a rough consistency check.
>
> Write `data/derived/ticker_check.csv` with one row per ticker: all of the
> above, a `result` column (pass / warn / fail) and a `suggested_fix` column.
> **Don't change sponsors.csv.** Suggestions only. If yfinance fails for a
> ticker, try Stooq and record which source worked.
>
> Checkpoint: give me a short table of every warn/fail with the reason and
> suggested fix, and the count of passes. Stop.

**You:** review the suggested fixes, apply the ones you agree with to
sponsors.csv with a note each, and rerun until there are no unexplained fails.

---

## Stage 1b: Resolve the `check` rows

> For each row in `data/ref/sponsors.csv` with `status == check`, find out
> with web search whether the sponsor (or, under R4, its majority parent) was
> publicly listed at the start date of 6 March 2026, and what the correct
> issuer and primary ticker are. For the corporate-action cases named in the
> notes (takeovers, mergers, spin-offs), find the completion date and terms
> and say which of R6 or R7 applies. Propose a new status, issuer, ticker and
> note, with a source URL, for each row in `data/derived/check_resolution.csv`.
> Don't edit sponsors.csv. Checkpoint: summary table. Stop.

---

## Stage 2: Point-in-time verification (R1, R2)

> For each team, find the Wayback Machine snapshot of the team's official
> partner page nearest to 6 March 2026, on or before it (R1). Compare its
> partner list and tier labels with sponsors.csv. Produce
> `data/derived/freeze_diff.csv` listing: partners missing from our table,
> partners in our table but not on the snapshot (likely joined later, so R6
> applies), and tier label differences. Add the snapshot URL for each team.
> Don't edit sponsors.csv. New sponsors need classifying and their tickers
> checking (rerun Stage 1 on them). Checkpoint: per-team summary. Stop.

---

## Stage 3: Calendar and data download

> Build `data/ref/calendar.csv` for the 2026 season from an official source
> (record the URL), including any cancelled or rescheduled rounds. Then write
> `src/f1fin/data.py` to download, and cache in `data/raw/`, adjusted and
> unadjusted daily prices for every main-index and Manufacturers' Cup ticker,
> the ACWI ETF, and daily FX to USD for every currency involved. Cover
> 2026-01-01 to the latest close. Run data-quality checks (coverage, gaps,
> stale prices, extreme moves) and write a report to
> `data/derived/data_quality.md`. Checkpoint: the report. Stop.

---

## Stage 4: Returns engine and tests

> Write `src/f1fin/returns.py` implementing RULES.md exactly: USD and
> local-currency total returns per stock over the window, buy-and-hold
> equal-weighted and tier-weighted team portfolios (with empty-tier
> redistribution), the R7 cash treatment, R8 flags, the Manufacturers' Cup
> table, and the ACWI benchmark. Also produce the daily cumulative team
> return series for charting. Write pytest tests including: a hand-worked
> 3-stock, 2-currency example; equal-weight buy-and-hold equalling the mean
> of constituent returns; tier redistribution when a tier is empty; and R7
> cash after a takeover. Write `data/derived/standings.csv`. Checkpoint: test
> results and the standings table. Stop.

---

## Stage 5: Minimal site

> Build the GitHub Pages site in `docs/` from code (`make site`). One page,
> with:
> 1. The standings table: rank, team, equal-weighted USD total return,
>    tier-weighted (where tiers are verified), number of listed issuers, R8
>    asterisks.
> 2. A cumulative return race chart with race weekends shaded and ACWI drawn
>    as a dashed "Safety Car" line.
> 3. The Manufacturers' Cup as a small separate table.
> 4. A methods section that summarises RULES.md and links to it, plus a "What
>    this does not show" section and the not-financial-advice note.
> 5. A downloadable CSV of derived returns (no raw prices).
>
> Team colours must not copy liveries; use one neutral, colour-blind-safe
> palette. No logos. Label the results provisional, as of the 4 December
> close. Checkpoint: screenshot or describe the page. Stop.

---

## Stage 6: Pre-publish audit (fresh session)

> Act as a sceptical reviewer who hasn't seen this code. Check that the site
> numbers can be reproduced with `make all` from a clean clone (with network
> access), that every rule in RULES.md is implemented and tested or explicitly
> marked not yet implemented, that there's no raw price data in git history,
> no logos, and no causal language. List problems by severity. Don't fix
> anything yet.

---

## Stage 7: Chequered flag (Monday 7 December, after the US close)

> Extend the window to the 7 December close, rerun `make all`, relabel the
> site from "provisional" to "final", and add a one-line note of any rank
> changes since the provisional table. Checkpoint: diff of standings.

---

## After the race

### Stage 8: Financial Grand Prix points table
> Treat each interval between consecutive races (close before race N to close
> before race N+1) as a round. Rank teams by equal-weighted portfolio return
> within each round and award 25-18-15-12-10-8-6-4-2-1. Produce the
> points table, a cumulative points chart, and a comparison with the
> total-return ranking. Explain any disagreements between the two.

### Stage 9: Multiverse
> Enumerate the specification grid: weighting {EW, tier} × currency {USD,
> local} × window {season, calendar YTD} × parent rule {strict R4, lenient} ×
> owners {excluded, included} × rebalancing {buy-and-hold, monthly}. Compute
> every team's rank in each specification. Show each team's rank distribution
> and the share of specifications it wins. Commit the grid definition before
> running it.

### Stage 10: Random-portfolio null and "composure" award
> Pool every main-index issuer across all teams. For each team with n
> issuers, draw 10,000 random n-stock equal-weighted portfolios from the pool
> and report the team's percentile for total return, max drawdown and
> information ratio against ACWI. The "composure" award goes on percentile,
> not raw volatility, so number of sponsors doesn't decide it.

### Stage 11: Attribution
> Break each team's excess return over ACWI into sector allocation, country
> allocation, currency and selection (Brinson-style, using GICS sector and
> country of listing). Write up the result in plain language, in the
> "the data can't distinguish" tone.

### Stage 12: Event study (write the pre-registration first)
> Before touching returns: write `analysis/event_study_prereg.md` with one
> primary hypothesis (pooled slope of the first-trading-day abnormal return
> on race-result surprise = finish minus grid), the abnormal return model
> (market model against ACWI, 120-day estimation window excluding event
> days), the event-day definition for each exchange (watch Tadawul's Sunday
> trading and Asian Monday opens), inference (permutation of surprises across
> teams within each race weekend, standard errors clustered by date), the
> minimum detectable effect from a power calculation, and Ferrari N.V. as a
> positive control. Commit it. Then implement it and report the primary
> result in full, labelling everything else exploratory.

### Stage 13: Bayesian hierarchical alpha
> Fit a hierarchical model of daily team excess returns over ACWI with
> partially pooled team alphas (PyMC or NumPyro). Report posterior alphas,
> P(rank = 1) for each team, and a plot showing how much the thin portfolios
> are pulled towards the field average. Run prior predictive checks and state
> the priors.
