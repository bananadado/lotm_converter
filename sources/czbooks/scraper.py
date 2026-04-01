"""
Playwright-based scraper for https://czbooks.net/n/u3h23

Chapter list is fully present in the book page HTML — parsed once from the index page.
Volumes are separated by <li class="volume"> elements in the chapter list.
All results are cached to disk so scraping can be resumed after interruption.
"""

import json
import re
import time
import random
from pathlib import Path

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

BASE_URL = "https://czbooks.net"
BOOK_URL = f"{BASE_URL}/n/u3h23"

CACHE_DIR = Path("cache/czbooks")
CHAPTERS_CACHE_DIR = CACHE_DIR / "chapters"
CHAPTER_LIST_CACHE = CACHE_DIR / "chapter_list.json"


def _ensure_cache_dirs():
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    CHAPTERS_CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _save_json(path: Path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _new_context(playwright):
    browser = playwright.chromium.launch(headless=True)
    context = browser.new_context(
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )
    )
    return browser, context


def fetch_chapter_list(debug: bool = False) -> list[dict]:
    """
    Return list of {title, url, volume, volume_index} for all chapters.
    Parses the book index page — the full chapter list is in the HTML.
    Uses disk cache if available.
    """
    _ensure_cache_dirs()

    if CHAPTER_LIST_CACHE.exists() and not debug:
        data = _load_json(CHAPTER_LIST_CACHE)
        print(f"[cache] Chapter list loaded ({len(data)} entries)")
        return data

    print("[scrape] Fetching chapter list...")
    with sync_playwright() as p:
        browser, context = _new_context(p)
        page = context.new_page()
        page.goto(BOOK_URL, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_load_state("networkidle", timeout=30000)
        html = page.content()
        browser.close()

    if debug:
        (CACHE_DIR / "book_page.html").write_text(html, encoding="utf-8")
        print("[debug] Saved book page HTML → cache/czbooks/book_page.html")

    chapters = _parse_chapter_list(html)
    if not chapters:
        raise RuntimeError("Could not find chapter list — check the page HTML with --debug")

    num_volumes = max((ch["volume_index"] for ch in chapters), default=-1) + 1
    _save_json(CHAPTER_LIST_CACHE, chapters)
    print(f"[scrape] Chapter list saved ({len(chapters)} chapters, {num_volumes} volumes).")
    return chapters


def _chapter_num(title: str) -> int | None:
    m = re.search(r"第\s*(\d+)\s*章", title)
    return int(m.group(1)) if m else None


def _parse_chapter_list(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    ul = soup.select_one("ul.nav.chapter-list, ul#chapter-list")
    if not ul:
        return []

    chapters = []
    current_volume = ""
    volume_index = -1
    last_num: int | None = None

    for li in ul.find_all("li"):
        if "volume" in li.get("class", []):
            name = li.get_text(strip=True)
            if name != current_volume:  # only advance on a genuinely new volume
                current_volume = name
                volume_index += 1
                last_num = None
        else:
            a = li.find("a", href=True)
            if not a:
                continue
            href = a["href"]
            if href.startswith("//"):
                href = "https:" + href
            elif not href.startswith("http"):
                href = BASE_URL + href

            title = a.get_text(strip=True)
            num = _chapter_num(title)

            # Number reset with no volume header = missing volume header on site
            if num is not None and last_num is not None and num < last_num - 5:
                current_volume = ""
                volume_index += 1

            if num is not None:
                last_num = num

            chapters.append({
                "title": title,
                "url": href,
                "volume": current_volume,
                "volume_index": volume_index,
            })

    return chapters


def fetch_all_chapters(
    chapter_list: list[dict],
    debug: bool = False,
    delay: float = 1.0,
) -> list[dict]:
    """
    Fetch title + content for every chapter in chapter_list.
    Skips chapters already cached. Returns list of successfully fetched dicts.
    """
    _ensure_cache_dirs()
    results = []
    total = len(chapter_list)

    with sync_playwright() as p:
        browser, context = _new_context(p)
        page = context.new_page()

        for i, ch in enumerate(chapter_list):
            chapter_id = ch["url"].rstrip("/").rsplit("/", 1)[-1]
            cache_path = CHAPTERS_CACHE_DIR / f"{chapter_id}.json"

            force_fetch = debug and i < 3

            if cache_path.exists() and not force_fetch:
                cached = _load_json(cache_path)
                # Volume assignment always comes from the current chapter list,
                # not from the cached file (which may have stale values)
                cached["volume"] = ch.get("volume", "")
                cached["volume_index"] = ch.get("volume_index", 0)
                results.append(cached)
                if (i + 1) % 50 == 0:
                    print(f"[cache] {i + 1}/{total} chapters")
                continue

            print(f"[scrape] {i + 1}/{total} — {ch['title']}")
            result = None

            for attempt in range(3):
                try:
                    page.goto(ch["url"], wait_until="domcontentloaded", timeout=30000)
                    page.wait_for_load_state("networkidle", timeout=30000)

                    if debug and i < 3:
                        debug_path = CACHE_DIR / f"chapter_{chapter_id}_debug.html"
                        debug_path.write_text(page.content(), encoding="utf-8")
                        print(f"  [debug] Saved HTML → {debug_path}")

                    result = _parse_chapter(page.content(), ch)
                    if result:
                        break
                except PlaywrightTimeout:
                    print(f"  [warn] Timeout, attempt {attempt + 1}/3")
                    time.sleep(2)
                except Exception as e:
                    print(f"  [warn] {e}, attempt {attempt + 1}/3")
                    time.sleep(2)

            if result:
                _save_json(cache_path, result)
                results.append(result)
            else:
                print(f"  [error] Skipping {ch['url']}")

            time.sleep(delay + random.uniform(0, 0.5))

        browser.close()

    return results


def _parse_chapter(html: str, ch_meta: dict) -> dict | None:
    soup = BeautifulSoup(html, "html.parser")

    # Title — strip leading "《novel name》" prefix if present
    title_el = soup.select_one("div.name")
    if title_el:
        title = title_el.get_text(strip=True)
        if "》" in title:
            title = title.split("》", 1)[-1].strip()
    else:
        title = ch_meta.get("title", "")

    # Content
    content_el = soup.select_one("div.content")
    if not content_el:
        return None

    raw = content_el.get_text(separator="\n")
    paragraphs = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    if not paragraphs:
        return None

    return {
        "title": title,
        "content": "\n".join(paragraphs),
        "volume": ch_meta.get("volume", ""),
        "volume_index": ch_meta.get("volume_index", 0),
        "url": ch_meta.get("url", ""),
    }
