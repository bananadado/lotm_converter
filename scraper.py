"""
Playwright-based scraper for https://ixdzs8.com/read/191976/

Handles the site's JavaScript challenge by waiting for network idle after
navigation, then caches all results to disk so scraping can be resumed.
"""

import json
import time
import random
import os
from pathlib import Path
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

BASE_URL = "https://ixdzs8.com"
BOOK_URL = f"{BASE_URL}/read/191976/"
CACHE_DIR = Path("cache")
CHAPTERS_CACHE_DIR = CACHE_DIR / "chapters"
CHAPTER_LIST_CACHE = CACHE_DIR / "chapter_list.json"

# Selectors to try for chapter title (in order of preference)
TITLE_SELECTORS = ["h1", ".bookname", ".chapter-title", "#chapter-title", ".title h1"]

# Selectors to try for chapter body content (in order of preference)
CONTENT_SELECTORS = [
    "#content",
    ".content",
    "#chapter_content",
    ".chapter-content",
    ".read-content",
    ".article-content",
    "article",
]


def _ensure_cache_dirs():
    CACHE_DIR.mkdir(exist_ok=True)
    CHAPTERS_CACHE_DIR.mkdir(exist_ok=True)


def _save_json(path: Path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _wait_for_challenge(page, url: str):
    """Navigate to a URL and wait for any JS challenge redirect to complete."""
    page.goto(url, wait_until="domcontentloaded", timeout=30000)
    # The site redirects with ?challenge=... token; wait until that's done
    page.wait_for_load_state("networkidle", timeout=30000)
    # If we're still on a challenge/redirect page, wait a bit more
    for _ in range(3):
        if "challenge" in page.url or page.url != url and "?" in page.url:
            page.wait_for_load_state("networkidle", timeout=15000)
        else:
            break


def fetch_chapter_list(debug: bool = False) -> list[dict]:
    """
    Return list of {url_num, title, url} dicts for all chapters.
    Uses cache if available.
    """
    _ensure_cache_dirs()
    if CHAPTER_LIST_CACHE.exists():
        print(f"[cache] Loading chapter list from {CHAPTER_LIST_CACHE}")
        return _load_json(CHAPTER_LIST_CACHE)

    print("[scrape] Fetching chapter list...")
    chapters = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
        )
        page = context.new_page()

        _wait_for_challenge(page, BOOK_URL)

        if debug:
            (CACHE_DIR / "book_page.html").write_text(page.content(), encoding="utf-8")
            print(f"[debug] Saved book page HTML to {CACHE_DIR / 'book_page.html'}")

        # Try to expand the full chapter list if there's a "view all" link
        try:
            expand_link = page.locator("a:has-text('查看完整章節目錄'), a:has-text('查看完整章节目录'), a:has-text('完整目錄'), a:has-text('完整目录')")
            if expand_link.count() > 0:
                expand_link.first.click()
                page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass

        # Also try the sort toggle to ensure ascending order
        try:
            sort_btn = page.locator(".s-right, button:has-text('正序'), a:has-text('正序')")
            if sort_btn.count() > 0:
                sort_btn.first.click()
                page.wait_for_load_state("networkidle", timeout=10000)
        except Exception:
            pass

        html = page.content()
        browser.close()

    soup = BeautifulSoup(html, "html.parser")

    # Find the chapter list container
    chapter_list = soup.select_one(".u-chapter, .clist ul, #chapter-list, .chapter-list")
    if chapter_list is None:
        # Fallback: find all links matching /read/191976/p*.html
        all_links = soup.find_all("a", href=True)
        chapter_links = [a for a in all_links if "/read/191976/p" in a["href"]]
    else:
        chapter_links = chapter_list.find_all("a", href=True)

    for a in chapter_links:
        href = a["href"]
        if not href.startswith("http"):
            href = BASE_URL + href
        # Extract URL number from /read/191976/p{N}.html
        try:
            url_num = int(href.rstrip("/").rstrip(".html").rsplit("p", 1)[-1].replace(".html", ""))
        except (ValueError, IndexError):
            continue
        title = a.get_text(strip=True)
        chapters.append({"url_num": url_num, "title": title, "url": href})

    chapters.sort(key=lambda c: c["url_num"])
    _save_json(CHAPTER_LIST_CACHE, chapters)
    print(f"[scrape] Found {len(chapters)} chapters, saved to cache.")
    return chapters


def fetch_chapter(url_num: int, url: str, debug: bool = False) -> dict | None:
    """
    Fetch a single chapter's title and content. Returns cached result if available.
    Returns None on unrecoverable failure.
    """
    _ensure_cache_dirs()
    cache_path = CHAPTERS_CACHE_DIR / f"{url_num}.json"
    if cache_path.exists():
        return _load_json(cache_path)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
        )
        page = context.new_page()
        result = None

        for attempt in range(3):
            try:
                _wait_for_challenge(page, url)

                if debug and url_num <= 2:
                    debug_path = CACHE_DIR / f"chapter_{url_num}_debug.html"
                    debug_path.write_text(page.content(), encoding="utf-8")
                    print(f"[debug] Saved chapter {url_num} HTML to {debug_path}")

                html = page.content()
                result = _parse_chapter(html, url_num)
                if result:
                    break
            except PlaywrightTimeout:
                print(f"[warn] Timeout on chapter {url_num}, attempt {attempt + 1}/3")
                time.sleep(2)
            except Exception as e:
                print(f"[warn] Error on chapter {url_num}, attempt {attempt + 1}/3: {e}")
                time.sleep(2)

        browser.close()

    if result:
        _save_json(cache_path, result)
    else:
        print(f"[error] Failed to fetch chapter {url_num} ({url})")

    return result


def _parse_chapter(html: str, url_num: int) -> dict | None:
    """Extract title and content from chapter page HTML."""
    soup = BeautifulSoup(html, "html.parser")

    # Find title
    title = None
    for sel in TITLE_SELECTORS:
        el = soup.select_one(sel)
        if el and el.get_text(strip=True):
            title = el.get_text(strip=True)
            break
    if not title:
        title = f"第{url_num}章"  # fallback

    # Find content
    content_el = None
    for sel in CONTENT_SELECTORS:
        el = soup.select_one(sel)
        if el and len(el.get_text(strip=True)) > 100:
            content_el = el
            break

    if content_el is None:
        return None

    # Extract paragraphs, preserving line breaks
    paragraphs = []
    for elem in content_el.find_all(["p", "br"]):
        text = elem.get_text(strip=True)
        if text:
            paragraphs.append(text)

    # If no <p> tags, fall back to splitting on newlines
    if not paragraphs:
        raw = content_el.get_text(separator="\n")
        paragraphs = [line.strip() for line in raw.splitlines() if line.strip()]

    content = "\n".join(paragraphs)
    if not content:
        return None

    return {"url_num": url_num, "title": title, "content": content}


def fetch_all_chapters(
    chapter_list: list[dict],
    debug: bool = False,
    delay: float = 1.5,
) -> list[dict]:
    """
    Fetch content for every chapter in chapter_list.
    Skips cached chapters. Returns list of successfully fetched chapter dicts.
    """
    results = []
    total = len(chapter_list)

    # Reuse a single browser instance for efficiency
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
        )
        page = context.new_page()

        for i, ch in enumerate(chapter_list):
            url_num = ch["url_num"]
            cache_path = CHAPTERS_CACHE_DIR / f"{url_num}.json"

            if cache_path.exists():
                results.append(_load_json(cache_path))
                if (i + 1) % 50 == 0:
                    print(f"[cache] {i + 1}/{total} chapters loaded from cache")
                continue

            print(f"[scrape] {i + 1}/{total} — Chapter {url_num}: {ch['title']}")
            result = None

            for attempt in range(3):
                try:
                    _wait_for_challenge_page(page, ch["url"])

                    if debug and i < 2:
                        debug_path = CACHE_DIR / f"chapter_{url_num}_debug.html"
                        debug_path.write_text(page.content(), encoding="utf-8")

                    html = page.content()
                    result = _parse_chapter(html, url_num)
                    if result:
                        break
                except PlaywrightTimeout:
                    print(f"  [warn] Timeout, attempt {attempt + 1}/3")
                    time.sleep(2)
                except Exception as e:
                    print(f"  [warn] Error: {e}, attempt {attempt + 1}/3")
                    time.sleep(2)

            if result:
                _save_json(cache_path, result)
                results.append(result)
            else:
                print(f"  [error] Skipping chapter {url_num}")

            # Random delay to be polite
            time.sleep(delay + random.uniform(0, 0.5))

        browser.close()

    return results


def _wait_for_challenge_page(page, url: str):
    """Shared page version of _wait_for_challenge (no browser creation)."""
    page.goto(url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_load_state("networkidle", timeout=30000)
    for _ in range(3):
        if "challenge" in page.url:
            page.wait_for_load_state("networkidle", timeout=15000)
        else:
            break
