#!/usr/bin/env python3
"""CoinMarketCap RWA API client for the RWA premium tracker.

Talks to the ``/v5/real-world-assets/`` endpoints on
pro-api.coinmarketcap.com. Two ways to authenticate:

* Keyed (the normal path) — ``CMC_API_KEY`` from the environment or a
  local ``.env`` file (git-ignored). The key is read from the
  environment only; it is never printed and never written to any
  output file.
* Connector helper (local convenience) — if no key is configured and
  the CoinMarketCap connector helper exists at ``CMC_HELPER`` (or the
  default path below), calls are routed through it. The helper resolves
  the credential itself; this module never sees a key.

Endpoints used (all verified live 2026-12-01, Startup plan):

* ``GET /v5/real-world-assets/map`` — stock ticker -> stable
  ``rwa_id``. 0 credits.
* ``GET /v5/real-world-assets/quotes/latest`` — per asset: the average
  tokenized price across issuers, tokenized market cap and 24h volume,
  plus one entry per underlying token (issuer name, price, market cap,
  volume). 1 credit per 250 assets.
* ``GET /v5/real-world-assets/quotes/historical`` — daily time series
  of the average tokenized price, tokenized market cap and 24h volume
  (snapshots at 05:00 UTC, history from 2020-01-01). 1 credit per call
  observed. This endpoint is new (API changelog v3.0.9, 2026-11-18).
* ``GET /v5/real-world-assets/assets/list`` — paginated RWA assets
  with the same aggregate quotes; the discovery endpoint. 1 credit
  per 250 assets.

What the RWA endpoints do NOT give you: the real stock price. There
is no TradFi price field anywhere in these responses — the
``tradfi_markets`` block only links to the exchange page. The real
price comes from the Yahoo Finance chart API (see ``yahoo_client.py``);
that split is the whole point of the tracker.

Response-shape notes (verified live, not from the docs):

* ``quotes/latest`` takes ``rwa_id`` (or ``rwa_slug``), NOT the token
  symbol: ``symbol=NVDAB`` is rejected with error 4001. Resolve the
  stock ticker through ``/map`` first.
* One identifier type per request: ``rwa_id``, ``rwa_slug`` or
  ``symbol`` — never mix them.
* Token entries carry ``price`` directly (no nested quote object), and
  some tokens have ``price: null`` (e.g. ``NVDA.D``) — skip those.
* ``quotes/historical`` with ``interval=1d`` returns one snapshot per
  day stamped 05:00 UTC (midnight ET).
* ``/v5/real-world-assets/market-pairs/list`` is Growth+ only; it is
  NOT on the Startup plan, so this tracker never calls it.

No API key is ever written to disk by this module: the cache stores
API responses only, and ``.env`` is git-ignored.
"""

import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE_DIR = ROOT / "data" / "cache"
KEYED_BASE = "https://pro-api.coinmarketcap.com"

# Default location of the CoinMarketCap connector helper (local
# convenience transport; see module docstring). Override with the
# CMC_HELPER environment variable.
DEFAULT_HELPER = Path.home() / "workspace" / "custom-connectors" / \
    "custom.coinmarketcap" / "bin" / "client.py"

# Error codes worth retrying: 1022 is the keyless/plan rate limit, 1008
# is a per-minute limit. Anything else fails fast.
RETRYABLE_CODES = {"1022", "1008"}
RETRY_BACKOFF_SECONDS = (5, 15, 30)

# Cache lifetimes (seconds). Quotes move fast, map/history barely move.
TTL_MAP = 24 * 3600
TTL_QUOTES = 300
TTL_HISTORY = 12 * 3600
TTL_ASSETS = 3600


class CMCError(Exception):
    """An error returned by the CoinMarketCap API (or transport)."""

    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


def load_dotenv(path=None):
    """Load KEY=VALUE lines from a .env file into os.environ (only for
    keys not already set). Never prints values."""
    path = Path(path) if path else ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


class CMCClient:
    """Small CMC RWA API client with caching, rate limiting and retries."""

    def __init__(self, api_key=None, cache_dir=CACHE_DIR,
                 helper=None, keyed_interval=0.5):
        self.api_key = api_key or os.environ.get("CMC_API_KEY")
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.helper = Path(helper or os.environ.get("CMC_HELPER")
                           or DEFAULT_HELPER)
        self.keyed_interval = keyed_interval
        self._last_request = 0.0
        self.calls_made = 0  # live HTTP calls (cache hits do not count)
        self.transport = "keyed" if self.api_key else (
            "helper" if self.helper.exists() else "none")

    @property
    def has_key(self):
        return bool(self.api_key)

    # ---------------------------------------------------------- transport

    def _cache_path(self, path, params):
        raw = json.dumps({"p": path, "q": params}, sort_keys=True)
        digest = hashlib.sha1(raw.encode()).hexdigest()[:16]
        stem = path.strip("/").replace("/", "_")
        return self.cache_dir / f"{stem}_{digest}.json"

    def _read_cache(self, cache_path, ttl):
        if ttl is None or not cache_path.exists():
            return None
        try:
            record = json.loads(cache_path.read_text())
        except (json.JSONDecodeError, OSError):
            return None
        age = time.time() - record.get("fetched_at", 0)
        if age > ttl:
            return None
        return record.get("payload")

    def _write_cache(self, cache_path, payload):
        record = {"fetched_at": time.time(), "payload": payload}
        try:
            cache_path.write_text(json.dumps(record))
        except OSError:
            pass  # caching is best-effort; a failed write is not fatal

    def _throttle(self):
        wait = self.keyed_interval - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()

    def _get_direct(self, path, params):
        """One keyed GET against pro-api.coinmarketcap.com."""
        query = urllib.parse.urlencode(params)
        url = f"{KEYED_BASE}{path}?{query}"
        headers = {"Accept": "application/json",
                   "User-Agent": "cmc-rwa-tracker/1.0",
                   "X-CMC_PRO_API_KEY": self.api_key}
        last_error = None
        for attempt, backoff in enumerate((0,) + RETRY_BACKOFF_SECONDS):
            if backoff:
                time.sleep(backoff)
            self._throttle()
            self.calls_made += 1
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=30) as resp:
                    payload = json.loads(resp.read().decode())
            except urllib.error.HTTPError as exc:
                raw = exc.read().decode(errors="replace")[:800]
                try:
                    err = json.loads(raw)
                    code = str(err.get("status", {}).get("error_code"))
                    msg = err.get("status", {}).get("error_message", raw)
                except json.JSONDecodeError:
                    code, msg = str(exc.code), raw
                last_error = CMCError(f"HTTP {exc.code} on {path}: {msg}",
                                      code=code)
                if code in RETRYABLE_CODES:
                    continue
                raise last_error from None
            except (urllib.error.URLError, TimeoutError) as exc:
                last_error = CMCError(f"transport error on {path}: {exc}")
                continue
            status = payload.get("status", {})
            if str(status.get("error_code")) not in ("0", "None"):
                code = str(status.get("error_code"))
                last_error = CMCError(
                    f"CMC error {code} on {path}: "
                    f"{status.get('error_message')}", code=code)
                if code in RETRYABLE_CODES:
                    continue
                raise last_error from None
            return payload.get("data")
        raise last_error or CMCError(f"failed GET {path}")

    def _get_helper(self, path, params):
        """One GET routed through the local connector helper, which
        resolves the credential itself. No key ever passes through here."""
        cmd = [sys.executable, str(self.helper), "get", "--path", path]
        for key, value in params.items():
            cmd += ["--param", f"{key}={value}"]
        last_error = None
        for attempt, backoff in enumerate((0,) + RETRY_BACKOFF_SECONDS):
            if backoff:
                time.sleep(backoff)
            self._throttle()
            self.calls_made += 1
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True,
                                      timeout=60)
            except (OSError, subprocess.TimeoutExpired) as exc:
                last_error = CMCError(f"helper transport error: {exc}")
                continue
            if proc.returncode != 0:
                msg = (proc.stderr or proc.stdout or "")[:400]
                if '"1022"' in msg or '"1008"' in msg:
                    last_error = CMCError(f"helper rate limit: {msg}")
                    continue
                raise CMCError(f"helper failed on {path}: {msg}")
            try:
                payload = json.loads(proc.stdout)
            except json.JSONDecodeError:
                raise CMCError(f"helper returned non-JSON on {path}: "
                               f"{proc.stdout[:200]}") from None
            status = payload.get("status", {})
            if str(status.get("error_code")) not in ("0", "None"):
                code = str(status.get("error_code"))
                last_error = CMCError(
                    f"CMC error {code} on {path}: "
                    f"{status.get('error_message')}", code=code)
                if code in RETRYABLE_CODES:
                    continue
                raise last_error from None
            return payload.get("data")
        raise last_error or CMCError(f"failed GET {path}")

    def _get(self, path, params, ttl):
        """GET one endpoint, with cache, throttling and retries.

        Returns the parsed ``data`` field of the CMC response.
        """
        cache_path = self._cache_path(path, params)
        cached = self._read_cache(cache_path, ttl)
        if cached is not None:
            return cached
        if self.api_key:
            data = self._get_direct(path, params)
        elif self.helper.exists():
            data = self._get_helper(path, params)
        else:
            raise CMCError(
                "no CMC credential: set CMC_API_KEY (or put it in .env), "
                "or install the CoinMarketCap connector helper",
                code="NO_KEY")
        self._write_cache(cache_path, data)
        return data

    # ------------------------------------------------------- RWA endpoints

    def rwa_map(self, symbols):
        """Resolve stock tickers to RWA assets.

        Returns a list of dicts with rwa_id, slug, name, symbol,
        asset_type, rwa_rank, has_tokens. 0 credits.
        """
        data = self._get("/v5/real-world-assets/map",
                         {"symbol": ",".join(symbols)}, TTL_MAP)
        return (data or {}).get("rwa_assets", [])

    def rwa_quotes_latest(self, rwa_ids, convert="USD"):
        """Latest tokenized quotes for RWA assets by rwa_id.

        Returns a list of asset dicts: average_tokenized_price,
        tokenized_market_cap, tokenized_volume_24h, and ``tokens`` —
        one entry per underlying token (symbol, name, price, crypto_id,
        issuer_name, market_cap, volume_24h). 1 credit per 250 assets.
        """
        data = self._get("/v5/real-world-assets/quotes/latest",
                         {"rwa_id": ",".join(str(i) for i in rwa_ids),
                          "convert": convert}, TTL_QUOTES)
        return (data or {}).get("rwa_assets", [])

    def rwa_quotes_historical(self, rwa_id, interval="1d", count=30):
        """Daily time series of the average tokenized price for one RWA
        asset. Returns a list of dicts with timestamp,
        average_tokenized_price, tokenized_market_cap,
        tokenized_volume_24h. Snapshots are stamped 05:00 UTC.
        """
        data = self._get("/v5/real-world-assets/quotes/historical",
                         {"rwa_id": str(rwa_id), "interval": interval,
                          "count": str(count)}, TTL_HISTORY)
        assets = (data or {}).get("rwa_assets", [])
        if not assets:
            return []
        return assets[0].get("quotes", [])

    def rwa_assets_list(self, symbols=None, limit=100):
        """Paginated RWA assets with aggregate tokenized quotes (the
        discovery endpoint). 1 credit per 250 assets."""
        params = {"limit": str(limit)}
        if symbols:
            params["symbol"] = ",".join(symbols)
        data = self._get("/v5/real-world-assets/assets/list", params,
                         TTL_ASSETS)
        return (data or {}).get("rwa_assets", [])


def _spot_cluster(asset):
    """Tokens that are actually the same 1:1 spot exposure.

    ``quotes/latest`` mixes genuine spot tokens with leveraged and
    pre-IPO derivative tokens that share the listing: TSLA on
    Hyperliquid at $1,448 vs ~$416 spot, SNDK on Backpack at $734 vs
    ~$92 spot (pre-split stale), SPACEX/tSpaceX at $541–581 for
    SpaceX, which is not even listed. The spot tokens cluster tightly
    around the median; anything beyond ±5% of it is a different
    product, not a price disagreement. Returns the clustered token
    dicts (prices present only), or [] when nothing clusters.
    """
    priced = [t for t in asset.get("tokens") or []
              if isinstance(t.get("price"), (int, float))]
    if not priced:
        return []
    prices = sorted(t["price"] for t in priced)
    median = prices[len(prices) // 2]
    return [t for t in priced if abs(t["price"] / median - 1.0) <= 0.05]


def token_price_for(asset, token_symbol):
    """Price of one named token (e.g. the Binance bStock ``MUB``) from
    a quotes/latest asset object. Prefers the named token; falls back
    to the median of the spot issuer cluster when the named token is
    missing or has a null price. The cross-issuer
    ``average_tokenized_price`` is NOT used as a fallback: leveraged
    and pre-IPO derivative tokens in the response can drag it away
    from the spot price. Returns (price, source) where source is
    'token', 'cluster-median', 'average', or 'missing'."""
    for token in asset.get("tokens") or []:
        if (token.get("symbol") or "").upper() == token_symbol.upper():
            price = token.get("price")
            if price is not None:
                return float(price), "token"
    cluster = _spot_cluster(asset)
    if cluster:
        prices = sorted(t["price"] for t in cluster)
        return float(prices[len(prices) // 2]), "cluster-median"
    avg = asset.get("average_tokenized_price")
    if avg is not None:
        return float(avg), "average"
    return None, "missing"


def issuer_spread(asset):
    """Spread across spot issuers for one asset: (min, max, spread_pct)
    over the clustered spot tokens only. None when fewer than two
    clustered tokens exist. A raw min–max over every token in the
    response mixes in leveraged/pre-IPO derivatives and reads as a
    200%+ spread, so only the spot cluster counts (see
    ``_spot_cluster``)."""
    cluster = _spot_cluster(asset)
    if len(cluster) < 2:
        return None
    prices = [float(t["price"]) for t in cluster]
    lo, hi = min(prices), max(prices)
    mid = sum(prices) / len(prices)
    return (lo, hi, (hi - lo) / mid * 100.0) if mid else None
