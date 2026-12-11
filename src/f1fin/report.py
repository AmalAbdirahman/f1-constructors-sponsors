"""Stage 5: build the one-page GitHub Pages site in docs/ from derived data.

Run:  python -m f1fin.report      (make site)
Every number on the page is read from data/derived/ or from the engine's
constants (CLAUDE.md rule 5). docs/ is generated: do not hand-edit it.
"""
from __future__ import annotations

import html
import json
import re
import shutil
from datetime import date
from pathlib import Path

import pandas as pd
from plotly.offline import get_plotlyjs

from f1fin import returns as rt

ROOT = Path(__file__).resolve().parents[2]
DERIVED = ROOT / "data" / "derived"
DOCS = ROOT / "docs"
CALENDAR = ROOT / "data" / "ref" / "calendar.csv"

# One accent + neutrals (dataviz emphasis form; no team liveries).
ACCENT = "#257de0"  # validated: passes lightness, CVD and contrast checks
CONTEXT = "#d4d4d4"  # other teams, recessive
SAFETY_CAR = "#555555"  # ACWI, dashed and labelled (not colour alone)
WEEKEND = "rgba(85,85,85,0.07)"  # race weekend shading
TEXT, MUTED = "#191919", "#666666"

NFA = ("This is a light-hearted index, not financial advice. It makes no claim "
       "that sponsorship affects share prices or that share prices affect races.")

def rules_version(text: str) -> tuple[str, str]:
    """Latest version in the RULES.md changelog and the amendment range, e.g. ("1.1", "A1-A10")."""
    versions = re.findall(r"^- v(\d+\.\d+)", text, flags=re.M)
    amends = sorted({int(n) for n in re.findall(r"^\*\*A(\d+) ", text, flags=re.M)})
    span = f"A{amends[0]}&ndash;A{amends[-1]}" if amends else ""
    return versions[-1], span


def day_month(d: pd.Timestamp, year: bool = True) -> str:
    return f"{d.day} {d.strftime('%B %Y' if year else '%B')}"


def position_range(best, worst) -> str:
    if pd.isna(best):
        return ""
    best, worst = int(best), int(worst)
    return str(best) if best == worst else f"{best}&ndash;{worst}"


SOURCE_NAMES = {"yfinance": "Yahoo Finance via yfinance", "stockanalysis": "StockAnalysis"}


def overlapping_neighbours(st: pd.DataFrame) -> int:
    """Neighbouring pairs in the standings whose drop-one position ranges overlap."""
    b, w = st.pos_drop_one_best.astype(float).to_numpy(), st.pos_drop_one_worst.astype(float).to_numpy()
    return int(sum(b[i + 1] <= w[i] for i in range(len(st) - 1)))


DOWNLOADS = ["standings.csv", "stock_returns.csv", "manufacturers_cup.csv", "team_daily.csv",
             "standings_provisional.csv"]


def ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def rank_moves(prov: pd.DataFrame, final: pd.DataFrame, key: str) -> list[str]:
    """Stage 7: entries whose position differs between the provisional and final
    tables, as "X 2nd to 3rd", in final order. Both tables must hold the same entries."""
    p = prov.set_index(key).position.astype(int)
    f = final.set_index(key).position.astype(int).sort_values()
    if set(p.index) != set(f.index):
        raise ValueError(f"provisional and final {key}s differ: {sorted(set(p.index) ^ set(f.index))}")
    return [f"{k} {ordinal(p[k])} to {ordinal(v)}" for k, v in f.items() if p[k] != v]


def rank_change_note(team_moves: list[str], cup_moves: list[str], prov_day: pd.Timestamp) -> str:
    """One line on position changes since the provisional table."""
    since = f"since the provisional table ({day_month(prov_day, year=False)} close)"
    if not team_moves and not cup_moves:
        return f"No team and no Manufacturers' Cup entry changed position {since}."
    parts = [f"teams: {', '.join(team_moves) if team_moves else 'none'}",
             f"Manufacturers' Cup: {', '.join(cup_moves) if cup_moves else 'none'}"]
    return f"Position changes {since}: " + "; ".join(parts) + "."


def pct(x: float, digits: int = 1) -> str:
    if pd.isna(x):
        return ""
    if round(x * 100, digits) == 0:
        return f"{0:.{digits}%}"  # no signed zero
    return f"{x:+.{digits}%}".replace("-", "−")


def esc(x) -> str:
    return html.escape(str(x))


# ---------- chart ----------

def race_weekends(start: pd.Timestamp, end: pd.Timestamp) -> list[tuple[str, str, str]]:
    cal = pd.read_csv(CALENDAR, dtype=str, keep_default_na=False)
    cal = cal[cal.status != "cancelled"]
    out = []
    for r in cal.itertuples():
        a, b = pd.Timestamp(r.start_date), pd.Timestamp(r.race_date)
        if b >= start and a <= end:
            out.append((str(max(a, start).date()), str(min(b, end).date()), r.name))
    return out


def _num(x, digits: int = 6):
    """JSON-safe number: NaN -> None (JSON has no NaN)."""
    return None if pd.isna(x) else round(float(x), digits)


def page_data(st: pd.DataFrame, stocks: pd.DataFrame, daily: pd.DataFrame, bench_usd: float,
              weekends: list[tuple[str, str, str]]) -> dict:
    """Everything the page's script needs, read from the derived files only."""
    bench_col = [c for c in daily.columns if c.startswith("ACWI")][0]
    teams = [{"team": r.team, "pos": int(r.position), "n": int(r.n_issuers),
              "qualified": bool(r.qualified), "verified": bool(r.list_verified_r1),
              "ew_usd": _num(r.ew_usd), "ew_local": _num(r.ew_local),
              "tw_usd": _num(r.tw_usd), "tw_local": _num(r.tw_local),
              "best": None if pd.isna(r.pos_drop_one_best) else int(r.pos_drop_one_best),
              "worst": None if pd.isna(r.pos_drop_one_worst) else int(r.pos_drop_one_worst)}
             for r in st.itertuples()]
    lines = {}
    for team, g in stocks.groupby("team"):
        g = g.sort_values("tr_usd", ascending=False)
        lines[team] = [{"issuer": r.issuer, "ticker": r.ticker, "sponsors": r.sponsors,
                        "tier": r.tier, "ccy": r.currency, "local": _num(r.tr_local),
                        "fx": _num(r.fx_return), "usd": _num(r.tr_usd), "flags": r.flags}
                       for r in g.itertuples()]
    d = daily.round(4)  # 0.01% is finer than the chart can show; keeps the page small
    series = {c: [_num(v, 4) for v in d[c]] for c in d.columns if c != bench_col}
    return {"teams": teams, "lines": lines, "bench_usd": _num(bench_usd),
            "dates": [x.strftime("%Y-%m-%d") for x in d.index], "series": series,
            "bench": [_num(v, 4) for v in d[bench_col]],
            "weekends": [[a, b, n] for a, b, n in weekends],
            "colors": {"accent": ACCENT, "context": CONTEXT, "safety_car": SAFETY_CAR,
                       "weekend": WEEKEND}}


def script_json(obj) -> str:
    """JSON for a <script type="application/json"> block ("</" cannot close it)."""
    return json.dumps(obj, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")


# The page's own script: re-ranks the standings, opens a team's stocks, and
# draws one chart panel per team. Plain JS, no build step; plotly.js is inlined.
PAGE_JS = r"""
(function () {
  "use strict";
  var D = JSON.parse(document.getElementById("f1fin-data").textContent);
  var state = {weight: "ew", ccy: "usd", open: {}};
  var NAMES = {ew: "equal-weighted", tw: "tier-weighted", usd: "in USD", local: "in local currency"};

  function pct(x, d) {
    if (x === null || x === undefined) return "";
    d = (d === undefined) ? 1 : d;
    var f = Math.pow(10, d), v = Math.round(x * 100 * f) / f;
    if (v === 0) return (0).toFixed(d) + "%";
    return (v > 0 ? "+" : "−") + Math.abs(v).toFixed(d) + "%";
  }
  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c];
    });
  }
  function marks(t) {
    return (t.qualified ? "" : "*") + (t.verified ? "" : "&Dagger;");
  }

  // ---------- standings ----------
  function detailRow(t) {
    var rows = (D.lines[t.team] || []).map(function (l) {
      return "<tr><td>" + esc(l.sponsors) + (l.sponsors === l.issuer ? "" :
               " <span class='muted'>(" + esc(l.issuer) + ")</span>") + "</td>" +
             "<td>" + esc(l.ticker) + "</td><td>" + esc(l.tier) + "</td><td>" + esc(l.ccy) + "</td>" +
             "<td class='num'>" + pct(l.local) + "</td><td class='num'>" + pct(l.fx) + "</td>" +
             "<td class='num'>" + pct(l.usd) + "</td><td class='flags'>" + esc(l.flags) + "</td></tr>";
    }).join("");
    return "<tr class='detail'><td colspan='7'><p class='muted small'>" + esc(t.team) + ": " +
      t.n + " listed issuer" + (t.n === 1 ? "" : "s") + ", each 1/" + t.n +
      " of the equal-weighted portfolio at the start. Best first, in USD.</p>" +
      "<div class='scroll'><table class='sub'><thead><tr><th>Sponsor (issuer)</th><th>Ticker</th>" +
      "<th>Tier</th><th>Ccy</th><th class='num'>Local</th><th class='num'>FX</th>" +
      "<th class='num'>USD</th><th>Flags</th></tr></thead><tbody>" + rows +
      "</tbody></table></div></td></tr>";
  }

  function renderStandings() {
    var ccy = state.ccy, key = state.weight + "_" + ccy;
    var teams = D.teams.slice().sort(function (a, b) {
      var x = a[key], y = b[key];
      if (x === null && y === null) return a.pos - b.pos;
      if (x === null) return 1;
      if (y === null) return -1;
      return y - x;
    });
    var html = teams.map(function (t, i) {
      var open = !!state.open[t.team];
      var ew = t["ew_" + ccy], tw = t["tw_" + ccy];
      var twCell = tw === null ? "<span class='muted'>not verified&dagger;</span>" : pct(tw);
      var dash = "<span class='muted'>&mdash;</span>";
      // the Safety Car is in USD; the drop-one check is run on the official view only
      var vs = (ccy === "usd" && t[key] !== null) ? pct(t[key] - D.bench_usd) : dash;
      var official = key === "ew_usd";
      var range = (!official || t.best === null) ? dash : (t.best === t.worst ? String(t.best) :
                  t.best + "&ndash;" + t.worst);
      var rank = t[key] === null ? "&ndash;" : String(i + 1);
      return "<tr class='team" + (open ? " open" : "") + "'>" +
        "<td>" + rank + "</td>" +
        "<td><button class='expand' aria-expanded='" + open + "' data-team='" + esc(t.team) + "'>" +
        "<span class='caret' aria-hidden='true'>&#9656;</span>" + esc(t.team) + marks(t) + "</button></td>" +
        "<td class='num" + (state.weight === "ew" ? " sorted" : "") + "'>" + pct(ew) + "</td>" +
        "<td class='num" + (state.weight === "tw" ? " sorted" : "") + "'>" + twCell + "</td>" +
        "<td class='num'>" + t.n + "</td><td class='num'>" + vs + "</td>" +
        "<td class='num'>" + range + "</td></tr>" + (open ? detailRow(t) : "");
    }).join("");
    document.querySelector("#standings tbody").innerHTML = html;
    var heads = document.querySelectorAll("#standings thead th");
    heads[2].className = "num" + (state.weight === "ew" ? " sorted" : "");
    heads[3].className = "num" + (state.weight === "tw" ? " sorted" : "");
    document.getElementById("view-note").innerHTML =
      "Showing " + NAMES[state.weight] + " returns " + NAMES[ccy] + ". " +
      (state.weight === "ew" && ccy === "usd" ? "This is the official order." :
       "The official order is equal-weighted in USD; this view is for comparison.") +
      (state.weight === "tw" ? " Teams without verified tiers go to the bottom." : "") +
      (ccy === "usd" ? "" : " The Safety Car is in USD, so it has no local-currency comparison.") +
      (state.weight === "ew" && ccy === "usd" ? "" : " The drop-one column is computed for the official view only.") +
      " Click a team to see its stocks.";
  }

  document.querySelectorAll(".seg").forEach(function (seg) {
    seg.addEventListener("click", function (e) {
      var b = e.target.closest("button");
      if (!b) return;
      state[seg.dataset.ctl] = b.dataset.v;
      seg.querySelectorAll("button").forEach(function (x) {
        x.setAttribute("aria-pressed", String(x === b));
      });
      renderStandings();
    });
  });
  document.querySelector("#standings tbody").addEventListener("click", function (e) {
    var b = e.target.closest("button.expand");
    if (!b) return;
    var t = b.dataset.team;
    state.open[t] = !state.open[t];
    renderStandings();
  });
  renderStandings();

  // ---------- race panels ----------
  var all = [];
  Object.keys(D.series).forEach(function (k) { all = all.concat(D.series[k]); });
  all = all.concat(D.bench).filter(function (v) { return v !== null; });
  var lo = Math.min.apply(null, all), hi = Math.max.apply(null, all), pad = (hi - lo) * 0.06;
  var yr = [lo - pad, hi + pad];
  var shapes = D.weekends.map(function (w) {
    return {type: "rect", xref: "x", yref: "paper", x0: w[0], x1: w[1] + " 23:59", y0: 0, y1: 1,
            fillcolor: D.colors.weekend, line: {width: 0}, layer: "below"};
  });
  var grid = document.getElementById("race");
  var order = D.teams.slice().sort(function (a, b) { return a.pos - b.pos; });
  order.forEach(function (t) {
    var card = document.createElement("figure");
    card.className = "panel";
    card.innerHTML = "<figcaption><button class='to-team' data-team='" + esc(t.team) + "'>" +
      "<span class='pos'>" + t.pos + "</span>" + esc(t.team) + marks(t) + "</button>" +
      "<span class='ret'>" + pct(t.ew_usd) + "</span></figcaption><div class='plot'></div>";
    grid.appendChild(card);
    var traces = [];
    order.forEach(function (o) {
      if (o.team === t.team) return;
      traces.push({x: D.dates, y: D.series[o.team], mode: "lines", connectgaps: true,
                   line: {color: D.colors.context, width: 1}, hoverinfo: "skip", showlegend: false});
    });
    traces.push({x: D.dates, y: D.bench, mode: "lines", connectgaps: true, name: "Safety Car",
                 line: {color: D.colors.safety_car, width: 1.5, dash: "dash"},
                 hovertemplate: "%{y:+.1%}<extra>Safety Car</extra>"});
    traces.push({x: D.dates, y: D.series[t.team], mode: "lines", connectgaps: true, name: t.team,
                 line: {color: D.colors.accent, width: 2.2},
                 hovertemplate: "%{y:+.1%}<extra>" + esc(t.team) + "</extra>"});
    Plotly.newPlot(card.querySelector(".plot"), traces, {
      height: 250, margin: {l: 46, r: 10, t: 6, b: 28}, showlegend: false,
      paper_bgcolor: "#ffffff", plot_bgcolor: "#ffffff", hovermode: "x unified",
      font: {family: "system-ui, -apple-system, Segoe UI, sans-serif", size: 12, color: "#191919"},
      xaxis: {type: "date", tickformat: "%b", dtick: "M2", gridcolor: "#f2f2f2", showspikes: true,
              spikemode: "across", spikethickness: 1, spikecolor: "#999999", spikedash: "dot",
              hoverformat: "%-d %b %Y"},
      yaxis: {range: yr, tickformat: "+.0%", gridcolor: "#eeeeee", zeroline: true,
              zerolinecolor: "#bbbbbb", zerolinewidth: 1, fixedrange: true},
      shapes: shapes
    }, {displayModeBar: false, responsive: true});
  });
  grid.addEventListener("click", function (e) {
    var b = e.target.closest("button.to-team");
    if (!b) return;
    state.open[b.dataset.team] = true;
    renderStandings();
    document.getElementById("standings").scrollIntoView({behavior: "smooth", block: "start"});
  });
})();
"""


# ---------- tables ----------

def standings_table(st: pd.DataFrame) -> str:
    rows = []
    for r in st.itertuples():
        star = ("" if r.qualified else "*") + ("" if r.list_verified_r1 else "&Dagger;")
        tw = pct(r.tw_usd) if not pd.isna(r.tw_usd) else '<span class="muted">not verified&dagger;</span>'
        rows.append(f"<tr><td>{esc(r.position)}</td><td>{esc(r.team)}{star}</td>"
                    f"<td class='num'>{pct(r.ew_usd)}</td><td class='num'>{tw}</td>"
                    f"<td class='num'>{esc(r.n_issuers)}</td><td class='num'>{pct(r.excess_vs_acwi)}</td>"
                    f"<td class='num'>{position_range(r.pos_drop_one_best, r.pos_drop_one_worst)}</td></tr>")
    return ("<div class='scroll'><table id='standings'><thead><tr><th>Pos</th><th>Team</th><th class='num sorted'>Equal-weighted</th>"
            "<th class='num'>Tier-weighted</th><th class='num'>Listed issuers</th>"
            "<th class='num'>vs Safety Car</th><th class='num'>Position, any one stock dropped</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")


def cup_table(cup: pd.DataFrame) -> str:
    rows = [f"<tr><td>{esc(r.position)}</td><td>{esc(r.issuer)}</td><td class='num'>{pct(r.tr_usd)}</td>"
            f"<td>{esc(r.why_in_cup)}</td><td>{esc(r.pu_supplied_to) or '&mdash;'}</td></tr>"
            for r in cup.itertuples()]
    return ("<div class='scroll'><table class='cup'><thead><tr><th>Pos</th><th>Company</th><th class='num'>Total return (USD)</th>"
            "<th>Why it's here</th><th>Supplies engines to</th></tr></thead><tbody>"
            + "".join(rows) + "</tbody></table></div>")


# ---------- page ----------

def build_page() -> str:
    st_all = pd.read_csv(DERIVED / "standings.csv", keep_default_na=False, na_values=[""])
    bench = st_all[st_all.team.str.startswith("ACWI")].iloc[0]
    st = st_all[~st_all.team.str.startswith("ACWI")].copy()
    st["position"] = st.position.astype(int)
    st["n_issuers"] = st.n_issuers.astype(int)
    st["qualified"] = st.qualified.astype(str) == "True"
    st["list_verified_r1"] = st.list_verified_r1.astype(str) == "True"
    settled = (st.settled.astype(str) == "True").all()
    uni = pd.read_csv(DERIVED / "data_universe.csv", keep_default_na=False)
    rules_text = (ROOT / "RULES.md").read_text(encoding="utf-8")
    stocks = pd.read_csv(DERIVED / "stock_returns.csv", keep_default_na=False)
    cup = pd.read_csv(DERIVED / "manufacturers_cup.csv", keep_default_na=False)
    cup["tr_usd"] = cup.tr_usd.astype(float)
    daily = pd.read_csv(DERIVED / "team_daily.csv", index_col="date", parse_dates=True)

    window = st.window.iloc[0]
    start, end = rt.START, pd.Timestamp(window.split(" to ")[1].split(" ")[0])
    status = window.split("(")[-1].rstrip(")")
    as_of = f"{end.day} {end.strftime('%B %Y')}"
    data_json = script_json(page_data(st, stocks, daily, bench.ew_usd, race_weekends(start, end)))

    pending = stocks[stocks["flags"].str.contains(rt.PENDING_FLAG, regex=False)]
    # A line still waiting for its close means the build is not settled, whatever
    # standings.csv says (it may predate the check in returns.unsettled_reasons).
    settled = settled and pending.empty
    rebuilt = stocks[stocks.method.str.startswith("rebuilt")]
    fixed_fx = stocks[stocks["flags"].str.contains("|".join(re.escape(v["note"])
                                                            for v in rt.FX_FIXED.values()))]
    a9 = stocks[stocks["flags"].str.contains("A9:")]
    version, amendments = rules_version(rules_text)
    final_day = rt.FINISH["final"]
    sources = uni.price_source.value_counts()
    other_src = uni[uni.price_source != "yfinance"]
    src_note = (f"Daily prices from Yahoo Finance via yfinance for {sources.get('yfinance', 0)} of "
                f"{len(uni)} tickers")
    if len(other_src):
        src_note += "; " + ", ".join(f"{esc(SOURCE_NAMES.get(r.price_source, r.price_source))} for {esc(r.ticker)}" for r in other_src.itertuples())
    moved = st[st.pos_drop_one_best.astype(float) != st.pos_drop_one_worst.astype(float)]
    n_overlap = overlapping_neighbours(st)
    big = st.loc[st.max_change_drop_one.astype(float).idxmax()]
    n_lines, n_teams = len(stocks), len(st)
    unverified = sorted(st.team[~st.list_verified_r1])
    n_weekends = len(race_weekends(start, end))
    b = rt.BUDGET
    top3 = st.ew_usd.iloc[:3]
    spread_top = top3.max() - top3.min()

    pending_note = ""
    if len(pending):
        pending_note = (" For " + ", ".join(f"{esc(p.ticker)} ({esc(p.team)})" for p in pending.itertuples())
                        + f" the {as_of} close was not yet published, so its return runs to the day before.")
    star_note = ("" if st.qualified.all() else
                 f"<p class='muted'>* Did not qualify: fewer than {rt.R8_MIN} listed issuers (R8).</p>")
    if len(unverified):
        star_note += (f"<p class='muted'>&Dagger; {' and '.join(unverified)}: the sponsor list could not "
                      "be checked against an archived partner page from the start date (R1), so it "
                      "comes from the project's draft table. Their positions rest on a list nobody "
                      "can verify after the fact.</p>")
    if settled and status == "final":
        prov_st = pd.read_csv(DERIVED / "standings_provisional.csv", keep_default_na=False)
        prov_st = prov_st[~prov_st.team.str.startswith("ACWI")]
        prov_cup = pd.read_csv(DERIVED / "manufacturers_cup_provisional.csv", keep_default_na=False)
        note = rank_change_note(rank_moves(prov_st, st, "team"), rank_moves(prov_cup, cup, "issuer"),
                                rt.FINISH["provisional"])
        banner = (f"<strong>Final, as of the {as_of} close</strong> (the chequered flag: each "
                  f"market's last close on or before {day_month(final_day)}, rule A7). {esc(note)}")
    elif settled:
        banner = (f"<strong>Provisional, as of the {as_of} close.</strong> The final standings use "
                  f"the last close on or before {day_month(final_day)} (rule A7).")
    else:
        banner = (f"<strong>Preview, not yet the {as_of} close.</strong> Built before every {as_of} "
                  "close and exchange rate was final, so these figures can still move. The final "
                  f"standings use the last close on or before {day_month(final_day)} (rule A7).")
    not_impl = "".join(f"<li>{esc(k)}: {esc(v)}.</li>" for k, v in rt.NOT_IMPLEMENTED.items())
    a9_note = (f" {len(a9)} line{'s' if len(a9) != 1 else ''} fall{'s' if len(a9) == 1 else ''} under "
               "A9 (a sponsor that left its exchange or stopped trading): "
               + ", ".join(f"{esc(r.ticker)} ({esc(r.team)})" for r in a9.itertuples()) + "."
               ) if len(a9) else ""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>The F1 Financial Constructors' Championship 2026</title>
<style>
  :root {{ color-scheme: light; }}
  body {{ font-family: system-ui, -apple-system, "Segoe UI", sans-serif; color: {TEXT};
         background: #fff; margin: 0; line-height: 1.55; }}
  main {{ max-width: 1040px; margin: 0 auto; padding: 24px 20px 72px; }}
  h1 {{ font-size: 1.9rem; margin: 0.2em 0 0.1em; }}
  h2 {{ font-size: 1.3rem; margin-top: 2.2em; border-bottom: 1px solid #e6e6e6; padding-bottom: 4px; }}
  .muted {{ color: {MUTED}; }}
  .banner {{ background: #f6f6f6; border-left: 4px solid {SAFETY_CAR}; padding: 10px 14px; margin: 16px 0; }}
  table {{ border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; margin: 8px 0; }}
  th, td {{ text-align: left; padding: 6px 10px; border-bottom: 1px solid #eee; }}
  th {{ font-weight: 600; border-bottom: 1px solid #ccc; }}
  .num {{ text-align: right; }}
  caption {{ caption-side: bottom; text-align: left; color: {MUTED}; padding-top: 6px; font-size: 0.9rem; }}
  ul {{ padding-left: 1.2em; }}
  code {{ background: #f3f3f3; padding: 0 3px; border-radius: 3px; }}
  .small {{ font-size: 0.88rem; }}
  .scroll {{ overflow-x: auto; }}
  th.sorted, td.sorted {{ font-weight: 600; }}
  th.sorted {{ box-shadow: inset 0 -2px 0 {ACCENT}; }}
  .controls {{ display: flex; flex-wrap: wrap; align-items: center; gap: 10px 18px; margin: 12px 0 6px; }}
  .ctl {{ display: flex; align-items: center; gap: 8px; }}
  .ctl-label {{ color: {MUTED}; font-size: 0.9rem; }}
  .seg {{ display: inline-flex; border: 1px solid #cfcfcf; border-radius: 8px; overflow: hidden; }}
  .seg button {{ font: inherit; font-size: 0.9rem; border: 0; background: #fff; color: {TEXT};
                padding: 6px 12px; cursor: pointer; }}
  .seg button + button {{ border-left: 1px solid #cfcfcf; }}
  .seg button[aria-pressed="true"] {{ background: {TEXT}; color: #fff; }}
  .seg button:focus-visible, button.expand:focus-visible, button.to-team:focus-visible
    {{ outline: 2px solid {ACCENT}; outline-offset: 2px; }}
  #view-note {{ margin: 2px 0 10px; }}
  button.expand, button.to-team {{ font: inherit; color: inherit; background: none; border: 0;
                                   padding: 0; cursor: pointer; text-align: left; }}
  button.expand:hover, button.to-team:hover {{ text-decoration: underline; }}
  .caret {{ display: inline-block; width: 1em; color: {MUTED}; transition: transform .15s; }}
  tr.open .caret {{ transform: rotate(90deg); }}
  tr.team:hover {{ background: #fafafa; }}
  tr.detail > td {{ background: #f8f8f8; padding: 10px 14px 14px; }}
  table.sub {{ font-size: 0.86rem; margin: 0; }}
  table.sub th, table.sub td {{ padding: 4px 8px; border-bottom: 1px solid #e8e8e8; }}
  td.flags {{ color: {MUTED}; max-width: 340px; }}
  table.cup td:nth-child(4) {{ max-width: 380px; }}
  .key {{ display: flex; flex-wrap: wrap; gap: 6px 22px; margin: 14px 0 6px; font-size: 0.9rem; color: {MUTED}; }}
  .key span {{ display: inline-flex; align-items: center; gap: 7px; }}
  .race-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 440px), 1fr));
               gap: 30px 30px; margin-top: 18px; }}
  .panel {{ margin: 0; border: 1px solid #ececec; border-radius: 10px; padding: 12px 12px 4px; }}
  .panel figcaption {{ display: flex; justify-content: space-between; align-items: baseline;
                      padding: 0 4px 6px; font-weight: 600; }}
  .panel .pos {{ display: inline-block; min-width: 1.6em; color: {MUTED}; font-weight: 400; }}
  .panel .ret {{ font-variant-numeric: tabular-nums; }}
</style>
</head>
<body>
<main>
<p class="muted">2026 season &middot; {esc(status)} results</p>
<h1>The F1 Financial Constructors' Championship 2026</h1>
<p>Each Formula 1 team gets a portfolio of its publicly listed sponsors. Teams are ranked by
that portfolio's total return in US dollars, from the last close before the first race
({start.day} {start.strftime('%B %Y')}) to the {as_of} close.</p>
<div class="banner">{banner} {NFA}</div>

<h2>Standings</h2>
<div class="controls">
  <div class="ctl"><span class="ctl-label">Rank by</span>
    <div class="seg" data-ctl="weight" role="group" aria-label="Weighting">
      <button data-v="ew" aria-pressed="true">Equal-weighted</button><button data-v="tw" aria-pressed="false">Tier-weighted</button></div></div>
  <div class="ctl"><span class="ctl-label">Currency</span>
    <div class="seg" data-ctl="ccy" role="group" aria-label="Currency">
      <button data-v="usd" aria-pressed="true">USD</button><button data-v="local" aria-pressed="false">Local</button></div></div>
</div>
<p id="view-note" class="muted small">Equal-weighted returns in USD: the official order.</p>
{standings_table(st)}
<p class="muted">Equal-weighted, buy-and-hold, total return in USD (dividends included). The
Safety Car is the iShares MSCI ACWI ETF: {pct(bench.ew_usd)} over the same window.
&dagger; Tier-weighted figures need the team's partner tiers as published at the start
date; for {" and ".join(unverified)} no archived partner page exists, so none is shown.
Tier weights are title {b['title']:.0%}, top tier {b['top']:.0%}, other {b['other']:.0%},
so a single stock can move them a long way.{pending_note}</p>
{star_note}
<p>The top three are {spread_top * 100:.1f} percentage points apart. The last column drops one
stock from one team at a time, leaving every other team as it is: {len(moved)} of {n_teams} teams
can change position that way, and the biggest single change is {big.team}'s, at
{big.max_change_drop_one * 100:.1f} percentage points. Read the order as a light-hearted
scoreboard, not as evidence that one set of sponsors is better than another.</p>

<h2>The race</h2>
<p class="muted">Cumulative total return in USD, equal-weighted, {start.day} {start.strftime('%b')} to
{end.day} {end.strftime('%b %Y')}. One panel per team in standings order: the team in blue,
the other teams in grey, the Safety Car (ACWI) dashed. Shaded bands are the {n_weekends} race
weekends in the window. Every panel uses the same scale. Hover for values; click a team's name
to see its stocks. Lines join across days a market is shut; each holding keeps its last close.</p>
<div class="key" aria-hidden="true">
  <span><svg width="26" height="8"><line x1="0" y1="4" x2="26" y2="4" stroke="{ACCENT}" stroke-width="2.2"/></svg>the team</span>
  <span><svg width="26" height="8"><line x1="0" y1="4" x2="26" y2="4" stroke="{CONTEXT}" stroke-width="1.5"/></svg>the other teams</span>
  <span><svg width="26" height="8"><line x1="0" y1="4" x2="26" y2="4" stroke="{SAFETY_CAR}" stroke-width="1.5" stroke-dasharray="5 3"/></svg>Safety Car (ACWI)</span>
  <span><svg width="16" height="12"><rect width="16" height="12" fill="{WEEKEND}"/></svg>race weekend</span>
</div>
<div id="race" class="race-grid"></div>
<noscript><p class="muted">The race charts need JavaScript. The daily series is in team_daily.csv below.</p></noscript>

<h2>Manufacturers' Cup</h2>
<p>Companies that own a team, or build its engines, are kept out of the main index (R3) and
ranked here on their own share price (A6). So the Cup is owners plus engine makers, not engine
makers alone: that is why Renault and General Motors are here, though neither supplies an engine
in 2026.</p>
{cup_table(cup)}

<h2>Method</h2>
<p>The full rulebook is <a href="RULES.md">RULES.md</a> (version {version}, with amendments {amendments}).
In short:</p>
<ul>
  <li><strong>Who counts.</strong> The sponsors on each team's own partner page in the Wayback
  Machine snapshot nearest to {start.day} {start.strftime('%B')}, on or before it (R1). Sponsors
  that joined later are left out; sponsors that left stay in (R6).</li>
  <li><strong>Which shares.</strong> A private sponsor counts only through a listed parent that
  owns a majority of it, or whose own brand it is (R4). One line per company per team, on its
  primary listing (R5). Owners, engine makers, the tyre supplier, governments and
  non-profits are excluded (R3, R9).</li>
  <li><strong>Returns.</strong> Total return with dividends, converted to USD at each day's
  exchange rate. Buy-and-hold from equal weights, with no rebalancing. A sponsor taken over for
  cash becomes cash at the deal price (R7, A3).</li>
  <li><strong>Tiers.</strong> Title, top tier and other come from the team's own labels (R2).
  An empty tier's weight goes to the others in proportion.</li>
  <li><strong>Data.</strong> {src_note}, with checks for gaps,
  stale prices and large moves. Of {n_lines} team lines, {len(rebuilt)} use total return rebuilt
  from the provider's own close and dividends, because its adjusted close under-counted the
  dividend; {len(fixed_fx)} convert at the Saudi riyal's official peg because the downloaded
  rate failed a peg check.{a9_note} All such lines are flagged in the CSV.</li>
  <li><strong>Not implemented</strong>, because no case has come up; each would need new code
  before it could be scored:<ul>{not_impl}</ul></li>
</ul>

<h2>What this does not show</h2>
<ul>
  <li>Any link between sponsoring F1 and these returns, in either direction. The returns are
  the sponsors' share returns; nothing here says the sponsorship, or how the team raced, had
  anything to do with them.</li>
  <li>Private sponsors, state-owned sponsors and owners, which are often a team's biggest
  backers. The index sees only the listed part of each team's partner list.</li>
  <li>Whether the gaps are meaningful. Teams hold between {st.n_issuers.min()} and
  {st.n_issuers.max()} stocks, and dropping a single stock moves {len(moved)} of {n_teams} teams
  (see the last column of the standings). For {n_overlap} of the {n_teams - 1} pairs of
  neighbouring teams, those position ranges overlap.</li>
  <li>Partner lists for {" and ".join(unverified)} checked against a dated archive: they come from
  the draft table instead (R1 could not be applied).</li>
  <li>Fees, taxes or trading costs. The benchmark is net of fees and withholding tax; the
  portfolios are not. The size of that mismatch is not estimated here.</li>
</ul>

<h2>Data</h2>
<p>Derived returns only; no raw prices are published.</p>
<ul>
{"".join(f'<li><a href="data/{f}" download>{f}</a></li>' for f in DOWNLOADS)}
</ul>
<p class="muted">{NFA} No team, livery or sponsor logos are used. Built {date.today().isoformat()}
from the project's code; every number on this page is generated, not typed.</p>
</main>
<script type="application/json" id="f1fin-data">{data_json}</script>
<script>{get_plotlyjs()}</script>
<script>{PAGE_JS}</script>
</body>
</html>
"""


def main() -> None:
    DOCS.mkdir(exist_ok=True)
    (DOCS / "data").mkdir(exist_ok=True)
    for f in DOWNLOADS:
        shutil.copy(DERIVED / f, DOCS / "data" / f)
    shutil.copy(ROOT / "RULES.md", DOCS / "RULES.md")
    (DOCS / ".nojekyll").write_text("", encoding="utf-8")
    (DOCS / "index.html").write_text(build_page(), encoding="utf-8")
    print(f"wrote {DOCS.relative_to(ROOT)}/index.html")


if __name__ == "__main__":
    main()
