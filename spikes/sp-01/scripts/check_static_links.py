"""두 정적 페이지에서 실제 새 탭 목적지 이동을 검증한다."""
from datetime import datetime, timezone
from playwright.sync_api import sync_playwright

def check_links(base, count=5):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            for path in ("/", "/gallery/"):
                for sample in range(1, count+1):
                    context = browser.new_context()
                    row = {"started_at_utc": datetime.now(timezone.utc).isoformat(),
                           "page": path, "sample": sample, "outcome": "error"}
                    try:
                        page = context.new_page()
                        response = page.goto(base+path, timeout=15000)
                        row["http_status"] = response.status if response else None
                        row["cards"] = page.locator("[data-card]").count()
                        with page.expect_popup(timeout=10000) as popup:
                            page.locator("[data-card] a").first.click(timeout=10000)
                        dest = popup.value
                        dest.locator("#destination").wait_for(timeout=10000)
                        row["destination"] = dest.url.removeprefix(base)
                        valid = (row["http_status"] == 200 and row["cards"] == 25
                                 and dest.url == base+"/destination.html")
                        row["outcome"] = "ok" if valid else "invalid_response"
                    except Exception as exc:
                        row["outcome"] = "timeout" if "Timeout" in type(exc).__name__ else "error"
                    finally:
                        context.close()
                    yield row
        finally:
            browser.close()
