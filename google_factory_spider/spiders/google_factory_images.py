"""Crawl Google properties for Android factory / OTA / AOSP image ZIP links.

Design goals
------------
* Discover URLs like:
  https://dl.google.com/dl/android/aosp/komodo-cp2a.260705.006.a1-factory-8b3396ac.zip
* Never download archive bodies (ZIP/IMG/etc.).
* Stay on Google / Android related hosts.
* Work with plain Scrapy locally and with scrapy-zyte-api on Zyte Scrapy Cloud.

Spider arguments (pass with -a name=value)
-----------------------------------------
start_urls
    Comma-separated seed URLs. Defaults to official factory/OTA catalog pages.
allowed_domains
    Comma-separated domain suffixes (default: google.com,googleapis.com,
    android.com,gvt1.com,gstatic.com).
max_depth
    Override DEPTH_LIMIT for this run (int).
probe_headers
    If "1"/"true", issue HEAD requests for discovered archives to capture
    Content-Length / Content-Type only (still no body download).
follow_links
    If "0"/"false", only parse seed pages (no crawl expansion). Default true.
include_ota
    If "0"/"false", skip OTA-classified URLs. Default true.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable, Optional
from urllib.parse import urljoin, urlparse

import scrapy
from scrapy.http import HtmlResponse, Response, TextResponse
from scrapy.linkextractors import LinkExtractor
from scrapy.spiders import Spider

from google_factory_spider.items import FactoryImageLinkItem
from google_factory_spider.utils import (
    DEFAULT_ALLOWED_DOMAIN_SUFFIXES,
    classify_kind,
    extract_urls_from_text,
    hostname,
    is_target_archive_url,
    normalize_url,
    parse_factory_filename,
    path_extension,
    should_follow_html_link,
)


# High-signal catalog pages where Google publishes factory / OTA download links.
DEFAULT_SEED_URLS: tuple[str, ...] = (
    "https://developers.google.com/android/images",
    "https://developers.google.com/android/ota",
    "https://developers.google.com/android/images-watch",
    "https://developer.android.com/about/versions/16/download",
    "https://developer.android.com/about/versions/15/download",
    "https://developer.android.com/about/versions/14/download",
)


def _truthy(value: Optional[str], default: bool = False) -> bool:
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


class GoogleFactoryImagesSpider(Spider):
    """Discover Google-hosted factory/OTA/AOSP ZIP links without downloading them."""

    name = "google_factory_images"

    # Safety middleware is always on for this spider.
    custom_settings = {
        "DOWNLOADER_MIDDLEWARES": {
            "google_factory_spider.middlewares.BlockBinaryDownloadMiddleware": 50,
        },
        # Prefer breadth-first discovery of catalog pages over deep rabbit holes.
        "DEPTH_PRIORITY": 1,
        "SCHEDULER_DISK_QUEUE": "scrapy.squeues.PickleFifoDiskQueue",
        "SCHEDULER_MEMORY_QUEUE": "scrapy.squeues.FifoMemoryQueue",
    }

    def __init__(
        self,
        start_urls: Optional[str] = None,
        allowed_domains: Optional[str] = None,
        max_depth: Optional[str] = None,
        probe_headers: Optional[str] = None,
        follow_links: Optional[str] = None,
        include_ota: Optional[str] = None,
        *args,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)

        if start_urls:
            self.start_urls = [u.strip() for u in start_urls.split(",") if u.strip()]
        else:
            self.start_urls = list(DEFAULT_SEED_URLS)

        if allowed_domains:
            self.allowed_suffixes = tuple(
                d.strip().lower().lstrip(".")
                for d in allowed_domains.split(",")
                if d.strip()
            )
        else:
            self.allowed_suffixes = DEFAULT_ALLOWED_DOMAIN_SUFFIXES

        # Scrapy's built-in OffsiteMiddleware uses allowed_domains (exact hosts
        # and subdomains). We feed the suffixes; OffsiteMiddleware treats them
        # as domain suffixes via the usual scrapy semantics.
        self.allowed_domains = list(self.allowed_suffixes)

        self.probe_headers = _truthy(probe_headers, default=False)
        self.follow_links = _truthy(follow_links, default=True)
        self.include_ota = _truthy(include_ota, default=True)

        # Applied in from_crawler — instance custom_settings are ignored by Scrapy.
        self._max_depth: Optional[int] = None
        if max_depth is not None and str(max_depth).strip() != "":
            try:
                self._max_depth = int(max_depth)
            except ValueError as exc:
                raise ValueError("max_depth must be an integer") from exc

        # Track URLs already yielded so we do not re-emit across pages.
        self._emitted_urls: set[str] = set()

        # Link extractor restricted to allowed domain suffixes.
        # deny_extensions covers common binaries; we still double-check in code.
        self.link_extractor = LinkExtractor(
            allow_domains=list(self.allowed_suffixes),
            deny_extensions=None,  # we apply our own binary filter
            unique=True,
            canonicalize=True,
            strip=True,
        )

    @classmethod
    def from_crawler(cls, crawler, *args, **kwargs):
        spider = super().from_crawler(crawler, *args, **kwargs)
        max_depth = getattr(spider, "_max_depth", None)
        if max_depth is not None:
            crawler.settings.set("DEPTH_LIMIT", max_depth, priority="spider")
            spider.logger.info("DEPTH_LIMIT set to %s via spider arg max_depth", max_depth)
        return spider

    async def start(self):
        """Scrapy 2.13+ async start; also works when framework falls back."""
        for url in self.start_urls:
            yield self._html_request(url, meta={"seed": True})

    def start_requests(self):
        """Compatibility entrypoint for older Scrapy versions on Scrapy Cloud stacks."""
        for url in self.start_urls:
            yield self._html_request(url, meta={"seed": True})

    def _html_request(self, url: str, meta: Optional[dict] = None) -> scrapy.Request:
        request_meta = {
            # Never let scrapy-zyte-api (or anyone) treat this as a file fetch.
            "binary_safe": True,
        }
        if meta:
            request_meta.update(meta)
        return scrapy.Request(
            url=url,
            callback=self.parse,
            errback=self.errback,
            meta=request_meta,
            dont_filter=False,
        )

    def errback(self, failure):
        self.logger.warning("Request failed: %s (%s)", failure.request.url, failure.value)
        self.crawler.stats.inc_value("factory_links/request_errors")

    def parse(self, response: Response):
        """Parse an HTML (or text) page for archive links and follow-ups."""
        if not isinstance(response, TextResponse):
            # Non-text response: do not attempt link extraction; drop.
            self.logger.debug("Skipping non-text response: %s", response.url)
            self.crawler.stats.inc_value("factory_links/non_text_skipped")
            return

        # Content-Type hard stop if a binary slipped through.
        content_type = (response.headers.get("Content-Type") or b"").decode(
            "latin-1", errors="replace"
        ).lower()
        if any(
            binary_hint in content_type
            for binary_hint in (
                "application/zip",
                "application/octet-stream",
                "application/x-gzip",
                "application/gzip",
                "application/x-tar",
                "application/java-archive",
            )
        ):
            self.logger.info(
                "Aborting binary Content-Type without storing body fields: %s (%s)",
                response.url,
                content_type,
            )
            self.crawler.stats.inc_value("factory_links/binary_content_type_aborted")
            return

        page_url = response.url
        self.crawler.stats.inc_value("factory_links/pages_parsed")

        # 1) Collect candidate absolute URLs from <a href> and raw page text.
        candidates: list[tuple[str, str]] = []  # (url, link_text)

        if isinstance(response, HtmlResponse):
            for href in response.css("a::attr(href)").getall():
                absolute = normalize_url(urljoin(page_url, href))
                if not absolute:
                    continue
                text = " ".join(
                    t.strip()
                    for t in response.css(f'a[href="{href}"]::text').getall()
                    if t and t.strip()
                )
                candidates.append((absolute, text))

        for raw in extract_urls_from_text(response.text or ""):
            candidates.append((raw, ""))

        # Deduplicate candidates while preserving order.
        seen_local: set[str] = set()
        unique_candidates: list[tuple[str, str]] = []
        for url, text in candidates:
            if url in seen_local:
                continue
            seen_local.add(url)
            unique_candidates.append((url, text))

        for url, link_text in unique_candidates:
            if not is_target_archive_url(url):
                continue
            kind = classify_kind(url)
            if kind == "ota" and not self.include_ota:
                continue
            yield from self._emit_archive_item(
                url=url,
                source_url=page_url,
                link_text=link_text,
                kind=kind,
            )

        # 2) Follow in-domain HTML links (never binaries / never target zips).
        if not self.follow_links:
            return

        if isinstance(response, HtmlResponse):
            for link in self.link_extractor.extract_links(response):
                follow_url = normalize_url(link.url)
                if not should_follow_html_link(follow_url, self.allowed_suffixes):
                    continue
                # Extra guard: skip anything that looks like a direct file.
                if path_extension(follow_url) in {".zip", ".gz", ".tgz", ".img", ".bin"}:
                    continue
                yield self._html_request(follow_url)

    def _emit_archive_item(
        self,
        url: str,
        source_url: str,
        link_text: str,
        kind: str,
    ) -> Iterable:
        if url in self._emitted_urls:
            return
        self._emitted_urls.add(url)

        path = urlparse(url).path or ""
        filename = path.rsplit("/", 1)[-1]
        parsed = parse_factory_filename(filename)
        resolved_kind = parsed.get("kind") or kind

        item = FactoryImageLinkItem(
            url=url,
            source_url=source_url,
            link_text=link_text or None,
            filename=filename,
            kind=resolved_kind,
            device_codename=parsed.get("device_codename"),
            build_id=parsed.get("build_id"),
            file_hash=parsed.get("file_hash"),
            host=hostname(url),
            content_length=None,
            content_type=None,
            discovered_at=datetime.now(timezone.utc).isoformat(),
        )

        self.logger.info("Found %s archive: %s", resolved_kind, url)
        self.crawler.stats.inc_value(f"factory_links/found/{resolved_kind}")
        self.crawler.stats.inc_value("factory_links/found_total")

        if self.probe_headers:
            yield scrapy.Request(
                url=url,
                method="HEAD",
                callback=self.parse_head,
                errback=self.errback_head,
                meta={
                    "allow_head_probe": True,
                    "item": item,
                    # scrapy-zyte-api: keep this as a plain HTTP HEAD when possible
                    "zyte_api": False,
                },
                dont_filter=True,
            )
        else:
            yield item

    def parse_head(self, response: Response):
        """Attach Content-Length / Content-Type from a HEAD probe, then yield item."""
        item = response.meta["item"]
        length = response.headers.get("Content-Length")
        ctype = response.headers.get("Content-Type")
        if length:
            try:
                item["content_length"] = int(length.decode("latin-1"))
            except (ValueError, AttributeError):
                item["content_length"] = (
                    length.decode("latin-1", errors="replace")
                    if isinstance(length, (bytes, bytearray))
                    else str(length)
                )
        if ctype:
            item["content_type"] = (
                ctype.decode("latin-1", errors="replace")
                if isinstance(ctype, (bytes, bytearray))
                else str(ctype)
            )
        self.crawler.stats.inc_value("factory_links/head_probes_ok")
        yield item

    def errback_head(self, failure):
        """If HEAD fails, still yield the link without size metadata."""
        item = failure.request.meta.get("item")
        self.logger.debug("HEAD probe failed for %s: %s", failure.request.url, failure.value)
        self.crawler.stats.inc_value("factory_links/head_probes_failed")
        if item is not None:
            yield item
