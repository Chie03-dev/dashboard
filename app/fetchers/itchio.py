from datetime import datetime
from typing import Any

from app.cache import get, set
from app.fetchers.base import BaseFetcher, FetcherConfig, FetchResult, FetchStatus
from app.logging_conf import get_logger

logger = get_logger(__name__)


class ItchioFetcher(BaseFetcher):
    """Fetcher for Itch.io free games."""

    def __init__(self, config: FetcherConfig):
        super().__init__(config)
        self.path = "/games/free.json"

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
            response = self.client.get(
                self.path,
                headers={"User-Agent": "dashboard/1.0"},
            )
            data = response.json() or []

            items = []
            for game in data:
                # Itch.io free games API returns: game, url, cover_url, platform, etc.
                items.append(
                    {
                        "title": game.get("title"),
                        "url": game.get("url"),
                        "cover_url": game.get("cover_url"),
                        "platform": ", ".join(game.get("platforms", [])) if game.get("platforms") else "Web",
                        "short_text": game.get("short_text"),
                        "published_at": game.get("published_at"),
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
            logger.error("Itch.io fetch failed: %s", e)
            return FetchResult(
                status=FetchStatus.FAILED,
                error=str(e),
                duration_ms=duration_ms,
            )

    def parse_item(self, item: Any) -> dict | None:
        # Already parsed in fetch
        return item


def create_itchio_fetcher() -> BaseFetcher:
    config = FetcherConfig(
        name="itchio",
        enabled=True,
        rate_limit=10,
        rate_period=60.0,
        cache_ttl=3600,  # 1 hour
        extra={"base_url": "https://itch.io"},
    )
    return ItchioFetcher(config)
