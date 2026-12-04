"""One-off: apply the author-approved Stage 2 resolutions (2026-12-04) to
data/ref/sponsors.csv. Evidence for each change: data/derived/freeze_diff.csv
and data/derived/freeze_resolution.csv. Removed rows are kept, unchanged, in
data/ref/removed_sponsors.csv with the reason. Do not rerun: it is not
idempotent (it would append to existing notes again).
"""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SP = ROOT / "data" / "ref" / "sponsors.csv"
REMOVED = ROOT / "data" / "ref" / "removed_sponsors.csv"
SNAPS = ROOT / "data" / "derived" / "snapshots.csv"
TAG = "2026-12-04 Stage 2"

LATER = "not on the freeze snapshot; joined after the freeze (R6)"
R1 = "not on the freeze snapshot (R1)"
REMOVE = {
    ("Alpine", "Adobe"): f"{LATER}: announced 22 Oct 2026, starts 2027. https://news.adobe.com/news/2026/10/adobe-bwt-alpine-formula-one-team-partner",
    ("Alpine", "Valvoline"): f"{LATER}: from the Italian GP, Sept 2026. https://www.alpinef1.com/news/new-partnership-with-valvoline",
    ("Alpine", "Skip"): f"{R1}; absent from 17 Mar and 18 May captures too. https://www.alpinef1.com/news/skip-joins-as-regional-partner",
    ("Alpine", "Mercado Libre"): f"{R1}, applied literally by author decision: renewal announced on the eve of the first race, on the page from the 17 Mar capture. https://alpinef1.com/news/mercado-libre-renews-as-team-partner",
    ("Alpine", "The Venetian Resort"): f"{LATER}: on the 18 May capture.",
    ("Alpine", "D3O"): f"{LATER}: on the 18 May capture.",
    ("Aston Martin", "Ogio"): f"{R1}; absent from all 2026 captures (18 Feb, 14 Mar, 9 Jun).",
    ("Aston Martin", "BK8 News"): f"{R1}; absent from all 2026 captures.",
    ("Audi", "Glasurit"): f"{R1}, applied literally by author decision: announced 5 Mar 2026, after the 19 Feb snapshot; on the page from 17 Mar. https://contenthub.audif1.com/en/releases/glasurit-becomes-exclusive-paint-supplier-of-audi-revolut-f1-team-for-2026-debut-151",
    ("Audi", "Bell Helmets"): f"{R1}; absent from 19 Feb, 17 Mar and 7 Jun captures.",
    ("Audi", "Libertex"): f"{LATER}: on the 17 Mar capture.",
    ("Audi", "Mammoet"): f"{LATER}: on the 17 Mar capture.",
    ("Audi", "Specialized"): f"{LATER}: on the 7 Jun capture.",
    ("Audi", "Sabelt"): f"{R1}; absent from 17 Mar and 7 Jun captures too.",
    ("Audi", "JigSpace"): f"{R1}; absent from 17 Mar and 7 Jun captures too.",
    ("Audi", "Öhlins"): f"{R1}; absent from 17 Mar and 7 Jun captures too.",
    ("Cadillac", "3M"): f"{LATER}: announced 30 Jun 2026. https://news.3m.com/2026-06-30-3M-joins-Cadillac-Formula-1-R-Team-as-Official-Material-Science-Partner-to-accelerate-racing-performance",
    ("Cadillac", "Frontieras North America"): f"{R1}; absent from all captures to 10 Jun.",
    ("Haas", "Bradesco"): f"{LATER}: announced 5 Nov 2026, valid from 2027. https://www.sportbusiness.com/news/camara-debut-unlocks-bradesco-deal-for-haas/",
    ("Haas", "Singha"): f"{LATER}: on the 9 Mar capture.",
    ("Haas", "MoneyGram"): f"{R1}; absent from all captures to 25 Jun.",
    ("Haas", "Tricorp Workwear"): f"{R1}; absent from all captures to 25 Jun.",
    ("Racing Bulls", "Piquadro"): f"table error, {R1}: moved to Audi for 2026 (Audi row kept). https://www.blackbookmotorsport.com/news/f1-audi-piquadro-luggage-partner-sponsorship-january-2026/",
    ("Racing Bulls", "Cefla"): f"{LATER}: on the 7 Mar capture.",
    ("Racing Bulls", "Riedel"): f"{R1}; absent from all captures to 19 Jun.",
    ("Red Bull", "Clear (Unilever)"): f"{R1}, applied literally by author decision: announced 21 Jan 2026 but absent from 13 Feb, 12 Mar and 7 Jun captures. https://cosmeticsbusiness.com/unilevers-clear-partners-with-oracle-red-bull-racing-team",
    ("Red Bull", "Indeed"): f"{LATER}: announced before round 2; on the 12 Mar capture. https://www.redbullracing.com/int-en/oracle-red-bull-racing-and-indeed-announce-new-partnership",
    ("Red Bull", "DAMAC Properties"): f"{LATER}: on the 12 Mar capture.",
    ("Williams", "Girard-Perregaux"): f"{LATER}: on the 8 Mar capture.",
    ("Williams", "Estrella Galicia 0,0"): f"{R1}; absent from all captures to 16 Jun.",
}

# (team, sponsor) -> field changes and the note to append
CHANGE = {
    ("Aston Martin", "Circle"): (
        {"sponsor": "Circle8", "status": "private", "issuer": "Circle8", "ticker": "",
         "source_tier": "Global Partners"},
        "table error: the page shows Circle8 (IT talent matching), not Circle Internet Group (CRCL). https://www.astonmartinf1.com/en-GB/news/announcement/aston-martin-aramco-finds-perfect-match-with-circle8"),
    ("Aston Martin", "Cognizant"): ({"tier": "other", "source_tier": "Premium Partners"},
        "R2: page ranks Principal (Ma'aden only) above Premium, so other"),
    ("Aston Martin", "NetApp"): ({"tier": "other", "source_tier": "Global Partners"},
        "R2: listed under Global Partners, so other"),
    ("Audi", "bp / Castrol"): ({"tier": "top", "source_tier": "Principal Partner"},
        "R2: labelled Principal Partner on the freeze snapshot, so top"),
    ("Audi", "Visit Qatar"): ({"tier": "top", "source_tier": "Principal Partner"},
        "R2: labelled Principal Partner on the freeze snapshot, so top"),
}

ADD = [
    ("Alpine", "Team Partner", "other", "SEALSQ", "listed", "SEALSQ Corp", "LAES",
     "on the freeze snapshot. Stage 1 warn: one move beyond 25% without heavy volume. https://www.alpinef1.com/news/sealsq-team-partner-announcement"),
    ("Alpine", "Team Partner", "other", "Claro", "listed", "América Móvil", "AMXB.MX",
     "on the freeze snapshot; Claro is América Móvil's own brand (R4), as at Cadillac. Stage 1 pass. https://www.alpinef1.com/partners/team-partner-claro"),
    ("Alpine", "Team Partner", "other", "BlockDAG", "private", "BlockDAG", "",
     "on the freeze snapshot; token project, no listed equity. https://www.alpinef1.com/news/new-partner-blockdag"),
    ("Aston Martin", "Global Partners", "other", "Celsius", "listed", "Celsius Holdings", "CELH",
     "on the freeze snapshot; announced 23 Jan 2026. Stage 1 pass. https://www.astonmartinf1.com/en-GB/news/announcement/aston-martin-aramco-and-celsius-enter-multi-year-global-partnership"),
    ("Aston Martin", "Global Partners", "other", "CoinPayments", "private", "CoinPayments", "",
     "on the freeze snapshot. https://www.astonmartinf1.com/en-GB/news/announcement/coinpayments-becomes-global-partner-of-aston-martin-aramco"),
    ("Aston Martin", "Global Partners", "other", "Breitling", "private", "Breitling", "",
     "on the freeze snapshot; held by private-equity funds (Partners Group), not a majority-owned subsidiary of a listed parent (R4). https://rtrsports.com/en/blog/aston-martin-f1-sponsorship/"),
    ("Aston Martin", "Official Partners", "other", "Eight Sleep", "private", "Eight Sleep", "",
     "on the freeze snapshot. https://www.astonmartinf1.com/en-GB/news/announcement/aston-martin-aramco-turns-to-eight-sleep-to-support-competitive-edge"),
]

UNVERIFIED = ("R1 unverified: no archived partner list at the freeze ({why}); "
              "kept from the draft table, tier not verified under R2 (author decision)")
WHY = {"Ferrari": "archived page is a client-rendered shell",
       "McLaren": "no archived partner index page"}


def add_note(old: str, new: str) -> str:
    return f"{old}; {TAG}: {new}" if old else f"{TAG}: {new}"


def main() -> None:
    with SP.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    fields = list(rows[0].keys())
    snap = {r["team"]: r["snapshot_url"] for r in csv.DictReader(SNAPS.open(encoding="utf-8"))}

    keep, removed, seen = [], [], set()
    for r in rows:
        key = (r["team"], r["sponsor"])
        if key in REMOVE:
            removed.append({**r, "removed_reason": f"{TAG}: {REMOVE[key]}",
                            "snapshot_url": snap.get(r["team"], "")})
            seen.add(key)
            continue
        if key in CHANGE:
            fieldset, note = CHANGE[key]
            r.update(fieldset)
            r["note"] = add_note(r["note"], note)
            seen.add(key)
        if r["team"] in WHY:
            r["note"] = add_note(r["note"], UNVERIFIED.format(why=WHY[r["team"]]))
        keep.append(r)
    missing = (set(REMOVE) | set(CHANGE)) - seen
    assert not missing, f"rows not found: {missing}"

    for team, st, tier, sponsor, status, issuer, ticker, note in ADD:
        keep.append(dict(zip(fields, [team, st, tier, sponsor, status, issuer, ticker,
                                      f"{TAG}: {note}"])))

    out_fields = fields + ["snapshot_url"]
    for r in keep:
        r["snapshot_url"] = "" if r["team"] in WHY else snap.get(r["team"], "")
    keep.sort(key=lambda r: r["team"])  # stable: original order within team
    with SP.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=out_fields, lineterminator="\n")
        w.writeheader()
        w.writerows(keep)
    with REMOVED.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=out_fields + ["removed_reason"], lineterminator="\n")
        w.writeheader()
        w.writerows(removed)
    print(f"kept {len(keep)}, removed {len(removed)}, added {len(ADD)}, changed {len(CHANGE)}")


if __name__ == "__main__":
    main()
