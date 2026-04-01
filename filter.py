"""
Chapter filtering and ordering logic.

Rules:
  - URL num >= 1406: keep all chapters
  - URL num < 1406: keep only chapters whose title matches ^第\\d+章
  - Sort by the chapter number extracted from 第N章 in the title
  - Chapters from 1406+ without a 第N章 title go at the end, ordered by url_num
"""

import re

CHAPTER_NUM_RE = re.compile(r"^第(\d+)章")
THRESHOLD_URL_NUM = 1406


def _chapter_sort_key(ch: dict) -> tuple:
    m = CHAPTER_NUM_RE.match(ch.get("title", ""))
    if m:
        return (0, int(m.group(1)))
    # No 第N章 in title — push to end, sort by url_num
    return (1, ch["url_num"])


def filter_and_order(chapters: list[dict]) -> list[dict]:
    """
    Filter out non-story chapters and return them in story order.

    Accepts list of dicts with at least {url_num, title}.
    Returns filtered, sorted list.
    """
    kept = []
    skipped = []

    for ch in chapters:
        url_num = ch["url_num"]
        title = ch.get("title", "")

        if url_num >= THRESHOLD_URL_NUM:
            kept.append(ch)
        else:
            if CHAPTER_NUM_RE.match(title):
                kept.append(ch)
            else:
                skipped.append(ch)

    kept.sort(key=_chapter_sort_key)

    if skipped:
        print(f"[filter] Skipped {len(skipped)} non-story entries:")
        for ch in skipped[:20]:
            print(f"  p{ch['url_num']}: {ch.get('title', '(no title)')}")
        if len(skipped) > 20:
            print(f"  ... and {len(skipped) - 20} more")

    print(f"[filter] Kept {len(kept)} chapters out of {len(chapters)} total")
    return kept
