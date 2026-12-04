"""Stage 2 (R1, R2): compare each team's partner list at the freeze, as
archived by the Wayback Machine, with data/ref/sponsors.csv. Suggestions only.

Run after f1fin.snapshots:  python -m f1fin.freeze
Writes data/derived/freeze_diff.csv. Never edits sponsors.csv.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from html.parser import HTMLParser
from pathlib import Path

import pandas as pd

from f1fin.snapshots import read_html

ROOT = Path(__file__).resolve().parents[2]
SPONSORS = ROOT / "data" / "ref" / "sponsors.csv"
SNAPSHOTS = ROOT / "data" / "derived" / "snapshots.csv"
OUT = ROOT / "data" / "derived" / "freeze_diff.csv"

# A text node that is a tier label on a partner page.
LABEL_RE = re.compile(
    r"^(?:Our\s+)?(?:Title|Principal|Premium|Major|Primary|Team|Technical|Official|"
    r"Regional|Global|Innovation)?\s*(?:Partners?|Suppliers?|Licensees?)$", re.I)
# R2: labels that rank a tier above the rest (a category such as Team or
# Technical is not a rank).
RANK_WORDS = ("principal", "premium", "major", "primary", "platinum")

# Partner links per site (regex on href). Audi and Cadillac use headings.
LINK_RE = {
    "Alpine": r"/partners/[a-z]",
    "Aston Martin": r"/partners?/[a-z]",
    "Haas": r"^/partners/[a-z]",
    "Mercedes": r"^/partners/[a-z]",
    "Red Bull": r"/partners/[a-z0-9]",
    "Racing Bulls": r"/partners/vcarb",
    "Williams": r"^/partners/[a-z]",
}

# Snapshot name (normalised) -> sponsor name in sponsors.csv, where they differ.
ALIASES = {
    "tgr": "TOYOTA GAZOO Racing (TGR)", "toyota gazoo racing": "TOYOTA GAZOO Racing (TGR)",
    "rukus networks": "Ruckus", "ruckus networks": "Ruckus", "ucm": "UChicago Medicine",
    "haastooling com": "Haas Tooling", "champagne taittinger": "Taittinger",
    "play n go": "Play'n GO", "playn go": "Play'n GO", "mgm rewards": "MGM Rewards",
    "mgm resorts international": "MGM Rewards", "snapdragon": "Qualcomm Snapdragon",
    "bp castrol": "bp / Castrol", "hyatt": "World of Hyatt",
    "gillette": "Gillette (Braun, Venus)", "philips professional displays": "Philips",
    "ppds phillips": "Philips", "gate": "Gate.io", "gate io crypto exchange": "Gate.io",
    "hard rock": "Hard Rock International", "mobil 1 mobil": "Mobil 1", "mobil1": "Mobil 1",
    "hugo": "Hugo", "hahnair": "Hahn Air", "neft": "NEFT Vodka", "claude": "Anthropic (Claude)",
    "gulf": "Gulf Oil", "jackpot city": "Jackpot City Casino",
    "spinal injuries association": "SIA", "boss": "Hugo Boss (BOSS)",
    "maaden": "Ma'aden", "krown produce": "KROWN", "elemis": "Elemis London",
    "studentcom": "Student.com", "student com": "Student.com", "xmtradng": "XMTrading",
    "crowd strike": "CrowdStrike", "team viewer": "TeamViewer",
    "sherwin williams": "Sherwin-Williams", "indra": "IndraMind", "indramind": "IndraMind",
    "moser": "H. Moser & Cie.", "h moser cie": "H. Moser & Cie.", "modo casino": "MODO (Modo Casino)",
    "alpine stars": "Alpinestars", "roland": "Roland DG", "roland dg": "Roland DG",
    "r5turbo3e": "R5 TURBO 3E", "partner delphi": "Delphi", "jim bean": "Jim Beam",
    "core sceintific": "Core Scientific", "tommy h": "Tommy Hilfiger",
    "extreme networks": "Extreme Networks", "visit qatar": "Visit Qatar",
    "athletic propulsion labs footwear brand": "Athletic Propulsion Labs",
    "carlyle investment management": "Carlyle", "armor all": "Armor All",
    "regent seven seas cruises": "Regent Seven Seas Cruises", "regent": "Regent Seven Seas Cruises", "velocity black": "Velocity Black",
}
NOISE = re.compile(r"\b(logo|official|partner|team|supplier|v2|rbr|vcarb|title|technical|"
                   r"apparel|headwear|racewear|innovation|cybersecurity|viewing|car|auto|"
                   r"cleaning|video|conferencing|hardware)\b")


# ---------- pure helpers (unit-tested) ----------

def norm(name: str) -> str:
    s = name.lower().replace("&amp;", "&").replace("®", "")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", NOISE.sub(" ", s)).strip()


def slug_name(href: str) -> str:
    slug = href.rstrip("/").split("/")[-1]
    slug = re.sub(r"-(\d+|v2)$", "", slug)
    return slug.replace("-", " ")


def is_label(text: str) -> bool:
    return bool(LABEL_RE.match(" ".join(text.split())))


def clean_alt(alt: str) -> str:
    """Logo alt text such as 'FinancialTimes-Mono-Black 1' -> 'Financial Times'."""
    s = re.sub(r"-?mono-?(black|white)|\(with ?icon\)", " ", alt, flags=re.I)
    s = re.sub(r"\b(?:19|20)\d\d\b|\s\d+$", " ", s)
    s = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", s)
    return " ".join(s.split())


def digits(s: str) -> str:
    return re.sub(r"\D", "", s)


def match_name(snap: str, table: list[str]) -> str | None:
    """Best sponsors.csv name for a snapshot name, or None. Digits must agree
    for a fuzzy match (Circle8 is not Circle)."""
    n = norm(snap)
    if not n:
        return None
    by_norm = {norm(t): t for t in table}
    if n in by_norm:
        return by_norm[n]
    alias = ALIASES.get(n) or ALIASES.get(n.replace(" ", ""))
    if alias in table:
        return alias
    best, score = None, 0.0
    for t in table:
        tn = norm(t)
        if digits(n) != digits(tn):
            continue
        s = SequenceMatcher(None, n, tn).ratio()
        if tn and (n.startswith(tn + " ") or tn.startswith(n + " ")):
            s = max(s, 0.9)
        if s > score:
            best, score = t, s
    return best if score >= 0.85 else None


def top_label(page_labels: list[str]) -> str | None:
    """R2: the highest tier below title is the first ranked label on the page
    (Principal, Premium, ...). A category such as Team or Technical is not a rank."""
    for lab in page_labels:
        low = lab.lower()
        if "title" not in low and any(w in low for w in RANK_WORDS):
            return lab
    return None


def tier_from_label(label: str, page_labels: list[str]) -> str:
    """R2 tier implied by a page label."""
    if "title" in label.lower():
        return "title"
    return "top" if label and label == top_label(page_labels) else "other"


# ---------- extraction ----------

class LinkParser(HTMLParser):
    """Collect partner links in page order with the latest tier label."""

    def __init__(self, link_re: str) -> None:
        super().__init__(convert_charrefs=True)
        self.link_re = re.compile(link_re, re.I)  # slugs can be upper case (/partner/JCB)
        self.label = ""
        self.cur: dict | None = None
        self.items: list[dict] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        a = dict(attrs)
        if tag == "a" and a.get("href") and self.link_re.search(a["href"]):
            self.cur = {"href": a["href"], "text": "", "alt": ""}
        elif tag == "img" and self.cur is not None and a.get("alt"):
            self.cur["alt"] = a["alt"]

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self.cur is not None:
            self.cur["label"] = self.label
            self.items.append(self.cur)
            self.cur = None

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if is_label(text):
            self.label = text
        elif self.cur is not None and text:
            self.cur["text"] += (" " if self.cur["text"] else "") + text


def best_link_name(item: dict) -> str:
    text = item["text"].strip()
    # Short link text is a name; long text is a card with a description.
    if text and text.lower() not in ("learn more", "discover more") and len(text.split()) <= 5:
        return text
    if item["alt"]:
        return clean_alt(item["alt"])
    return slug_name(item["href"])


def extract_links(html: str, link_re: str) -> list[tuple[str, str]]:
    p = LinkParser(link_re)
    p.feed(html)
    seen: dict[str, tuple[str, str]] = {}
    for it in p.items:
        key = it["href"].rstrip("/").split("/")[-1]
        seen.setdefault(key, (best_link_name(it), it["label"]))
    return list(seen.values())


def extract_audi(html: str) -> list[tuple[str, str]]:
    out = []
    for inner in re.findall(r"<h3[^>]*>(.*?)</h3>", html, re.S):
        parts = [re.sub(r"<[^>]+>", "", p).strip() for p in re.split(r"<br\s*/?>", inner)]
        parts = [p.replace("&amp;", "&") for p in parts if p]
        if len(parts) >= 2 and is_label(parts[1]):
            out.append((parts[0], parts[1]))
    return list(dict.fromkeys(out))


def extract_cadillac(html: str) -> list[tuple[str, str]]:
    heads = [re.sub(r"<[^>]+>", "", h).replace("\xa0", " ").strip()
             for h in re.findall(r"<h[23][^>]*>(.*?)</h[23]>", html, re.S)]
    out = []
    for i, h in enumerate(heads):
        nxt = heads[i + 1] if i + 1 < len(heads) else ""
        if re.search(r"(Partner|Supplier)$", nxt) and not re.search(r"(Partner|Supplier)$", h):
            out.append((h, nxt))
    if "TWG AI" in heads and not any(n == "TWG AI" for n, _ in out):
        out.insert(0, ("TWG AI", ""))
    return out


def extract(team: str, html: str) -> list[tuple[str, str]]:
    if team == "Audi":
        return extract_audi(html)
    if team == "Cadillac":
        return extract_cadillac(html)
    if team in LINK_RE:
        return extract_links(html, LINK_RE[team])
    return []


# ---------- comparison ----------

def compare_team(team: str, snap: list[tuple[str, str]], table: pd.DataFrame,
                 url: str) -> list[dict]:
    names = list(table.sponsor)
    labels = [lab for _, lab in snap]
    rows, matched = [], set()
    for name, label in snap:
        hit = match_name(name, names)
        base = {"team": team, "snapshot_name": name, "snapshot_label": label,
                "snapshot_url": url}
        if hit is None:
            rows.append({**base, "kind": "missing_from_table",
                         "suggested_tier": tier_from_label(label, labels)})
            continue
        matched.add(hit)
        r = table[table.sponsor == hit].iloc[0]
        want = tier_from_label(label, labels)
        have = "other" if r.tier == "supplier" else r.tier
        note = ""
        if r.tier == "title":  # R2: title partner comes from the FIA entry name
            want, note = "title", "title from FIA entry name (R2)"
        kind = "match" if r.tier == "owner_pu" or want == have else "tier_label_diff"
        rows.append({**base, "kind": kind, "note": note, "table_sponsor": hit, "table_source_tier":
                     r.source_tier, "table_tier": r.tier, "table_status": r.status,
                     "suggested_tier": want})
    for _, r in table[~table.sponsor.isin(matched)].iterrows():
        note = ""
        if r.tier == "owner_pu":
            note = "owner or PU maker: not expected on a partner page (R3)"
        elif r.status == "series":
            note = "F1-level partner: excluded anyway (R9)"
        else:
            note = "not on the freeze-date page: joined later (R6) or a table error"
        rows.append({"team": team, "kind": "not_on_snapshot", "table_sponsor": r.sponsor,
                     "table_source_tier": r.source_tier, "table_tier": r.tier,
                     "table_status": r.status, "snapshot_url": url, "note": note})
    return rows


def unverified(team: str, table: pd.DataFrame, reason: str, url: str) -> list[dict]:
    return [{"team": team, "kind": "unverified", "table_sponsor": r.sponsor,
             "table_source_tier": r.source_tier, "table_tier": r.tier,
             "table_status": r.status, "snapshot_url": url, "note": reason}
            for _, r in table.iterrows()]


def later_captures(page: str) -> list[str]:
    """First and last capture after the freeze (up to SEARCH_TO), if any."""
    from f1fin import snapshots as sn
    after = [t for t in sn.cdx_timestamps(page) if sn.parse_ts(t) > sn.FREEZE]
    return sorted({after[0], after[-1]}) if after else []


def add_later_evidence(team: str, page: str, rows: list[dict]) -> None:
    """For rows not on the freeze snapshot, record whether the sponsor is on
    the first and last later capture: evidence for R6 (joined later) versus a
    table error. Evidence only; nothing is decided here."""
    from f1fin import snapshots as sn
    caps = later_captures(page)
    if not caps:
        return
    seen: dict[str, set[str]] = {}
    for ts in caps:
        try:
            names = [n for n, _ in extract(team, read_html(sn.fetch_snapshot(ts, page)))]
        except Exception as exc:  # noqa: BLE001  report, don't skip silently
            print(f"  {team}: later capture {ts} failed: {exc}")
            continue
        seen[ts] = {norm(n) for n in names}
    for r in rows:
        if r["kind"] != "not_on_snapshot":
            continue
        for col, ts in (("first_later_seen", caps[0]), ("last_later_seen", caps[-1])):
            if ts not in seen:
                r[col] = f"{ts}: fetch failed"
                continue
            hit = match_name(r["table_sponsor"], [n for n in seen[ts]]) if seen[ts] else None
            r[col] = f"{ts}: {'yes' if hit else 'no'}"


def main() -> None:
    sponsors = pd.read_csv(SPONSORS, dtype=str, keep_default_na=False)
    snaps = pd.read_csv(SNAPSHOTS, dtype=str, keep_default_na=False).set_index("team")
    rows: list[dict] = []
    for team, table in sponsors.groupby("team", sort=True):
        s = snaps.loc[team] if team in snaps.index else None
        snap = extract(team, read_html(ROOT / s.html_cache)) if s is not None and s.html_cache else []
        if not snap:
            reason = "R1 cannot be applied: no archived partner list " + (
                "(page content is rendered in the browser)" if s is not None and s.html_cache
                else "(no snapshot of a partner index page)")
            rows += unverified(team, table, reason, "" if s is None else s.snapshot_url)
        else:
            team_rows = compare_team(team, snap, table, s.snapshot_url)
            add_later_evidence(team, s.page, team_rows)
            rows += team_rows
        print(f"{team:13} snapshot partners: {len(snap):3}")
    cols = ["team", "kind", "snapshot_name", "snapshot_label", "table_sponsor",
            "table_source_tier", "table_tier", "table_status", "suggested_tier",
            "snapshot_url", "first_later_seen", "last_later_seen", "note"]
    df = pd.DataFrame(rows).reindex(columns=cols).fillna("")
    df.to_csv(OUT, index=False)
    print(df.groupby(["team", "kind"]).size().unstack(fill_value=0).to_string())
    new = check_new()
    print(new[["ticker", "sponsors", "result", "long_name", "first_date", "start_close", "reasons"]].to_string())



# ---------- Stage 1 checks on partners missing from the table ----------

# Classification of snapshot partners missing from sponsors.csv. Suggestions
# for the author, not edits: sponsors.csv is changed only by hand, with a note.
NEW_CANDIDATES = [
    # team, snapshot name, suggested status, issuer, ticker, source
    ("Alpine", "SEALSQ", "listed", "SEALSQ Corp", "LAES",
     "https://www.alpinef1.com/news/sealsq-team-partner-announcement"),
    ("Alpine", "Claro", "listed", "América Móvil", "AMXB.MX",
     "https://www.alpinef1.com/partners/team-partner-claro"),
    ("Alpine", "BlockDAG", "private", "BlockDAG (token project)", "",
     "https://www.alpinef1.com/news/new-partner-blockdag"),
    ("Aston Martin", "Celsius", "listed", "Celsius Holdings", "CELH",
     "https://www.astonmartinf1.com/en-GB/news/announcement/aston-martin-aramco-and-celsius-enter-multi-year-global-partnership"),
    ("Aston Martin", "Coinpayments", "private", "CoinPayments", "",
     "https://www.astonmartinf1.com/en-GB/news/announcement/coinpayments-becomes-global-partner-of-aston-martin-aramco"),
    ("Aston Martin", "Circle8", "private", "Circle8", "",
     "https://www.astonmartinf1.com/en-GB/news/announcement/aston-martin-aramco-finds-perfect-match-with-circle8"),
    ("Aston Martin", "Breitling", "private", "Breitling (fund-owned, Partners Group)", "",
     "https://rtrsports.com/en/blog/aston-martin-f1-sponsorship/"),
    ("Aston Martin", "Eight Sleep", "private", "Eight Sleep", "",
     "https://www.astonmartinf1.com/en-GB/news/announcement/aston-martin-aramco-turns-to-eight-sleep-to-support-competitive-edge"),
]
NEW_OUT = ROOT / "data" / "derived" / "freeze_new_ticker_check.csv"


def check_new(refresh: bool = False) -> pd.DataFrame:
    from f1fin import check_tickers as ct
    checks = []
    for team, name, status, issuer, ticker, _src in NEW_CANDIDATES:
        if status != "listed":
            continue
        c = ct.Check(ticker=ticker, issuer=issuer, teams=team, sponsors=name,
                     csv_status="candidate")
        checks.append(ct.apply_judgement(ct.check_ticker(c, refresh), refresh))
    df = ct.to_frame(checks)
    df.to_csv(NEW_OUT, index=False)
    return df


if __name__ == "__main__":
    main()
