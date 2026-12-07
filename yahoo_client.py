#!/usr/bin/env python3
"""Yahoo Finance chart API client — the real-stock side of the tracker.

CoinMarketCap's RWA endpoints give you the tokenized price, but no
real stock price anywhere in the response. The real price comes from
here, with no key: the Yahoo Finance chart API (v8).

Two calls, both keyless:

* ``GET /v8/finance/chart/{TICKER}?range=1d&interval=1m&includePrePost=true``
  — ``meta.regularMarketPrice`` is the last regular-session close;
  the last non-null 1-minute close is the latest traded price, which
  during pre/post-market hours IS the pre/post-market price. That is
  what makes the "premium vs live" column possible.
* ``GET /v8/finance/chart/{TICKER}?range={N}d&interval=1d`` — daily
  closes for the premium-history backfill.

Gotchas (verified live 2026-12-01):

* The ``/v7/finance/quote`` endpoint returns HTTP 200 with
  ``{"error": {"code": "Unauthorized"}}`` from this environment — do
  not use it. The v8 chart endpoint works with a browser User-Agent.
* ``meta.preMarketPrice`` / ``meta.postMarketPrice`` are usually null
  even when pre/post-market trading happened; the 1-minute candles
  are the reliable source. With ``includePrePost=true`` the 1m series
  starts at 09:00 UTC (04:00 ET, pre-market open).
* ``meta.marketState`` is also often null; the session label is
  derived from the New York clock instead (see ``market_session``).

No key, no account. Yahoo rate-limits aggressively if hammered, so
this client sends at most one request per second and caches quotes
for 60 seconds.
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
CACHE_DIR = ROOT / "data" / "cache"
BASE = "https://query1.finance.yahoo.com/v8/finance/chart"
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) "
                         "AppleWebKit/537.36 (KHTML, like Gecko) "
                         "Chrome/120.0 Safari/537.36"}
NY = ZoneInfo("America/New_York")

# Yahoo's own session boundaries, US Eastern time, weekdays.
PRE_OPEN = (4, 0)
REGULAR_OPEN = (9, 30)
REGULAR_CLOSE = (16, 0)
POST_CLOSE = (20, 0)


class YahooError(Exception):
    """An error from the Yahoo Finance chart API (or transport)."""


def market_session(now=None):
    """Return 'pre-market', 'regular', 'post-market' or 'closed' for a
    moment in time (default: now), from the New York clock."""
    now = now or datetime.now(NY)
    if now.weekday() >= 5:  # Saturday / Sunday
        return "closed"
    mins = now.hour * 60 + now.minute
    pre = PRE_OPEN[0] * 60 + PRE_OPEN[1]
    reg_open = REGULAR_OPEN[0] * 60 + REGULAR_OPEN[1]
    reg_close = REGULAR_CLOSE[0] * 60 + REGULAR_CLOSE[1]
    post = POST_CLOSE[0] * 60 + POST_CLOSE[1]
    if pre <= mins < reg_open:
        return "pre-market"
    if reg_open <= mins < reg_close:
        return "regular"
    if reg_close <= mins < post:
        return "post-market"
    return "closed"


class YahooClient:
    """Small Yahoo Finance chart API client with caching and throttling."""

    def __init__(self, cache_dir=CACHE_DIR, interval=1.0):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.interval = interval
        self._last_request = 0.0
        self.calls_made = 0

    def _throttle(self):
        wait = self.interval - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()

    def _get(self, ticker, params):
        cache_key = f"yahoo_{ticker}_{params['range']}_{params['interval']}"
        cache_path = self.cache_dir / (cache_key + ".json")
        if cache_path.exists():
            try:
                record = json.loads(cache_path.read_text())
                if time.time() - record.get("fetched_at", 0) < 60:
                    return record["payload"]
            except (json.JSONDecodeError, OSError, KeyError):
                pass
        url = f"{BASE}/{urllib.parse.quote(ticker)}?{urllib.parse.urlencode(params)}"
        last_error = None
        for backoff in (0, 5, 15):
            if backoff:
                time.sleep(backoff)
            self._throttle()
            self.calls_made += 1
            try:
                req = urllib.request.Request(url, headers=HEADERS)
                with urllib.request.urlopen(req, timeout=30) as resp:
                    payload = json.loads(resp.read().decode())
            except (urllib.error.URLError, TimeoutError) as exc:
                last_error = YahooError(f"transport error for {ticker}: {exc}")
                continue
            break
        else:
            raise last_error or YahooError(f"failed chart call for {ticker}")
        error = (payload.get("chart") or {}).get("error")
        if error:
            raise YahooError(f"Yahoo error for {ticker}: {error}")
        results = (payload.get("chart") or {}).get("result") or []
        if not results:
            raise YahooError(f"no chart data for {ticker}")
        try:
            cache_path.write_text(json.dumps(
                {"fetched_at": time.time(), "payload": results[0]}))
        except OSError:
            pass  # caching is best-effort
        return results[0]

    def quote(self, ticker):
        """Live quote for one stock.

        Returns a dict: close (last regular-session close),
        previous_close, live (latest traded price incl. pre/post-market),
        live_time (UTC ISO of the last 1m candle), session, change_pct
        (live vs previous close). Raises YahooError when the ticker has
        no usable data.
        """
        result = self._get(ticker, {"range": "1d", "interval": "1m",
                                    "includePrePost": "true"})
        meta = result.get("meta") or {}
        close = meta.get("regularMarketPrice")
        prev_close = meta.get("previousClose")
        if close is None:
            # Fall back to the last daily close in the series.
            closes = (result.get("indicators", {}).get("quote", [{}])[0]
                      .get("close") or [])
            closes = [c for c in closes if c is not None]
            if not closes:
                raise YahooError(f"no close for {ticker}")
            close = closes[-1]
        stamps = result.get("timestamp") or []
        closes = (result.get("indicators", {}).get("quote", [{}])[0]
                  .get("close") or [])
        live, live_time = None, None
        for stamp, price in zip(reversed(stamps), reversed(closes)):
            if price is not None:
                live = float(price)
                live_time = datetime.fromtimestamp(
                    stamp, timezone.utc).isoformat()
                break
        if live is None:
            live = float(close)
        change_pct = None
        if prev_close:
            change_pct = (live - prev_close) / prev_close * 100.0
        return {
            "ticker": ticker,
            "close": float(close),
            "previous_close": float(prev_close) if prev_close else None,
            "live": live,
            "live_time": live_time,
            "session": market_session(),
            "change_pct": change_pct,
        }

    def daily_closes(self, ticker, days=30):
        """Daily closes for one stock, oldest first.

        Returns a list of (date_iso, close) tuples. Used to backfill
        the premium history on the real-stock side.
        """
        result = self._get(ticker, {"range": f"{days}d", "interval": "1d",
                                    "includePrePost": "false"})
        stamps = result.get("timestamp") or []
        closes = (result.get("indicators", {}).get("quote", [{}])[0]
                  .get("close") or [])
        out = []
        for stamp, price in zip(stamps, closes):
            if price is None:
                continue
            day = datetime.fromtimestamp(stamp, timezone.utc).date()
            out.append((day.isoformat(), float(price)))
        return out

    def splits(self, ticker):
        """Stock splits for one ticker, oldest first.

        Returns a list of (date_iso, ratio) tuples, e.g. ("2026-11-20",
        8.0) for an 8:1 split. Yahoo adjusts its historical closes for
        splits, but CMC's tokenized history does not — so the tracker
        divides pre-split token prices by the split ratio to keep the
        premium history comparable (see ``tracker.backfill``).
        """
        result = self._get(ticker, {"range": "1y", "interval": "1d",
                                    "events": "split"})
        out = []
        for event in (result.get("events") or {}).get("splits", {}).values():
            day = datetime.fromtimestamp(
                event["date"], timezone.utc).date().isoformat()
            ratio = float(event["numerator"]) / float(event["denominator"])
            out.append((day, ratio))
        return sorted(out)
