#!/usr/bin/env python3
"""Standalone HTML dashboard builder for the RWA premium tracker.

Writes a single self-contained HTML file (inline CSS and JS, no
external dependencies — it works opened straight from disk). The table
is sortable, each row expands to a premium-history chart (SVG, drawn
from the backfilled history when present, else from stored snapshots),
and the header states the one insight the board exists to show: the
premium vs the last close looks large after hours, the premium vs the
live pre/post-market price mostly is not.
"""

import html
import json
from datetime import datetime, timezone
from pathlib import Path


def _svg_chart(points, width=720, height=180):
    """Simple SVG line chart of premium_pct over dates. Returns an SVG
    string, or an empty string when there are too few points."""
    pts = [p for p in points if p.get("premium_pct") is not None]
    if len(pts) < 2:
        return ""
    values = [p["premium_pct"] for p in pts]
    lo, hi = min(values + [0]), max(values + [0])
    pad = max((hi - lo) * 0.15, 0.5)
    lo, hi = lo - pad, hi + pad
    x0, y0, x1, y1 = 46, 12, width - 12, height - 30
    def x(i):
        return x0 + (x1 - x0) * i / (len(pts) - 1)
    def y(v):
        return y1 - (y1 - y0) * (v - lo) / (hi - lo)
    zero_y = y(0)
    path = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(values))
    dots = "".join(
        f'<circle cx="{x(i):.1f}" cy="{y(v):.1f}" r="3" fill="#2563eb">'
        f'<title>{pts[i]["date"]}: {v:+.2f}%</title></circle>'
        for i, v in enumerate(values))
    labels = ""
    for j, i in enumerate((0, len(pts) // 2, len(pts) - 1)):
        anchor = ("start" if j == 0 else
                  "end" if j == 2 else "middle")
        labels += (f'<text x="{x(i):.1f}" y="{height - 8}" font-size="11" '
                   f'fill="#64748b" text-anchor="{anchor}">{pts[i]["date"]}'
                   f'</text>')
    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" '
        f'aria-label="Premium history chart">'
        f'<line x1="{x0}" y1="{zero_y:.1f}" x2="{x1}" y2="{zero_y:.1f}" '
        f'stroke="#94a3b8" stroke-dasharray="4 3"/>'
        f'<polyline points="{path}" fill="none" stroke="#2563eb" '
        f'stroke-width="2"/>{dots}'
        f'<text x="{x0}" y="{y0 + 2}" font-size="11" fill="#64748b">'
        f'{hi:+.1f}%</text>'
        f'<text x="{x0}" y="{y1 - 4}" font-size="11" fill="#64748b">'
        f'{lo:+.1f}%</text>{labels}</svg>')


def build_dashboard(rows, history, out_path):
    """Write the dashboard HTML. ``rows`` is the live refresh output
    from ``tracker.refresh_pairs``; ``history`` maps token symbols to
    ``{"stock": ..., "points": [...]}`` premium histories."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    session = rows[0]["stock_session"] if rows else "unknown"
    premiums_close = sorted(
        (r["premium_close_pct"] for r in rows
         if r["premium_close_pct"] is not None), reverse=True)
    premiums_live = sorted(
        (r["premium_live_pct"] for r in rows
         if r["premium_live_pct"] is not None), reverse=True)
    widest_close = premiums_close[0] if premiums_close else None
    widest_live = premiums_live[0] if premiums_live else None
    median_close = (premiums_close[len(premiums_close) // 2]
                    if premiums_close else None)
    discounts = sum(1 for p in premiums_close if p < 0)

    def pct(v):
        return f"{v:+.2f}%" if v is not None else "n/a"

    cards = [
        ("Widest premium vs close", pct(widest_close),
         "Token vs yesterday's regular close"),
        ("Widest premium vs live", pct(widest_live),
         "Token vs the latest traded price"),
        ("Median premium vs close", pct(median_close),
         f"{discounts} of {len(rows)} pairs at a discount to the close"),
        ("Market session", session,
         "Close prices freeze at 16:00 ET; tokens trade 24/7"),
    ]
    card_html = "".join(
        f'<div class="card"><div class="card-label">{label}</div>'
        f'<div class="card-value">{html.escape(str(value))}</div>'
        f'<div class="card-note">{note}</div></div>'
        for label, value, note in cards)

    rows_html = ""
    for i, r in enumerate(rows):
        hist = (history or {}).get(r["token"], {})
        points = hist.get("points", [])
        chart = _svg_chart(points)
        detail = (f'<div class="detail-chart">{chart}</div>'
                  if chart else
                  '<p class="muted">No premium history yet — run '
                  '<code>tracker.py --backfill</code>.</p>')
        spread = (f"{r['issuer_spread_pct']:.2f}%"
                  if r["issuer_spread_pct"] is not None else "n/a")
        rows_html += (
            f'<tr class="main-row" data-i="{i}">'
            f'<td><strong>{html.escape(r["token"])}</strong><br>'
            f'<span class="muted">{html.escape(r["name"])}</span></td>'
            f'<td>{html.escape(r["stock"])}</td>'
            f'<td class="num">${r["token_price"]:,.2f}</td>'
            f'<td class="num">${r["stock_close"]:,.2f}</td>'
            f'<td class="num">${r["stock_live"]:,.2f}</td>'
            f'<td class="num {("pos" if r["premium_close_pct"] and r["premium_close_pct"] > 0 else "neg")}">'
            f'{pct(r["premium_close_pct"])}</td>'
            f'<td class="num {("pos" if r["premium_live_pct"] and r["premium_live_pct"] > 0 else "neg")}">'
            f'{pct(r["premium_live_pct"])}</td>'
            f'<td class="num">{spread}</td></tr>'
            f'<tr class="detail-row" id="detail-{i}" hidden>'
            f'<td colspan="8"><div class="detail">'
            f'<p>Issuer spread across the spot token issuers: '
            f'<strong>{spread}</strong>. Token 24h volume: '
            f'${(r["token_volume_24h"] or 0):,.0f}. '
            f'Price source: {html.escape(r["token_price_source"])} '
            f'(named bStock token, else the median of the spot issuer '
            f'cluster). '
            f'History: {len(points)} daily points.</p>'
            f'{detail}</div></td></tr>')

    out = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>RWA premium tracker</title>
<style>
body {{ font-family: system-ui, -apple-system, Segoe UI, sans-serif; margin: 0; background: #f8fafc; color: #0f172a; }}
header {{ background: #0f172a; color: #f8fafc; padding: 28px 24px; }}
header h1 {{ margin: 0 0 6px; font-size: 26px; }}
header p {{ margin: 4px 0; color: #cbd5e1; max-width: 760px; }}
main {{ max-width: 1020px; margin: 0 auto; padding: 20px 16px 40px; }}
.cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; margin: 16px 0 20px; }}
.card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px 16px; }}
.card-label {{ font-size: 12px; text-transform: uppercase; letter-spacing: .04em; color: #64748b; }}
.card-value {{ font-size: 26px; font-weight: 700; margin: 4px 0; }}
.card-note {{ font-size: 12px; color: #64748b; }}
table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; overflow: hidden; }}
th, td {{ padding: 10px 12px; border-bottom: 1px solid #e2e8f0; text-align: left; font-size: 14px; }}
th {{ background: #f1f5f9; cursor: pointer; user-select: none; }}
td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
tr.main-row {{ cursor: pointer; }}
tr.main-row:hover {{ background: #f8fafc; }}
.pos {{ color: #15803d; }} .neg {{ color: #b91c1c; }}
.muted {{ color: #64748b; font-size: 12px; }}
.detail {{ padding: 6px 4px 10px; }}
.detail-chart {{ max-width: 760px; }}
footer {{ margin-top: 18px; font-size: 12px; color: #64748b; }}
code {{ background: #f1f5f9; padding: 1px 5px; border-radius: 4px; }}
</style>
</head>
<body>
<header>
<h1>RWA premium tracker</h1>
<p>Tokenized stocks vs the real share. The token trades 24/7; the share
price freezes at the 16:00 ET close. Compare the token with the close
and the premium looks large — compare it with the latest traded price
and it mostly is not.</p>
<p>As of {now} &middot; session: {html.escape(session)} &middot;
{len(rows)} pairs &middot; click a row for its premium history.</p>
</header>
<main>
<div class="cards">{card_html}</div>
<table id="board">
<thead><tr>
<th data-k="0">Token</th><th data-k="1">Stock</th>
<th class="num" data-k="2">Token $</th><th class="num" data-k="3">Close $</th>
<th class="num" data-k="4">Live $</th><th class="num" data-k="5">Premium vs close</th>
<th class="num" data-k="6">Premium vs live</th><th class="num" data-k="7">Issuer spread</th>
</tr></thead>
<tbody>{rows_html}</tbody>
</table>
<footer>
Token prices: CoinMarketCap RWA API
<code>GET /v5/real-world-assets/quotes/latest</code> (named bStock token,
else the median of the spot issuer cluster). Real prices: Yahoo Finance chart API
(<code>regularMarketPrice</code> for the close, last 1-minute candle
with pre/post for the live price). History: CMC RWA
<code>quotes/historical</code> (token side) + Yahoo daily closes
(real side). Not financial advice.
</footer>
</main>
<script>
document.querySelectorAll("tr.main-row").forEach(function (row) {{
  row.addEventListener("click", function () {{
    var d = document.getElementById("detail-" + row.dataset.i);
    d.hidden = !d.hidden;
  }});
}});
document.querySelectorAll("th[data-k]").forEach(function (th) {{
  th.addEventListener("click", function () {{
    var k = parseInt(th.dataset.k, 10), tbody = document.querySelector("#board tbody");
    var mains = Array.prototype.slice.call(tbody.querySelectorAll("tr.main-row"));
    var asc = th.dataset.asc !== "1";
    th.dataset.asc = asc ? "1" : "0";
    mains.sort(function (a, b) {{
      var av = a.cells[k].textContent.trim(), bv = b.cells[k].textContent.trim();
      var an = parseFloat(av.replace(/[^0-9.\\-+]/g, "")), bn = parseFloat(bv.replace(/[^0-9.\\-+]/g, ""));
      var cmp = (isNaN(an) || isNaN(bn)) ? av.localeCompare(bv) : an - bn;
      return asc ? cmp : -cmp;
    }});
    mains.forEach(function (row) {{
      tbody.appendChild(row);
      tbody.appendChild(document.getElementById("detail-" + row.dataset.i));
    }});
  }});
}});
</script>
</body>
</html>
"""
    Path(out_path).write_text(out)
