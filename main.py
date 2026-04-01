"""
Main entrypoint for the LOTM novel scraper and converter.

Usage:
    python main.py [--epub] [--pdf] [--no-cache] [--debug]

Options:
    --epub        Output an EPUB file (default: on)
    --pdf         Output a PDF file (default: on)
    --no-cache    Ignore existing cache and re-scrape everything
    --debug       Save raw HTML of first chapter pages for selector debugging
    --list-only   Only fetch and print the chapter list, don't scrape content
"""

import argparse
import json
import shutil
from pathlib import Path

from scraper import fetch_chapter_list, fetch_all_chapters, CACHE_DIR, CHAPTERS_CACHE_DIR
from filter import filter_and_order
from converter import convert_chapter
from builder import build_epub, build_pdf

OUTPUT_EPUB = "lord_of_the_mysteries.epub"
OUTPUT_PDF = "lord_of_the_mysteries.pdf"
NOVEL_TITLE = "詭秘之主"  # Traditional Chinese title


def parse_args():
    parser = argparse.ArgumentParser(description="Scrape and convert LOTM novel")
    parser.add_argument("--epub", action="store_true", default=False)
    parser.add_argument("--pdf", action="store_true", default=False)
    parser.add_argument("--no-cache", action="store_true", default=False)
    parser.add_argument("--debug", action="store_true", default=False)
    parser.add_argument("--list-only", action="store_true", default=False)
    return parser.parse_args()


def clear_cache():
    if CACHE_DIR.exists():
        shutil.rmtree(CACHE_DIR)
        print("[cache] Cleared.")


def load_cached_chapters(chapter_list: list[dict]) -> list[dict]:
    """Load already-fetched chapter content from cache without re-scraping."""
    results = []
    missing = []
    for ch in chapter_list:
        cache_path = CHAPTERS_CACHE_DIR / f"{ch['url_num']}.json"
        if cache_path.exists():
            results.append(json.loads(cache_path.read_text(encoding="utf-8")))
        else:
            missing.append(ch)
    return results, missing


def main():
    args = parse_args()

    # Default: produce both formats if neither is specified
    do_epub = args.epub or (not args.epub and not args.pdf)
    do_pdf = args.pdf or (not args.epub and not args.pdf)

    if args.no_cache:
        clear_cache()

    # ── Step 1: Chapter list ─────────────────────────────────────────────────
    print("\n=== Step 1: Fetch chapter list ===")
    chapter_list = fetch_chapter_list(debug=args.debug)
    print(f"Total chapters on site: {len(chapter_list)}")

    if args.list_only:
        print("\nChapter list (url_num | title):")
        for ch in chapter_list:
            print(f"  p{ch['url_num']:>4} | {ch['title']}")
        return

    # ── Step 2: Filter (determines what we need to scrape) ──────────────────
    print("\n=== Step 2: Filter chapter list ===")
    filtered_list = filter_and_order(chapter_list)
    print(f"Story chapters to fetch: {len(filtered_list)}")

    # ── Step 3: Scrape content ───────────────────────────────────────────────
    print("\n=== Step 3: Scrape chapter content ===")
    fetched = fetch_all_chapters(filtered_list, debug=args.debug)
    print(f"Successfully fetched: {len(fetched)} chapters")

    if not fetched:
        print("[error] No chapters fetched. Check --debug output or network.")
        return

    # Merge scraped content back with filter ordering
    # fetch_all_chapters returns in the same order as input
    # but we re-apply filter ordering using titles from fetched data
    fetched_by_url = {ch["url_num"]: ch for ch in fetched}
    ordered = []
    for ch in filtered_list:
        if ch["url_num"] in fetched_by_url:
            ordered.append(fetched_by_url[ch["url_num"]])

    # ── Step 4: Convert to Traditional Chinese ───────────────────────────────
    print("\n=== Step 4: Convert to Traditional Chinese ===")
    converted = []
    for i, ch in enumerate(ordered):
        converted.append(convert_chapter(ch))
        if (i + 1) % 200 == 0:
            print(f"  Converted {i + 1}/{len(ordered)}...")
    print(f"Converted {len(converted)} chapters.")

    # ── Step 5: Build output ─────────────────────────────────────────────────
    if do_epub:
        print(f"\n=== Step 5a: Build EPUB → {OUTPUT_EPUB} ===")
        build_epub(converted, OUTPUT_EPUB, title=NOVEL_TITLE)

    if do_pdf:
        print(f"\n=== Step 5b: Build PDF → {OUTPUT_PDF} ===")
        try:
            build_pdf(converted, OUTPUT_PDF, title=NOVEL_TITLE)
        except RuntimeError as e:
            print(f"[pdf error] {e}")

    print("\nDone.")


if __name__ == "__main__":
    main()
