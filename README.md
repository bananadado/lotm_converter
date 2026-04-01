# Lord of the Mysteries Converter

Scrapes a Chinese novel reading site (book ID 191976) and builds a Traditional Chinese EPUB and PDF of 詭秘之主.

> **Disclaimer:** For personal use only. This tool does not distribute any copyrighted content. The novel 詭秘之主 is the property of 爱潜水的乌贼.

## How to run

```bash
pip install -r requirements.txt
python main.py
```

By default both EPUB and PDF are built. Output goes to `out/`.

```bash
python main.py --epub        # EPUB only
python main.py --pdf         # PDF only
python main.py --no-cache    # Re-scrape everything
python main.py --list-only   # Print chapter list without scraping content
```

## Cache

Scraped chapters are cached in `cache/` so the script can be resumed after interruption without re-fetching pages. Delete `cache/` or use `--no-cache` to force a fresh scrape.

## Skipped chapters in precompiled files

The following story chapters are missing from the precompiled EPUB/PDF on my end due to missing webpages in the source:

| Chapter | (page) | Title |
|---------|--------|-------|
| 132 | 132 | 交易（第二更) |
| 217 | 218 | 未变的聚会（求推荐票月票... |
| 487 | 489 | 克莱恩的猜测 |
| 738 | 742 | 正式登场（周一求推荐票求... |
| 953 | 959 | 世界真小 |
| 1158 | 1165 | 风度 |
| 1275 | 1284 | 局势的稳定 |
| 1363 | 1373 | 见证 |
