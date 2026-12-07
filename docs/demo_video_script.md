# Demo video script (~60 seconds)

Same style as the screener demo: still frames + narration, assembled
with ffmpeg. Frames are built by `demo_build/make_frames.py`
(PIL slides from real run output) and `demo_build/shots.py`
(Playwright screenshots of the live dashboard). Narration is
synthesized with `/opt/hatch/bin/tts` into `demo_build/narN.mp3`.
Assembly: `demo_build/build_video.sh`.

## Shot 1 — the problem (0:00-0:09)

Title slide: "RWA Premium Tracker — what does the token really cost
vs the share?"

> "Tokenized stocks trade twenty-four seven. The share stops at
> four pm. At three in the morning, a token can read seven percent
> over the stock — not because the token is expensive, but because
> the stock price is yesterday's."

## Shot 2 — run it (0:09-0:24)

Terminal frame, the real output of `python3 tracker.py` on 1 December
2026, pre-market.

> "One command pulls sixteen Binance bStocks from CoinMarketCap,
> and the real share price from Yahoo Finance, then shows both
> premiums side by side. Against the close, Hood reads plus seven
> point two percent. Against the live pre-market price, plus zero
> point two."

## Shot 3 — the dashboard (0:24-0:36)

Playwright screenshot of `results/dashboard.html`, full board.

> "Same result as a dashboard. Sortable, sixteen pairs, with the
> premium against the close and the premium against the live price
> in the same row. Click any pair and it opens its thirty-day
> premium history."

## Shot 4 — the history (0:36-0:44)

Playwright screenshot of the dashboard with the NVDAB row expanded,
showing its premium-history chart.

> "The history is a backfill of daily token prices against daily
> closes. It even caught SanDisk's eight-for-one split: the raw
> history read plus seven hundred percent until the token prices
> were split-adjusted."

## Shot 5 — the API evidence, part 1 (0:44-0:50)

Code frame: the RWA endpoints from `cmc_client.py`.

> "Everything on the token side runs on the CoinMarketCap RWA API:
> the map, quotes latest for live per-issuer prices, and quotes
> historical for the backfill. One full refresh costs a single
> credit."

## Shot 6 — the API evidence, part 2 (0:50-0:55)

JSON response frame (`docs/sample_api_response.json`, NVDA).

> "This is a real response from the API: Nvidia's average tokenized
> price, and the price of each issuer's token. The issuer spread
> lives here."

## Shot 7 — close (0:55-1:00)

Closing slide: repo URL.

> "Built for the Build with CMC hackathon, Real World Assets track.
> Link to the repo and the DoraHacks submission are in the
> description."

## Recording notes

- 1920x1080, terminal font large enough to read at half size.
- Keep the API key out of frame: the tracker reads it from `.env`,
  which is never shown; the demo run needs no key at all.
- If a live call hits a rate limit mid-recording, wait 20 seconds
  and re-run; the cache makes the second run instant.
- Export as MP4 and upload unlisted to YouTube, or attach the file
  directly to the DoraHacks submission. Do NOT upload or submit
  until the user says so.
