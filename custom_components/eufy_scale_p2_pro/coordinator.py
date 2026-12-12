"""DataUpdateCoordinator for Eufy Smart Scale P2 Pro (T9149)."""

from __future__ import annotations

import logging
from collections import Counter
from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api.client import AuthenticationError, Client, CloudError
from .api.measurements import FIELDS, hourly_statistics, latest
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
        self._imported_latest: dict[str, dict[str, Any]] = {}
        self.imported_stat_points: int = 0

    def import_entity_history(self, entity_id: str, customer: str, key: str) -> None:
        """Import historical EufyLife measurements into HA Long-Term Statistics."""
        if not self.last_raw_records:
            return
        rows = hourly_statistics(self.last_raw_records, customer, key, include_sample_times=True)
        if not rows:
            return
        newest = rows[-1]
        previous = self._imported_latest.get(entity_id)
        if newest["start"].timestamp() <= 0:
            return
        if previous is not None:
            cutoff = previous["start"]
            accepted_samples = Counter(previous["sample_times"])
            rows = [
                row
                for row in rows
                if row["start"] > cutoff
                or (
                    row["start"] == cutoff
                    and row != previous
                    and accepted_samples <= Counter(row["sample_times"])
                )
            ]
            if not rows:
                return

        try:
            from homeassistant.components.recorder.models import (
                StatisticData,
                StatisticMeanType,
                StatisticMetaData,
            )
            from homeassistant.components.recorder.statistics import (
                async_import_statistics,
            )
        except ImportError:
            _LOGGER.debug("Recorder statistics unavailable; skipping history import")
            return

        unit = FIELDS[key][1]
        unit_class = "mass" if unit == "kg" else None
        metadata = StatisticMetaData(
            has_sum=False,
            mean_type=StatisticMeanType.ARITHMETIC,
            name=None,
            source="recorder",
            statistic_id=entity_id,
            unit_class=unit_class,
            unit_of_measurement=unit,
        )
        stats = [
            StatisticData(
                start=row["start"],
                mean=row["mean"],
                min=row["min"],
                max=row["max"],
                state=row["state"],
            )
            for row in rows
        ]
        try:
            async_import_statistics(self.hass, metadata, stats)
        except Exception:
            _LOGGER.exception("Failed importing statistics for %s", entity_id)
            return

        self._imported_latest[entity_id] = newest
        self.imported_stat_points += len(stats)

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
