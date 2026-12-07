# Live verification — 2026-12-01

All checks run from `~/workspace/crypto/rwa-tracker/` on 2026-12-01.
Times UTC. Prices are live fetches, not fixtures.

## 1. CMC RWA endpoints (key: Startup plan, 450,000 credits/month)

Verified via the local CoinMarketCap connector helper
(`custom.coinmarketcap`), which resolves the key itself.

| Endpoint | Call | Result |
|---|---|---|
| `GET /v5/real-world-assets/map` | `symbol=NVDA,MU,TSLA,CRCL` | NVDA=2, MU=12, TSLA=14, CRCL=115; 0 credits |
| `GET /v5/real-world-assets/quotes/latest` | `rwa_id=2,12` | NVDA + MU with average + per-issuer tokens; 1 credit |
| `GET /v5/real-world-assets/quotes/historical` | `rwa_id=2, interval=1d, count=5` | 5 daily snapshots, 27 Nov–1 Dec (154.80, 149.12, 149.15, 150.30, 153.45); 1 credit |
| `GET /v5/real-world-assets/market-pairs/list` | — | **Not called**: Growth+ only, not on Startup |

Response-shape notes (verified live, not from the docs):

- `quotes/latest` takes `rwa_id` (or `rwa_slug`), **not** the token
  symbol — `symbol=NVDAB` is rejected with error 4001.
- `tokens[]` mixes spot tokens with leveraged/pre-IPO derivatives
  (TSLA/Hyperliquid $1,448.76 vs ~$416 spot; SPACEX $580.75 for
  unlisted SpaceX; SNDK/Backpack $734.40, pre-split stale). The
  tracker clusters spot tokens (±5% of the median) for the issuer
  spread and the fallback price.
- Some tokens have `price: null` (e.g. `NVDA.D`, `wSNDKx`) — skipped.
- `tradfi_markets` carries an exchange link only, **no real-stock
  price anywhere in the RWA responses** — that is why the real price
  comes from Yahoo Finance.
- `quotes/historical` snapshots are stamped 05:00 UTC; history from
  2020-01-01.

## 2. Yahoo Finance chart API (no key, browser User-Agent)

- `meta.regularMarketPrice` = last regular-session close (NVDA
  152.55, MU 690.46 — matches the exchange close).
- 1-minute candles with `includePrePost=true` give the live
  pre/post-market price (12:18 UTC: NVDA $159.0).
- `meta.preMarketPrice` / `postMarketPrice` / `marketState` are
  usually null — the session is derived from the New York clock.
- `/v7/finance/quote` returns `{"error": {"code": "Unauthorized"}}`
  — not used.
- **SNDK data gap:** after SanDisk's 8:1 split (2026-11-20) Yahoo
  publishes no daily closes for SNDK (range=1mo returns closes only
  to 2026-11-19; range=5d returns a single candle). The backfill
  shows this honestly as a gap, not invented data.

## 3. End-to-end refresh — 2026-12-01 ~12:24 UTC (pre-market)

`python3 tracker.py` — CMC transport: helper, 2 live calls;
Yahoo: 16 calls. 16/16 pairs returned data.

| Token | Stock | Token $ | Close $ | Live $ | Prem vs close | Prem vs live |
|---|---|---|---|---|---|---|
| HOODB | HOOD | 74.67 | 69.31 | 74.16 | +7.74% | +0.69% |
| CRCLB | CRCL | 51.93 | 48.35 | 51.68 | +7.40% | +0.48% |
| COINB | COIN | 111.58 | 103.91 | 111.24 | +7.38% | +0.30% |
| NVDAB | NVDA | 158.97 | 152.55 | 158.35 | +4.21% | +0.39% |
| AMDB | AMD | 442.65 | 427.78 | 441.00 | +3.48% | +0.37% |
| MUB | MU | 711.93 | 690.46 | 709.86 | +3.11% | +0.29% |
| SNDKB | SNDK | 91.90 | 89.83 | 91.60 | +2.30% | +0.32% |
| EWYB | EWY | 147.86 | 144.75 | 147.82 | +2.15% | +0.02% |
| PLTRB | PLTR | 170.90 | 168.39 | 170.71 | +1.49% | +0.11% |
| SPCXB | SPCX | 139.81 | 137.92 | 139.65 | +1.37% | +0.12% |
| METAB | META | 637.16 | 633.47 | 637.71 | +0.58% | −0.09% |
| TSLAB | TSLA | 416.01 | 413.73 | 415.86 | +0.55% | +0.04% |
| GOOGLB | GOOGL | 296.35 | 295.16 | 296.01 | +0.40% | +0.12% |
| AAPLB | AAPL | 352.14 | 354.00 | 351.79 | −0.53% | +0.10% |
| MSFTB | MSFT | 484.62 | 487.20 | 485.01 | −0.53% | −0.08% |
| AMZNB | AMZN | 256.41 | 258.74 | 256.30 | −0.90% | +0.04% |

Cross-checks against the live RWA Premium Tracker Space (same day,
~12:14–12:16 UTC): NVDAB $159.15 vs $158.97 here, MUB $712.69 vs
$711.93, TSLAB $416.01 vs $416.01 — small live drift between runs,
same picture. The Space's per-pair premiums vs close matched to
within ~0.1pp (e.g. HOODB +7.72% there, +7.74% here).

Issuer spreads after the spot-cluster fix: 0.12% (AMZNB) to 3.75%
(HOODB). Before the fix the same column read up to 254.67% (SNDKB)
because leveraged/pre-IPO tokens were included.

## 4. Backfill — 30 days

`python3 tracker.py --backfill --days 30` — CMC calls: 16 (cached
historical responses), Yahoo calls: 32. 15/16 pairs have 20 daily
points (2026-11-02 → 2026-11-30); SNDKB has 14 points ending
2026-11-19 (Yahoo post-split gap, see §2).

**Split fix verified:** before the fix, SNDKB's history read
+636–898% premium (pre-split token prices ~$788–1,192 vs
split-adjusted closes ~$94–134). After dividing pre-split token
prices by the 8:1 ratio, the same points read +4.38% (19 Nov) and
+10.85% (2 Nov); max |premium| across the pair is now 24.75%.
Max |premium| across all pairs: 24.75% (SNDKB), 18.70% (NVDAB).

## 5. Modes checked

- `python3 tracker.py --demo` — renders from the committed sample
  snapshot, no key, no network. Works.
- `python3 tracker.py --pairs NVDAB,MUB,TSLAB,CRCLB --no-dashboard`
  — 4-pair subset refresh. Works (CRCLB +7.16% vs close / +0.08%
  vs live at that run).
- `results/dashboard.html` — standalone, 16 SVG premium-history
  charts (one per pair), sortable table, click-to-expand rows.
  Verified by inspecting the generated file (16 `<svg>` elements,
  all pairs present, spreads sane).

## 6. Credit cost

- One full 16-pair refresh: **1 CMC credit** (one `quotes/latest`
  call; the `map` call is free and cached for 24h).
- One 30-day backfill: **~16 credits** (one `quotes/historical`
  call per pair; Yahoo is free).
- Total CMC credits spent building and verifying this project:
  well under 100 of the 450,000/month Startup allowance.
