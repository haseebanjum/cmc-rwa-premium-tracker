#!/usr/bin/env python3
"""RWA premium tracker — tokenized stock vs the real share.

For each pair in ``pairs.json`` (a Binance bStock token and its
underlying listed share) this tool fetches:

* the token price from CoinMarketCap's RWA endpoints
  (``/v5/real-world-assets/quotes/latest`` — average across issuers,
  plus the named bStock token's own price and the spread across
  issuers), and
* the real share price from the Yahoo Finance chart API (last regular
  close, plus the latest traded price including pre/post-market),

then prints the premium between them two ways:

* **premium vs close** — token / last regular close − 1. This is the
  number that looks alarming at 3am: the stock price is frozen at
  yesterday's close while the token kept trading overnight.
* **premium vs live** — token / latest traded (pre/post-market) price
  − 1. This is the honest number: once you compare the token with a
  live stock price, the premium mostly collapses to well under 1%.

Usage:

    python3 tracker.py                 # refresh all pairs, write reports
    python3 tracker.py --pairs NVDAB,MUB
    python3 tracker.py --backfill --days 30   # 30-day premium history
    python3 tracker.py --demo          # no key, no network: sample data
    python3 tracker.py --no-dashboard  # skip the HTML dashboard

Every run appends one snapshot per pair to
``data/history/snapshots.jsonl`` and writes dated reports to
``results/``: ``premiums_YYYY-MM-DD.md`` / ``.csv`` / ``.json``, plus
``results/dashboard.html`` (standalone, no external dependencies).

CMC credentials: ``CMC_API_KEY`` in the environment or a local ``.env``
file. Without a key, the tracker falls back to the local CoinMarketCap
connector helper when it exists (see ``cmc_client.py``); ``--demo``
needs neither.
"""

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from cmc_client import (CMCClient, CMCError, issuer_spread, load_dotenv,
                        token_price_for)
from yahoo_client import YahooClient, YahooError

ROOT = Path(__file__).resolve().parent
PAIRS_FILE = ROOT / "pairs.json"
SNAPSHOT_FILE = ROOT / "data" / "history" / "snapshots.jsonl"
HISTORY_FILE = ROOT / "data" / "history" / "premium_history.json"
DEMO_FILE = ROOT / "data" / "demo" / "sample_snapshot.json"
RESULTS_DIR = ROOT / "results"


def load_pairs():
    data = json.loads(PAIRS_FILE.read_text())
    return data["pairs"]


def premium(token_price, stock_price):
    if token_price is None or stock_price is None or stock_price == 0:
        return None
    return (token_price / stock_price - 1.0) * 100.0


def refresh_pairs(pairs, cmc, yahoo, verbose=True):
    """Fetch live token + stock prices for each pair.

    Returns a list of row dicts, each with token price, stock close,
    stock live price, both premiums, issuer spread, volumes and the
    session label.
    """
    tickers = [p["stock_ticker"] for p in pairs]
    assets = {a["symbol"]: a for a in cmc.rwa_map(tickers)}
    missing = [t for t in tickers if t not in assets]
    if missing:
        print(f"warning: no RWA asset on CMC for {missing}", file=sys.stderr)
    rwa_ids = [assets[t]["rwa_id"] for t in tickers if t in assets]
    quotes = {a["symbol"]: a for a in cmc.rwa_quotes_latest(rwa_ids)}
    rows = []
    for pair in pairs:
        ticker = pair["stock_ticker"]
        asset = quotes.get(ticker)
        if asset is None:
            print(f"warning: no RWA quote for {ticker}", file=sys.stderr)
            continue
        token_price, source = token_price_for(asset, pair["token_symbol"])
        if token_price is None:
            print(f"warning: no token price for {pair['token_symbol']}",
                  file=sys.stderr)
            continue
        spread = issuer_spread(asset)
        try:
            stock = yahoo.quote(ticker)
        except YahooError as exc:
            print(f"warning: Yahoo failed for {ticker}: {exc}",
                  file=sys.stderr)
            continue
        avg = asset.get("average_tokenized_price")
        rows.append({
            "token": pair["token_symbol"],
            "stock": ticker,
            "name": pair["name"],
            "issuer": pair.get("issuer", ""),
            "rwa_id": asset.get("rwa_id"),
            "token_price": round(token_price, 4),
            "token_price_source": source,
            "avg_tokenized_price": (round(avg, 4) if avg else None),
            "token_volume_24h": asset.get("tokenized_volume_24h"),
            "issuer_spread_pct": (round(spread[2], 2) if spread else None),
            "stock_close": round(stock["close"], 4),
            "stock_live": round(stock["live"], 4),
            "stock_session": stock["session"],
            "stock_change_pct": (round(stock["change_pct"], 2)
                                 if stock["change_pct"] is not None else None),
            "premium_close_pct": _round2(premium(token_price, stock["close"])),
            "premium_live_pct": _round2(premium(token_price, stock["live"])),
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        })
    rows.sort(key=lambda r: (r["premium_close_pct"] is None,
                             -(r["premium_close_pct"] or 0)))
    return rows


def _round2(value):
    return round(value, 2) if value is not None else None


def print_table(rows):
    print(f"\n{'Token':<7} {'Stock':<6} {'Token $':>10} {'Close $':>9} "
          f"{'Live $':>9} {'Prem vs close':>13} {'Prem vs live':>12}  Session")
    print("-" * 84)
    for r in rows:
        pc = f"{r['premium_close_pct']:+.2f}%" if r["premium_close_pct"] is not None else "  n/a"
        pl = f"{r['premium_live_pct']:+.2f}%" if r["premium_live_pct"] is not None else "  n/a"
        print(f"{r['token']:<7} {r['stock']:<6} {r['token_price']:>10,.2f} "
              f"{r['stock_close']:>9,.2f} {r['stock_live']:>9,.2f} "
              f"{pc:>13} {pl:>12}  {r['stock_session']}")
    print(f"\n{len(rows)} pairs. Premium vs close uses the last regular "
          f"close; premium vs live uses the latest traded price "
          f"(incl. pre/post-market).")


def append_snapshots(rows):
    SNAPSHOT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with SNAPSHOT_FILE.open("a") as fh:
        for row in rows:
            fh.write(json.dumps(row) + "\n")


def write_reports(rows):
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    session = rows[0]["stock_session"] if rows else "unknown"
    payload = {"as_of": datetime.now(timezone.utc).isoformat(),
               "session": session, "pairs": rows}
    (RESULTS_DIR / f"premiums_{stamp}.json").write_text(
        json.dumps(payload, indent=2))
    with (RESULTS_DIR / f"premiums_{stamp}.csv").open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=[
            "token", "stock", "name", "token_price", "stock_close",
            "stock_live", "premium_close_pct", "premium_live_pct",
            "stock_session", "token_volume_24h", "issuer_spread_pct"])
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k) for k in writer.fieldnames})
    lines = [f"# RWA premiums — {stamp} (UTC)",
             "",
             f"Session at fetch: **{session}**. Premium vs close compares "
             "the token with the last regular-session close; premium vs "
             "live compares it with the latest traded price (including "
             "pre/post-market).",
             "",
             "| Token | Stock | Token $ | Close $ | Live $ | Premium vs close | "
             "Premium vs live | Issuer spread |",
             "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(
            f"| {r['token']} | {r['stock']} | {r['token_price']:,.2f} | "
            f"{r['stock_close']:,.2f} | {r['stock_live']:,.2f} | "
            f"{r['premium_close_pct']:+.2f}% | {r['premium_live_pct']:+.2f}% | "
            f"{r['issuer_spread_pct'] if r['issuer_spread_pct'] is not None else 'n/a'}% |")
    lines += ["",
              "Token prices: CoinMarketCap RWA quotes/latest "
              "(`/v5/real-world-assets/quotes/latest`), named bStock token "
              "where available, else the median of the spot issuer cluster. Real prices: "
              "Yahoo Finance chart API (regularMarketPrice for the close, "
              "last 1-minute candle with pre/post for the live price)."]
    (RESULTS_DIR / f"premiums_{stamp}.md").write_text("\n".join(lines) + "\n")
    return stamp


def backfill(pairs, cmc, yahoo, days=30):
    """Build a daily premium history per pair.

    Token side: CMC RWA quotes/historical (average tokenized price,
    one snapshot per day at 05:00 UTC). Real side: Yahoo daily closes.
    Premium per day = token average / stock close − 1. Written to
    ``data/history/premium_history.json``.

    Split handling: Yahoo adjusts historical closes for stock splits,
    CMC's tokenized history does not. A pre-split token price against
    a split-adjusted close reads as a ~700% premium (SanDisk's 8:1
    split, 2026-11-20, was the live example). Pre-split token prices
    are divided by the split ratio so the series stays comparable.
    Any point still beyond ±50% is dropped as a data error and warned
    about — no token trades 50% away from its share for a whole day.
    """
    tickers = [p["stock_ticker"] for p in pairs]
    assets = {a["symbol"]: a for a in cmc.rwa_map(tickers)}
    history = {}
    for pair in pairs:
        ticker = pair["stock_ticker"]
        asset = assets.get(ticker)
        if asset is None:
            continue
        token_series = {q["timestamp"][:10]: q["average_tokenized_price"]
                        for q in cmc.rwa_quotes_historical(
                            asset["rwa_id"], interval="1d", count=days)}
        try:
            splits = yahoo.splits(ticker)
        except YahooError:
            splits = []
        closes = dict(yahoo.daily_closes(ticker, days=days))
        points = []
        for date in sorted(set(token_series) & set(closes)):
            token_price = token_series[date]
            stock_close = closes[date]
            if token_price is None or not stock_close:
                continue
            # Split-adjust the token price: Yahoo's close is adjusted,
            # CMC's token price is not.
            for split_date, ratio in splits:
                if date < split_date:
                    token_price = token_price / ratio
            premium_pct = (token_price / stock_close - 1.0) * 100.0
            if abs(premium_pct) > 50:
                print(f"warning: dropping {pair['token_symbol']} {date} "
                      f"premium {premium_pct:+.1f}% (data error)",
                      file=sys.stderr)
                continue
            points.append({
                "date": date,
                "token_avg": round(token_price, 4),
                "stock_close": round(stock_close, 4),
                "premium_pct": round(premium_pct, 2),
            })
        history[pair["token_symbol"]] = {
            "stock": ticker, "name": pair["name"], "points": points}
        print(f"{pair['token_symbol']}: {len(points)} daily points")
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    HISTORY_FILE.write_text(json.dumps(
        {"generated_at": datetime.now(timezone.utc).isoformat(),
         "days": days, "history": history}, indent=2))
    return history


def load_history():
    if HISTORY_FILE.exists():
        try:
            return json.loads(HISTORY_FILE.read_text()).get("history", {})
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def load_snapshots():
    """Premium history from stored snapshots (fallback when no backfill
    exists): one point per pair per day, latest snapshot of the day."""
    if not SNAPSHOT_FILE.exists():
        return {}
    by_pair_day = {}
    for line in SNAPSHOT_FILE.read_text().splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        day = row.get("fetched_at", "")[:10]
        by_pair_day.setdefault(row["token"], {})[day] = {
            "date": day,
            "token_avg": row.get("token_price"),
            "stock_close": row.get("stock_close"),
            "premium_pct": row.get("premium_close_pct"),
        }
    return {token: {"stock": None, "name": None,
                    "points": [by_pair_day[token][d]
                               for d in sorted(by_pair_day[token])]}
            for token in by_pair_day}


def main():
    parser = argparse.ArgumentParser(
        description="RWA premium tracker: tokenized stock vs the real share.")
    parser.add_argument("--pairs",
                        help="comma-separated token symbols to refresh "
                             "(default: all pairs in pairs.json)")
    parser.add_argument("--backfill", action="store_true",
                        help="build the daily premium history and exit")
    parser.add_argument("--days", type=int, default=30,
                        help="days of history for --backfill (default 30)")
    parser.add_argument("--demo", action="store_true",
                        help="no key, no network: render from the committed "
                             "sample snapshot")
    parser.add_argument("--no-dashboard", action="store_true",
                        help="skip writing results/dashboard.html")
    args = parser.parse_args()

    load_dotenv()
    pairs = load_pairs()
    if args.pairs:
        wanted = {s.strip().upper() for s in args.pairs.split(",")}
        pairs = [p for p in pairs if p["token_symbol"].upper() in wanted]
        if not pairs:
            print("no matching pairs", file=sys.stderr)
            return 1

    if args.demo:
        if not DEMO_FILE.exists():
            print("demo sample missing: run a live refresh first",
                  file=sys.stderr)
            return 1
        rows = json.loads(DEMO_FILE.read_text())["pairs"]
        print("demo mode: sample snapshot, no live data")
    else:
        cmc = CMCClient()
        yahoo = YahooClient()
        if args.backfill:
            print(f"backfilling {args.days} days of premium history...")
            backfill(pairs, cmc, yahoo, days=args.days)
            print(f"wrote {HISTORY_FILE} "
                  f"(CMC calls: {cmc.calls_made}, "
                  f"Yahoo calls: {yahoo.calls_made})")
            return 0
        try:
            rows = refresh_pairs(pairs, cmc, yahoo)
        except CMCError as exc:
            print(f"CMC error: {exc}", file=sys.stderr)
            return 1
        print(f"CMC transport: {cmc.transport} "
              f"(live calls: {cmc.calls_made}, Yahoo calls: {yahoo.calls_made})")
        if rows:
            append_snapshots(rows)

    if not rows:
        print("no pairs returned data", file=sys.stderr)
        return 1
    print_table(rows)
    stamp = write_reports(rows)
    print(f"wrote results/premiums_{stamp}.{{md,csv,json}}")
    if not args.no_dashboard:
        from dashboard import build_dashboard
        history = load_history() or load_snapshots()
        build_dashboard(rows, history, RESULTS_DIR / "dashboard.html")
        print("wrote results/dashboard.html")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
