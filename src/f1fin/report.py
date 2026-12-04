"""Stage 5: build the one-page GitHub Pages site in docs/ from derived data.

Run:  python -m f1fin.report      (make site)
Every number on the page is read from data/derived/ or from the engine's
constants (CLAUDE.md rule 5). docs/ is generated: do not hand-edit it.
"""
from __future__ import annotations

import html
import shutil
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from f1fin import returns as rt

ROOT = Path(__file__).resolve().parents[2]
DERIVED = ROOT / "data" / "derived"
DOCS = ROOT / "docs"
CALENDAR = ROOT / "data" / "ref" / "calendar.csv"

# One accent + neutrals (dataviz emphasis form; no team liveries).
ACCENT = "#257de0"  # validated: passes lightness, CVD and contrast checks
CONTEXT = "#d4d4d4"  # other teams, recessive
SAFETY_CAR = "#555555"  # ACWI, dashed and labelled (not colour alone)
WEEKEND = "rgba(85,85,85,0.13)"  # race weekend shading
TEXT, MUTED = "#191919", "#666666"

NFA = ("This is a light-hearted index, not financial advice. It makes no claim "
       "that sponsorship affects share prices or that share prices affect races.")

DOWNLOADS = ["standings.csv", "stock_returns.csv", "manufacturers_cup.csv", "team_daily.csv"]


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


def build_chart(daily: pd.DataFrame, order: list[str], labels: dict[str, str],
                start: pd.Timestamp, end: pd.Timestamp) -> str:
    bench = [c for c in daily.columns if c.startswith("ACWI")][0]
    daily = daily.round(4)  # 0.01% is finer than the chart can show; keeps the page small
    cols = 3
    rows = -(-len(order) // cols)
    fig = make_subplots(rows=rows, cols=cols, shared_xaxes=True, shared_yaxes=True,
                        subplot_titles=[labels[t] for t in order],
                        vertical_spacing=0.06, horizontal_spacing=0.03)
    weekends = race_weekends(start, end)
    for i, team in enumerate(order):
        r, c = i // cols + 1, i % cols + 1
        for other in order:  # context: every other team, recessive, no hover
            if other != team:
                fig.add_trace(go.Scatter(x=daily.index, y=daily[other], mode="lines",
                                         line=dict(color=CONTEXT, width=1), hoverinfo="skip", connectgaps=True,
                                         showlegend=False), row=r, col=c)
        fig.add_trace(go.Scatter(x=daily.index, y=daily[bench], mode="lines", name="Safety Car (ACWI)",
                                 line=dict(color=SAFETY_CAR, width=1.5, dash="dash"), connectgaps=True,
                                 hovertemplate="Safety Car (ACWI)<br>%{x|%d %b}: %{y:+.1%}<extra></extra>",
                                 showlegend=(i == 0), legendgroup="sc"), row=r, col=c)
        fig.add_trace(go.Scatter(x=daily.index, y=daily[team], mode="lines", name="Team (panel)",
                                 line=dict(color=ACCENT, width=2), connectgaps=True,
                                 hovertemplate=f"{esc(team)}<br>%{{x|%d %b}}: %{{y:+.1%}}<extra></extra>",
                                 showlegend=(i == 0), legendgroup="team"), row=r, col=c)
    # weekend bands after the traces: plotly skips shapes on still-empty subplots
    for i in range(len(order)):
        r, c = i // cols + 1, i % cols + 1
        for a, b_, _name in weekends:
            fig.add_vrect(x0=a, x1=b_, fillcolor=WEEKEND, line_width=0, layer="below", row=r, col=c)
    fig.add_trace(go.Scatter(x=[None], y=[None], mode="lines", name="Other teams",
                             line=dict(color=CONTEXT, width=1)), row=1, col=1)
    fig.update_yaxes(tickformat="+.0%", gridcolor="#eeeeee", zeroline=True,
                     zerolinecolor="#bbbbbb", zerolinewidth=1)
    fig.update_xaxes(gridcolor="#f4f4f4", tickformat="%b", dtick="M2")
    fig.update_annotations(font=dict(size=13, color=TEXT))
    fig.update_layout(height=260 * rows, margin=dict(l=50, r=10, t=70, b=30),
                      plot_bgcolor="#ffffff", paper_bgcolor="#ffffff",
                      font=dict(family="system-ui, -apple-system, Segoe UI, sans-serif",
                                color=TEXT, size=12),
                      hovermode="closest",
                      legend=dict(orientation="h", y=1.04, x=0, yanchor="bottom"))
    return fig.to_html(full_html=False, include_plotlyjs=True,
                       config={"displaylogo": False, "responsive": True})


# ---------- tables ----------

def standings_table(st: pd.DataFrame) -> str:
    rows = []
    for r in st.itertuples():
        star = "" if r.qualified else "*"
        tw = pct(r.tw_usd) if not pd.isna(r.tw_usd) else '<span class="muted">not verified&dagger;</span>'
        rows.append(f"<tr><td>{esc(r.position)}</td><td>{esc(r.team)}{star}</td>"
                    f"<td class='num'>{pct(r.ew_usd)}</td><td class='num'>{tw}</td>"
                    f"<td class='num'>{esc(r.n_issuers)}</td><td class='num'>{pct(r.excess_vs_acwi)}</td></tr>")
    return ("<table><thead><tr><th>Pos</th><th>Team</th><th class='num'>Equal-weighted</th>"
            "<th class='num'>Tier-weighted</th><th class='num'>Listed issuers</th>"
            "<th class='num'>vs Safety Car</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>")


def cup_table(cup: pd.DataFrame) -> str:
    rows = [f"<tr><td>{esc(r.position)}</td><td>{esc(r.issuer)}</td><td class='num'>{pct(r.tr_usd)}</td>"
            f"<td>{esc(r.teams_owned_or_affiliated)}</td><td>{esc(r.pu_supplied_to) or '&mdash;'}</td></tr>"
            for r in cup.itertuples()]
    return ("<table><thead><tr><th>Pos</th><th>Company</th><th class='num'>Total return (USD)</th>"
            "<th>Owns or affiliated with</th><th>Supplies engines to</th></tr></thead><tbody>"
            + "".join(rows) + "</tbody></table>")


# ---------- page ----------

def build_page() -> str:
    st_all = pd.read_csv(DERIVED / "standings.csv", keep_default_na=False, na_values=[""])
    bench = st_all[st_all.team.str.startswith("ACWI")].iloc[0]
    st = st_all[~st_all.team.str.startswith("ACWI")].copy()
    st["position"] = st.position.astype(int)
    st["n_issuers"] = st.n_issuers.astype(int)
    st["qualified"] = st.qualified.astype(str) == "True"
    stocks = pd.read_csv(DERIVED / "stock_returns.csv", keep_default_na=False)
    cup = pd.read_csv(DERIVED / "manufacturers_cup.csv", keep_default_na=False)
    cup["tr_usd"] = cup.tr_usd.astype(float)
    daily = pd.read_csv(DERIVED / "team_daily.csv", index_col="date", parse_dates=True)

    window = st.window.iloc[0]
    start, end = rt.START, pd.Timestamp(window.split(" to ")[1].split(" ")[0])
    status = window.split("(")[-1].rstrip(")")
    as_of = f"{end.day} {end.strftime('%B %Y')}"
    order = list(st.team)
    labels = {r.team: f"{r.position}. {r.team}  {pct(r.ew_usd)}" for r in st.itertuples()}
    chart = build_chart(daily, order, labels, start, end)

    pending = stocks[stocks["flags"].str.contains("not yet published")]
    rebuilt = stocks[stocks.method.str.startswith("rebuilt")]
    fixed_fx = stocks[stocks["flags"].str.contains("official 3.75 peg")]
    n_lines, n_teams = len(stocks), len(st)
    unverified = sorted(rt.TIERS_UNVERIFIED)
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
  main {{ max-width: 980px; margin: 0 auto; padding: 24px 20px 64px; }}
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
</style>
</head>
<body>
<main>
<p class="muted">2026 season &middot; {esc(status)} results</p>
<h1>The F1 Financial Constructors' Championship 2026</h1>
<p>Each Formula 1 team gets a portfolio of its publicly listed sponsors. Teams are ranked by
that portfolio's total return in US dollars, from the last close before the first race
({start.day} {start.strftime('%B %Y')}) to the {as_of} close.</p>
<div class="banner"><strong>Provisional, as of the {as_of} close.</strong> The final standings use
the close on 7 December 2026 (rule A7). {NFA}</div>

<h2>Standings</h2>
{standings_table(st)}
<p class="muted">Equal-weighted, buy-and-hold, total return in USD (dividends included). The
Safety Car is the iShares MSCI ACWI ETF: {pct(bench.ew_usd)} over the same window.
&dagger; Tier-weighted figures need the team's partner tiers as published at the start
date; for {" and ".join(unverified)} no archived partner page exists, so none is shown.
Tier weights are title {b['title']:.0%}, top tier {b['top']:.0%}, other {b['other']:.0%},
so a single stock can move them a long way.{pending_note}</p>
{star_note}
<p>The top three are {spread_top * 100:.1f} percentage points apart, and a single stock can move a
team by several points. Read the order as a light-hearted scoreboard, not as evidence that one
set of sponsors is better than another.</p>

<h2>The race</h2>
<p class="muted">Cumulative total return in USD, equal-weighted, {start.day} {start.strftime('%b')} to
{end.day} {end.strftime('%b %Y')}. One panel per team in standings order: the team in blue,
the other teams in grey, the Safety Car (ACWI) dashed. Shaded bands are the {n_weekends} race
weekends in the window. Hover for values. Lines join across days a
market is shut; each holding keeps its last close.</p>
{chart}

<h2>Manufacturers' Cup</h2>
<p>Owners and power-unit makers are kept out of the main index (R3) and ranked here on their
own share price (A6).</p>
{cup_table(cup)}

<h2>Method</h2>
<p>The full rulebook is <a href="RULES.md">RULES.md</a> (version 1.1, with amendments A1&ndash;A10).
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
  <li><strong>Data.</strong> Daily prices from Yahoo Finance via yfinance, with checks for gaps,
  stale prices and large moves. Of {n_lines} team lines, {len(rebuilt)} use total return rebuilt
  from the provider's own close and dividends, because its adjusted close under-counted the
  dividend; {len(fixed_fx)} convert at the Saudi riyal's official peg because the downloaded
  rate failed a peg check. All such lines are flagged in the CSV.</li>
</ul>

<h2>What this does not show</h2>
<ul>
  <li>Anything about cause. Sponsors did not make these returns and teams did not earn them.</li>
  <li>Private sponsors, state-owned sponsors and owners, which are often a team's biggest
  backers. The index sees only the listed part of each team's partner list.</li>
  <li>Whether the gaps are meaningful. With {n_teams} teams, between {st.n_issuers.min()} and
  {st.n_issuers.max()} stocks each and heavy overlap in sectors, most of the order is noise.</li>
  <li>Partner lists for {" and ".join(unverified)} checked against a dated archive: they come from
  the draft table instead (R1 could not be applied).</li>
  <li>Fees, taxes or trading costs. The benchmark is net of fees and withholding tax; the
  portfolios are not. The mismatch is small and documented.</li>
</ul>

<h2>Data</h2>
<p>Derived returns only; no raw prices are published.</p>
<ul>
{"".join(f'<li><a href="data/{f}" download>{f}</a></li>' for f in DOWNLOADS)}
</ul>
<p class="muted">{NFA} No team, livery or sponsor logos are used. Built {date.today().isoformat()}
from the project's code; every number on this page is generated, not typed.</p>
</main>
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
