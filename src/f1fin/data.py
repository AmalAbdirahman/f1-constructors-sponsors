"""Stage 3: download and cache daily prices (adjusted and unadjusted, with
dividends and splits) for every main-index and Manufacturers' Cup ticker, the
ACWI benchmark, and daily FX to USD; then run data-quality checks.

Run:  python -m f1fin.data [--refresh]
Raw downloads are cached in data/raw/prices/ and data/raw/fx/ (gitignored,
CLAUDE.md rule 2). Writes data/derived/data_universe.csv (tickers and
currencies, no prices) and data/derived/data_quality.md (summary checks only).
"""
from __future__ import annotations

import argparse
import io
import json
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from f1fin.check_tickers import (GAP_DAYS, MOVE_LIMIT, _retry, _safe, find_gaps,
                                 local_dates, move_is_confirmed, weekmask_for)

ROOT = Path(__file__).resolve().parents[2]
SPONSORS = ROOT / "data" / "ref" / "sponsors.csv"
RAW_PX = ROOT / "data" / "raw" / "prices"
RAW_FX = ROOT / "data" / "raw" / "fx"
UNIVERSE_OUT = ROOT / "data" / "derived" / "data_universe.csv"
REPORT = ROOT / "data" / "derived" / "data_quality.md"

FETCH_FROM = "2026-01-01"  # Stage 3: cover 2026-01-01 to the latest close
START = pd.Timestamp("2026-03-06")  # RULES: start (last close on or before)
PROVISIONAL = pd.Timestamp("2026-12-04")  # RULES: provisional finish
FINISH = {"provisional": PROVISIONAL,
          "final": pd.Timestamp("2026-12-07")}  # A7: last close on or before
# A finish day is "settled" once every close for it is final. The last markets
# to close are New York equities (21:00 UTC) and spot FX, which Yahoo keeps
# updating until the New York 17:00 roll (22:00 UTC in December). Allow a margin
# for Yahoo publishing late closes. Stage 6 found a build at 21:46 UTC used
# intraday FX and an unsettled Mexico close.
SETTLE_LAG = pd.Timedelta(hours=26)  # finish day 00:00 UTC + 26h = next day 02:00 UTC
BENCHMARK = "ACWI"  # RULES: Safety Car

STALE_DAYS = 5  # identical closes on this many consecutive trading days or more
FX_MOVE_LIMIT = 0.05  # a one-day FX move beyond 5% is checked by hand
# Yahoo quotes some markets in minor units: divide by the factor (CLAUDE.md, LSE note)
MINOR_UNITS = {"GBp": ("GBP", 100.0), "GBX": ("GBP", 100.0), "ZAc": ("ZAR", 100.0),
               "ILA": ("ILS", 100.0)}
# Pairs Yahoo quotes as USD per unit; every other currency is fetched as
# USD{ccy}=X (units per USD) and inverted in Stage 4.
QUOTED_PER_USD_UNIT = {"EUR", "GBP", "AUD", "NZD"}


# ---------- pure helpers (unit-tested) ----------

def major_currency(ccy: str) -> tuple[str, float]:
    """('GBp') -> ('GBP', 100.0): currency of the price and the divisor to get there."""
    return MINOR_UNITS.get(ccy, (ccy, 1.0))


def fx_symbol(ccy: str) -> tuple[str, bool]:
    """Yahoo symbol for a currency against USD, and whether it must be inverted
    to give USD per unit of the currency."""
    if ccy in QUOTED_PER_USD_UNIT:
        return f"{ccy}USD=X", False
    return f"USD{ccy}=X", True


def stale_runs(close: pd.Series, min_days: int = STALE_DAYS) -> list[str]:
    """Runs of identical consecutive closes lasting at least `min_days` rows."""
    c = close.dropna()
    if c.empty:
        return []
    block = (c != c.shift()).cumsum()
    out = []
    for _, g in c.groupby(block):
        if len(g) >= min_days:
            out.append(f"{g.index[0].date()}..{g.index[-1].date()} ({len(g)}d)")
    return out


def expected_days(a: pd.Timestamp, b: pd.Timestamp, weekmask: str) -> int:
    """Weekdays (per the market's weekmask) from a to b inclusive; holidays not removed."""
    return int(np.busday_count(a.date(), (b + pd.Timedelta(days=1)).date(), weekmask=weekmask))


def load_universe(path: Path = SPONSORS) -> pd.DataFrame:
    """One row per ticker: main index (status listed) and/or Manufacturers'
    Cup (status owner with a ticker). Series, state, private rows excluded (R9, R3)."""
    sp = pd.read_csv(path, dtype=str, keep_default_na=False)
    sp = sp[(sp.ticker != "") & sp.status.isin(["listed", "owner"])]
    rows = []
    for ticker, g in sp.groupby("ticker", sort=True):
        groups = []
        if (g.status == "listed").any():
            groups.append("main")
        if (g.status == "owner").any():
            groups.append("cup")
        rows.append({"ticker": ticker, "group": "+".join(groups),
                     "issuer": " / ".join(sorted(set(g.issuer) - {""})),
                     "teams": ", ".join(sorted(set(g.team)))})
    rows.append({"ticker": BENCHMARK, "group": "benchmark",
                 "issuer": "iShares MSCI ACWI ETF", "teams": ""})
    return pd.DataFrame(rows)


# Second source, used only where yfinance has no data and only for the
# tickers named here (CLAUDE.md: fall back where yfinance fails; Stooq is
# blocked by a challenge page). StockAnalysis serves daily OHLC, close and
# adjusted close for delisted US stocks.
FALLBACK = {
    "CFLT": ("stockanalysis", "delisted 17 Mar 2026 after IBM's $31 cash takeover (A3); "
             "paid no dividends, so Dividends=0 is exact"),
}
UA = {"User-Agent": "f1fin-research/0.1 (cached, low volume)"}

# ECB euro reference rates: an independent FX source for the cross-check.
ECB_URL = ("https://data-api.ecb.europa.eu/service/data/EXR/D.{ccys}.EUR.SP00.A"
           "?startPeriod={start}&format=csvdata")
FX_XCHECK_TOL = 0.02  # Yahoo vs ECB, USD per unit: flag differences beyond 2%
# Pegged currencies: (symbol, low, high) band for the Yahoo quote (units per USD).
# SAR: 3.75 since 1986 (SAMA, https://sama.gov.sa/en-US/News/Pages/news-557.aspx);
# HKD: 7.75-7.85 convertibility band (HKMA). A quote outside the band is a data error.
PEG_BANDS = {"USDSAR=X": (3.745, 3.755), "USDHKD=X": (7.75, 7.85)}


# ---------- downloads with cache ----------

def stockanalysis_to_frame(payload: dict) -> pd.DataFrame:
    """StockAnalysis daily JSON -> the yfinance column layout (unit-tested)."""
    rows = payload["data"]
    df = pd.DataFrame(rows).rename(columns={"t": "Date", "o": "Open", "h": "High", "l": "Low",
                                            "c": "Close", "a": "Adj Close", "v": "Volume"})
    df["Date"] = pd.to_datetime(df["Date"])
    df = df.set_index("Date").sort_index()[["Open", "High", "Low", "Close", "Adj Close", "Volume"]]
    df["Dividends"], df["Stock Splits"] = 0.0, 0.0
    return df[df.index >= pd.Timestamp(FETCH_FROM)]


def fetch_fallback(ticker: str, refresh: bool = False) -> tuple[dict, pd.DataFrame]:
    source, why = FALLBACK[ticker]
    raw = RAW_PX / f"{_safe(ticker)}.{source}.json"
    if refresh or not raw.exists():
        url = f"https://stockanalysis.com/api/symbol/s/{ticker.lower()}/history?range=1Y&period=daily"
        req = urllib.request.Request(url, headers=UA)
        RAW_PX.mkdir(parents=True, exist_ok=True)
        raw.write_bytes(_retry(lambda: urllib.request.urlopen(req, timeout=40).read()))
    hist = stockanalysis_to_frame(json.loads(raw.read_text(encoding="utf-8")))
    info = {"currency": "USD", "exchange": "NMS (delisted)", "source": source, "note": why}
    return info, hist


def settle_time(day: pd.Timestamp) -> pd.Timestamp:
    """UTC time after which every close for `day` is final."""
    return pd.Timestamp(day.date(), tz="UTC") + SETTLE_LAG


def now_utc() -> pd.Timestamp:
    return pd.Timestamp.now(tz="UTC")


def cache_predates_settlement(written: pd.Timestamp, now: pd.Timestamp,
                              finishes=tuple(FINISH.values())) -> bool:
    """True if a cache file was written before a finish day settled and that day
    has settled since: its last rows may hold intraday values, so re-download."""
    return any(written < settle_time(d) <= now for d in finishes)


def cache_is_stale(path: Path) -> bool:
    written = pd.Timestamp(path.stat().st_mtime, unit="s", tz="UTC")
    return cache_predates_settlement(written, now_utc())


def has_placeholder_tail(hist: pd.DataFrame) -> bool:
    """Yahoo sometimes returns an empty row for a day whose close is not yet
    published. Such a row is re-downloaded, never filled."""
    return len(hist) > 0 and pd.isna(hist["Close"].iloc[-1])


def fetch_prices(ticker: str, refresh: bool = False) -> tuple[dict, pd.DataFrame]:
    """Daily OHLC, Close, Adj Close, Volume, Dividends, Stock Splits (raw, cached)."""
    import yfinance as yf

    if ticker in FALLBACK:
        return fetch_fallback(ticker, refresh)
    hist_path = RAW_PX / f"{_safe(ticker)}.csv"
    info_path = RAW_PX / f"{_safe(ticker)}.info.json"
    if hist_path.exists() and not refresh:
        cached = pd.read_csv(hist_path, index_col=0)
        refresh = has_placeholder_tail(cached) or cache_is_stale(hist_path)
    if refresh or not hist_path.exists():
        t = yf.Ticker(ticker)
        hist = _retry(lambda: t.history(start=FETCH_FROM, auto_adjust=False, actions=True))
        if hist is None or hist.empty:
            raise RuntimeError("no rows returned")
        info = _retry(lambda: t.info) or {}
        RAW_PX.mkdir(parents=True, exist_ok=True)
        hist.to_csv(hist_path)
        keep = {k: info.get(k) for k in ("currency", "exchange", "longName", "quoteType",
                                         "exchangeTimezoneName")}
        info_path.write_text(json.dumps(keep), encoding="utf-8")
        time.sleep(0.5)  # be polite to an unofficial API
    hist = pd.read_csv(hist_path, index_col=0)
    hist.index = local_dates(hist.index)
    return json.loads(info_path.read_text(encoding="utf-8")), hist


def fetch_fx(symbol: str, refresh: bool = False) -> pd.DataFrame:
    import yfinance as yf

    path = RAW_FX / f"{_safe(symbol)}.csv"
    if path.exists() and not refresh:
        refresh = cache_is_stale(path)
    if refresh or not path.exists():
        hist = _retry(lambda: yf.Ticker(symbol).history(start=FETCH_FROM, auto_adjust=False))
        if hist is None or hist.empty:
            raise RuntimeError("no rows returned")
        RAW_FX.mkdir(parents=True, exist_ok=True)
        hist.to_csv(path)
        time.sleep(0.5)
    hist = pd.read_csv(path, index_col=0)
    hist.index = local_dates(hist.index)
    return hist


# ---------- checks ----------

@dataclass
class Quality:
    ticker: str
    group: str
    teams: str = ""
    currency: str = ""
    exchange: str = ""
    first_date: str = ""
    last_date: str = ""
    rows: int = 0
    coverage: float = 0.0  # rows / expected weekdays, start..last
    has_start: bool = False
    has_provisional: bool = False
    has_final: bool = False
    nan_closes: int = 0
    gaps: list[str] = field(default_factory=list)
    stale: list[str] = field(default_factory=list)
    moves_unconfirmed: list[str] = field(default_factory=list)
    moves_confirmed: list[str] = field(default_factory=list)
    dividends: int = 0
    splits: int = 0
    source: str = "yfinance"
    pending_close: str = ""  # date of a trailing row whose close Yahoo has not published
    delisted: str = ""  # last trading day, for tickers that stopped trading (A3, A9)
    error: str = ""

    @property
    def issues(self) -> list[str]:
        out = []
        if self.error:
            out.append(f"download failed: {self.error}")
            return out
        if not self.has_start:
            out.append("no close on or before the start date")
        if self.delisted:
            out.append(f"delisted: last trading day {self.delisted} ({FALLBACK[self.ticker][1].split(';')[0]})")
        elif not self.has_provisional:
            out.append("no close on or before the provisional finish")
        if self.pending_close:
            out.append(f"close for {self.pending_close} not yet published by Yahoo (open, high, "
                       "low and volume present); re-downloaded on every run, never filled")
        if self.nan_closes:
            out.append(f"{self.nan_closes} missing closes")
        if self.gaps:
            out.append("gaps: " + ", ".join(self.gaps))
        if self.stale:
            out.append("stale: " + ", ".join(self.stale))
        if self.moves_unconfirmed:
            out.append("unconfirmed moves: " + ", ".join(self.moves_unconfirmed))
        return out


def check_prices(q: Quality, info: dict, hist: pd.DataFrame) -> Quality:
    q.currency = info.get("currency") or ""
    q.source = info.get("source", "yfinance")
    q.exchange = info.get("exchange") or ""
    h = hist[hist.index >= pd.Timestamp(FETCH_FROM)]
    q.rows = len(h)
    if not q.rows:
        q.error = "no rows in 2026"
        return q
    closes = h["Close"].dropna()  # latest *published* close, not an empty placeholder row
    q.first_date, q.last_date = str(h.index[0].date()), str(closes.index[-1].date())
    wm = weekmask_for(q.ticker)
    q.coverage = round(q.rows / max(1, expected_days(h.index[0], h.index[-1], wm)), 3)
    q.has_start = bool((h.index <= START).any())
    q.has_provisional = bool((h.index <= PROVISIONAL).any()) and h.index[-1] >= PROVISIONAL - pd.Timedelta(days=7)
    fin = FINISH["final"]
    q.has_final = bool((h.index <= fin).any()) and h.index[-1] >= fin - pd.Timedelta(days=7)
    if has_placeholder_tail(h):
        q.pending_close = str(h.index[-1].date())
    q.nan_closes = int(h["Close"].isna().sum()) - (1 if q.pending_close else 0)
    if q.ticker in FALLBACK:
        q.delisted = q.last_date
    q.gaps = find_gaps(h.index, wm, GAP_DAYS)
    q.stale = stale_runs(h["Close"])
    adj = h["Adj Close"]
    ret = adj.pct_change(fill_method=None)
    for day, r in ret[ret.abs() > MOVE_LIMIT].items():
        tag = f"{day.date()}:{r:+.1%}"
        (q.moves_confirmed if move_is_confirmed(adj, h["Volume"], day)
         else q.moves_unconfirmed).append(tag)
    q.dividends = int((h.get("Dividends", pd.Series(dtype=float)) != 0).sum())
    q.splits = int((h.get("Stock Splits", pd.Series(dtype=float)) != 0).sum())
    return q


def fetch_ecb(ccys: list[str], refresh: bool = False) -> pd.DataFrame:
    """ECB reference rates, units of currency per EUR, one column per currency."""
    path = RAW_FX / "ecb_reference_rates.csv"
    if path.exists() and not refresh:
        refresh = cache_is_stale(path)
    if refresh or not path.exists():
        url = ECB_URL.format(ccys="+".join(sorted(set(ccys) | {"USD"})), start=FETCH_FROM)
        req = urllib.request.Request(url, headers=UA)
        RAW_FX.mkdir(parents=True, exist_ok=True)
        path.write_bytes(_retry(lambda: urllib.request.urlopen(req, timeout=60).read()))
    df = pd.read_csv(io.StringIO(path.read_text(encoding="utf-8")))
    df["TIME_PERIOD"] = pd.to_datetime(df["TIME_PERIOD"])
    return df.pivot(index="TIME_PERIOD", columns="CURRENCY", values="OBS_VALUE")


def usd_per_unit(close: pd.Series, invert: bool) -> pd.Series:
    return 1.0 / close if invert else close


def fx_crosscheck(ccy: str, yahoo_usd_per_unit: pd.Series, ecb: pd.DataFrame) -> dict:
    """Relative difference Yahoo vs ECB (USD per unit) on common dates (unit-tested)."""
    if ccy == "EUR":
        ecb_usd = ecb["USD"].dropna()  # the ECB quotes USD per EUR directly
    elif ccy not in ecb.columns:
        return {"ccy": ccy, "ecb": "not published by the ECB"}
    else:
        ecb_usd = (ecb["USD"] / ecb[ccy]).dropna()
    both = pd.concat([yahoo_usd_per_unit.rename("y"), ecb_usd.rename("e")], axis=1).dropna()
    diff = (both.y / both.e - 1.0)
    worst = diff.abs().idxmax()
    at_start = diff[diff.index <= START]
    return {"ccy": ccy, "days": len(both), "median_abs": float(diff.abs().median()),
            "max_abs": float(diff.abs().max()), "max_date": str(worst.date()),
            "start_diff": float(at_start.iloc[-1]) if len(at_start) else float("nan"),
            "days_over_tol": int((diff.abs() > FX_XCHECK_TOL).sum())}


def check_fx(symbol: str, hist: pd.DataFrame) -> dict:
    h = hist[hist.index >= pd.Timestamp(FETCH_FROM)]
    close = h["Close"]
    ret = close.pct_change(fill_method=None)
    return {"symbol": symbol, "rows": len(h),
            "first_date": str(h.index[0].date()) if len(h) else "",
            "last_date": str(h.index[-1].date()) if len(h) else "",
            "has_start": bool((h.index <= START).any()),
            "nan": int(close.isna().sum()),
            "gaps": find_gaps(h.index, "1111100", GAP_DAYS),
            "stale": stale_runs(close),
            "moves": [f"{d.date()}:{r:+.1%}" for d, r in ret[ret.abs() > FX_MOVE_LIMIT].items()],
            "off_peg": off_peg(symbol, close)}


def off_peg(symbol: str, close: pd.Series) -> str:
    """Days a pegged currency's quote sits outside its band (unit-tested)."""
    if symbol not in PEG_BANDS:
        return ""
    lo, hi = PEG_BANDS[symbol]
    c = close.dropna()
    bad = c[(c < lo) | (c > hi)]
    if bad.empty:
        return ""
    return (f"{len(bad)} of {len(c)} days outside the peg band {lo}-{hi} "
            f"(range {c.min():.4f}-{c.max():.4f}): data error, do not use")


# ---------- report ----------

def write_report(qs: list[Quality], fx: list[dict], fx_needed: dict[str, list[str]],
                 xcheck: list[dict]) -> None:
    ok = [q for q in qs if not q.error]
    bad = [q for q in qs if q.error]
    flagged = [q for q in ok if q.issues]
    last_dates = pd.Series([q.last_date for q in ok]).value_counts().sort_index()
    lines = [
        "# Data quality report (Stage 3)",
        "",
        "Generated by `python -m f1fin.data`. Raw prices stay in `data/raw/` and are",
        "not committed; this report holds summary checks only. Not financial advice.",
        "",
        "## Coverage",
        "",
        f"- Tickers requested: {len(qs)} "
        f"({sum('main' in q.group for q in qs)} main index, "
        f"{sum('cup' in q.group for q in qs)} Manufacturers' Cup, 1 benchmark; "
        f"a ticker can be in both groups).",
        f"- Downloaded: {len(ok)}. Failed: {len(bad)}. From a second source: "
        f"{sum(q.source != 'yfinance' for q in ok)}.",
        f"- Latest close not yet published by Yahoo: {sum(bool(q.pending_close) for q in ok)} "
        f"tickers (" + (", ".join(q.ticker for q in ok if q.pending_close) or "none") + ").",
        f"- Window requested: {FETCH_FROM} to the latest close.",
        f"- Latest close per ticker: " + ", ".join(f"{d} ({n})" for d, n in last_dates.items()) + ".",
        f"- Tickers with a close on or before the start ({START.date()}): "
        f"{sum(q.has_start for q in ok)} of {len(ok)}.",
        f"- Tickers with a close within 7 days before the provisional finish "
        f"({PROVISIONAL.date()}): {sum(q.has_provisional for q in ok)} of {len(ok)}.",
        f"- Tickers with a close within 7 days before the final finish "
        f"({FINISH['final'].date()}): {sum(q.has_final for q in ok)} of {len(ok)}.",
        f"- Median coverage (rows / weekdays, holidays not removed): "
        f"{np.median([q.coverage for q in ok]):.3f}; lowest: "
        + ", ".join(f"{q.ticker} {q.coverage:.3f}" for q in sorted(ok, key=lambda q: q.coverage)[:5]) + ".",
        f"- Dividend events in 2026: {sum(q.dividends for q in ok)} across "
        f"{sum(q.dividends > 0 for q in ok)} tickers. Split events: {sum(q.splits for q in ok)} "
        f"({', '.join(q.ticker for q in ok if q.splits) or 'none'}).",
        "",
        "## Thresholds",
        "",
        f"- Gap: more than {GAP_DAYS} weekdays without a price (market weekmask; Tadawul Sun-Thu).",
        f"- Stale: the same close on {STALE_DAYS} or more consecutive trading days.",
        f"- Extreme move: one-day adjusted-close change beyond {MOVE_LIMIT:.0%}. It counts as",
        "  confirmed if volume was at least 3x the median and the next day did not reverse",
        "  more than half of it; unconfirmed moves need a look before Stage 4.",
        f"- FX: one-day move beyond {FX_MOVE_LIMIT:.0%}.",
        "",
        "## Failed downloads",
        "",
    ]
    second = [q for q in qs if q.source != "yfinance"]
    lines += [f"- `{q.ticker}` ({q.group}; {q.teams}): {q.error}" for q in bad] or ["- None."]
    lines += ["", "## Second sources", ""]
    lines += [f"- `{q.ticker}`: {q.source}, {q.first_date} to {q.last_date} ({q.rows} rows). "
              f"{FALLBACK[q.ticker][1]}." for q in second] or ["- None."]
    lines += ["", f"## Tickers with issues ({len(flagged)})", ""]
    if flagged:
        lines += ["| Ticker | Group | Teams | Currency | Issues |", "|---|---|---|---|---|"]
        for q in flagged:
            lines.append(f"| `{q.ticker}` | {q.group} | {q.teams} | {q.currency} | "
                         + "; ".join(q.issues) + " |")
    else:
        lines.append("- None.")
    conf = [q for q in ok if q.moves_confirmed]
    lines += ["", f"## Extreme moves that look genuine ({len(conf)} tickers)", ""]
    lines += [f"- `{q.ticker}`: " + ", ".join(q.moves_confirmed) for q in conf] or ["- None."]
    minor = sorted({q.ticker for q in ok if q.currency in MINOR_UNITS})
    lines += ["", "## Currency notes", "",
              f"- Currencies: " + ", ".join(f"{c} ({len(t)})" for c, t in sorted(fx_needed.items())) + ".",
              f"- Quoted in minor units (divide by 100 before FX): {', '.join(minor) or 'none'}.",
              "- LSE lines: yfinance's Adj Close under-applies pence dividends (Stage 1);",
              "  Stage 4 rebuilds total return from Close and Dividends for them.",
              "- Yahoo FX daily closes are not struck at each stock market's close. The",
              "  timing mismatch is small and is documented, not corrected.",
              "", "## FX series", "",
              "| Pair | Rows | First | Last | Start covered | Issues |", "|---|---|---|---|---|---|"]
    for f in fx:
        issues = []
        if f.get("error"):
            issues.append(f"download failed: {f['error']}")
        else:
            if f["nan"]:
                issues.append(f"{f['nan']} missing")
            issues += [f"gap {g}" for g in f["gaps"]] + [f"stale {s}" for s in f["stale"]]
            issues += [f"move {m}" for m in f["moves"]]
            if f.get("off_peg"):
                issues.append(f["off_peg"])
        lines.append(f"| `{f['symbol']}` | {f.get('rows', 0)} | {f.get('first_date', '')} | "
                     f"{f.get('last_date', '')} | {f.get('has_start', False)} | "
                     f"{'; '.join(issues) or 'none'} |")
    lines += ["", f"## FX cross-check against ECB reference rates", "",
              "Yahoo USD per unit compared with the ECB rate (USD per EUR divided by currency",
              f"per EUR) on days both publish. The ECB fixes at 14:15 CET, Yahoo at its own close,",
              f"so small differences are expected; days beyond {FX_XCHECK_TOL:.0%} are counted.", "",
              "| Currency | Days | Median abs diff | Max abs diff (date) | Diff at start | Days over tolerance |",
              "|---|---|---|---|---|---|"]
    for x in xcheck:
        if "ecb" in x:
            lines.append(f"| {x['ccy']} | | | | | {x['ecb']} |")
        else:
            lines.append(f"| {x['ccy']} | {x['days']} | {x['median_abs']:.2%} | "
                         f"{x['max_abs']:.2%} ({x['max_date']}) | {x['start_diff']:+.2%} | "
                         f"{x['days_over_tol']} |")
    lines += ["", "_Pegged currencies (for example SAR, HKD) are expected to look stale; "
              "a stale flag on them is not an error._", ""]
    REPORT.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--refresh", action="store_true", help="ignore the raw cache")
    args = ap.parse_args()

    uni = load_universe()
    qs: list[Quality] = []
    fx_needed: dict[str, list[str]] = {}
    for i, r in enumerate(uni.itertuples(), 1):
        q = Quality(ticker=r.ticker, group=r.group, teams=r.teams)
        try:
            info, hist = fetch_prices(r.ticker, args.refresh)
            check_prices(q, info, hist)
        except Exception as exc:  # noqa: BLE001  reported, never skipped silently
            q.error = f"{type(exc).__name__}: {exc}"[:200]
        if q.currency:
            fx_needed.setdefault(major_currency(q.currency)[0], []).append(q.ticker)
        print(f"[{i:3}/{len(uni)}] {q.ticker:12} {q.currency:4} {q.last_date:10} "
              f"{'FAIL ' + q.error if q.error else '; '.join(q.issues)[:90]}")
        qs.append(q)

    fx_rows, yahoo_usd = [], {}
    for ccy in sorted(c for c in fx_needed if c != "USD"):
        sym, inv = fx_symbol(ccy)
        try:
            h = fetch_fx(sym, args.refresh)
            fx_rows.append(check_fx(sym, h))
            yahoo_usd[ccy] = usd_per_unit(h["Close"], inv).dropna()
        except Exception as exc:  # noqa: BLE001
            fx_rows.append({"symbol": sym, "error": f"{type(exc).__name__}: {exc}"[:200]})
        print(f"FX {sym}: {fx_rows[-1].get('error') or 'ok'}")
    try:
        ecb = fetch_ecb(list(yahoo_usd), args.refresh)
        xcheck = [fx_crosscheck(c, ser, ecb) for c, ser in sorted(yahoo_usd.items())]
    except Exception as exc:  # noqa: BLE001
        xcheck = [{"ccy": "all", "ecb": f"ECB download failed: {exc}"}]

    uni["currency"] = [q.currency for q in qs]
    uni["price_ccy"] = [major_currency(q.currency)[0] if q.currency else "" for q in qs]
    uni["minor_unit_divisor"] = [major_currency(q.currency)[1] if q.currency else "" for q in qs]
    uni["fx_symbol"] = [fx_symbol(c)[0] if c and c != "USD" else "" for c in uni.price_ccy]
    uni["fx_invert"] = [fx_symbol(c)[1] if c and c != "USD" else "" for c in uni.price_ccy]
    uni["download"] = ["failed" if q.error else "ok" for q in qs]
    uni["price_source"] = [q.source for q in qs]
    UNIVERSE_OUT.parent.mkdir(parents=True, exist_ok=True)
    uni.to_csv(UNIVERSE_OUT, index=False)
    write_report(qs, fx_rows, fx_needed, xcheck)
    print(f"wrote {UNIVERSE_OUT.relative_to(ROOT)} and {REPORT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
