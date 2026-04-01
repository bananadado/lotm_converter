"""
Main entrypoint for the LOTM novel scraper and converter.

Usage:
    python main.py [--source ixdzs8|czbooks] [--epub] [--pdf]
                   [--split-volumes] [--no-cache] [--debug] [--list-only]

Options:
    --source        Which site to scrape: ixdzs8 (default) or czbooks
    --epub          Output an EPUB file (default: on)
    --pdf           Output a PDF file (default: on)
    --split-volumes Build one file per volume (czbooks only)
    --no-cache      Ignore existing cache and re-scrape everything
    --debug         Save raw HTML of first 3 chapter pages for selector debugging
    --list-only     Fetch chapter list and print it, don't scrape content
"""

import argparse
import importlib
import os
import shutil

from converter import convert_chapter
from builder import build_epub, build_pdf

OUT_DIR = "out"
NOVEL_TITLE = "詭秘之主"


def parse_args():
    parser = argparse.ArgumentParser(description="Scrape and convert LOTM novel")
    parser.add_argument("--source", default="ixdzs8", choices=["ixdzs8", "czbooks"])
    parser.add_argument("--epub", action="store_true", default=False)
    parser.add_argument("--pdf", action="store_true", default=False)
    parser.add_argument("--split-volumes", action="store_true", default=False)
    parser.add_argument("--no-cache", action="store_true", default=False)
    parser.add_argument("--debug", action="store_true", default=False)
    parser.add_argument("--list-only", action="store_true", default=False)
    return parser.parse_args()


def _load_source(name: str):
    scraper = importlib.import_module(f"sources.{name}.scraper")
    filter_mod = importlib.import_module(f"sources.{name}.filter")
    return scraper, filter_mod


def main():
    args = parse_args()
    do_epub = args.epub or (not args.epub and not args.pdf)
    do_pdf = args.pdf or (not args.epub and not args.pdf)

    scraper, filter_mod = _load_source(args.source)

    if args.no_cache and scraper.CACHE_DIR.exists():
        shutil.rmtree(scraper.CACHE_DIR)
        print("[cache] Cleared.")

    # ── Step 1: Chapter list ─────────────────────────────────────────────────
    print("\n=== Step 1: Fetch chapter list ===")
    chapter_list = scraper.fetch_chapter_list(debug=args.debug)
    print(f"Total chapters: {len(chapter_list)}")

    if args.list_only:
        for ch in chapter_list:
            title = ch.get("title") or "(no title yet)"
            vol = f"  [{ch['volume']}]" if ch.get("volume") else ""
            ref = ch.get("url") or f"p{ch.get('url_num', '?')}"
            print(f"  {ref}{vol} | {title}")
        return

    # ── Step 2: Scrape all chapter content ───────────────────────────────────
    print("\n=== Step 2: Scrape chapter content ===")
    fetched = scraper.fetch_all_chapters(chapter_list, debug=args.debug)
    print(f"Fetched: {len(fetched)} chapters")

    if not fetched:
        print("[error] No chapters fetched. Try --debug to inspect the HTML.")
        return

    # ── Step 3: Filter and order ─────────────────────────────────────────────
    print("\n=== Step 3: Filter and order ===")
    ordered = filter_mod.filter_and_order(fetched)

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
            ref = ch.get("url") or f"p{ch.get('url_num', '?')}"
            print(f"  {ref} | {ch['title']}")
        if len(empty) > 10:
            print(f"  ... and {len(empty) - 10} more")
        print("  (These will be skipped in output. Use --debug to inspect HTML.)")

    # ── Step 5: Build output ─────────────────────────────────────────────────
    os.makedirs(OUT_DIR, exist_ok=True)

    groups = _split_into_groups(converted, args.source, args.split_volumes)

    step = "5"
    for label, title, chapters in groups:
        epub_path = f"{OUT_DIR}/{label}.epub"
        pdf_path = f"{OUT_DIR}/{label}.pdf"

        if do_epub:
            print(f"\n=== Step {step}a: Build EPUB → {epub_path} ===")
            build_epub(chapters, epub_path, title=title)

        if do_pdf:
            print(f"\n=== Step {step}b: Build PDF → {pdf_path} ===")
            try:
                build_pdf(chapters, pdf_path, title=title)
            except RuntimeError as e:
                print(f"[pdf error] {e}")

    print("\nDone.")


def _split_into_groups(
    chapters: list[dict],
    source: str,
    split_volumes: bool,
) -> list[tuple[str, str, list[dict]]]:
    """
    Returns list of (filename_label, title, chapters) tuples.
    If split_volumes is True and chapters have volume info, one group per volume.
    Otherwise a single group with all chapters.
    """
    has_volumes = split_volumes and any(ch.get("volume") for ch in chapters)

    if not has_volumes:
        return [("lord_of_the_mysteries", NOVEL_TITLE, chapters)]

    # Group by volume_index, preserving order
    volumes: dict[int, list[dict]] = {}
    for ch in chapters:
        idx = ch.get("volume_index", 0)
        volumes.setdefault(idx, []).append(ch)

    groups = []
    for idx, vol_chapters in sorted(volumes.items()):
        volume_name = vol_chapters[0].get("volume", f"Vol{idx + 1}")
        label = f"vol{idx + 1}_{_safe_filename(volume_name)}"
        title = f"{NOVEL_TITLE} — {volume_name}"
        groups.append((label, title, vol_chapters))

    return groups


def _safe_filename(s: str) -> str:
    """Strip characters not safe in filenames."""
    keep = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_")
    # Allow CJK unicode range too
    return "".join(
        c for c in s
        if c in keep or "\u4e00" <= c <= "\u9fff"
    )


if __name__ == "__main__":
    main()
