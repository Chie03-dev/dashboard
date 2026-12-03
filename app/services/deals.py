import logging

from app.fetchers import FetchStatus, fetcher_registry

logger = logging.getLogger(__name__)


def fetch_deals(limit=12):
    """Fetch deals from all registered deal fetchers using the fetcher registry."""
    out = []

    cheapshark_fetcher = fetcher_registry.get("cheapshark")
    if cheapshark_fetcher:
        try:
            result = cheapshark_fetcher.fetch_with_retry()
            if result.status in (
                FetchStatus.SUCCESS,
                FetchStatus.SKIPPED,
                FetchStatus.CACHED,
            ):
                out.extend(result.items[:limit])
            if result.status == FetchStatus.FAILED:
                logger.warning("CheapShark fetcher failed: %s", result.error)
        except Exception as e:
            logger.warning("CheapShark fetcher error: %s", e)

    return out
