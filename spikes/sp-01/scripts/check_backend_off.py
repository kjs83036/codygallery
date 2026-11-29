import csv
from pathlib import Path
from playwright.sync_api import sync_playwright
import httpx

def main():
    out = Path("evidence/local-001/backend-off.csv")
    with httpx.Client(timeout=2) as client:
        try:
            client.get("http://127.0.0.1:8770/healthz/")
        except httpx.TransportError:
            pass
        else:
            raise RuntimeError("Backend is not OFF")
    with sync_playwright() as pw, out.open("x", newline="", encoding="utf-8") as f:
        browser = pw.chromium.launch()
        writer = csv.DictWriter(f, fieldnames=["page","sample","cards","destination","outcome"])
        writer.writeheader()
        for path in ("/", "/gallery/"):
            for sample in range(1, 6):
                context = browser.new_context()
                page = context.new_page()
                row = dict(page=path, sample=sample, outcome="error")
                try:
                    response = page.goto("http://127.0.0.1:8769"+path)
                    row["cards"] = page.locator("[data-card]").count()
                    with page.expect_popup() as popup:
                        page.locator("[data-card] a").first.click()
                    dest = popup.value
                    dest.locator("#destination").wait_for()
                    row["destination"] = dest.url
                    row["outcome"] = "ok" if response.status == 200 and row["cards"] == 25 and dest.url == "http://127.0.0.1:8769/destination.html" else "invalid"
                except Exception:
                    row["outcome"] = "error"
                finally:
                    writer.writerow(row)
                    f.flush()
                    context.close()
        browser.close()

if __name__ == "__main__":
    main()
