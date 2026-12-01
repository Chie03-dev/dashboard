import logging

from app.fetchers import FetchStatus, fetcher_registry
from app.fetchers.openmeteo import OpenMeteoFetcher, create_openmeteo_fetcher

logger = logging.getLogger(__name__)


def fetch_weather(lat=40.7128, lon=-74.0060):
    """Fetch weather using the fetcher registry."""
    out = {}
    # Use the default fetcher if coordinates match defaults, otherwise create a new one
    fetcher = fetcher_registry.get("openmeteo")
    if fetcher is None or fetcher.config.extra.get("latitude") != lat or fetcher.config.extra.get("longitude") != lon:
        fetcher = create_openmeteo_fetcher(latitude=lat, longitude=lon)

    if fetcher:
        try:
            result = fetcher.fetch_with_retry()
            if result.status in (FetchStatus.SUCCESS, FetchStatus.SKIPPED, FetchStatus.CACHED):
                if result.items:
                    out = result.items[0]
            if result.status == FetchStatus.FAILED:
                logger.warning("OpenMeteo fetcher failed: %s", result.error)
        except Exception as e:
            logger.warning("OpenMeteo fetcher error: %s", e)
    return out
