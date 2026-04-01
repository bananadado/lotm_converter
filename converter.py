"""
Simplified Chinese → Traditional Chinese conversion.
Uses chinese-converter: https://pypi.org/project/chinese-converter/

Install: pip install chinese-converter
"""

import chinese_converter


def to_traditional(text: str) -> str:
    """Convert a Simplified Chinese string to Traditional Chinese."""
    return chinese_converter.to_traditional(text)


def convert_chapter(chapter: dict) -> dict:
    """Return a new dict with title and content converted to Traditional Chinese."""
    return {
        **chapter,
        "title": chinese_converter.to_traditional(chapter.get("title", "")),
        "content": chinese_converter.to_traditional(chapter.get("content", "")),
    }
