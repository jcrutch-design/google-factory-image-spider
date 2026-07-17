"""Item pipelines."""

from __future__ import annotations

from itemadapter import ItemAdapter


class DedupeFactoryLinkPipeline:
    """Drop duplicate archive URLs within a single job."""

    def __init__(self) -> None:
        self._seen: set[str] = set()

    def process_item(self, item, spider):
        adapter = ItemAdapter(item)
        url = (adapter.get("url") or "").strip()
        if not url:
            return item
        if url in self._seen:
            spider.crawler.stats.inc_value("factory_links/duplicate_dropped")
            from scrapy.exceptions import DropItem

            raise DropItem(f"Duplicate factory link: {url}")
        self._seen.add(url)
        spider.crawler.stats.inc_value("factory_links/unique")
        return item
