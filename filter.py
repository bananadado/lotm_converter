"""
Chapter filtering using sequential detection.

Before URL 1406:
  - Extract chapter number from title using flexible patterns
  - Only keep chapters that form a sequential chain (1, 2, 3, ...)
  - Skip author notes, summaries, etc. that break the sequence

From URL 1406+:
  - Keep all chapters (no chapter numbers in titles anyway)
  - Append at the end in URL order
"""

import re

THRESHOLD_URL_NUM = 1406

# Flexible patterns to extract chapter numbers (handles typos)
CHAPTER_PATTERNS = [
    r"第\s*(\d+)\s*章",    # 第10章, 第 10 章
    r"第\s*(\d+)\s*张",    # 第10张 (typo: 张 instead of 章)
    r"弟\s*(\d+)\s*章",    # 弟10章 (typo: 弟 instead of 第)
    r"^(\d+)\s*[\.、．]\s*第",  # 10. 第xxx
    r"^(\d+)\s*[\.、．]",       # 10. xxx (number prefix)
]


def _extract_chapter_num(title: str) -> int | None:
    """Try to extract a chapter number from the title."""
    for pattern in CHAPTER_PATTERNS:
        m = re.search(pattern, title)
        if m:
            return int(m.group(1))
    return None


def filter_and_order(chapters: list[dict]) -> list[dict]:
    """
    Filter out non-story entries and return chapters in story order.
    Uses sequential detection for chapters before URL 1406.
    """
    # Split into before/after threshold
    before = [ch for ch in chapters if ch["url_num"] < THRESHOLD_URL_NUM]
    after = [ch for ch in chapters if ch["url_num"] >= THRESHOLD_URL_NUM]

    # Sort by url_num for sequential processing
    before.sort(key=lambda c: c["url_num"])
    after.sort(key=lambda c: c["url_num"])

    # Sequential detection for "before" chapters
    kept_before = []
    skipped = []
    expected = 1  # Next expected chapter number

    for ch in before:
        title = ch.get("title", "")
        num = _extract_chapter_num(title)

        if num is None:
            # No chapter number → author note
            skipped.append(ch)
            continue

        # Allow some tolerance: expected, expected+1, or expected+2
        # (in case a chapter was accidentally skipped in source)
        if expected <= num <= expected + 2:
            kept_before.append(ch)
            expected = num + 1
        elif num == expected - 1:
            # Possible duplicate or re-upload, skip
            skipped.append(ch)
        elif num > expected + 2:
            # Big gap — could be author note disguised as chapter, or source error
            # Be conservative: skip it (likely not a real sequential chapter)
            skipped.append(ch)
        else:
            # num < expected - 1: old chapter re-uploaded? skip
            skipped.append(ch)

    # Sort kept_before by extracted chapter number for correct ordering
    kept_before.sort(key=lambda c: _extract_chapter_num(c.get("title", "")) or 0)

    # Combine: story chapters first, then 1406+ chapters
    kept = kept_before + after

    # Stats
    print(f"[filter] Before p{THRESHOLD_URL_NUM}: kept {len(kept_before)}, skipped {len(skipped)}")
    print(f"[filter] From p{THRESHOLD_URL_NUM}+: kept {len(after)}")
    print(f"[filter] Total: {len(kept)} chapters")

    if skipped:
        print(f"\n[filter] Skipped entries (first 15):")
        for ch in skipped[:15]:
            print(f"  p{ch['url_num']:>4} | {ch.get('title', '(no title)')}")
        if len(skipped) > 15:
            print(f"  ... and {len(skipped) - 15} more")

    return kept
