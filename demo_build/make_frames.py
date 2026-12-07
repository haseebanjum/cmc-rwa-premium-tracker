#!/usr/bin/env python3
"""Build 1920x1080 frames for the RWA premium tracker demo video
from real artifacts (same approach as the screener demo)."""
import json
from PIL import Image, ImageDraw, ImageFont

OUT = "/home/hatch/workspace/crypto/rwa-tracker/demo_build"
W, H = 1920, 1080
BG = (13, 17, 23)
PANEL = (22, 27, 34)
WHITE = (230, 237, 243)
GRAY = (139, 148, 158)
GREEN = (63, 185, 80)
AMBER = (210, 153, 34)
RED = (248, 81, 73)
CYAN = (88, 166, 255)
GOLD = (240, 185, 11)

MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
MONOB = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
SANSB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def mono(size, bold=False):
    return ImageFont.truetype(MONOB if bold else MONO, size)


def titlebar(d, text):
    d.rounded_rectangle([0, 0, W, 64], radius=0, fill=PANEL)
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        x = 36 + i * 34
        d.ellipse([x, 22, x + 20, 42], fill=c)
    d.text((130, 32), text, font=mono(26), fill=GRAY, anchor="lm")


def center(d, y, text, fnt, fill):
    d.text((W // 2, y), text, font=fnt, fill=fill, anchor="ma")
    return y + fnt.size + 28


# ---- shot 1: title / problem slide ----
img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)
y = 240
y = center(d, y, "RWA PREMIUM TRACKER", ImageFont.truetype(SANSB, 72), GOLD)
y = center(d, y, "What does the token really cost vs the share?",
           ImageFont.truetype(SANS, 44), WHITE)
y += 50
y = center(d, y, "Tokenized stocks trade 24/7. The share stops at 4pm.",
           ImageFont.truetype(SANS, 36), GRAY)
y = center(d, y, "At 3am the token can read +7% over the stock —",
           ImageFont.truetype(SANS, 36), GRAY)
y = center(d, y, "because the stock price is yesterday's.",
           ImageFont.truetype(SANS, 36), GRAY)
img.save(f"{OUT}/shot1_title.png")
print("saved shot1_title.png")

# ---- shot 2: terminal frame from the real run log ----
log = open(f"{OUT}/terminal_run.log").read().splitlines()
# log[0]=transport, log[1]=blank, log[2]=header, log[3]=rule, log[4:20]=rows
rows = [log[2], log[3]] + log[4:14]  # header + top 10 rows
img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)
titlebar(d, "terminal — python3 tracker.py")
fnt = mono(30)
fntb = mono(30, bold=True)
y = 130
d.text((90, y), "$ ", font=fntb, fill=GREEN)
d.text((90 + d.textlength("$ ", font=fntb), y),
       "python3 tracker.py", font=fnt, fill=WHITE)
y += 70
for i, line in enumerate(rows):
    if i == 0:
        d.text((90, y), line, font=fntb, fill=CYAN)
    elif i == 1:
        d.text((90, y), line, font=fnt, fill=GRAY)
    else:
        d.text((90, y), line, font=fnt, fill=WHITE)
    y += 52
d.text((90, y + 20), "16 pairs — premium vs close up to +7.15%, vs live within ±0.3%",
       font=mono(28), fill=GOLD)
img.save(f"{OUT}/shot2_terminal.png")
print("saved shot2_terminal.png")

# ---- shot 5: code frame — RWA endpoints used ----
endpoints = [
    ("GET ", "/v5/real-world-assets/map", "ticker → rwa_id · 0 credits"),
    ("GET ", "/v5/real-world-assets/quotes/latest",
     "token prices · 1 credit / 250"),
    ("GET ", "/v5/real-world-assets/quotes/historical",
     "daily history · 1 credit / call"),
    ("GET ", "/v5/real-world-assets/assets/list", "discovery · 1 credit / 250"),
]
img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)
titlebar(d, "cmc_client.py — RWA endpoints used")
fnt = mono(30)
y = 190
d.text((90, y), "CoinMarketCap RWA API — the whole token side of the product",
       font=mono(30, bold=True), fill=WHITE)
y += 90
for method, path, note in endpoints:
    d.text((90, y), method, font=fnt, fill=CYAN)
    x = 90 + d.textlength(method, font=fnt)
    d.text((x, y), path, font=fnt, fill=WHITE)
    x += d.textlength(path, font=fnt)
    d.text((x, y), "  — " + note, font=fnt, fill=GRAY)
    y += 64
y += 30
d.text((90, y), "Real share price: Yahoo Finance chart API (no key) —",
       font=mono(28), fill=GOLD)
y += 48
d.text((90, y), "no CMC RWA response carries one. One full refresh = 1 credit.",
       font=mono(28), fill=GOLD)
img.save(f"{OUT}/shot5_endpoints.png")
print("saved shot5_endpoints.png")

# ---- shot 6: json frame — real quotes/latest excerpt ----
resp = json.load(open(
    "/home/hatch/workspace/crypto/rwa-tracker/docs/sample_api_response.json"))
nvda = resp["data"]["rwa_assets"][0]
q = nvda["quotes"][0]
tok = nvda["tokens"][0]
lines = [
    "{",
    '  "symbol": "NVDA",',
    f'  "rwa_id": {nvda["rwa_id"]},',
    f'  "average_tokenized_price": {nvda["average_tokenized_price"]:.2f},',
    '  "tokens": [',
    "    {",
    f'      "symbol": "{tok["symbol"]}",',
    f'      "price": {tok["price"]:.2f},',
    f'      "issuer_name": "{tok["issuer_name"]}",',
    "    }",
    "  ],",
    "}",
]
img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)
titlebar(d, "docs/sample_api_response.json — real quotes/latest response")
fnt = mono(34)
y = 170
for line in lines:
    d.text((180, y), line, font=fnt, fill=WHITE)
    y += 52
d.text((180, y + 30),
       "per-issuer token prices — the issuer spread lives here",
       font=mono(28), fill=GOLD)
img.save(f"{OUT}/shot6_json.png")
print("saved shot6_json.png")

# ---- shot 7: closing slide ----
img = Image.new("RGB", (W, H), (13, 17, 28))
d = ImageDraw.Draw(img)
for yy in range(H):
    t = yy / H
    r = int(13 + (24 - 13) * t)
    g = int(17 + (28 - 17) * t)
    b = int(28 + (44 - 28) * t)
    d.line([(0, yy), (W, yy)], fill=(r, g, b))
y = 300
y = center(d, y, "RWA PREMIUM TRACKER", ImageFont.truetype(SANSB, 54), GOLD)
y = center(d, y, "Built for the Build with CMC hackathon — Real World Assets track",
           ImageFont.truetype(SANS, 40), WHITE)
y += 40
d.line([(W // 2 - 120, y), (W // 2 + 120, y)], fill=GOLD, width=6)
y += 70
y = center(d, y, "github.com/haseebanjum/cmc-rwa-premium-tracker",
           ImageFont.truetype(MONO, 40), (200, 205, 215))
y = center(d, y, "Not financial advice.", ImageFont.truetype(SANS, 36), GRAY)
img.save(f"{OUT}/shot7_close.png")
print("saved shot7_close.png")
