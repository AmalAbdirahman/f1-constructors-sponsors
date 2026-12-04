"""Stage 2 (R1): find and cache the Wayback Machine snapshot of each team's
partner page nearest to the freeze, on or before it.

Run: python -m f1fin.snapshots
Raw CDX answers and archived HTML are cached in data/raw/wayback/ (gitignored).
Writes data/derived/snapshots.csv (one row per team).
"""
from __future__ import annotations

import gzip
import json
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "wayback"
OUT = ROOT / "data" / "derived" / "snapshots.csv"

FREEZE = datetime(2026, 3, 6, 23, 59, 59)  # RULES: start date (R1 freeze)
WINDOW_DAYS = 30  # R1: snapshot must be within 30 days on or before the freeze
SEARCH_FROM, SEARCH_TO = "20251201", "20260630"
UA = {"User-Agent": "f1fin-research/0.1 (archival lookup; contact via repo)"}

# Team partner pages, in order of preference.
PAGES: dict[str, list[str]] = {
    "Alpine": ["www.alpinef1.com/partners"],
    "Aston Martin": ["www.astonmartinf1.com/en-GB/partners"],
    "Audi": ["www.audif1.com/en/partners"],
    "Cadillac": ["www.cadillacf1team.com/partners"],
    "Ferrari": ["www.ferrari.com/en-EN/formula1/partners"],
    "Haas": ["www.haasf1team.com/partners"],
    "McLaren": ["www.mclaren.com/racing/partners/"],
    "Mercedes": ["www.mercedesamgf1.com/partners"],
    "Red Bull": ["www.redbullracing.com/int-en/partners"],
    "Racing Bulls": ["www.visacashapprb.com/int-en/partners"],
    "Williams": ["www.williamsf1.com/partners"],
}


# ---------- pure helpers (unit-tested) ----------

def parse_ts(ts: str) -> datetime:
    return datetime.strptime(ts[:14], "%Y%m%d%H%M%S")


def choose_snapshot(timestamps: list[str], freeze: datetime = FREEZE,
                    window_days: int = WINDOW_DAYS) -> tuple[str | None, str]:
    """R1: nearest snapshot on or before the freeze; if none within
    `window_days`, the nearest later one, flagged. Returns (timestamp, flag)."""
    ts = sorted(set(timestamps))
    before = [t for t in ts if parse_ts(t) <= freeze]
    if before and (freeze - parse_ts(before[-1])).days <= window_days:
        return before[-1], ""
    after = [t for t in ts if parse_ts(t) > freeze]
    if after:
        return after[0], "R1 flag: no snapshot within 30 days before the freeze; nearest later used"
    if before:
        return before[-1], "R1 flag: only snapshot is more than 30 days before the freeze"
    return None, "no snapshot found"


def days_from_freeze(ts: str, freeze: datetime = FREEZE) -> int:
    return (parse_ts(ts).date() - freeze.date()).days


def decode_body(data: bytes) -> str:
    """Archived bodies keep their original encoding: gunzip when needed."""
    if data[:2] == bytes([0x1F, 0x8B]):  # gzip magic number
        data = gzip.decompress(data)
    return data.decode("utf-8", errors="replace")


def read_html(path: Path) -> str:
    return decode_body(path.read_bytes())


def safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", text)


# ---------- network with cache ----------

def _get(url: str, tries: int = 5, timeout: int = 90) -> bytes:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception:  # network errors of many kinds; report after retries
            if i == tries - 1:
                raise
            time.sleep(5 * 2 ** i)
    raise RuntimeError("unreachable")


def cdx_timestamps(page: str, refresh: bool = False) -> list[str]:
    path = RAW / f"cdx_{safe_name(page)}.json"
    if refresh or not path.exists():
        q = "https://web.archive.org/cdx/search/cdx?" + urllib.parse.urlencode({
            "url": page, "from": SEARCH_FROM, "to": SEARCH_TO, "output": "json",
            "filter": "statuscode:200", "fl": "timestamp"})
        RAW.mkdir(parents=True, exist_ok=True)
        path.write_bytes(_get(q))
        time.sleep(2)
    rows = json.loads(path.read_text(encoding="utf-8") or "[]")
    return [r[0] for r in rows[1:]]


def snapshot_url(ts: str, page: str, raw: bool = False) -> str:
    return f"https://web.archive.org/web/{ts}{'id_' if raw else ''}/https://{page}"


def fetch_snapshot(ts: str, page: str, refresh: bool = False) -> Path:
    """Archived HTML as the site served it (id_ = no Wayback toolbar)."""
    path = RAW / f"page_{safe_name(page)}_{ts}.html"
    if refresh or not path.exists():
        path.write_bytes(_get(snapshot_url(ts, page, raw=True)))
        time.sleep(2)
    return path


# ---------- driver ----------

def find_team(team: str, refresh: bool = False) -> dict:
    row = {"team": team, "page": "", "snapshot_ts": "", "days_from_freeze": "",
           "snapshot_url": "", "flag": "", "html_cache": ""}
    for page in PAGES[team]:
        try:
            ts, flag = choose_snapshot(cdx_timestamps(page, refresh))
        except Exception as exc:  # noqa: BLE001
            row["flag"] = f"CDX error: {exc}"
            continue
        if ts:
            row.update(page=page, snapshot_ts=ts, days_from_freeze=days_from_freeze(ts),
                       snapshot_url=snapshot_url(ts, page), flag=flag)
            try:
                row["html_cache"] = str(fetch_snapshot(ts, page, refresh).relative_to(ROOT))
            except Exception as exc:  # noqa: BLE001
                row["flag"] = (flag + "; " if flag else "") + f"fetch error: {exc}"
            return row
        row["flag"] = flag
    return row


def main() -> None:
    rows = []
    for team in PAGES:
        row = find_team(team)
        print(f"{team:13} {row['snapshot_ts'] or '-':15} {str(row['days_from_freeze']):>4}d  {row['flag']}")
        rows.append(row)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(OUT, index=False)
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
