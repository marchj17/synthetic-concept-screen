"""Self-contained HTML report for a concept screen (no external files or libraries).

Charts are hand-built inline SVG so the report opens anywhere, works offline and
can be published as a single file.
"""

import html
import math
from datetime import datetime

import pandas as pd

CSS = """
:root{--bg:#f7f6f3;--panel:#ffffff;--ink:#1d1f23;--muted:#5f6670;--line:#d9dbe0;
--accent:#2f5d8a;--accent-soft:#d6e3f0;--warn:#9a4b00;--warn-bg:#fdf1e2;--good:#2e6b45;
--heat-lo:#f1ece4;--heat-hi:#2f5d8a;--mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#15171b;--panel:#1e2126;
--ink:#e8e9ec;--muted:#a0a6b0;--line:#343840;--accent:#7fb0e0;--accent-soft:#25384c;
--warn:#f0b26a;--warn-bg:#3a2a17;--good:#7fc79a;--heat-lo:#262a31;--heat-hi:#4f8fcf}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
main{max-width:980px;margin:0 auto;padding:32px 16px 64px}
h1{font-size:28px;line-height:1.2;margin:0 0 6px}
h2{font-size:19px;margin:40px 0 4px}
h3{font-size:15px;margin:18px 0 6px}
p.sub,.note{color:var(--muted)}
.note{font-size:13px;margin:8px 0 0}
.banner{background:var(--warn-bg);color:var(--warn);border-radius:8px;padding:10px 14px;margin:18px 0;
font-size:14px}
.banner strong{color:inherit}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:18px;margin-top:12px;
overflow-x:auto}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;margin-top:18px}
.kpi{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.kpi .v{font-size:22px;font-weight:650}
.kpi .l{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}
svg text{fill:var(--ink);font-size:12px}
.panel svg{min-width:640px;display:block}
svg .muted{fill:var(--muted)}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;padding:7px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em;font-weight:600}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.tag{display:inline-block;font-size:12px;padding:1px 8px;border-radius:99px;background:var(--accent-soft);
color:var(--ink)}
.tag.yes{background:var(--accent);color:var(--panel)}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:10px}
.card{border:1px solid var(--line);border-radius:8px;padding:10px 12px;font-size:14px;background:var(--bg)}
.card .who{font-size:12px;color:var(--muted);margin-bottom:4px}
details{margin-top:10px}
summary{cursor:pointer;font-weight:600}
ul.tight{margin:6px 0;padding-left:18px}
footer{margin-top:48px;color:var(--muted);font-size:13px}
a{color:var(--accent)}
"""


def esc(x):
    return html.escape("" if x is None else str(x))


def _num(x, nd=2):
    return "" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{nd}f}"


def _scale(lo, hi, width, pad_left, pad_right):
    span = (hi - lo) or 1.0

    def f(v):
        return pad_left + (v - lo) / span * (width - pad_left - pad_right)
    return f


def _ticks(lo, hi, n=5):
    step = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(step)) if step > 0 else 0.1
    step = min((s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= step), default=step)
    start = math.ceil(lo / step) * step
    out, v = [], start
    while v <= hi + 1e-9:
        out.append(round(v, 6))
        v += step
    return out


def ranking_chart(summ, per_run):
    """Dot = mean score, bar = 95% interval, small marks = each run's mean."""
    rows = list(summ.itertuples(index=False))
    lows = [r.ci95_low for r in rows if not math.isnan(r.ci95_low)] or [r.mean_score for r in rows]
    highs = [r.ci95_high for r in rows if not math.isnan(r.ci95_high)] or [r.mean_score for r in rows]
    run_vals = per_run.values.flatten()
    run_vals = [v for v in run_vals if not math.isnan(v)]
    lo = max(1.0, min(lows + run_vals) - 0.1)
    hi = min(5.0, max(highs + run_vals) + 0.1)
    if hi - lo < 0.4:
        mid = (hi + lo) / 2
        lo, hi = mid - 0.2, mid + 0.2
    W, row_h, top, label_w = 900, 46, 26, 260
    H = top + row_h * len(rows) + 30
    x = _scale(lo, hi, W, label_w, 30)
    parts = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" '
             f'aria-label="Concept scores with 95% intervals">']
    for t in _ticks(lo, hi):
        parts.append(f'<line x1="{x(t):.1f}" y1="{top - 8}" x2="{x(t):.1f}" y2="{H - 26}" '
                     f'stroke="var(--line)"/>')
        parts.append(f'<text x="{x(t):.1f}" y="{H - 10}" text-anchor="middle" class="muted">'
                     f'{t:g}</text>')
    for i, r in enumerate(rows):
        cy = top + row_h * i + row_h / 2
        parts.append(f'<text x="0" y="{cy - 3:.1f}" font-weight="600">{esc(r.concept_id)}  '
                     f'{esc(str(r.name)[:34])}</text>')
        parts.append(f'<text x="0" y="{cy + 13:.1f}" class="muted">#{r.rank} · {r.personas} '
                     f'personas · {r.responses} responses</text>')
        if not math.isnan(r.ci95_low):
            parts.append(f'<line x1="{x(r.ci95_low):.1f}" y1="{cy:.1f}" x2="{x(r.ci95_high):.1f}" '
                         f'y2="{cy:.1f}" stroke="var(--accent)" stroke-width="6" '
                         f'stroke-linecap="round" opacity=".35"/>')
        if r.concept_id in per_run.columns:
            for v in per_run[r.concept_id].dropna():
                parts.append(f'<line x1="{x(v):.1f}" y1="{cy - 9:.1f}" x2="{x(v):.1f}" '
                             f'y2="{cy + 9:.1f}" stroke="var(--muted)" stroke-width="1.5"/>')
        parts.append(f'<circle cx="{x(r.mean_score):.1f}" cy="{cy:.1f}" r="7" fill="var(--accent)"/>')
        parts.append(f'<text x="{x(r.mean_score):.1f}" y="{cy - 13:.1f}" text-anchor="middle" '
                     f'font-weight="600">{r.mean_score:.2f}</text>')
    parts.append("</svg>")
    return "".join(parts)


def diff_chart(pairs_df):
    """Leader minus each other concept, paired by persona, with 95% interval and zero line."""
    rows = list(pairs_df.itertuples(index=False))
    vals = [v for r in rows for v in (r.ci95_low, r.ci95_high, r.mean_difference)
            if not math.isnan(v)] + [0.0]
    lo, hi = min(vals) - 0.05, max(vals) + 0.05
    W, row_h, top, label_w = 900, 36, 20, 260
    H = top + row_h * len(rows) + 30
    x = _scale(lo, hi, W, label_w, 30)
    parts = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" '
             f'aria-label="Leader advantage over each concept">']
    for t in _ticks(lo, hi):
        parts.append(f'<text x="{x(t):.1f}" y="{H - 10}" text-anchor="middle" class="muted">{t:g}</text>')
    parts.append(f'<line x1="{x(0):.1f}" y1="{top - 8}" x2="{x(0):.1f}" y2="{H - 26}" '
                 f'stroke="var(--muted)" stroke-dasharray="4 3"/>')
    for i, r in enumerate(rows):
        cy = top + row_h * i + row_h / 2
        sep = r.separated == "yes"
        parts.append(f'<text x="0" y="{cy + 4:.1f}">{esc(r.comparison)}</text>')
        if not math.isnan(r.ci95_low):
            parts.append(f'<line x1="{x(r.ci95_low):.1f}" y1="{cy:.1f}" x2="{x(r.ci95_high):.1f}" '
                         f'y2="{cy:.1f}" stroke="var(--accent)" stroke-width="4" '
                         f'stroke-linecap="round" opacity="{1 if sep else .4}"/>')
        parts.append(f'<circle cx="{x(r.mean_difference):.1f}" cy="{cy:.1f}" r="5" '
                     f'fill="{"var(--accent)" if sep else "var(--panel)"}" stroke="var(--accent)" '
                     f'stroke-width="2"/>')
    parts.append("</svg>")
    return "".join(parts)


def segment_table(seg):
    concept_cols = [c for c in seg.columns if c != "personas"]
    vals = seg[concept_cols].values.flatten()
    vals = [v for v in vals if not math.isnan(v)]
    lo, hi = (min(vals), max(vals)) if vals else (0, 1)
    span = (hi - lo) or 1.0
    head = "".join(f'<th class="num">{esc(c)}</th>' for c in concept_cols)
    body = []
    for segname, r in seg.iterrows():
        cells = []
        for c in concept_cols:
            v = r[c]
            if isinstance(v, float) and math.isnan(v):
                cells.append('<td class="num"></td>')
                continue
            pct = round((v - lo) / span * 100)
            ink = "var(--panel)" if pct > 60 else "var(--ink)"
            cells.append(f'<td class="num" style="background:color-mix(in srgb,var(--heat-hi) {pct}%,'
                         f'var(--heat-lo));color:{ink}">{v:.2f}</td>')
        body.append(f'<tr><td>{esc(segname)}</td><td class="num">{int(r["personas"])}</td>'
                    f'{"".join(cells)}</tr>')
    return (f'<table><thead><tr><th>Segment</th><th class="num">Personas</th>{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table>')


def summary_table(summ, is_ssr):
    has_known = summ["known_result"].astype(str).str.strip().any()
    has_match = not summ["message_match"].isna().all()
    head = ['<th>#</th><th>Concept</th><th class="num">Score</th><th class="num">95% interval</th>',
            '<th class="num">SD</th>']
    if has_match:
        head.append('<th class="num">Message match</th>')
    head.append('<th class="num">No hesitation</th>')
    if has_known:
        head.append("<th>Known result</th>")
    rows = []
    for r in summ.itertuples(index=False):
        cells = [f"<td>{r.rank}</td><td><strong>{esc(r.concept_id)}</strong> {esc(r.name)}</td>",
                 f'<td class="num">{_num(r.mean_score)}</td>',
                 f'<td class="num">{_num(r.ci95_low)} – {_num(r.ci95_high)}</td>',
                 f'<td class="num">{_num(r.sd_across_personas)}</td>']
        if has_match:
            cells.append(f'<td class="num">{_num(r.message_match)}</td>')
        cells.append(f'<td class="num">{r.pct_hesitation_none:.0f}%</td>')
        if has_known:
            cells.append(f"<td>{esc(r.known_result)}</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return f'<table><thead><tr>{"".join(head)}</tr></thead><tbody>{"".join(rows)}</tbody></table>'


def verbatim_section(df, summ, concepts, no_hesitation):
    out = []
    for r in summ.itertuples(index=False):
        g = df[df.concept_id == r.concept_id].sort_values("score")
        name = concepts.get(r.concept_id, {}).get("name", r.name)
        out.append(f'<details{" open" if r.rank == 1 else ""}><summary>{esc(r.concept_id)} · '
                   f'{esc(name)}</summary>')
        for title, sub in (("Lowest-scoring reactions", g.head(3)),
                           ("Highest-scoring reactions", g.tail(3).iloc[::-1])):
            out.append(f"<h3>{title}</h3><div class='cards'>")
            for _, v in sub.iterrows():
                out.append(f"<div class='card'><div class='who'>{esc(v['persona_id'])} · "
                           f"{esc(v['segment'])} · score {v['score']:.2f}</div>"
                           f"{esc(v['reaction'])}<div class='note'><em>Likelihood:</em> "
                           f"{esc(v['likelihood'])}</div></div>")
            out.append("</div>")
        hes = g[~g["hesitation"].map(no_hesitation)]
        if len(hes):
            out.append("<h3>Hesitations</h3><ul class='tight'>")
            for _, v in hes.sample(min(8, len(hes)), random_state=1).iterrows():
                out.append(f"<li>{esc(v['hesitation'])} <span class='note'>({esc(v['persona_id'])}, "
                           f"{esc(v['segment'])})</span></li>")
            out.append("</ul>")
        intended = concepts.get(r.concept_id, {}).get("intended_message", "")
        if intended:
            out.append(f"<h3>Takeaways vs. intended message</h3><p class='note'>Intended: "
                       f"{esc(intended)}</p><ul class='tight'>")
            for _, v in g.sample(min(5, len(g)), random_state=2).iterrows():
                out.append(f"<li>{esc(v['takeaway'])}</li>")
            out.append("</ul>")
        out.append("</details>")
    return "".join(out)


def write_html_report(path, *, title, cfg, mock, summ, pairs_df, per_run, winners, seg, df,
                      concepts, quality, no_hesitation):
    is_ssr = cfg["scorer"] == "ssr"
    stable = winners.nunique() == 1
    leader = summ.iloc[0]
    separated = int((pairs_df["separated"] == "yes").sum()) if len(pairs_df) else 0
    kpis = [
        ("Leader", f"{leader['concept_id']}"),
        ("Leader score", f"{leader['mean_score']:.2f}"),
        ("Clearly behind leader", f"{separated} of {max(len(summ) - 1, 0)}"),
        ("Same leader every run", "Yes" if stable else "No"),
        ("Responses", f"{len(df):,}"),
    ]
    kpi_html = "".join(f"<div class='kpi'><div class='l'>{esc(l)}</div><div class='v'>{esc(v)}</div>"
                       f"</div>" for l, v in kpis)
    banner = ("<div class='banner'><strong>Synthetic screen.</strong> These are AI-generated "
              "reactions from fictional personas, used to narrow concepts before research with "
              "real people. Directional only; not consumer or patient research.</div>")
    if mock:
        banner += ("<div class='banner'><strong>Mock data.</strong> Generated with --mock for "
                   "testing. The numbers are meaningless.</div>")
    score_note = ("Scores come from Semantic Similarity Rating and cluster near the middle of the "
                  "scale by design, so read the gaps between concepts, not the absolute numbers."
                  if is_ssr else
                  "Scores are a second model's coding of each answer and inherit its biases.")
    doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title><style>{CSS}</style></head><body><main>
<h1>{esc(title)}</h1>
<p class="sub">Generated {datetime.now():%B %d, %Y} · model {esc(cfg['model'])} · scorer {esc(cfg['scorer'])}
 · {int(per_run.shape[0])} runs per persona × concept</p>
{banner}
<div class="kpis">{kpi_html}</div>

<h2>Concept ranking</h2>
<p class="note">Dot = average likelihood (1–5), each persona's runs averaged first. Shaded bar = 95%
interval across personas. Tick marks = the average from each repeat run. {score_note}</p>
<div class="panel">{ranking_chart(summ, per_run)}</div>
<div class="panel">{summary_table(summ, is_ssr)}
<p class="note">The 95% interval shows how consistent this synthetic panel was. It is not a margin of
error for real people. A low SD means the personas barely disagreed, a known weakness of synthetic
respondents.{' Message match = similarity between each stated takeaway and the intended message; compare across concepts only.' if is_ssr else ''}</p></div>

<h2>Is the leader actually ahead?</h2>
<p class="note">Leader's score minus each other concept, paired by persona. Filled dots: the whole
interval is above zero, so the leader won consistently. Hollow dots: treat as tied.</p>
<div class="panel">{diff_chart(pairs_df) if len(pairs_df) else '<p>Only one concept.</p>'}</div>

<h2>Stability across runs</h2>
<p class="note">Top concept by run: {esc(', '.join(f'run {int(r)}: {w}' for r, w in winners.items()))}.
{'Same leader in every run.' if stable else '<strong>The leader changes between runs, so treat the ranking as unstable.</strong>'}</p>

<h2>By segment</h2>
<p class="note">Average score by segment. Darker = higher within this table. With a handful of personas
per segment, these are hypotheses, not findings.</p>
<div class="panel">{segment_table(seg)}</div>

<h2>What the personas said</h2>
<p class="note">AI-generated, not quotes from real people.</p>
<div class="panel">{verbatim_section(df, summ, concepts, no_hesitation)}</div>

<h2>Data quality</h2>
<div class="panel"><ul class="tight">{''.join(f'<li>{esc(q)}</li>' for q in quality)}</ul></div>

<footer>Built with synthetic-concept-screen. Method adapted from Maier et al. (2025),
<a href="https://arxiv.org/abs/2510.08338">LLMs Reproduce Human Purchase Intent via Semantic
Similarity</a>.</footer>
</main></body></html>"""
    path.write_text(doc, encoding="utf-8")
