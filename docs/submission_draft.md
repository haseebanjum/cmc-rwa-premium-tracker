# DoraHacks submission draft

Fill in the [TODO] items once the repo is public and the demo video
is uploaded, then paste into the DoraHacks submission form.

## Project name

RWA Premium Tracker

## Track

Real World Assets

## One-line summary

Shows what tokenized stocks really cost versus the share they track —
the premium vs the last close and the premium vs the live
pre/post-market price, side by side — so a holder can tell a real
premium from a frozen price.

## Description

Tokenized stocks trade 24/7. The share they track stops at the 16:00
ET close. At 3am a token can read +7% over "the stock" — not because
the token is expensive, but because the stock price is yesterday's.
This tracker puts both comparisons on one board for 16 Binance
bStocks: the premium vs the last regular close, and the premium vs
the latest traded price including pre- and post-market. On 1 December
2026, pre-market, the widest premium vs close was HOODB +7.74% —
but vs the live price every pair sat within ±0.7%. The premium was
the clock, not the token.

Each row also shows the spread across the spot token issuers for the
same stock (a second, quieter premium), and clicks open a 30-day
premium-history chart. Pairs are a config file, so adding a ticker
is one line. One command refreshes the board and writes Markdown,
CSV and JSON reports plus a standalone HTML dashboard with no
external dependencies; a demo mode runs with no API key at all from
a committed sample snapshot. A full 16-pair refresh costs 1 CMC
credit.

## Repository

https://github.com/haseebanjum/cmc-rwa-premium-tracker

## Demo video

[TODO] public link. Video file is ready: `demo-video.mp4` (78.2s,
1080p) in the repo root, not committed. Either upload it unlisted to
YouTube and paste the link here, or attach the file directly to the
DoraHacks submission.

## X post

[TODO] Post URL, with the DoraHacks submission link, the demo video
and #BuildwithCMC

## CMC API endpoints used

- GET /v5/real-world-assets/map — stock ticker → rwa_id (NVDA = 2,
  MU = 12, TSLA = 14, CRCL = 115); 0 credits
- GET /v5/real-world-assets/quotes/latest — average tokenized price
  + per-issuer token prices + tokenized volume; 1 credit per 250
  assets (one full 16-pair refresh = 1 credit)
- GET /v5/real-world-assets/quotes/historical — daily average
  tokenized price for the 30-day premium-history backfill; 1 credit
  per call
- GET /v5/real-world-assets/assets/list — discovery/listing
  (optional); 1 credit per 250 assets

The real share price comes from the Yahoo Finance chart API (no
key), because no CMC RWA response carries a real-stock price — that
split is the design: CMC prices the token, Yahoo prices the share,
the tracker is the subtraction.

Visible evidence of a real API call: `docs/sample_api_response.json`
in the repo holds a real `quotes/latest` response for NVDA and MU
fetched live on 2026-12-01, and `docs/verification_2026-12-01.md`
records the full live end-to-end run (16/16 pairs, prices, credit
cost, cross-checks against Binance's own bStocks board).

## What the API made possible, and where it got in the way

Made possible: the RWA endpoints cover the whole token side of the
product — ticker lookup, live per-issuer prices, and a daily
history series — for about 1 credit per refresh, so the tracker is
effectively free to run on the Startup allowance. The per-issuer
token list is what makes the second signal (the issuer spread)
possible at all.

Got in the way: (1) `quotes/latest` takes `rwa_id`, not the token
symbol — `symbol=NVDAB` is rejected (error 4001), so every pair
needs the map lookup first; (2) the `tokens[]` array mixes genuine
spot tokens with leveraged and pre-IPO derivatives sharing the
listing (TSLA on Hyperliquid at $1,448 vs ~$416 spot; SPACEX at
$581 for unlisted SpaceX), so the spread and the fallback price
have to be computed over a clustered spot subset, not the raw list;
(3) Yahoo adjusts historical closes for splits but CMC's tokenized
history does not — SanDisk's 8:1 split (2026-11-20) made the raw
history read as a +700–900% premium until pre-split token prices
were divided by the split ratio; (4) there is no real-stock price
in any RWA response, so the honest comparison needs a second data
source (Yahoo) and the session has to be derived from the New York
clock because Yahoo's market-state fields are usually null; (5)
`market-pairs/list` is Growth+ only and is not available on the
Startup plan, so per-issuer volume breakdowns are not in the board.
