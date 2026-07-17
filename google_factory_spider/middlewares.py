"""Downloader middleware that aborts accidental binary body downloads.

The spider already avoids scheduling Requests for .zip factory images. This
middleware is a safety net: if any binary-looking URL slips into the schedule,
we cancel the download before the body is stored.
"""

from __future__ import annotations

from scrapy import signals
from scrapy.exceptions import IgnoreRequest
from scrapy.http import Request

from google_factory_spider.utils import is_binary_url, is_target_archive_url


class BlockBinaryDownloadMiddleware:
    """Refuse full-body downloads of archives and other binary assets.

    HEAD probes are allowed only when request.meta['allow_head_probe'] is true.
    """

    @classmethod
    def from_crawler(cls, crawler):
        mw = cls()
        crawler.signals.connect(mw.spider_opened, signal=signals.spider_opened)
        return mw

    def spider_opened(self, spider):
        spider.logger.info("BlockBinaryDownloadMiddleware enabled (no archive bodies).")

    def process_request(self, request: Request, spider):
        method = (request.method or "GET").upper()
        url = request.url

        if is_target_archive_url(url) or is_binary_url(url):
            if method == "HEAD" and request.meta.get("allow_head_probe"):
                # Metadata-only probe; scrapy will not store a multi-GB body.
                return None
            spider.crawler.stats.inc_value("binary_block/blocked_request")
            spider.logger.debug("Blocked binary download attempt: %s %s", method, url)
            raise IgnoreRequest(f"Binary download blocked: {url}")

        return None
