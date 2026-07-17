"""Scrapy settings for google_factory_spider.

Compatible with local Scrapy runs and Zyte Scrapy Cloud deploys.
Zyte API is enabled via scrapy-zyte-api when ZYTE_API_KEY is available.
"""

from __future__ import annotations

import os

BOT_NAME = "google_factory_spider"

SPIDER_MODULES = ["google_factory_spider.spiders"]
NEWSPIDER_MODULE = "google_factory_spider.spiders"

# --- Politeness / safety ----------------------------------------------------
# Google pages: be gentle. Binary bodies are blocked separately by the spider.
ROBOTSTXT_OBEY = True
COOKIES_ENABLED = False
TELNETCONSOLE_ENABLED = False

CONCURRENT_REQUESTS = 8
CONCURRENT_REQUESTS_PER_DOMAIN = 4
DOWNLOAD_DELAY = 0.5
RANDOMIZE_DOWNLOAD_DELAY = True

# Hard caps so a mistaken request cannot pull multi-GB factory images.
# Factory ZIPs are multi-GB; 2 MiB is enough for HTML catalog pages.
DOWNLOAD_MAXSIZE = 2 * 1024 * 1024
DOWNLOAD_WARNSIZE = 1 * 1024 * 1024
DOWNLOAD_TIMEOUT = 60

# Default crawl depth for link-following mode (spider arg can override via
# custom settings at run time if needed).
DEPTH_LIMIT = 5
DEPTH_PRIORITY = 1
SCHEDULER_DISK_QUEUE = "scrapy.squeues.PickleFifoDiskQueue"
SCHEDULER_MEMORY_QUEUE = "scrapy.squeues.FifoMemoryQueue"

# --- Identification ---------------------------------------------------------
USER_AGENT = (
    "google-factory-image-spider/1.0 "
    "(+https://github.com/; research crawl; metadata only; no binary downloads)"
)

DEFAULT_REQUEST_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en",
}

# --- Pipelines --------------------------------------------------------------
ITEM_PIPELINES = {
    "google_factory_spider.pipelines.DedupeFactoryLinkPipeline": 100,
}

# --- Logging ----------------------------------------------------------------
LOG_LEVEL = "INFO"

# --- Feeds (local convenience; Scrapy Cloud stores items automatically) ----
# Example local run:
#   scrapy crawl google_factory_images -O output/factory_links.jsonl
FEEDS = {}

# --- Zyte API (scrapy-zyte-api) ---------------------------------------------
# Scrapy Cloud injects ZYTE_API_KEY when the account has a Zyte API subscription.
# Locally, export ZYTE_API_KEY or use a .env loader of your choice.
ZYTE_API_KEY = os.environ.get("ZYTE_API_KEY", "")

# Enable Zyte API transparent mode when a key is present. Without a key the
# project still runs with normal Scrapy downloads (fine for many Google pages).
ADDONS = {}
if ZYTE_API_KEY:
    ADDONS["scrapy_zyte_api.Addon"] = 500
    # Prefer browser HTML only when needed; catalog pages are usually static.
    ZYTE_API_TRANSPARENT_MODE = True
    ZYTE_API_PROVIDER_PARAMS = {
        # Keep default extract mode off; we parse HTML ourselves for links.
    }

# Request fingerprints / retries
RETRY_ENABLED = True
RETRY_TIMES = 3
RETRY_HTTP_CODES = [500, 502, 503, 504, 522, 524, 408, 429]

# Autothrottle softens bursts on large Google sections.
AUTOTHROTTLE_ENABLED = True
AUTOTHROTTLE_START_DELAY = 0.5
AUTOTHROTTLE_MAX_DELAY = 10.0
AUTOTHROTTLE_TARGET_CONCURRENCY = 2.0

# Twisted reactor on Windows is fine; leave defaults.
REQUEST_FINGERPRINTER_IMPLEMENTATION = "2.7"
TWISTED_REACTOR = "twisted.internet.asyncioreactor.AsyncioSelectorReactor"
FEED_EXPORT_ENCODING = "utf-8"
