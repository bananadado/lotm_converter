"""
Simplified Chinese → Traditional Chinese (Taiwan) conversion.
Uses opencc-python-reimplemented (pure Python, no system deps).

Install: pip install opencc-python-reimplemented
"""

import opencc

_converter = None


def _get_converter() -> opencc.OpenCC:
    global _converter
    if _converter is None:
        # s2twp: Simplified → Traditional (Taiwan), including phrase-level conversion
        _converter = opencc.OpenCC("s2twp")
    return _converter


def to_traditional(text: str) -> str:
    """Convert a Simplified Chinese string to Traditional Chinese (Taiwan)."""
    return _get_converter().convert(text)


def convert_chapter(chapter: dict) -> dict:
    """Return a new dict with title and content converted to Traditional Chinese."""
    cc = _get_converter()
    return {
        **chapter,
        "title": cc.convert(chapter.get("title", "")),
        "content": cc.convert(chapter.get("content", "")),
    }
