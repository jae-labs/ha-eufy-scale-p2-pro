"""DataUpdateCoordinator for Eufy Smart Scale P2 Pro (T9149)."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api.client import AuthenticationError, Client, CloudError
from .api.measurements import latest
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
_POLL_INTERVAL = timedelta(minutes=15)


class ScaleCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    """Poll EufyLife cloud measurements for T9149."""

    def __init__(self, hass: HomeAssistant, client: Client) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=_POLL_INTERVAL,
        )
        self.client = client
        self.last_raw_records: list[dict[str, Any]] = []

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        try:
            records = await self.client.measurements()
            self.last_raw_records = records
            parsed = latest(records)
            _LOGGER.debug(
                "Fetched %d raw records, parsed %d profiles",
                len(records),
                len(parsed),
            )
            return parsed
        except AuthenticationError as err:
            raise ConfigEntryAuthFailed("EufyLife authentication failed") from err
        except CloudError as err:
            raise UpdateFailed("EufyLife is unavailable") from err
