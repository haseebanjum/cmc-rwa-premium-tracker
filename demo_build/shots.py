#!/usr/bin/env python3
"""Playwright screenshots of the RWA dashboard for the demo video."""
import os
from playwright.sync_api import sync_playwright

OUT = os.path.expanduser("~/workspace/crypto/rwa-tracker/demo_build")
DASH = "file:///home/hatch/workspace/crypto/rwa-tracker/results/dashboard.html"

with sync_playwright() as p:
    b = p.firefox.launch()
    pg = b.new_page(viewport={"width": 1920, "height": 1080})
    pg.goto(DASH)
    pg.wait_for_timeout(800)
    pg.screenshot(path=f"{OUT}/shot3_dashboard.png")
    print("dashboard ok")
    # Expand the NVDAB row to show its premium-history chart
    pg.click("tr.main-row >> nth=3")  # NVDAB is 4th in the ranked table
    pg.wait_for_timeout(600)
    pg.evaluate("document.querySelector('#detail-3').scrollIntoView({block:'center'})")
    pg.wait_for_timeout(400)
    pg.screenshot(path=f"{OUT}/shot4_history.png")
    print("history ok")
    b.close()
print("done")
