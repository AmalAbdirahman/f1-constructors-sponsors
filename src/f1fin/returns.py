"""Stage 4: returns engine. Implements RULES.md v1.1.

Run:  python -m f1fin.returns [--finish provisional|final]
Reads data/ref/sponsors.csv, data/derived/data_universe.csv and the raw cache
from Stage 3 (data/raw/, gitignored). Writes derived returns only:
  data/derived/standings.csv          team table (headline: equal-weighted, USD)
  data/derived/stock_returns.csv      one row per team line (issuer)
  data/derived/manufacturers_cup.csv  A6
  data/derived/team_daily.csv         daily cumulative team returns (charts)
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from f1fin.data import (fetch_fx, fetch_prices, fx_symbol, major_currency, usd_per_unit)

ROOT = Path(__file__).resolve().parents[2]
SPONSORS = ROOT / "data" / "ref" / "sponsors.csv"
UNIVERSE = ROOT / "data" / "derived" / "data_universe.csv"
DERIVED = ROOT / "data" / "derived"

START = pd.Timestamp("2026-03-06")  # RULES: last close on or before
FINISH = {"provisional": pd.Timestamp("2026-12-04"),  # RULES: provisional finish
          "final": pd.Timestamp("2026-12-07")}  # A7: last close on or before
BENCHMARK = "ACWI"  # RULES: Safety Car

BUDGET = {"title": 0.40, "top": 0.40, "other": 0.20}  # RULES: tier-weighted
TIER_RANK = {"title": 0, "top": 1, "other": 2}  # A2: highest tier wins
R8_MIN = 3  # R8: fewer listed issuers than this -> "Did not qualify"
ADJ_TOL = 0.005  # 50 bp: provider Adj Close vs its own Close+Dividends (Stage 1)
FX_MAX_STALE_DAYS = 4  # FX as-of lookup for a stock date (e.g. Tadawul Sunday)

# R2: teams whose tiers could not be verified at the freeze (Stage 2, author
# decision): no tier-weighted figure.
TIERS_UNVERIFIED = {"Ferrari", "McLaren"}

# R7 / A3: cash takeovers. Price while the shares trade; deal price in the deal
# currency from the last trading day.
TAKEOVERS = {
    "CFLT": {"last_trading_day": pd.Timestamp("2026-03-16"), "cash": 31.0, "currency": "USD",
             "source": "https://newsroom.ibm.com/2026-03-17-ibm-completes-acquisition-of-confluent,"
                       "-making-real-time-data-the-engine-of-enterprise-ai-and-agents"},
}

# FX that cannot be taken from Yahoo. SAR: every Yahoo SAR symbol wanders
# 3.61-3.79 with daily moves up to 4% (Stage 4 check; data_quality.md), while
# the riyal stayed pegged at 3.75 per USD (SAMA). A second source
# (fawazahmed0 currency-api, 5 Mar and 16 Jun 2026) also gives 3.75. So SAR
# converts at the official peg: 0% FX return.
FX_FIXED = {"SAR": {"usd_per_unit": 1 / 3.75,
                    "note": "FX: SAR at the official 3.75 peg (Yahoo SAR series fails the peg check)",
                    "source": "https://sama.gov.sa/en-US/News/Pages/news-557.aspx"}}

# A6: power-unit supply in 2026 (display only, beside each Cup row).
# https://www.autosport.com/f1/news/which-engine-will-each-f1-team-use-in-2026/10788570/
PU_SUPPLY = {
    "Mercedes-Benz Group": ["Mercedes", "McLaren", "Williams", "Alpine"],
    "Ferrari N.V.": ["Ferrari", "Haas", "Cadillac"],
    "Honda Motor": ["Aston Martin"],
    "Ford Motor": ["Red Bull", "Racing Bulls"],
    "Volkswagen AG": ["Audi"],
}


# ---------- pure helpers (unit-tested) ----------

def tr_from_dividends(close: pd.Series, dividends: pd.Series) -> pd.Series:
    """Total-return index with the provider's adjustment: on an ex-date,
    r_t = Close_t / (Close_{t-1} - D_t) - 1. Index starts at 1."""
    c = close.dropna()
    d = dividends.reindex(c.index).fillna(0.0)
    r = c / (c.shift(1) - d) - 1.0
    return (1.0 + r.fillna(0.0)).cumprod()


def tr_from_adj(adj: pd.Series) -> pd.Series:
    a = adj.dropna()
    return a / a.iloc[0]


def choose_tr(close: pd.Series, adj: pd.Series, dividends: pd.Series,
              tol: float = ADJ_TOL) -> tuple[pd.Series, str, float]:
    """Provider Adj Close, unless it disagrees with the provider's own Close and
    Dividends by more than `tol` over the series (then rebuilt, and flagged)."""
    a = tr_from_adj(adj)
    b = tr_from_dividends(close, dividends).reindex(a.index)
    gap = float(abs(a.iloc[-1] / b.iloc[-1] - 1.0))
    if gap > tol:
        return tr_from_dividends(close, dividends), "rebuilt from Close+Dividends", gap
    return a, "provider Adj Close", gap


def apply_cash_takeover(tr: pd.Series, close: pd.Series, last_day: pd.Timestamp,
                        cash: float, until: pd.Timestamp) -> pd.Series:
    """R7/A3: the holding is worth the deal price from the last trading day.
    Shares held = TR index / Close on the day before; value = shares x cash.
    Extended on weekdays to `until` (cash does not trade, so it has no calendar)."""
    before = tr[tr.index < last_day]
    shares = before.iloc[-1] / close.dropna()[close.dropna().index < last_day].iloc[-1]
    after = pd.bdate_range(last_day, until)
    return pd.concat([before, pd.Series(shares * cash, index=after)])


def asof(series: pd.Series, day: pd.Timestamp) -> tuple[pd.Timestamp | None, float]:
    """Last value on or before `day` (never later)."""
    s = series.dropna()
    s = s[s.index <= day]
    return (s.index[-1], float(s.iloc[-1])) if len(s) else (None, float("nan"))


def fx_on(fx: pd.Series, day: pd.Timestamp, max_stale: int = FX_MAX_STALE_DAYS) -> float:
    d, v = asof(fx, day)
    if d is None or (day - d).days > max_stale:
        raise ValueError(f"no FX within {max_stale} days of {day.date()}")
    return v


def to_usd(local: pd.Series, fx_usd_per_unit: pd.Series | None) -> pd.Series:
    """USD value index: local value x that day's FX close (USD per unit).
    USD return = (1 + local) x (1 + FX) - 1 follows from the ratio."""
    if fx_usd_per_unit is None:
        return local.copy()
    return pd.Series([v * fx_on(fx_usd_per_unit, d) for d, v in local.items()], index=local.index)


def window_return(index: pd.Series, start: pd.Timestamp, end: pd.Timestamp
                  ) -> tuple[float, pd.Timestamp, pd.Timestamp]:
    d0, v0 = asof(index, start)
    d1, v1 = asof(index, end)
    if d0 is None:
        raise ValueError("no value on or before the start (R6: not listed at the freeze)")
    return v1 / v0 - 1.0, d0, d1


def tier_weights(tiers: dict[str, str], budget: dict[str, float] = BUDGET) -> dict[str, float]:
    """RULES tier weights: budget split equally within each tier; an empty
    tier's budget goes to the non-empty tiers in proportion to their budgets."""
    present = {t for t in tiers.values()}
    live = {t: b for t, b in budget.items() if t in present}
    total = sum(live.values())
    out = {}
    for line, t in tiers.items():
        n = sum(1 for x in tiers.values() if x == t)
        out[line] = live[t] / total / n
    return out


def equal_weights(lines: list[str]) -> dict[str, float]:
    return {line: 1.0 / len(lines) for line in lines}


def portfolio_return(returns: dict[str, float], weights: dict[str, float]) -> float:
    """Buy-and-hold from the start weights, no rebalancing: sum of w_i R_i."""
    return float(sum(weights[k] * returns[k] for k in weights))


def portfolio_daily(indexes: dict[str, pd.Series], weights: dict[str, float],
                    start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
    """Daily cumulative return of the buy-and-hold portfolio. Each holding is
    valued at its latest close on or before each date (holdings are not
    traded on a market holiday; no price is invented for a return)."""
    cols = {}
    for k, s in indexes.items():
        s = s.dropna()
        _, v0 = asof(s, start)
        cols[k] = (s[(s.index > start) & (s.index <= end)] / v0)
    frame = pd.DataFrame(cols).sort_index()
    frame.loc[start] = 1.0
    frame = frame.sort_index().ffill()
    w = pd.Series(weights)
    return (frame[w.index] * w).sum(axis=1) - 1.0


def team_lines(sponsors: pd.DataFrame) -> pd.DataFrame:
    """Main-index lines: listed sponsors, one line per issuer per team (R5),
    tier = highest held (A2; supplier counts as other, R2)."""
    s = sponsors[(sponsors.status == "listed") & (sponsors.ticker != "")].copy()
    s["tier_r2"] = s.tier.replace({"supplier": "other"})
    rows = []
    for (team, issuer), g in s.groupby(["team", "issuer"], sort=True):
        tickers = sorted(set(g.ticker))
        if len(tickers) != 1:
            raise ValueError(f"{team}/{issuer}: several tickers {tickers} (R5 wants one)")
        tier = min(g.tier_r2, key=lambda t: TIER_RANK[t])
        rows.append({"team": team, "issuer": issuer, "ticker": tickers[0], "tier": tier,
                     "sponsors": "; ".join(sorted(g.sponsor))})
    return pd.DataFrame(rows)


# ---------- per-stock series ----------

def stock_series(ticker: str, end: pd.Timestamp, uni: pd.DataFrame, fx: dict[str, pd.Series]
                 ) -> dict:
    """Local TR index, USD value index, and flags for one ticker."""
    info, hist = fetch_prices(ticker)
    h = hist.copy()
    flags = []
    pending = h[h["Close"].isna() & (h.index <= end)]
    published = h.dropna(subset=["Close"])
    if len(pending) and pending.index[-1] > published.index[-1]:
        flags.append(f"close for {pending.index[-1].date()} not yet published; "
                     f"return runs to {published.index[-1].date()}")
    h = published
    tr, method, gap = choose_tr(h["Close"], h["Adj Close"], h["Dividends"])
    if method != "provider Adj Close":
        flags.append(f"{method} (provider Adj Close off by {gap:.2%})")
    if ticker in TAKEOVERS:
        t = TAKEOVERS[ticker]
        tr = apply_cash_takeover(tr, h["Close"], t["last_trading_day"], t["cash"], end)
        flags.append(f"R7/A3: cash at {t['cash']} {t['currency']} from "
                     f"{t['last_trading_day'].date()}")
    # Only the window matters (ratios are unaffected); keep two weeks before the
    # start so the start value is the last close on or before it.
    tr = tr[tr.index >= START - pd.Timedelta(days=14)]
    ccy = uni.set_index("ticker").loc[ticker].price_ccy
    if ticker in TAKEOVERS and TAKEOVERS[ticker]["currency"] != ccy:
        raise NotImplementedError("A3 cash in a currency other than the listing currency")
    usd = to_usd(tr, None if ccy == "USD" else fx[ccy])
    if ccy in FX_FIXED:
        flags.append(FX_FIXED[ccy]["note"])
    return {"local": tr, "usd": usd, "ccy": ccy, "method": method, "flags": flags,
            "fx": fx.get(ccy)}


def load_fx(uni: pd.DataFrame) -> dict[str, pd.Series]:
    out = {}
    for ccy in sorted(set(uni.price_ccy.dropna()) - {"USD", ""}):
        if ccy in FX_FIXED:
            days = pd.bdate_range(START - pd.Timedelta(days=30), max(FINISH.values()), freq="C",
                                  weekmask="Mon Tue Wed Thu Fri Sun")
            out[ccy] = pd.Series(FX_FIXED[ccy]["usd_per_unit"], index=days)
            continue
        sym, inv = fx_symbol(ccy)
        out[ccy] = usd_per_unit(fetch_fx(sym)["Close"], inv).dropna()
    return out


# ---------- driver ----------

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--finish", choices=list(FINISH), default="provisional")
    args = ap.parse_args()
    end = FINISH[args.finish]

    sponsors = pd.read_csv(SPONSORS, dtype=str, keep_default_na=False)
    uni = pd.read_csv(UNIVERSE, dtype=str, keep_default_na=False)
    fx = load_fx(uni)
    cache: dict[str, dict] = {}

    def series(t: str) -> dict:
        if t not in cache:
            cache[t] = stock_series(t, end, uni, fx)
        return cache[t]

    # per line
    lines = team_lines(sponsors)
    stock_rows = []
    for r in lines.itertuples():
        s = series(r.ticker)
        loc, d0, d1 = window_return(s["local"], START, end)
        usd, _, _ = window_return(s["usd"], START, end)
        stock_rows.append({"team": r.team, "issuer": r.issuer, "ticker": r.ticker,
                           "tier": r.tier, "sponsors": r.sponsors, "currency": s["ccy"],
                           "start_date": d0.date(), "end_date": d1.date(),
                           "tr_local": loc, "fx_return": (1 + usd) / (1 + loc) - 1,
                           "tr_usd": usd, "method": s["method"], "flags": "; ".join(s["flags"])})
    stocks = pd.DataFrame(stock_rows)

    # benchmark
    b = series(BENCHMARK)
    bench, b0, b1 = window_return(b["usd"], START, end)

    # teams
    team_rows, daily = [], {}
    for team, g in stocks.groupby("team", sort=True):
        keys = list(g.issuer)
        ret_usd = dict(zip(keys, g.tr_usd))
        ret_loc = dict(zip(keys, g.tr_local))
        ew = equal_weights(keys)
        row = {"team": team, "n_issuers": len(keys),
               "qualified": len(keys) >= R8_MIN,
               "ew_usd": portfolio_return(ret_usd, ew),
               "ew_local": portfolio_return(ret_loc, ew)}
        if team in TIERS_UNVERIFIED:
            row.update(tw_usd=np.nan, tw_local=np.nan,
                       tiers="not verified under R2 (no archived partner list at the freeze)")
        else:
            tw = tier_weights(dict(zip(keys, g.tier)))
            row.update(tw_usd=portfolio_return(ret_usd, tw), tw_local=portfolio_return(ret_loc, tw),
                       tiers=", ".join(f"{t}: {(g.tier == t).sum()}" for t in BUDGET))
        row["n_flagged_lines"] = int((g["flags"] != "").sum())
        team_rows.append(row)
        daily[team] = portfolio_daily({k: series(t)["usd"] for k, t in zip(keys, g.ticker)},
                                      ew, START, end)
    daily["ACWI (Safety Car)"] = portfolio_daily({"ACWI": b["usd"]}, {"ACWI": 1.0}, START, end)

    st = pd.DataFrame(team_rows).sort_values("ew_usd", ascending=False, ignore_index=True)
    st.insert(0, "position", range(1, len(st) + 1))
    st["label"] = np.where(st.qualified, "", "* Did not qualify (R8)")
    st["excess_vs_acwi"] = st.ew_usd - bench  # display only (RULES)
    st["window"] = f"{START.date()} to {end.date()} ({args.finish})"
    bench_row = {"position": "", "team": "ACWI (Safety Car)", "ew_usd": bench,
                 "window": f"{b0.date()} to {b1.date()}"}
    st = pd.concat([st, pd.DataFrame([bench_row])], ignore_index=True)
    for c in ["n_issuers", "n_flagged_lines"]:
        st[c] = st[c].astype("Int64")
    # consistency: each daily series ends at the team's buy-and-hold return
    for team in daily:
        want = bench if team.startswith("ACWI") else st.set_index("team").loc[team, "ew_usd"]
        assert abs(daily[team].iloc[-1] - want) < 1e-9, (team, daily[team].iloc[-1], want)

    # Manufacturers' Cup (A6)
    owners = sponsors[(sponsors.status == "owner") & (sponsors.ticker != "")]
    cup_rows = []
    for (issuer, ticker), g in owners.groupby(["issuer", "ticker"], sort=True):
        s = series(ticker)
        usd, d0, d1 = window_return(s["usd"], START, end)
        loc, _, _ = window_return(s["local"], START, end)
        owns = sorted(set(g.team))
        cup_rows.append({"issuer": issuer, "ticker": ticker, "currency": s["ccy"],
                         "tr_usd": usd, "tr_local": loc,
                         "teams_owned_or_affiliated": ", ".join(owns),
                         "pu_supplied_to": ", ".join(PU_SUPPLY.get(issuer, [])),
                         "start_date": d0.date(), "end_date": d1.date(),
                         "flags": "; ".join(s["flags"])})
    cup = pd.DataFrame(cup_rows).sort_values("tr_usd", ascending=False, ignore_index=True)
    cup.insert(0, "position", range(1, len(cup) + 1))

    DERIVED.mkdir(parents=True, exist_ok=True)
    st.to_csv(DERIVED / "standings.csv", index=False, float_format="%.6f")
    stocks.to_csv(DERIVED / "stock_returns.csv", index=False, float_format="%.6f")
    cup.to_csv(DERIVED / "manufacturers_cup.csv", index=False, float_format="%.6f")
    pd.DataFrame(daily).to_csv(DERIVED / "team_daily.csv", float_format="%.6f",
                               index_label="date")
    show = st[["position", "team", "n_issuers", "ew_usd", "ew_local", "tw_usd", "tw_local",
               "excess_vs_acwi", "n_flagged_lines", "label"]].copy()
    for c in ["ew_usd", "ew_local", "tw_usd", "tw_local", "excess_vs_acwi"]:
        show[c] = show[c].map(lambda x: "" if pd.isna(x) else f"{x:+.2%}")
    print(show.astype(object).fillna("").to_string(index=False))
    print()
    print(cup[["position", "issuer", "ticker", "tr_usd", "teams_owned_or_affiliated",
               "pu_supplied_to"]].to_string(index=False, float_format=lambda x: f"{x:+.2%}"))


if __name__ == "__main__":
    main()
