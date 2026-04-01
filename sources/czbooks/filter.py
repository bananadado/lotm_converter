"""
Chapter filtering for czbooks.net using sequential detection.
Skips non-story entries (author notes, volume summaries, etc.) that lack
a chapter number or break the sequential chain.
Sequential detection runs per-volume since chapter numbers restart each volume.
"""

import re
from itertools import groupby

CHAPTER_PATTERNS = [
    r"第\s*(\d+)\s*章",    # 第10章, 第 10 章
    r"第\s*(\d+)\s*张",    # 第10张 (typo: 张 instead of 章)
    r"弟\s*(\d+)\s*章",    # 弟10章 (typo: 弟 instead of 第)
]


def _extract_chapter_num(title: str) -> int | None:
    for pattern in CHAPTER_PATTERNS:
        m = re.search(pattern, title)
        if m:
            return int(m.group(1))
    return None


def _filter_volume(chapters: list[dict]) -> tuple[list[dict], list[dict]]:
    """Run sequential detection on a single volume's chapters."""
    kept = []
    skipped = []
    expected = 1

    for ch in chapters:
        num = _extract_chapter_num(ch.get("title", ""))

        if num is None:
            skipped.append(ch)
            continue

        if expected <= num <= expected + 2:
            kept.append(ch)
            expected = num + 1
        elif num == expected - 1:
            skipped.append(ch)  # duplicate
        else:
            skipped.append(ch)

    kept.sort(key=lambda c: _extract_chapter_num(c.get("title", "")) or 0)
    return kept, skipped


def filter_and_order(chapters: list[dict]) -> list[dict]:
    """
    Filter out non-story entries and return chapters in story order.
    Processes each volume independently since chapter numbers restart per volume.
    """
    all_kept = []
    all_skipped = []

    for vol_index, grp in groupby(chapters, key=lambda c: c.get("volume_index", 0)):
        vol_chapters = list(grp)
        kept, skipped = _filter_volume(vol_chapters)
        vol_name = vol_chapters[0].get("volume", f"vol{vol_index}")
        print(f"[filter] {vol_name}: kept {len(kept)}, skipped {len(skipped)}")
        all_kept.extend(kept)
        all_skipped.extend(skipped)

    print(f"[filter] Total: {len(all_kept)} chapters ({len(all_skipped)} skipped)")

    if all_skipped:
        print("[filter] Skipped entries (first 15):")
        for ch in all_skipped[:15]:
            print(f"  {ch.get('url', '')} | {ch.get('title', '(no title)')}")
        if len(all_skipped) > 15:
            print(f"  ... and {len(all_skipped) - 15} more")

    return all_kept
