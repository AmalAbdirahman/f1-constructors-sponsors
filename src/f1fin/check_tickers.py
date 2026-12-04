"""Stage 1: validate every ticker in data/ref/sponsors.csv. Suggestions only.

Run: python -m f1fin.check_tickers [--refresh]
Writes data/derived/ticker_check.csv. Raw responses are cached in data/raw/
(gitignored, hard rule 2). Never edits sponsors.csv (hard rule 6).
"""
from __future__ import annotations

import argparse
import io
import json
import re
import time
import urllib.request
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SPONSORS = ROOT / "data" / "ref" / "sponsors.csv"
RAW = ROOT / "data" / "raw" / "ticker_check"
OUT = ROOT / "data" / "derived" / "ticker_check.csv"

START = pd.Timestamp("2026-03-06")  # RULES: scoring window start
END = pd.Timestamp("2026-12-04")  # RULES: provisional finish
FETCH_FROM, FETCH_TO = "2025-12-01", "2026-12-06"  # yfinance end is exclusive

GAP_DAYS = 5  # Stage 1 item 4
MOVE_LIMIT = 0.25  # Stage 1 item 5
ADJ_TOL_BP = 50.0  # Stage 1 item 7: tolerance on the dividend-adjustment check
NAME_MIN = 0.6  # below this the long name is a doubtful match for the issuer
LATE_DAYS = 3  # last price more than this many weekdays before END is suspicious

WEEKMASK_TADAWUL = "1111001"  # Sun-Thu (numpy order is Mon..Sun)
WEEKMASK_DEFAULT = "1111100"

# Known multi-class issuers: alternative class to compare liquidity with (R5).
ALT_CLASSES = {
    "GOOGL": "GOOG", "BF-B": "BF-A", "BRK-B": "BRK-A", "BBDC4.SA": "BBDC3.SA",
    "VOW3.DE": "VOW.DE", "SKF-B.ST": "SKF-A.ST",
}

EXCHANGE_COUNTRY = {
    "NMS": "United States", "NYQ": "United States", "NGM": "United States",
    "NCM": "United States", "ASE": "United States", "PCX": "United States",
    "BTS": "United States", "LSE": "United Kingdom", "GER": "Germany",
    "FRA": "Germany", "PAR": "France", "MIL": "Italy", "AMS": "Netherlands",
    "EBS": "Switzerland", "STO": "Sweden", "JPX": "Japan", "HKG": "Hong Kong",
    "ASX": "Australia", "TOR": "Canada", "SAU": "Saudi Arabia", "SAO": "Brazil",
    "MEX": "Mexico", "NSI": "India", "ATH": "Greece", "MCE": "Spain",
    "KSC": "South Korea",
}

# Symbols that no longer resolve, with the current symbol found by yf.Search.
# The candidate is checked too; sponsors.csv is not changed (suggestion only).
# Applied to sponsors.csv on 2026-12-04: BK->BNY, COMM->VISN, EIN3.DE->EIN.DE,
# MODG->CALY, OPAP.AT->ALWN.AT (and NXE->NXE.TO for R5).
RENAMED: dict[str, str] = {}

# Judgement: HQ country differs from the listing country, but this is the
# issuer's only or primary equity listing of ordinary shares (R5 satisfied).
ACCEPTED_LISTINGS = {
    "AON": "Irish-domiciled; NYSE is its only listing",
    "ETOR": "Nasdaq is its only listing (Class A ordinary shares)",
    "MELI": "Nasdaq is its primary listing; Brazil line is a BDR",
    "NU": "NYSE is its primary listing; Brazil line is a BDR",
    "SGHC": "NYSE is its only listing",
    "TEAM": "Nasdaq is its only listing (US-domiciled since 2022)",
}

# Judgement: things the automatic checks cannot see.
EXTRA_FLAGS = {
    "ARM": ("warn", "Arm trades only as Nasdaq ADSs; no ordinary-share listing",
            "R5 bars ADRs: needs a rule decision for ADR-only issuers"),
    "1910.HK": ("warn", "Samsonite planned a US dual listing",
                "confirm HK is still the primary listing at the freeze (R5)"),
    "CFLT": ("fail", "symbol removed from Yahoo, consistent with the IBM cash takeover",
             "find completion date and deal price; R7 cash from completion"),
}

OTC_EXCHANGES = {"OQB", "OQX", "PNK", "OEM"}
VOLUME_CONFIRM = 3.0  # big move on >= 3x median volume with no reversal: genuine
LSE_FIX = ("yfinance applies pence dividends as pounds on LSE lines: rebuild "
           "total return from Close + Dividends in Stage 3")

STOOQ_SUFFIX = {"": ".us", ".DE": ".de", ".L": ".uk", ".T": ".jp", ".HK": ".hk"}

NAME_NOISE = {
    "inc", "incorporated", "corp", "corporation", "co", "company", "plc", "ag",
    "sa", "se", "nv", "spa", "ltd", "limited", "holdings", "holding", "group",
    "the", "class", "a", "b", "ordinary", "shares", "de", "cv", "sab", "ab",
    "publ", "asa", "kgaa", "oyj", "international", "n", "v",
}


# ---------- pure helpers (unit-tested) ----------

LEGAL_FORMS = {"inc", "corp", "corporation", "co", "company", "plc", "ltd",
               "sa", "ag", "nv", "se", "the", "of", "and", "de"}


def initials(name: str) -> str:
    words = re.findall(r"[a-z0-9]+", name.lower())
    return "".join(w[0] for w in words if w not in LEGAL_FORMS and len(w) > 1)


def is_acronym(token: str, inits: str) -> bool:
    """Exact initials for 2-letter tokens (so HP is not HPE); a prefix of the
    initials is enough from 3 letters (BNY for Bank of New York Mellon)."""
    if len(token) == 2:
        return token == inits
    return 3 <= len(token) <= 5 and inits.startswith(token)


def normalise_name(name: str) -> list[str]:
    """Lower-case word tokens with legal-form noise removed."""
    words = re.findall(r"[a-z0-9]+", name.lower().replace("&", " and "))
    return [w for w in words if w not in NAME_NOISE]


def name_score(issuer: str, long_name: str) -> float:
    """Best match of any '/'-separated issuer alternative against the long name."""
    target = normalise_name(long_name)
    best = 0.0
    issuer = re.sub(r"\(.*?\)", "", issuer.replace("?", ""))
    for alt in issuer.split("/"):
        tokens = normalise_name(alt)
        if not tokens or not target:
            continue
        ratio = SequenceMatcher(None, " ".join(tokens), " ".join(target)).ratio()
        overlap = sum(t in target for t in tokens) / len(tokens)
        acronym = float(len(tokens) == 1 and is_acronym(tokens[0], initials(long_name)))
        best = max(best, ratio, overlap, acronym)
    return round(best, 2)


def local_dates(index: pd.Index) -> pd.DatetimeIndex:
    """Exchange-local calendar dates from Yahoo timestamps such as
    '2026-03-06 00:00:00+01:00'. Converting to UTC first would shift every
    European and Asian session back one day, so keep the local date part."""
    return pd.DatetimeIndex(pd.to_datetime(index.astype(str).str[:10]))


def weekmask_for(ticker: str) -> str:
    return WEEKMASK_TADAWUL if ticker.endswith(".SR") else WEEKMASK_DEFAULT


def find_gaps(dates: pd.DatetimeIndex, weekmask: str, limit: int = GAP_DAYS) -> list[str]:
    """Runs of more than `limit` weekdays with no price, between consecutive dates.

    Weekdays approximate trading days (exchange holidays count as trading days),
    so this over-reports slightly; it never under-reports.
    """
    d = np.array(dates.values.astype("datetime64[D]"))
    out = []
    for a, b in zip(d[:-1], d[1:]):
        missing = int(np.busday_count(a + 1, b, weekmask=weekmask))
        if missing > limit:
            out.append(f"{a}..{b} ({missing}d)")
    return out


def big_moves(adj: pd.Series, limit: float = MOVE_LIMIT) -> list[str]:
    ret = adj.pct_change(fill_method=None).dropna()
    hits = ret[ret.abs() > limit]
    return [f"{d.date()}:{r:+.1%}" for d, r in hits.items()]


def move_is_confirmed(adj: pd.Series, volume: pd.Series, day: pd.Timestamp) -> bool:
    """A big move looks genuine if volume is >= VOLUME_CONFIRM x the median and
    the next day does not reverse more than half of it."""
    ret = adj.pct_change(fill_method=None)
    pos = adj.index.get_loc(day)
    heavy = volume.iloc[pos] >= VOLUME_CONFIRM * volume.median()
    nxt = ret.iloc[pos + 1] if pos + 1 < len(ret) else 0.0
    reverses = np.sign(nxt) == -np.sign(ret.iloc[pos]) and abs(nxt) > abs(ret.iloc[pos]) / 2
    return bool(heavy and not reverses)


def implied_adj_factor(close: pd.Series, adj: pd.Series) -> float:
    """Change in Adj/Close between first and last row: the provider's total
    dividend adjustment over the period."""
    return float((adj.iloc[0] / close.iloc[0]) / (adj.iloc[-1] / close.iloc[-1]))


def expected_adj_factor(close: pd.Series, dividends: pd.Series) -> float:
    """Product of (1 - D / previous close) over ex-dates after the first row."""
    factor = 1.0
    for day, amount in dividends[dividends > 0].items():
        prev = close[close.index < day]
        if day > close.index[0] and len(prev):
            factor *= 1 - amount / prev.iloc[-1]
    return factor


def adj_mismatch_bp(close: pd.Series, adj: pd.Series, dividends: pd.Series) -> float:
    return round(1e4 * (implied_adj_factor(close, adj) - expected_adj_factor(close, dividends)), 1)


def last_on_or_before(dates: pd.DatetimeIndex, day: pd.Timestamp) -> pd.Timestamp | None:
    before = dates[dates <= day]
    return before[-1] if len(before) else None


def weekdays_between(a: pd.Timestamp, b: pd.Timestamp, weekmask: str) -> int:
    return int(np.busday_count(a.date(), b.date(), weekmask=weekmask))


def looks_like_adr(long_name: str) -> bool:
    return bool(re.search(r"depositary|\badrs?\b|\bads\b", long_name, re.I))


# ---------- fetching with cache ----------

def _retry(fn, tries: int = 4):
    for i in range(tries):
        try:
            return fn()
        except Exception:  # yfinance raises many types; report after retries
            if i == tries - 1:
                raise
            time.sleep(2 ** (i + 1))


def _safe(ticker: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", ticker)


def fetch_yf(ticker: str, refresh: bool) -> tuple[dict, pd.DataFrame]:
    import yfinance as yf

    info_path = RAW / f"{_safe(ticker)}.info.json"
    hist_path = RAW / f"{_safe(ticker)}.hist.csv"
    if refresh or not hist_path.exists():
        t = yf.Ticker(ticker)
        hist = _retry(lambda: t.history(start=FETCH_FROM, end=FETCH_TO,
                                        auto_adjust=False, actions=True))
        info = _retry(lambda: t.info) or {}
        RAW.mkdir(parents=True, exist_ok=True)
        hist.to_csv(hist_path)
        info_path.write_text(json.dumps(info, default=str), encoding="utf-8")
        time.sleep(0.5)
    hist = pd.read_csv(hist_path, index_col=0)
    hist.index = local_dates(hist.index)
    info = json.loads(info_path.read_text(encoding="utf-8"))
    return info, hist


def stooq_symbol(ticker: str) -> str | None:
    m = re.match(r"^([A-Z0-9-]+?)(\.[A-Z]+)?$", ticker)
    if not m or (m.group(2) or "") not in STOOQ_SUFFIX:
        return None
    return m.group(1).lower() + STOOQ_SUFFIX[m.group(2) or ""]


def fetch_stooq(ticker: str, refresh: bool) -> pd.DataFrame:
    """Unadjusted daily OHLCV from Stooq (no adjusted close, no actions)."""
    sym = stooq_symbol(ticker)
    if sym is None:
        return pd.DataFrame()
    path = RAW / f"{_safe(ticker)}.stooq.csv"
    if refresh or not path.exists():
        url = f"https://stooq.com/q/d/l/?s={sym}&i=d&d1=20251201&d2=20261205"
        with urllib.request.urlopen(url, timeout=30) as resp:
            path.write_bytes(resp.read())
    text = path.read_text(encoding="utf-8", errors="replace")
    if not text.startswith("Date"):
        return pd.DataFrame()
    df = pd.read_csv(io.StringIO(text), parse_dates=["Date"], index_col="Date")
    return df


# ---------- per-ticker check ----------

@dataclass
class Check:
    ticker: str
    issuer: str
    teams: str
    sponsors: str
    csv_status: str
    source: str = ""
    long_name: str = ""
    exchange: str = ""
    currency: str = ""
    quote_type: str = ""
    country: str = ""
    name_score: float = 0.0
    first_date: str = ""
    last_date: str = ""
    start_close: str = ""
    end_close: str = ""
    gaps: str = ""
    big_moves: str = ""
    splits: str = ""
    dividends: str = ""
    adj_mismatch_bp: float | None = None
    alt_class: str = ""
    result: str = "pass"
    reasons: list[str] = field(default_factory=list)
    fixes: list[str] = field(default_factory=list)

    def flag(self, level: str, reason: str, fix: str = "") -> None:
        order = {"pass": 0, "warn": 1, "fail": 2}
        if order[level] > order[self.result]:
            self.result = level
        self.reasons.append(reason)
        if fix:
            self.fixes.append(fix)


def describe_info(c: Check, info: dict) -> None:
    c.long_name = info.get("longName") or info.get("shortName") or ""
    c.exchange = info.get("exchange", "")
    c.currency = info.get("currency", "")
    c.quote_type = info.get("quoteType", "")
    c.country = info.get("country", "")
    c.name_score = name_score(c.issuer, c.long_name) if c.issuer else 0.0


def check_identity(c: Check) -> None:
    if c.quote_type and c.quote_type != "EQUITY":
        c.flag("warn", f"quote type {c.quote_type}", "confirm this is the ordinary share")
    if c.issuer and c.name_score < NAME_MIN:
        c.flag("warn", f"name '{c.long_name}' vs issuer '{c.issuer}' ({c.name_score})",
               "verify the ticker belongs to the issuer")
    if c.exchange in OTC_EXCHANGES:
        c.flag("warn", f"trades over the counter ({c.exchange})",
               "check when it left its exchange; is this still the primary line? (R5)")
    if looks_like_adr(c.long_name):
        c.flag("warn", "depositary receipt (R5: ADRs not used)",
               "use the primary listing, or rule on ADR-only issuers")
    listing = EXCHANGE_COUNTRY.get(c.exchange, "")
    if c.ticker in ACCEPTED_LISTINGS:
        c.reasons.append(f"listing reviewed: {ACCEPTED_LISTINGS[c.ticker]}")
    elif c.country and listing and c.country != listing:
        c.flag("warn", f"HQ {c.country}, listed in {listing}",
               "confirm this is the primary listing (R5)")
    if c.currency == "GBp":
        c.reasons.append("quoted in pence (GBp): divide by 100 before FX")


def check_coverage(c: Check, hist: pd.DataFrame) -> None:
    mask = weekmask_for(c.ticker)
    dates = hist.index
    c.first_date, c.last_date = str(dates[0].date()), str(dates[-1].date())
    start = last_on_or_before(dates, START)
    end = last_on_or_before(dates, END)
    c.start_close = str(start.date()) if start is not None else ""
    c.end_close = str(end.date()) if end is not None else ""
    if start is None:
        c.flag("fail", f"no price on or before {START.date()} (first {c.first_date})",
               "listed after the freeze: exclude under R6, or wrong ticker")
    elif weekdays_between(start, START, mask) > GAP_DAYS:
        c.flag("warn", f"start close is stale ({c.start_close})", "check trading halt")
    if weekdays_between(dates[-1], END, mask) > LATE_DAYS:
        c.flag("fail", f"last price {c.last_date}, before {END.date()}",
               "possible delisting or takeover: find completion date, apply R7")
    window = hist[(hist.index >= (start or dates[0])) & (hist.index <= END)]
    gaps = find_gaps(window.index, mask)
    c.gaps = "; ".join(gaps)
    if gaps:
        c.flag("warn", f"{len(gaps)} gap(s) > {GAP_DAYS} weekdays", "inspect the gap dates")


def check_actions(c: Check, window: pd.DataFrame) -> None:
    adj, vol = window["Adj Close"], window["Volume"]
    moves = big_moves(adj)
    c.big_moves = "; ".join(moves)
    days = [pd.Timestamp(m.split(":")[0]) for m in moves]
    doubtful = [d for d in days if not move_is_confirmed(adj, vol, d)]
    if doubtful:
        c.flag("warn", f"{len(doubtful)} move(s) beyond +/-{MOVE_LIMIT:.0%} without "
               "heavy volume, or reversed next day",
               "check for a corporate action or bad print on those dates")
    elif moves:
        c.reasons.append(f"{len(moves)} big move(s), all on heavy volume and not reversed")
    splits = window["Stock Splits"][window["Stock Splits"] > 0]
    c.splits = "; ".join(f"{d.date()}:{v:g}" for d, v in splits.items())
    near = [d for d in splits.index if any(abs((d - m).days) <= 3 for m in days)]
    if near:
        c.flag("warn", "big move next to a split", "adjusted prices may miss the split")
    elif len(splits):
        c.reasons.append("split in window; adjusted series continuous across it")
    divs = window["Dividends"][window["Dividends"] > 0]
    c.dividends = "; ".join(f"{d.date()}:{v:g}" for d, v in divs.items())
    c.adj_mismatch_bp = adj_mismatch_bp(window["Close"], window["Adj Close"], window["Dividends"])
    if abs(c.adj_mismatch_bp) > ADJ_TOL_BP:
        fix = LSE_FIX if c.ticker.endswith(".L") else \
            "adj close misses a dividend (or a spin-off): rebuild from Close + Dividends"
        c.flag("warn", f"adj close vs dividends off by {c.adj_mismatch_bp}bp", fix)


def median_value_traded(hist: pd.DataFrame) -> float:
    w = hist[(hist.index >= START) & (hist.index <= END)]
    return float((w["Close"] * w["Volume"]).median())


def check_alt_class(c: Check, hist: pd.DataFrame, refresh: bool) -> None:
    alt = ALT_CLASSES.get(c.ticker)
    if not alt:
        return
    try:
        _, alt_hist = fetch_yf(alt, refresh)
    except Exception as exc:  # noqa: BLE001
        c.reasons.append(f"could not fetch other class {alt}: {exc}")
        return
    mine, theirs = median_value_traded(hist), median_value_traded(alt_hist)
    c.alt_class = f"{alt}: median value traded {theirs:,.0f} vs {mine:,.0f}"
    if theirs > mine:
        c.flag("warn", f"{alt} is more liquid than {c.ticker}", f"switch to {alt} (R5)")


def apply_judgement(c: Check, refresh: bool) -> Check:
    if c.ticker in EXTRA_FLAGS:
        c.flag(*EXTRA_FLAGS[c.ticker])
    new = RENAMED.get(c.ticker)
    if new:
        probe = check_ticker(Check(new, c.issuer, c.teams, c.sponsors, c.csv_status), refresh)
        c.flag("fail", f"symbol no longer resolves; current symbol {new} "
               f"('{probe.long_name}', {probe.result}, from {probe.start_close or probe.first_date})",
               f"change ticker to {new}")
    return c


def check_ticker(c: Check, refresh: bool) -> Check:
    try:
        info, hist = fetch_yf(c.ticker, refresh)
    except Exception as exc:  # noqa: BLE001
        info, hist = {}, pd.DataFrame()
        c.reasons.append(f"yfinance error: {exc}")
    if len(hist):
        c.source = "yfinance"
        describe_info(c, info)
        check_identity(c)
        check_coverage(c, hist)
        start = last_on_or_before(hist.index, START) or hist.index[0]
        check_actions(c, hist[(hist.index >= start) & (hist.index <= END)])
        check_alt_class(c, hist, refresh)
        return c
    return check_stooq(c, refresh)


def check_stooq(c: Check, refresh: bool) -> Check:
    try:
        hist = fetch_stooq(c.ticker, refresh)
    except Exception as exc:  # noqa: BLE001
        hist = pd.DataFrame()
        c.reasons.append(f"stooq error: {exc}")
    if not len(hist):
        c.flag("fail", "no data from yfinance or Stooq",
               "ticker wrong, delisted, or not covered: find the correct symbol")
        return c
    c.source = "stooq"
    check_coverage(c, hist)
    c.flag("warn", "Stooq only: no adjusted close or dividends",
           "find a source with adjusted prices before Stage 3")
    return c


# ---------- driver ----------

def load_targets(path: Path = SPONSORS) -> list[Check]:
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    rows = df[df.status.isin(["listed", "check"]) & (df.ticker != "")]
    out = []
    for ticker, g in rows.groupby("ticker", sort=True):
        out.append(Check(
            ticker=ticker,
            issuer=" / ".join(sorted(set(g.issuer) - {""})),
            teams=", ".join(sorted(set(g.team))),
            sponsors=", ".join(sorted(set(g.sponsor))),
            csv_status=", ".join(sorted(set(g.status))),
        ))
    return out


def to_frame(checks: list[Check]) -> pd.DataFrame:
    rows = []
    for c in checks:
        d = {k: v for k, v in c.__dict__.items() if k not in ("reasons", "fixes")}
        d["reasons"] = "; ".join(c.reasons)
        d["suggested_fix"] = "; ".join(dict.fromkeys(c.fixes))
        rows.append(d)
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--refresh", action="store_true", help="ignore the raw cache")
    args = ap.parse_args()
    checks = load_targets()
    for i, c in enumerate(checks, 1):
        apply_judgement(check_ticker(c, args.refresh), args.refresh)
        print(f"[{i}/{len(checks)}] {c.ticker:12} {c.result:4} {'; '.join(c.reasons)[:90]}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    to_frame(checks).to_csv(OUT, index=False)
    print(f"\nwrote {OUT.relative_to(ROOT)}")
    print(pd.Series([c.result for c in checks]).value_counts().to_string())


if __name__ == "__main__":
    main()
