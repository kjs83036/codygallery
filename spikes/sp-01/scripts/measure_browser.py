import argparse
import csv
from datetime import datetime, timezone
from pathlib import Path
from playwright.sync_api import sync_playwright

MOBILE_NETWORK = {"offline": False, "latency": 150,
                  "downloadThroughput": 200000, "uploadThroughput": 93750}

def configure_network(context, page, mobile):
    session = context.new_cdp_session(page)
    session.send("Network.enable")
    if mobile:
        session.send("Network.emulateNetworkConditions", MOBILE_NETWORK)
    return session

def sample_page(page, url):
    row = {"outcome": "error"}
    page.add_init_script("""window.spike={};new PerformanceObserver(l=>{for(const e of l.getEntries())window.spike.lcp=e.startTime}).observe({type:'largest-contentful-paint',buffered:true});""")
    try:
        response = page.goto(url, wait_until="domcontentloaded", timeout=65000)
        row["http_status"] = response.status if response else None
        card = page.locator("[data-card]").first
        card.wait_for(state="visible", timeout=10000)
        page.wait_for_function("""() => {
            const i = document.querySelector('[data-card] img');
            return i && i.complete && i.naturalWidth > 0;
        }""", timeout=10000)
        page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        row["first_card_ms"] = page.evaluate("performance.now()")
        link = card.locator("a")
        link.click(trial=True, timeout=10000)
        row["link_ms"] = page.evaluate("performance.now()")
        page.wait_for_load_state("load", timeout=10000)
        page.wait_for_function("window.spike.lcp !== undefined", timeout=10000)
        # 로드 후 고정된 관찰 구간을 적용한다.
        page.wait_for_timeout(500)
        row["lcp_ms"] = page.evaluate("window.spike.lcp")
        row.update(page.evaluate("""() => {
            const n=performance.getEntriesByType('navigation')[0];
            const r=performance.getEntriesByType('resource');
            return {ttfb_ms:n.responseStart,transfer_bytes:n.transferSize+r.reduce((s,e)=>s+e.transferSize,0)};
        }"""))
        valid = (row["http_status"] == 200 and
                 page.locator("[data-card]").count() == 25 and
                 link.get_attribute("href") == "/destination.html")
        row["outcome"] = "ok" if valid else "invalid_response"
    except Exception as exc:
        row["outcome"] = "timeout" if "Timeout" in type(exc).__name__ else "error"
    return row

def main():
    p = argparse.ArgumentParser()
    p.add_argument("url")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--label", required=True)
    p.add_argument("--count", type=int, default=30)
    p.add_argument("--mobile", action="store_true")
    p.add_argument("--warm", action="store_true")
    a = p.parse_args()
    if a.count < 1:
        p.error("count must be positive")
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw, a.output.open("x", newline="", encoding="utf-8") as f:
        browser = pw.chromium.launch()
        fields = ["started_at_utc","condition","sample","http_status","lcp_ms","first_card_ms","link_ms","ttfb_ms","transfer_bytes","outcome"]
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        context = None
        for i in range(a.count):
            if context is None:
                context = browser.new_context(viewport={"width":390,"height":844} if a.mobile else {"width":1280,"height":720})
                if a.warm:
                    preheat = context.new_page()
                    try:
                        configure_network(context, preheat, a.mobile)
                        prime = sample_page(preheat, a.url)
                    except Exception:
                        prime = {"outcome": "setup_error"}
                    finally:
                        preheat.close()
                    w.writerow(dict(started_at_utc=datetime.now(timezone.utc).isoformat(),condition=a.label,sample=0,**prime))
                    f.flush()
                    if prime["outcome"] != "ok":
                        for n in range(1, a.count+1):
                            w.writerow(dict(started_at_utc=datetime.now(timezone.utc).isoformat(),condition=a.label,sample=n,outcome="preheat_failed"))
                        break
            page = context.new_page()
            row = dict(started_at_utc=datetime.now(timezone.utc).isoformat(),condition=a.label,sample=i+1,outcome="setup_error")
            try:
                configure_network(context, page, a.mobile)
                row.update(sample_page(page, a.url))
            except Exception:
                pass
            finally:
                w.writerow(row)
                f.flush()
                page.close()
                if not a.warm:
                    context.close()
                    context = None
        if context is not None:
            context.close()
        browser.close()

if __name__ == "__main__":
    main()
