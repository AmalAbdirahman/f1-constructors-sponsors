# CLAUDE.md

## What this project is

"The F1 Financial Constructors' Championship 2026": each of the 11 F1 teams
gets a portfolio of its publicly listed sponsors, and teams are ranked by the
total return of that portfolio over the 2026 season. It's a light-hearted
index, published on GitHub Pages, built by a maths/statistics student as a
portfolio project. Honest methods and no overclaiming matter more than polish.

## Hard rules (never break these without the user saying so in this session)

1. **RULES.md is the rulebook and is frozen.** Never edit it to make results
   look better or code easier. If a rule is ambiguous or impossible to apply,
   stop and ask. Approved changes go in its changelog with the date and reason.
2. **No raw price data in git.** Raw downloads go in `data/raw/`, which is
   gitignored. Only derived returns, ranks and summary statistics are
   committed or published.
3. **No team logos, liveries or sponsor logos** anywhere in the repo or site.
4. **No causal language.** Don't write that sponsors "drove", "caused" or
   "benefited from" results. Every published page carries the
   not-financial-advice note.
5. **Every number in the site or README comes from code**, never typed in by
   hand. If a number in prose goes stale, regenerate it.
6. **Never silently fix data.** Every change to `data/ref/sponsors.csv` must
   say why in its `note` column. Report anomalies; don't smooth them away.
7. **Work one stage of PROMPTS.md at a time.** Stop at each checkpoint and
   summarise for the user. Don't start the next stage unasked.

## Stack and layout

- Python 3.11+, pandas, numpy, yfinance (fall back to Stooq where yfinance
  fails), plotly for charts (self-contained HTML), pytest.
- `data/ref/sponsors.csv`: the sponsor universe and the hand-maintained source
  of truth. Columns: `team, source_tier, tier, sponsor, status, issuer,
  ticker, note, snapshot_url` (snapshot_url added in Stage 2;
  empty for Ferrari and McLaren, which R1 cannot verify). Rows removed in
  Stage 2 are kept in `data/ref/removed_sponsors.csv` with the reason.
  `status` ∈ {listed, private, owner, series, state, check}.
  `tier` ∈ {title, top, other, supplier, owner_pu}.
- `data/ref/calendar.csv`: 2026 race calendar (round, name, race date, sprint
  flag), from an official source with its URL recorded.
- `data/raw/`: cached downloads (gitignored).
- `data/derived/`: committed outputs (team returns, ranks, checks).
- `src/f1fin/`: package code (`data.py`, `returns.py`, `rules.py`,
  `report.py`).
- `tests/`: pytest. The returns engine must have a hand-calculated test case.
- `docs/`: the GitHub Pages site (generated; don't hand-edit HTML).
- `Makefile`: `make data`, `make returns`, `make site`, `make test`,
  `make all`.

## Conventions

- Rules are referred to by number in code comments and notes (`# R4`).
- Dates are ISO format. Each market uses its own trading calendar. Never fill
  a price across a missing day to create a return.
- Total return in USD = (1 + local total return) × (1 + FX return) − 1.
  Compute it from USD-converted adjusted prices; don't add percentages.
- Cache every download. Respect rate limits (yfinance is unofficial and
  flaky). Retry with backoff, then report failures rather than skip them.
- Charts state the window, weighting and currency in the title or caption.
- When unsure whether something is a fact (a takeover date, a ticker change),
  look it up and put the source URL in the note. Don't guess.

## Tone for written output

Plain, precise, a bit playful about the F1 framing, never hype. Prefer "the
data can't distinguish these teams" over a confident ranking story.
