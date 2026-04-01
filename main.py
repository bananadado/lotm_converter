"""
Main entrypoint for the LOTM novel scraper and converter.

Usage:
    python main.py [--epub] [--pdf] [--no-cache] [--debug] [--list-only]

Options:
    --epub        Output an EPUB file (default: on)
    --pdf         Output a PDF file (default: on)
    --no-cache    Ignore existing cache and re-scrape everything
    --debug       Save raw HTML of first 3 chapter pages for selector debugging
    --list-only   Fetch chapter list and print it, don't scrape content
"""

import argparse
import shutil

from sources.ixdzs8.scraper import fetch_chapter_list, fetch_all_chapters, CACHE_DIR
from sources.ixdzs8.filter import filter_and_order
from converter import convert_chapter
from builder import build_epub, build_pdf

OUT_DIR = "out"
OUTPUT_EPUB = f"{OUT_DIR}/lord_of_the_mysteries.epub"
OUTPUT_PDF = f"{OUT_DIR}/lord_of_the_mysteries.pdf"
NOVEL_TITLE = "詭秘之主"


def parse_args():
    parser = argparse.ArgumentParser(description="Scrape and convert LOTM novel")
    parser.add_argument("--epub", action="store_true", default=False)
    parser.add_argument("--pdf", action="store_true", default=False)
    parser.add_argument("--no-cache", action="store_true", default=False)
    parser.add_argument("--debug", action="store_true", default=False)
    parser.add_argument("--list-only", action="store_true", default=False)
    return parser.parse_args()


def main():
    args = parse_args()
    do_epub = args.epub or (not args.epub and not args.pdf)
    do_pdf = args.pdf or (not args.epub and not args.pdf)

    if args.no_cache and CACHE_DIR.exists():
        shutil.rmtree(CACHE_DIR)
        print("[cache] Cleared.")

    # ── Step 1: Chapter list ─────────────────────────────────────────────────
    print("\n=== Step 1: Fetch chapter list ===")
    chapter_list = fetch_chapter_list(debug=args.debug)
    print(f"Total chapters: {len(chapter_list)}")

    if args.list_only:
        for ch in chapter_list:
            title = ch.get("title") or "(no title yet)"
            print(f"  p{ch['url_num']:>4} | {title}")
        return

    # ── Step 2: Scrape all chapter content ───────────────────────────────────
    # Filtering happens AFTER fetching because titles come from the chapter pages,
    # not the chapter list (which may have no titles when falling back to generated URLs).
    print("\n=== Step 2: Scrape chapter content ===")
    fetched = fetch_all_chapters(chapter_list, debug=args.debug)
    print(f"Fetched: {len(fetched)} chapters")

    if not fetched:
        print("[error] No chapters fetched. Try --debug to inspect the HTML.")
        return

    # ── Step 3: Filter and order ─────────────────────────────────────────────
    print("\n=== Step 3: Filter and order ===")
    ordered = filter_and_order(fetched)

    # ── Step 4: Convert to Traditional Chinese ───────────────────────────────
    print("\n=== Step 4: Convert to Traditional Chinese ===")
    converted = []
    for i, ch in enumerate(ordered):
        converted.append(convert_chapter(ch))
        if (i + 1) % 200 == 0:
            print(f"  {i + 1}/{len(ordered)} converted...")
    print(f"Converted {len(converted)} chapters.")

    # Check for empty content
    empty = [ch for ch in converted if not ch.get("content", "").strip()]
    if empty:
        print(f"\n[warn] {len(empty)} chapters have empty content:")
        for ch in empty[:10]:
            print(f"  p{ch['url_num']} | {ch['title']}")
        if len(empty) > 10:
            print(f"  ... and {len(empty) - 10} more")
        print("  (These will be skipped in output. Use --debug to inspect HTML.)")

    # ── Step 5: Build output ─────────────────────────────────────────────────
    import os
    os.makedirs(OUT_DIR, exist_ok=True)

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
