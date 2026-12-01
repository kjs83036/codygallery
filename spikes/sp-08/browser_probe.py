"""MS Edge headless + localhost 합성 카드 UI 확인. 외부 URL 요청은 차단한다."""

import argparse
import json
import threading
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parent
    handler = partial(QuietHandler, directory=str(root))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    checks = []

    def record(name, condition, detail=None):
        checks.append({"check": name, "status": "PASS" if condition else "FAIL", "detail": detail})
        if not condition:
            raise AssertionError(name + ": " + repr(detail))

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True,
                                                 args=["--disable-background-networking"])
            context = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="dark")

            def no_external(route):
                if route.request.url.startswith(base + "/"):
                    route.continue_()
                else:
                    route.abort()

            context.route("**/*", no_external)
            page = context.new_page()
            page_errors = []
            dialogs = []
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            page.on("dialog", lambda dialog: (dialogs.append(dialog.message), dialog.dismiss()))
            page.goto(base + "/sample_cards.html", wait_until="load")
            for width, expected in ((320, 1), (390, 1), (600, 1),
                                    (601, 3), (800, 3), (920, 3), (921, 4), (1440, 4)):
                page.set_viewport_size({"width": width, "height": 900})
                columns = page.locator("#cards").evaluate(
                    "el => getComputedStyle(el).gridTemplateColumns.split(' ').filter(Boolean).length")
                overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
                image_ratio = page.locator(".card img").first.evaluate(
                    "el => { const box=el.getBoundingClientRect(); return box.width/box.height; }")
                record(f"viewport-{width}", columns == expected and not overflow and abs(image_ratio - 16 / 9) < .02,
                       {"columns": columns, "overflow": overflow, "ratio": round(image_ratio, 4)})
                if width in (320, 390, 601, 1440):
                    page.screenshot(path=str(args.output.parent / f"cards-{width}.png"), full_page=True)

            record("cards-and-escaped-text", page.locator(".card").count() == 4
                   and page.locator("script:not([src])").count() == 0
                   and page.locator("[onerror],[onclick],[onmouseover]").count() == 0)
            record("report-buttons-within-cards", page.locator(".report-button").count() == 4
                   and page.locator(".report-button").first.evaluate(
                       "el => { const a=el.getBoundingClientRect(), b=el.closest('.card').getBoundingClientRect(); return a.top >= b.top && a.bottom <= b.bottom && a.width > 0; }"))
            first = page.locator(".card-link").first
            first.focus()
            record("keyboard-focus", first.evaluate("el => document.activeElement === el"))
            record("system-theme", page.evaluate("!document.documentElement.dataset.theme")
                   and page.evaluate("matchMedia('(prefers-color-scheme: dark)').matches"))
            page.locator("#theme-toggle").click()
            record("manual-theme", page.evaluate("document.documentElement.dataset.theme === 'light'"))
            page.set_viewport_size({"width": 390, "height": 900})
            page.screenshot(path=str(args.output.parent / "cards-light-390.png"), full_page=True)
            page.reload(wait_until="load")
            record("theme-persist-after-reload", page.evaluate("document.documentElement.dataset.theme === 'light'"))
            page.set_viewport_size({"width": 320, "height": 900})
            submit = page.locator("#submit-info")
            submit.focus()
            page.keyboard.press("Enter")
            record("registration-dialog-open", page.locator("#info-dialog").evaluate("el => el.open")
                   and "등록 요청을 전송하지 않습니다" in page.locator("#dialog-description").inner_text(),
                   {"page_errors": page_errors, "focused": page.evaluate("document.activeElement.id")})
            record("registration-dialog-focus", page.locator("#dialog-close").evaluate(
                "el => document.activeElement === el"))
            record("registration-dialog-fits-320", page.locator("#info-dialog").evaluate(
                "el => { const b=el.getBoundingClientRect(); return b.left >= 0 && b.right <= window.innerWidth && b.height <= window.innerHeight; }"))
            page.screenshot(path=str(args.output.parent / "dialog-320.png"), full_page=False)
            page.keyboard.press("Enter")
            record("registration-dialog-keyboard-close-restores-focus",
                   not page.locator("#info-dialog").evaluate("el => el.open")
                   and submit.evaluate("el => document.activeElement === el"))

            report = page.locator(".report-button").nth(1)
            report.focus()
            page.keyboard.press("Enter")
            record("report-dialog-open-escaped-title", page.locator("#info-dialog").evaluate("el => el.open")
                   and '<script>alert("XSS")</script>' in page.locator("#dialog-description").inner_text()
                   and page.locator("#dialog-description script").count() == 0)
            page.keyboard.press("Escape")
            record("report-dialog-escape-restores-focus", not page.locator("#info-dialog").evaluate(
                "el => el.open") and report.evaluate("el => document.activeElement === el"))
            record("dialog-aria-labels", page.locator("#info-dialog").get_attribute("aria-labelledby")
                   == "dialog-title" and page.locator("#info-dialog").get_attribute("aria-describedby")
                   == "dialog-description")
            record("no-script-error-or-xss-dialog", not page_errors and not dialogs,
                   {"page_errors": page_errors, "dialogs": dialogs})
            original = page.url
            with context.expect_page() as pop:
                page.locator(".card-link").first.focus()
                page.keyboard.press("Enter")
            pop.value.wait_for_load_state("domcontentloaded", timeout=5000)
            record("new-tab-without-replacing-original", page.url == original
                   and context.pages[-1] != page)
            record("opener-isolation", pop.value.evaluate("window.opener === null"))
            pop.value.close()
            for name, phrase in (("empty", "등록된 작품"), ("pending", "반영을 기다리고"),
                                 ("error", "표시할 수 없습니다")):
                page.goto(base + "/sample_" + name + ".html", wait_until="load")
                record("state-" + name, phrase in page.locator('[role="status"]').inner_text()
                       and page.locator(".card").count() == 0)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()

    result = {"run_at_utc": datetime.now(timezone.utc).isoformat(),
              "environment": "Windows Edge headless, localhost only, 외부 요청 route.abort()",
              "checks": checks, "passed": sum(c["status"] == "PASS" for c in checks)}
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"browser checks={len(checks)} passed={result['passed']} output={args.output}")


if __name__ == "__main__":
    main()
