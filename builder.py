"""
EPUB and PDF builder for the converted novel chapters.
"""

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# EPUB
# ---------------------------------------------------------------------------

def build_epub(chapters: list[dict], output_path: str, title: str = "Lord of the Mysteries"):
    from ebooklib import epub

    book = epub.EpubBook()
    book.set_identifier("lotm-001")
    book.set_title(title)
    book.set_language("zh-TW")
    book.add_author("愛潛水的烏賊")

    css = epub.EpubItem(
        uid="style",
        file_name="style/main.css",
        media_type="text/css",
        content=_epub_css(),
    )
    book.add_item(css)

    spine = ["nav"]
    toc = []
    epub_chapters = []

    for i, ch in enumerate(chapters):
        ch_id = f"chap_{i:04d}"
        file_name = f"chapters/{ch_id}.xhtml"

        content_html = _paragraphs_to_html(ch.get("content", ""))
        body = f"""<?xml version='1.0' encoding='utf-8'?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="zh-TW">
<head>
  <title>{_escape(ch['title'])}</title>
  <link rel="stylesheet" type="text/css" href="../style/main.css"/>
</head>
<body>
  <h2 class="chapter-title">{_escape(ch['title'])}</h2>
  {content_html}
</body>
</html>"""

        epub_ch = epub.EpubHtml(
            title=ch["title"],
            file_name=file_name,
            lang="zh-TW",
            content=body,
        )
        epub_ch.add_item(css)
        book.add_item(epub_ch)
        epub_chapters.append(epub_ch)
        spine.append(epub_ch)
        toc.append(epub.Link(file_name, ch["title"], ch_id))

    book.toc = toc
    book.spine = spine
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())

    epub.write_epub(output_path, book)
    print(f"[epub] Written to {output_path}")


def _epub_css() -> str:
    return """
body {
    font-family: "Microsoft JhengHei", "PingFang TC", "Noto Sans CJK TC",
                 serif;
    font-size: 1em;
    line-height: 1.8;
    margin: 1em 2em;
}
h2.chapter-title {
    font-size: 1.3em;
    margin: 1.5em 0 0.8em;
    border-bottom: 1px solid #ccc;
    padding-bottom: 0.3em;
}
p {
    margin: 0.4em 0;
    text-indent: 2em;
}
"""


def _paragraphs_to_html(content: str) -> str:
    lines = content.splitlines()
    parts = []
    for line in lines:
        line = line.strip()
        if line:
            parts.append(f"  <p>{_escape(line)}</p>")
    return "\n".join(parts)


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
    )


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------

# Common locations for Traditional Chinese fonts on Windows
_FONT_CANDIDATES = [
    "C:/Windows/Fonts/msjh.ttc",     # Microsoft JhengHei (Traditional Chinese)
    "C:/Windows/Fonts/msjhbd.ttc",
    "C:/Windows/Fonts/mingliu.ttc",  # MingLiU
    "C:/Windows/Fonts/kaiu.ttf",     # DFKai-SB
    "C:/Windows/Fonts/simsun.ttc",   # SimSun (Simplified but readable)
]


def _find_cjk_font() -> str | None:
    for path in _FONT_CANDIDATES:
        if os.path.exists(path):
            return path
    return None


def build_pdf(chapters: list[dict], output_path: str, title: str = "Lord of the Mysteries"):
    from fpdf import FPDF

    font_path = _find_cjk_font()
    if not font_path:
        raise RuntimeError(
            "No CJK font found. Please install a Traditional Chinese font and "
            "add its path to _FONT_CANDIDATES in builder.py.\n"
            "Expected one of:\n" + "\n".join(_FONT_CANDIDATES)
        )

    print(f"[pdf] Using font: {font_path}")

    class NovelPDF(FPDF):
        pass

    pdf = NovelPDF()
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.set_margins(20, 20, 20)

    # Add the CJK font (index 0 for .ttc files)
    font_name = "CJK"
    pdf.add_font(font_name, style="", fname=font_path)
    pdf.add_font(font_name, style="B", fname=font_path)

    # Title page
    pdf.add_page()
    pdf.set_font(font_name, size=24)
    pdf.set_y(pdf.h / 3)
    pdf.multi_cell(0, 15, title, align="C")
    pdf.set_font(font_name, size=14)
    pdf.ln(10)
    pdf.multi_cell(0, 10, "愛潛水的烏賊", align="C")

    for i, ch in enumerate(chapters):
        pdf.add_page()

        # Chapter title
        pdf.set_font(font_name, size=14)
        pdf.multi_cell(0, 10, ch["title"], align="L")
        pdf.ln(4)

        # Chapter body
        pdf.set_font(font_name, size=11)
        for line in ch.get("content", "").splitlines():
            line = line.strip()
            if line:
                pdf.multi_cell(0, 7, line, align="L")
                pdf.ln(1)

        if (i + 1) % 100 == 0:
            print(f"[pdf] Rendered {i + 1}/{len(chapters)} chapters...")

    pdf.output(output_path)
    print(f"[pdf] Written to {output_path}")
