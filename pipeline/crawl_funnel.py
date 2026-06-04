import argparse
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path


def root():
    return Path(__file__).resolve().parents[1]


def slug(text, fallback):
    value = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "-", text.strip()).strip("-").lower()
    return (value[:80] or fallback).strip("-")


@dataclass
class Option:
    index: int
    text: str
    selector: str


def require_playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise SystemExit(
            "Playwright is required for live funnel crawling. "
            "Install with: python -m pip install playwright && python -m playwright install chromium"
        ) from exc
    return sync_playwright


def visible_text(page):
    text = page.locator("body").inner_text(timeout=5000)
    return re.sub(r"\s+", " ", text).strip()


def extract_options(page, limit):
    raw = page.evaluate(
        """
        () => {
          const skip = /privacy|terms|faq|subscription policy|money-back|settings|support@|zendesk|here|docs|over 10 million|choosing your age|pilates for beginners|select your age|1-minute quiz/i;
          const nodes = [...document.querySelectorAll('button,a,label,[role=button],div,li,span')];
          return nodes.map((el) => {
            const rect = el.getBoundingClientRect();
            const text = (el.innerText || el.getAttribute('aria-label') || el.getAttribute('title') || '').replace(/\\s+/g, ' ').trim();
            const childSameText = [...el.children].some((child) => (child.innerText || '').replace(/\\s+/g, ' ').trim() === text);
            const style = window.getComputedStyle(el);
            return {
              text,
              visible: rect.width >= 20 && rect.height >= 20 && style.visibility !== 'hidden' && style.display !== 'none',
              childSameText,
              top: rect.top,
              left: rect.left,
              cursor: style.cursor,
              role: el.getAttribute('role') || '',
              tag: el.tagName.toLowerCase()
            };
          }).filter((x) => {
            const words = x.text.split(/\\s+/).length;
            const interactive = x.tag === 'button' || x.role === 'button' || x.cursor === 'pointer';
            return x.visible && x.text && x.text.length <= 70 && words <= 8 && (interactive || !x.childSameText) && !skip.test(x.text);
          });
        }
        """
    )
    candidates = []
    for item in raw:
        text = item["text"].strip()
        if not text:
            continue
        candidates.append(Option(index=len(candidates), text=text[:120], selector=f"text={text}"))
    unique = []
    seen = set()
    for item in candidates:
        key = item.text.lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
        if len(unique) >= limit:
            break
    return unique


def save_state(page, out_dir, state_id, path_labels):
    out_dir.mkdir(parents=True, exist_ok=True)
    page.wait_for_timeout(1200)
    png = out_dir / f"{state_id}.png"
    html_path = out_dir / f"{state_id}.html"
    json_path = out_dir / f"{state_id}.json"
    page.screenshot(path=str(png), full_page=True)
    html_path.write_text(page.content(), encoding="utf-8")
    text = visible_text(page)
    state = {
        "state_id": state_id,
        "url": page.url,
        "title": page.title(),
        "path": path_labels,
        "text_excerpt": text[:1200],
        "screenshot": str(png),
        "html": str(html_path),
        "captured_at_epoch": time.time(),
    }
    json_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return state


def replay_path(page, url, actions):
    page.goto(url, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(1200)
    for action in actions:
        try:
            selector = action["selector"]
            if selector.startswith("text="):
                page.get_by_text(selector[5:], exact=True).first.click(timeout=6000, force=True)
            else:
                page.locator(selector).first.click(timeout=6000)
            try:
                page.wait_for_load_state("domcontentloaded", timeout=12000)
            except Exception:
                pass
        except Exception:
            return False
        page.wait_for_timeout(2500)
    return True


def crawl(args):
    sync_playwright = require_playwright()
    out_dir = root() / args.output
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*"):
        if old.is_file() and old.suffix.lower() in {".png", ".html", ".json"}:
            old.unlink()
    states = []
    edges = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed)
        context = browser.new_context(viewport={"width": args.width, "height": args.height}, locale=args.locale)
        context.route(re.compile(r".*(stripe|paypal|checkout|payment).*$"), lambda route: route.abort())
        page = context.new_page()

        queue = [{"actions": [], "labels": [], "depth": 0}]
        visited = set()
        while queue and len(states) < args.max_states:
            node = queue.pop(0)
            if not replay_path(page, args.url, node["actions"]):
                continue
            state_key = slug("|".join(node["labels"]) + "|" + page.url + "|" + visible_text(page)[:160], f"state-{len(states):03d}")
            if state_key in visited:
                continue
            visited.add(state_key)

            state_id = f"{len(states):03d}-{state_key}"
            state = save_state(page, out_dir, state_id, node["labels"])
            options = extract_options(page, args.max_options)
            state["options"] = [{"index": item.index, "text": item.text, "selector": item.selector} for item in options]
            states.append(state)

            if node["depth"] >= args.max_depth:
                continue
            for option in options:
                next_actions = node["actions"] + [{"selector": option.selector, "text": option.text}]
                next_labels = node["labels"] + [option.text]
                edges.append({"from": state_id, "option": option.text, "depth": node["depth"] + 1})
                queue.append({"actions": next_actions, "labels": next_labels, "depth": node["depth"] + 1})

        browser.close()

    manifest = {
        "target_url": args.url,
        "viewport": {"width": args.width, "height": args.height},
        "locale": args.locale,
        "max_depth": args.max_depth,
        "max_options": args.max_options,
        "state_count": len(states),
        "states": states,
        "edges": edges,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"manifest": str(out_dir / "manifest.json"), "state_count": len(states)}, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description="Click through the BetterMe funnel and save screenshots after each step.")
    parser.add_argument("--url", default="https://betterme-pilates.com/first-page-brand-palette?flow=2117")
    parser.add_argument("--output", default="pipeline/outputs/funnel_snapshots")
    parser.add_argument("--max-depth", type=int, default=4)
    parser.add_argument("--max-options", type=int, default=4)
    parser.add_argument("--max-states", type=int, default=40)
    parser.add_argument("--width", type=int, default=390)
    parser.add_argument("--height", type=int, default=844)
    parser.add_argument("--locale", default="en-US")
    parser.add_argument("--headed", action="store_true")
    args = parser.parse_args()
    crawl(args)


if __name__ == "__main__":
    main()
