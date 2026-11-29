"""Cloud polling."""
from datetime import timedelta
import logging
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from .api.client import AuthenticationError, CloudError
from .api.measurements import latest
from .const import DOMAIN


class ScaleCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, client):
        super().__init__(hass, logging.getLogger(__name__), name=DOMAIN, update_interval=timedelta(minutes=15))
        self.client = client

    async def _async_update_data(self):
        try:
            return latest(await self.client.measurements())
        except AuthenticationError as err:
            raise ConfigEntryAuthFailed("EufyLife authentication failed") from err
        except CloudError as err:
            raise UpdateFailed("EufyLife is unavailable") from err
