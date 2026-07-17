# google-factory-image-spider

Scrapy spider (Zyte Scrapy Cloud ready) that **crawls Google domains and related hosts** to **discover** Android factory / OTA / AOSP image ZIP links — **without downloading any of the files**.

Target example:

```text
https://dl.google.com/dl/android/aosp/komodo-cp2a.260705.006.a1-factory-8b3396ac.zip
```

## What it does

| Action | Behavior |
|--------|----------|
| Crawl HTML catalog pages on `*.google.com`, `*.android.com`, etc. | Yes |
| Extract matching factory / OTA / AOSP `.zip` URLs | Yes |
| Follow in-domain HTML links (bounded by depth) | Yes (optional) |
| Download ZIP / binary bodies | **Never** |
| Optional HEAD probe for `Content-Length` | Opt-in only |

Safety layers:

1. Spider never schedules `GET` requests for target archives.
2. `BlockBinaryDownloadMiddleware` rejects accidental binary body downloads.
3. `DOWNLOAD_MAXSIZE` is capped at 2 MiB so multi-GB factory images cannot be stored even if something goes wrong.

## Project layout

```text
google-factory-image-spider/
├── scrapy.cfg
├── scrapinghub.yml          # Zyte Scrapy Cloud deploy
├── requirements.txt
├── google_factory_spider/
│   ├── settings.py
│   ├── items.py
│   ├── middlewares.py
│   ├── pipelines.py
│   ├── utils.py
│   └── spiders/
│       └── google_factory_images.py
└── tests/
    └── test_url_match.py
```

## Local setup

Requires Python 3.9+.

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

Optional Zyte API for local anti-bot / browser rendering:

```bash
# Windows PowerShell
$env:ZYTE_API_KEY = "your_key"

# bash
export ZYTE_API_KEY=your_key
```

Copy `.env.example` if you use a dotenv workflow (not required).

### Run the spider

Default seeds are official Google factory / OTA catalog pages:

```bash
scrapy crawl google_factory_images -O output/factory_links.jsonl
```

Seed pages only (no link following):

```bash
scrapy crawl google_factory_images -a follow_links=0 -O output/factory_links.jsonl
```

Custom seeds:

```bash
scrapy crawl google_factory_images ^
  -a start_urls=https://developers.google.com/android/images,https://developers.google.com/android/ota ^
  -a max_depth=3 ^
  -O output/factory_links.jsonl
```

Optional HEAD probes (metadata only — still no body download):

```bash
scrapy crawl google_factory_images -a probe_headers=1 -O output/factory_links.jsonl
```

Skip OTA packages:

```bash
scrapy crawl google_factory_images -a include_ota=0 -O output/factory_links.jsonl
```

### Item fields

Each item looks like:

```json
{
  "url": "https://dl.google.com/dl/android/aosp/komodo-cp2a.260705.006.a1-factory-8b3396ac.zip",
  "source_url": "https://developers.google.com/android/images",
  "link_text": "Link",
  "filename": "komodo-cp2a.260705.006.a1-factory-8b3396ac.zip",
  "kind": "aosp",
  "device_codename": "komodo",
  "build_id": "cp2a.260705.006.a1",
  "file_hash": "8b3396ac",
  "host": "dl.google.com",
  "content_length": null,
  "content_type": null,
  "discovered_at": "2026-07-17T12:00:00+00:00"
}
```

### Tests

```bash
python -m unittest discover -s tests -v
```

## Deploy to Zyte Scrapy Cloud from GitHub

### Option A — Connect the GitHub repo in Zyte UI

1. Push this repository to GitHub.
2. Open [app.zyte.com](https://app.zyte.com/) → your Scrapy Cloud project.
3. Connect the GitHub repository / branch (Zyte “deploy from GitHub” flow).
4. Ensure the project has a **Zyte API** subscription if you want `scrapy-zyte-api` transparent mode (settings enable it automatically when `ZYTE_API_KEY` is present; Cloud injects the key).
5. Deploy, then run spider `google_factory_images`.

### Option B — Deploy with `shub`

1. Create a Scrapy Cloud project and copy its numeric ID from the URL.
2. Edit `scrapinghub.yml`:

   ```yaml
   projects:
     default: YOUR_PROJECT_ID
   stacks:
     default: scrapy:2.11-20241022
   requirements:
     file: requirements.txt
   ```

3. Login and deploy:

   ```bash
   pip install shub
   shub login
   shub deploy
   ```

4. Schedule or run:

   ```bash
   shub schedule google_factory_images
   # or
   shub schedule google_factory_images -a follow_links=0
   ```

### Stack note

If deploy fails because of an outdated stack name, pick a current stack from Zyte’s Scrapy Cloud stack list and update `scrapinghub.yml`.

## Spider arguments

| Argument | Default | Description |
|----------|---------|-------------|
| `start_urls` | Official factory/OTA catalog pages | Comma-separated seed URLs |
| `allowed_domains` | `google.com,googleapis.com,android.com,gvt1.com,gstatic.com` | Domain suffixes allowed for crawling |
| `max_depth` | settings `DEPTH_LIMIT` (5) | Crawl depth limit |
| `follow_links` | `true` | Follow in-domain HTML links |
| `probe_headers` | `false` | HEAD-only size/type probe for archives |
| `include_ota` | `true` | Include OTA-classified ZIPs |

## Matching rules (summary)

A URL is recorded when **all** of the following hold:

* Host is under Google / Android related suffixes (`*.google.com`, `*.googleapis.com`, `*.gvt1.com`, `*.android.com`).
* Path ends with `.zip`.
* Path/filename matches factory / OTA / AOSP patterns (e.g. `*-factory-*.zip`, `/dl/android/aosp/…`, `/images/factory/…`).

See `google_factory_spider/utils.py` for the exact heuristics.

## Legal / ethics

* This project only collects **public hyperlink metadata**.
* Respect Google’s Terms of Service and `robots.txt` (enabled by default via `ROBOTSTXT_OBEY = True`).
* Factory images remain Google’s property; do not redistribute archives in violation of their license terms.
* Prefer official catalog pages and modest crawl rates.

## License

BSD 3-Clause (same family as Scrapy / Zyte open-source templates). See [LICENSE](LICENSE).
