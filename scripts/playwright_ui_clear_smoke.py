#!/usr/bin/env python3
"""Smoke: empty cart via site UI, then API-add, then check checkout LS.

Preferred: attach to your already-logged-in Chrome via CDP (no re-login).

  # 1) Quit Chrome fully, then start it with debugging (keeps your normal profile):
  ./scripts/chrome-cdp.sh
  # 2) Run smoke against that instance:
  PYTHONPATH=src python3 scripts/playwright_ui_clear_smoke.py --cdp http://127.0.0.1:9222

Fallback (separate profile; must already be logged in; quit anything using it first):

  PYTHONPATH=src python3 scripts/playwright_ui_clear_smoke.py
  PYTHONPATH=src python3 scripts/playwright_ui_clear_smoke.py --user-data-dir /tmp/rl-checkout-clean
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MARKET_URL = "https://www.rami-levy.co.il/he/online/market"
CHECKOUT_URL = "https://www.rami-levy.co.il/he/dashboard/checkout"

EMPTY_ARIA = "רוקן סל"
CONFIRM_ARIA = "כן, מחיקת הסל"


def _ls_cart_ids(page) -> list:
    return page.evaluate(
        """() => {
          const raw = localStorage.getItem('ramilevy');
          if (!raw) return [];
          const data = JSON.parse(raw);
          return (data.cart && data.cart.items || []).map(i => i.id);
        }"""
    )


def _click_empty_cart(page) -> str:
    empty = page.locator(f'[aria-label="{EMPTY_ARIA}"]')
    empty.first.wait_for(state="visible", timeout=15000)
    empty.first.click()
    confirm = page.locator(f'[aria-label="{CONFIRM_ARIA}"]')
    confirm.first.wait_for(state="visible", timeout=10000)
    with page.expect_response(
        lambda r: "cart/delete" in r.url and r.request.method == "DELETE",
        timeout=15000,
    ):
        confirm.first.click()
    return f"clicked:{EMPTY_ARIA} -> {CONFIRM_ARIA}"


def _api_clear_and_add() -> None:
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    for cmd in (
        ["python3", "-m", "rami_levy.tools", "session"],
        ["python3", "-m", "rami_levy.tools", "cart-clear"],
        ["python3", "-m", "rami_levy.tools", "cart-add", "113476", "1"],
        ["python3", "-m", "rami_levy.tools", "cart-add", "2377", "1"],
    ):
        print("+", " ".join(cmd), flush=True)
        subprocess.run(cmd, cwd=ROOT, env=env, check=True)


def _page_from_cdp(p, cdp_url: str):
    """Attach to an already-running Chrome; reuse its cookies + localStorage."""
    browser = p.chromium.connect_over_cdp(cdp_url)
    if not browser.contexts:
        raise RuntimeError(f"CDP connected but no contexts at {cdp_url}")
    ctx = browser.contexts[0]
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    return browser, ctx, page


def _page_from_profile(p, user_data_dir: str, headed: bool):
    ctx = p.chromium.launch_persistent_context(
        user_data_dir,
        headless=not headed,
        viewport={"width": 1280, "height": 900},
        locale="he-IL",
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    return None, ctx, page


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--cdp",
        default=None,
        help="Attach to Chrome DevTools endpoint, e.g. http://127.0.0.1:9222",
    )
    ap.add_argument(
        "--user-data-dir",
        default="/tmp/rl-checkout-clean",
        help="Chromium persistent profile (ignored when --cdp is set)",
    )
    ap.add_argument("--headed", action="store_true", default=True)
    ap.add_argument("--headless", action="store_true")
    ap.add_argument(
        "--keep-open-ms",
        type=int,
        default=30000,
        help="How long to leave checkout visible before closing (profile mode only)",
    )
    args = ap.parse_args()
    headed = not args.headless

    with sync_playwright() as p:
        if args.cdp:
            print(f"mode=cdp endpoint={args.cdp}", flush=True)
            browser, ctx, page = _page_from_cdp(p, args.cdp)
            owns_browser = False  # do not close user's Chrome
        else:
            print(f"mode=profile dir={args.user_data_dir} headed={headed}", flush=True)
            browser, ctx, page = _page_from_profile(p, args.user_data_dir, headed)
            owns_browser = True

        page.goto(MARKET_URL, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(2500)
        before = _ls_cart_ids(page)
        print("LS cart ids before UI clear:", before, flush=True)

        how = _click_empty_cart(page)
        page.wait_for_timeout(1500)
        after_ui = _ls_cart_ids(page)
        print(f"UI clear via {how}; LS cart ids after:", after_ui, flush=True)

        print("--- API clear+add ---", flush=True)
        _api_clear_and_add()

        page.goto(CHECKOUT_URL, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(3000)
        at_checkout = _ls_cart_ids(page)
        print("LS cart ids at checkout:", at_checkout, flush=True)
        print(
            "PASS" if set(at_checkout) <= {2377, 113476, 164854} and 10 not in at_checkout
            else "CHECK: unexpected ids (watermelon/other leftovers?)",
            flush=True,
        )

        if owns_browser:
            page.wait_for_timeout(args.keep_open_ms)
            ctx.close()
        else:
            # Leave the user's Chrome running; only drop the CDP connection.
            if browser is not None:
                browser.close()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as e:
        print("FAIL:", e, file=sys.stderr)
        raise SystemExit(1)
