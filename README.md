# Lord of the Mysteries Converter

Scrapes Chinese novel reading sites and builds a Traditional Chinese EPUB and PDF of 詭秘之主.

> **Disclaimer:** For personal use only. This tool does not distribute any copyrighted content. The novel 詭秘之主 is the property of 爱潜水的乌贼.
> Also probably like 70% vibe coded icl :D

## How to run

```bash
pip install -r requirements.txt
python main.py
```

By default both EPUB and PDF are built from the `ixdzs8` source. Output goes to `out/`.

```bash
python main.py --source ixdzs8                   # default source (one combined file)
python main.py --source czbooks                  # alternative source (one combined file)
python main.py --source czbooks --split-volumes  # one file per volume (8 books)

python main.py --epub                # EPUB only
python main.py --pdf                 # PDF only
python main.py --no-cache            # re-scrape everything for the selected source
python main.py --list-only           # print chapter list without scraping content
python main.py --debug               # save raw HTML of first 3 pages for debugging
```

## Sources

| Source | URL | Notes |
|--------|-----|-------|
| `ixdzs8` | book ID 191976 | uses Playwright; some chapters missing (see below) |
| `czbooks` | book ID u3h23 | uses Playwright; missing vol5 ch1; supports `--split-volumes` for 8 separate books |

## Cache

Scraped chapters are cached in `cache/<source>/` so the script can be resumed after interruption without re-fetching pages. Delete the relevant subdirectory or use `--no-cache` to force a fresh scrape for the selected source.

## Skipped chapters in precompiled files (ixdzs8)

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
