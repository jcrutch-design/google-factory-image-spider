"""Item definitions for discovered Google download links."""

from __future__ import annotations

import scrapy


class FactoryImageLinkItem(scrapy.Item):
    """Metadata for a discovered factory/OTA (or similar) archive URL.

    The spider never downloads the binary; it only records the link and
    optional lightweight metadata parsed from the URL / page context.
    """

    # Absolute URL of the archive (never fetched as a full body by the spider).
    url = scrapy.Field()

    # Page where the link was first observed.
    source_url = scrapy.Field()

    # Raw link text / nearby label if available.
    link_text = scrapy.Field()

    # Basename of the file, e.g. komodo-cp2a.260705.006.a1-factory-8b3396ac.zip
    filename = scrapy.Field()

    # Heuristic kind: factory | ota | aosp | other
    kind = scrapy.Field()

    # Parsed device codename when filename matches known patterns (e.g. komodo).
    device_codename = scrapy.Field()

    # Parsed build id when available (e.g. cp2a.260705.006.a1).
    build_id = scrapy.Field()

    # Trailing short hash from classic factory filenames (e.g. 8b3396ac).
    file_hash = scrapy.Field()

    # Host that serves the file (e.g. dl.google.com).
    host = scrapy.Field()

    # Optional Content-Length from a HEAD probe (only if probe_headers=1).
    content_length = scrapy.Field()

    # Optional Content-Type from a HEAD probe.
    content_type = scrapy.Field()

    # ISO-8601 UTC timestamp when the item was yielded.
    discovered_at = scrapy.Field()
