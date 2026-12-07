# RWA Premium Tracker

**How much more are you paying for the token than for the share?**

Tokenized stocks trade 24/7. The share they track stops at the 16:00
ET close. Compare a token with yesterday's close at 3am and the
"premium" looks huge — compare it with the live pre-market price and
it mostly is not. This tracker shows both numbers side by side, for
16 Binance bStocks, so you can tell a real premium from a frozen
price.

Built for the **CoinMarketCap API Hackathon, Round 2** — Real World
Assets track. Tokenized prices come from CoinMarketCap's RWA
endpoints; the real share prices come from the Yahoo Finance chart
API, because CMC's RWA responses carry no real-stock price. That
split is the whole point: CMC tells you what the token costs, Yahoo
tells you what the share costs, and the tracker is the subtraction.

## What it shows

| Column | Meaning |
|---|---|
| Token $ | The named bStock token (e.g. `NVDAB`), else the median of the spot issuer cluster |
| Close $ | The share's last regular-session close |
| Live $ | The share's latest traded price, including pre/post-market |
| Premium vs close | Token / close − 1. Looks alarming after hours. |
| Premium vs live | Token / live price − 1. The honest number. |
| Issuer spread | Min–max across the spot token issuers for the same stock |

Live run, 2026-12-01, pre-market: the widest premium vs close was
HOODB +7.74%, CRCLB +7.40%, COINB +7.38% — but vs the live
pre-market price every pair sat within ±0.7%. The premium was the
clock, not the token.

## Quick start

```bash
git clone https://github.com/haseebanjum/cmc-rwa-premium-tracker
cd cmc-rwa-premium-tracker
cp .env.example .env        # add your CMC_API_KEY
python3 tracker.py          # refresh all 16 pairs
```

No key? Run the demo from the committed sample snapshot:

```bash
python3 tracker.py --demo
```

Outputs, every run:

- `results/premiums_YYYY-MM-DD.md` / `.csv` / `.json` — the ranked board
- `results/dashboard.html` — standalone dashboard (no external
  dependencies, open it straight from disk): sortable table, click a
  row for that pair's premium-history chart
- `data/history/snapshots.jsonl` — one snapshot per pair per run

```bash
python3 tracker.py --pairs NVDAB,MUB,TSLAB,CRCLB   # subset
python3 tracker.py --backfill --days 30             # 30-day premium history
python3 tracker.py --backfill --days 90             # longer history
```

## How the CMC API is used

All under `/v5/real-world-assets/` (keyed API; the RWA endpoints are
not in the keyless catalog):

| Endpoint | Used for | Cost |
|---|---|---|
| `real-world-assets/map` | Stock ticker → `rwa_id` (NVDA = 2, MU = 12, TSLA = 14, CRCL = 115) | 0 credits |
| `real-world-assets/quotes/latest` | Average tokenized price + per-issuer token prices + tokenized volume | 1 credit / 250 assets |
| `real-world-assets/quotes/historical` | Daily average tokenized price for the history backfill | 1 credit / call |
| `real-world-assets/assets/list` | Discovery / listing (optional) | 1 credit / 250 assets |

A full 16-pair refresh costs **1 CMC credit**. A 30-day backfill
costs ~16 credits. The whole project runs on a fraction of the
450,000-credit Startup allowance.

**The real share price is not in any CMC RWA response.** It comes
from the Yahoo Finance chart API (no key): `regularMarketPrice` for
the close, the last 1-minute candle with `includePrePost=true` for
the live pre/post-market price. The session (pre-market / regular /
post-market / closed) is derived from the New York clock, because
Yahoo's `marketState`/`preMarketPrice` fields are usually null.

## Verified live (2026-12-01)

See [`docs/verification_2026-12-01.md`](docs/verification_2026-12-01.md)
for the full log. Highlights:

- 16/16 pairs refreshed live; token prices cross-checked against
  Binance's own bStocks board and the live Space.
- `quotes/latest` takes `rwa_id`, **not** the token symbol —
  `symbol=NVDAB` is rejected (error 4001).
- Some tokens have `price: null` (e.g. `NVDA.D`) and are skipped.
- **Two data traps found and fixed while building this:**
  1. **Split adjustment.** Yahoo adjusts historical closes for
     splits; CMC's tokenized history does not. SanDisk's 8:1 split
     (2026-11-20) made the raw history read as a +700–900%
     premium. Pre-split token prices are divided by the split ratio
     before comparing. Yahoo also stops publishing SNDK daily closes
     after the split, so that pair's history ends 2026-11-19 — a
     Yahoo data gap, shown honestly as a gap.
  2. **Derivative tokens in the issuer list.** `quotes/latest`
     mixes spot tokens with leveraged/pre-IPO derivatives sharing
     the listing (TSLA on Hyperliquid $1,448 vs ~$416 spot; SPACEX
     $581 for unlisted SpaceX). The issuer spread and the fallback
     price use only the spot cluster — tokens within ±5% of the
     median — so the spread reads 0.12–3.75%, not 200%+.

## Files

| File | What it is |
|---|---|
| `tracker.py` | CLI: refresh, backfill, demo, reports |
| `dashboard.py` | Standalone HTML dashboard builder |
| `cmc_client.py` | CMC RWA client (keyed direct, or the local connector helper when no key is set) |
| `yahoo_client.py` | Yahoo Finance chart API client (close, live pre/post, daily closes, splits) |
| `pairs.json` | The 16 tracked pairs (Binance bStock → listed share) |
| `data/demo/sample_snapshot.json` | Real snapshot from 2026-12-01 for `--demo` |
| `data/history/premium_history.json` | 30-day backfill (2026-11-02 → 2026-11-30) |
| `docs/sample_api_response.json` | Real `quotes/latest` response (NVDA + MU, trimmed) |
| `docs/sample_report.md` | Real report output from 2026-12-01 |
| `docs/submission_draft.md` | DoraHacks submission text |
| `docs/demo_video_script.md` | Demo video narration (~60s) |

## Adding a pair

Add the token symbol and stock ticker to `pairs.json` (and the
issuer if the token is not a Binance bStock). The next refresh
resolves the `rwa_id` automatically via `real-world-assets/map`.

## Requirements

Python 3.10+, no third-party packages (stdlib only: `urllib`,
`json`, `csv`, `argparse`). A CoinMarketCap Pro API key for live
refreshes (Startup tier or above; hackathon participants get a free
Startup tier). Without a key, `--demo` works from the sample data.

## License

MIT. Not financial advice — a premium vs a frozen close is a clock
artifact, not an arbitrage signal.
