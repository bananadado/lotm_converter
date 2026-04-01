"""
Playwright-based scraper for https://ixdzs8.com/read/191976/

Chapter list strategy:
  1. Intercept the AJAX /clist/ request the page makes — this returns all chapters with titles.
  2. If that yields fewer than TOTAL_CHAPTERS entries, fall back to generating p1..TOTAL_CHAPTERS.
     Titles will then be extracted from each chapter page when content is fetched.

Handles the site's JS challenge by waiting for network idle after navigation.
All results are cached to disk so scraping can be resumed after interruption.
"""

import json
import time
import random
from pathlib import Path
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

BASE_URL = "https://ixdzs8.com"
BOOK_URL = f"{BASE_URL}/read/191976/"
TOTAL_CHAPTERS = 1417

CACHE_DIR = Path("cache/ixdzs8")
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


def _chapter_url(n: int) -> str:
    return f"{BASE_URL}/read/191976/p{n}.html"


def _generate_all_urls() -> list[dict]:
    """Fallback: generate p1..TOTAL_CHAPTERS without titles."""
    return [
        {"url_num": n, "title": "", "url": _chapter_url(n)}
        for n in range(1, TOTAL_CHAPTERS + 1)
    ]


def fetch_chapter_list(debug: bool = False) -> list[dict]:
    """
    Return list of {url_num, title, url} for all chapters.
    Tries to get titles via AJAX interception; falls back to generating all URLs.
    Uses disk cache if available.
    """
    _ensure_cache_dirs()

    # If debug requested, always fetch fresh to save debug HTML
    if CHAPTER_LIST_CACHE.exists() and not debug:
        data = _load_json(CHAPTER_LIST_CACHE)
        print(f"[cache] Chapter list loaded ({len(data)} entries)")
        return data

    print("[scrape] Fetching chapter list via network interception...")
    chapters = _scrape_chapter_list_with_interception(debug)

    if len(chapters) < TOTAL_CHAPTERS * 0.9:
        print(
            f"[warn] Only got {len(chapters)} chapters from AJAX "
            f"(expected ~{TOTAL_CHAPTERS}). Falling back to generated URLs."
        )
        chapters = _generate_all_urls()

    chapters.sort(key=lambda c: c["url_num"])
    _save_json(CHAPTER_LIST_CACHE, chapters)
    print(f"[scrape] Chapter list saved ({len(chapters)} entries).")
    return chapters


def _scrape_chapter_list_with_interception(debug: bool) -> list[dict]:
    """
    Load the book page with Playwright, intercept AJAX responses that look like
    chapter lists, and parse them. Also tries clicking a "view all" link.
    """
    chapters = []
    ajax_bodies: list[str] = []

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

        # Intercept responses that look like chapter lists
        def on_response(response):
            url = response.url
            if any(kw in url for kw in ("clist", "chapter", "catalog", "catalog")):
                try:
                    body = response.text()
                    if body and len(body) > 200:
                        ajax_bodies.append(body)
                except Exception:
                    pass

        page.on("response", on_response)

        # Navigate and wait for JS challenge to resolve
        page.goto(BOOK_URL, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_load_state("networkidle", timeout=30000)

        # Try to click a "view all chapters" link
        for text in ["查看完整章節目錄", "查看完整章节目录", "完整目錄", "完整目录", "全部章節", "全部章节"]:
            try:
                loc = page.get_by_text(text, exact=False)
                if loc.count() > 0:
                    loc.first.click()
                    page.wait_for_load_state("networkidle", timeout=15000)
                    break
            except Exception:
                pass

        if debug:
            (CACHE_DIR / "book_page.html").write_text(page.content(), encoding="utf-8")
            print(f"[debug] Saved book page HTML → cache/book_page.html")

        # Parse whatever is in the page DOM
        html = page.content()
        browser.close()

    # Try parsing AJAX responses first
    for body in ajax_bodies:
        parsed = _try_parse_ajax_chapter_list(body)
        if len(parsed) > len(chapters):
            chapters = parsed

    # Also try parsing the DOM
    dom_chapters = _parse_chapter_list_html(html)
    if len(dom_chapters) > len(chapters):
        chapters = dom_chapters

    return chapters


def _try_parse_ajax_chapter_list(body: str) -> list[dict]:
    """Try to parse a chapter list from an AJAX response (JSON or HTML)."""
    chapters = []

    # Try JSON
    try:
        data = json.loads(body)
        # Common patterns: list of objects, or nested under a key
        items = data if isinstance(data, list) else data.get("data") or data.get("list") or []
        for item in items:
            if isinstance(item, dict):
                url_num = int(item.get("id") or item.get("num") or item.get("chapter_id") or 0)
                title = item.get("title") or item.get("name") or item.get("chapter_name") or ""
                if url_num:
                    chapters.append({"url_num": url_num, "title": title, "url": _chapter_url(url_num)})
        return chapters
    except Exception:
        pass

    # Try HTML
    return _parse_chapter_list_html(body)


def _parse_chapter_list_html(html: str) -> list[dict]:
    """Extract chapter links from HTML (list page or inline DOM)."""
    soup = BeautifulSoup(html, "html.parser")

    # Try known containers first, then fall back to any matching links
    container = soup.select_one(".u-chapter, .clist ul, #chapter-list, .chapter-list, .list-chapter")
    links = container.find_all("a", href=True) if container else []

    if not links:
        links = [
            a for a in soup.find_all("a", href=True)
            if "/read/191976/p" in a.get("href", "")
        ]

    chapters = []
    for a in links:
        href = a["href"]
        if not href.startswith("http"):
            href = BASE_URL + href
        try:
            url_num = int(href.rstrip("/").replace(".html", "").rsplit("p", 1)[-1])
        except (ValueError, IndexError):
            continue
        chapters.append({"url_num": url_num, "title": a.get_text(strip=True), "url": href})

    return chapters


# ---------------------------------------------------------------------------
# Chapter content fetching
# ---------------------------------------------------------------------------

def fetch_all_chapters(
    chapter_list: list[dict],
    debug: bool = False,
    delay: float = 1.5,
) -> list[dict]:
    """
    Fetch title + content for every chapter in chapter_list.
    Skips chapters already cached. Returns list of successfully fetched dicts.
    """
    _ensure_cache_dirs()
    results = []
    total = len(chapter_list)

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

            # When debug, force-fetch first 3 chapters to save debug HTML
            force_fetch = debug and i < 3

            if cache_path.exists() and not force_fetch:
                results.append(_load_json(cache_path))
                if (i + 1) % 50 == 0:
                    print(f"[cache] {i + 1}/{total} chapters")
                continue

            print(f"[scrape] {i + 1}/{total} — p{url_num}: {ch.get('title') or '(fetching title from page)'}")
            result = None

            for attempt in range(3):
                try:
                    _navigate_and_wait(page, ch["url"])

                    if debug and i < 3:
                        debug_path = CACHE_DIR / f"chapter_{url_num}_debug.html"
                        debug_path.write_text(page.content(), encoding="utf-8")
                        print(f"  [debug] Saved HTML → {debug_path}")

                    result = _parse_chapter(page.content(), url_num)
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
                print(f"  [error] Skipping p{url_num}")

            time.sleep(delay + random.uniform(0, 0.5))

        browser.close()

    return results


def _navigate_and_wait(page, url: str):
    page.goto(url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_load_state("networkidle", timeout=30000)
    # Handle JS challenge redirect loop
    for _ in range(3):
        if "challenge" in page.url:
            page.wait_for_load_state("networkidle", timeout=15000)
        else:
            break


def _parse_chapter(html: str, url_num: int) -> dict | None:
    """Extract title and content from a chapter page."""
    soup = BeautifulSoup(html, "html.parser")

    title = None
    for sel in TITLE_SELECTORS:
        el = soup.select_one(sel)
        if el and el.get_text(strip=True):
            title = el.get_text(strip=True)
            break
    if not title:
        title = f"第{url_num}章"

    content_el = None
    for sel in CONTENT_SELECTORS:
        el = soup.select_one(sel)
        if el and len(el.get_text(strip=True)) > 100:
            content_el = el
            break

    if content_el is None:
        return None

    paragraphs = []
    for elem in content_el.find_all(["p", "br"]):
        text = elem.get_text(strip=True)
        if text:
            paragraphs.append(text)

    if not paragraphs:
        raw = content_el.get_text(separator="\n")
        paragraphs = [ln.strip() for ln in raw.splitlines() if ln.strip()]

    content = "\n".join(paragraphs)
    if not content:
        return None

    return {"url_num": url_num, "title": title, "content": content}
