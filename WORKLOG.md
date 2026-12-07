# Work log — RWA Premium Tracker (hackathon entry 2)

## 2026-12-01 — built the standalone project

Source: the live RWA Premium Tracker Space (artifact
bf00163f-ae81-4e65-9df8-2c4ed5f83c33) + the screener repo's submission
materials as template. Project dir: `~/workspace/crypto/rwa-tracker/`.

### What was built

- `tracker.py` — CLI: live refresh of 16 pairs, `--backfill`
  (30-day premium history), `--demo` (no key, no network),
  `--pairs` subset; writes MD/CSV/JSON reports + dashboard, appends
  snapshots to `data/history/snapshots.jsonl`.
- `dashboard.py` — standalone HTML dashboard (no external deps):
  sortable table, summary cards, click a row for the pair's
  premium-history SVG chart.
- `cmc_client.py` — CMC RWA client: `map`, `quotes/latest`,
  `quotes/historical`, `assets/list`; keyed direct via `CMC_API_KEY`
  / `.env`, or the local connector helper when no key is set; disk
  cache, throttling, retries on 1022/1008.
- `yahoo_client.py` — Yahoo chart API: close, live pre/post price,
  daily closes, splits, NY-clock session.
- `pairs.json` — 16 Binance bStocks → listed shares.
- `README.md`, `docs/submission_draft.md`,
  `docs/demo_video_script.md`, `docs/sample_api_response.json`
  (real NVDA+MU response), `docs/sample_report.md`,
  `docs/verification_2026-12-01.md`, `data/demo/sample_snapshot.json`,
  `data/history/premium_history.json` (30-day backfill).
- `demo-video.mp4` — 78.2s, 1920×1080, h264+AAC, 2.1MB. 7 still
  segments + TTS narration (`demo_build/`: `make_frames.py`,
  `shots.py`, `build_video.sh`, `nar1-7.mp3`). **Not uploaded
  anywhere. Not submitted.**

### Live verification (2026-12-01, full log in docs/)

- 16/16 pairs refreshed live; token prices cross-checked against
  Binance's bStocks board and the live Space (within ~0.1pp).
- Headline result, pre-market: widest premium vs close HOODB +7.74%,
  but vs the live pre-market price every pair within ±0.7% — the
  premium is the clock, not the token.
- Credit cost: 1 credit per 16-pair refresh; ~16 credits for the
  30-day backfill. Total spent building this: well under 100 of
  450,000/month.
- `quotes/latest` takes `rwa_id`, not token symbol (error 4001).
  Some tokens have `price: null` — skipped.

### Two data traps found and fixed while building

1. **Split adjustment.** Yahoo adjusts historical closes for splits;
   CMC's tokenized history does not. SanDisk's 8:1 split (2026-11-20)
   made the raw history read +636–898% premium. Pre-split token
   prices are now divided by the split ratio; any point still beyond
   ±50% is dropped as a data error. After the fix SNDKB max
   |premium| is 24.75%. Yahoo also publishes no SNDK daily closes
   after the split, so that pair's history ends 2026-11-19 — shown
   as a gap, not invented data.
2. **Derivative tokens in the issuer list.** `quotes/latest` mixes
   spot tokens with leveraged/pre-IPO derivatives (TSLA/Hyperliquid
   $1,448 vs ~$416 spot; SPACEX $581 for unlisted SpaceX; SNDK/
   Backpack $734, pre-split stale). Issuer spread and fallback price
   now use only the spot cluster (within ±5% of the median). Spreads
   went from up to 254.67% to 0.12–3.75%.

### Tooling notes

- Playwright was not installed in this Python; installed via pip
  (`--break-system-packages`) and downloaded firefox-1572 with
  `playwright install firefox` (the cached firefox-1543 was
  protocol-incompatible with the new driver). The install run ended
  with a user-confirmation timeout notice; the download itself had
  completed and the screenshots then worked. Flagged in the report
  in case the approval needs a re-look.
- No `.env` file exists in the project; the key comes from the
  connector helper. Nothing secret is in the commit.

### Git state

- Local repo initialised, branch `main`, 1 commit `5ccf099`
  ("RWA Premium Tracker: tokenized stock vs the real share"), 29
  files. **Not pushed: `gh` is not logged in** — publishing needs
  the parent agent's route with the saved GitHub login
  (@haseebanjum). Intended repo:
  https://github.com/haseebanjum/cmc-rwa-premium-tracker

### Still to do (needs the user's go-ahead)

1. Push to GitHub (needs the saved login route).
2. Upload the demo video (unlisted YouTube, or attach to DoraHacks).
3. Submit on DoraHacks (draft ready in `docs/submission_draft.md`).
4. X post with the DoraHacks link + video + #BuildwithCMC.
5. Entry 1 (screener) still has the same four open steps.
   Deadline for both: Wed 9 Dec 2026 23:59 UTC.
