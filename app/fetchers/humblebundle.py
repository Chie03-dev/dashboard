from datetime import datetime
from typing import Any

from app.cache import get, set
from app.fetchers.base import BaseFetcher, FetcherConfig, FetchResult, FetchStatus
from app.logging_conf import get_logger

logger = get_logger(__name__)


class HumbleBundleFetcher(BaseFetcher):
    """Fetcher for Humble Bundle free games."""

    def __init__(self, config: FetcherConfig):
        super().__init__(config)
        self.path = "/api/v1/subscription/choices"

    def fetch(self) -> FetchResult:
        start = datetime.now()
        cache_k = self.get_cache_key("data")

        # Check cache first
        cached = get(cache_k)
        if cached is not None:
            return FetchResult(
                status=FetchStatus.CACHED,
                items=cached,
                cached=True,
            )

        try:
            # Humble Bundle free games typically from their API
            # Using their free games endpoint
            response = self.client.get(
                "https://www.humblebundle.com/api/v1/subscription/choices",
                headers={"User-Agent": "dashboard/1.0"},
            )
            data = response.json() or {}

            items = []
            choices = data.get("choices", [])
            for choice in choices:
                product = choice.get("product", {})
                price = choice.get("price", {})

                # Check if free (price == 0 or "free" flag)
                is_free = price.get("amount", 0) == 0 or choice.get("is_free", False)

                if is_free:
                    items.append(
                        {
                            "title": product.get("human_name"),
                            "url": f"https://www.humblebundle.com/subscription/choices?choice={choice.get('id')}",
                            "cover_url": product.get("cover", {}).get("url"),
                            "platform": ", ".join(product.get("platforms", [])),
                            "description": product.get("description"),
                            "original_price": price.get("original", {}).get("amount"),
                        }
                    )

            # Cache results
            set(cache_k, items, self.config.cache_ttl)

            duration_ms = (datetime.now() - start).total_seconds() * 1000
            return FetchResult(
                status=FetchStatus.SUCCESS,
                items=items,
                duration_ms=duration_ms,
            )
        except Exception as e:
            duration_ms = (datetime.now() - start).total_seconds() * 1000
            logger.error("Humble Bundle fetch failed: %s", e)
            return FetchResult(
                status=FetchStatus.FAILED,
                error=str(e),
                duration_ms=duration_ms,
            )

    def parse_item(self, item: Any) -> dict | None:
        # Already parsed in fetch
        return item


def create_humblebundle_fetcher() -> BaseFetcher:
    config = FetcherConfig(
        name="humblebundle",
        enabled=True,
        rate_limit=10,
        rate_period=60.0,
        cache_ttl=3600,  # 1 hour
        extra={"base_url": "https://www.humblebundle.com"},
    )
    return HumbleBundleFetcher(config)
