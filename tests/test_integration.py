"""Offline behavior tests for the Home Assistant-facing integration."""

from __future__ import annotations

import asyncio
import importlib
import json
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from custom_components.eufy_scale_p2_pro.api.client import AuthenticationError, CloudError
from custom_components.eufy_scale_p2_pro.api.measurements import FIELDS
from custom_components.eufy_scale_p2_pro.const import DOMAIN

PACKAGE = "custom_components.eufy_scale_p2_pro"
EMAIL = "scale-user@example.invalid"
PASSWORD = "synthetic-password"
ENTRY_DATA = {"email": EMAIL, "password": PASSWORD, "country": "IE"}
PROFILE = "synthetic-profile-123456"
HOUR = datetime(2026, 1, 2, 8, tzinfo=UTC)
TIMESTAMP = HOUR.timestamp() + 60


class FakeConfigFlow:
    def __init_subclass__(cls, *, domain):
        super().__init_subclass__()
        cls.domain = domain


class FakeCoordinator[T]:
    def __init__(self, hass, logger, **options):
        self.hass = hass
        self.options = options
        self.data = None
        self.async_add_listener = Mock()

    async def async_config_entry_first_refresh(self):
        self.data = await self._async_update_data()


class FakeCoordinatorEntity[T]:
    entity_id = None

    def __init__(self, coordinator):
        self.coordinator = coordinator
        self.lifecycle = []

    async def async_added_to_hass(self):
        self.lifecycle.append("added")

    def _handle_coordinator_update(self):
        self.lifecycle.append("updated")


class FakeAuthFailed(Exception):
    pass


class FakeUpdateFailed(Exception):
    pass


class FakeAbortFlow(Exception):
    pass


@dataclass(frozen=True)
class Required:
    key: str
    default: str | None = None


def install_module(monkeypatch, name, **attrs):
    module = ModuleType(name)
    module.__path__ = []
    vars(module).update(attrs)
    monkeypatch.setitem(sys.modules, name, module)
    return module


@pytest.fixture
def integration(monkeypatch):
    """Provide only the HA boundary APIs called by this integration; no HA core or I/O."""
    install_module(monkeypatch, "homeassistant")
    install_module(monkeypatch, "homeassistant.components")
    install_module(monkeypatch, "homeassistant.helpers")
    install_module(
        monkeypatch,
        "voluptuous",
        Required=Required,
        Schema=lambda schema: SimpleNamespace(schema=schema),
    )
    install_module(
        monkeypatch,
        "homeassistant.config_entries",
        ConfigEntry=object,
        ConfigFlow=FakeConfigFlow,
        ConfigFlowResult=dict,
    )
    install_module(
        monkeypatch,
        "homeassistant.const",
        CONF_EMAIL="email",
        CONF_PASSWORD="password",
        Platform=StrEnum("Platform", {"SENSOR": "sensor"}),
    )
    install_module(monkeypatch, "homeassistant.core", HomeAssistant=object, callback=lambda fn: fn)
    install_module(monkeypatch, "homeassistant.exceptions", ConfigEntryAuthFailed=FakeAuthFailed)
    session_getter = Mock(return_value=object())
    install_module(
        monkeypatch, "homeassistant.helpers.aiohttp_client", async_get_clientsession=session_getter
    )
    install_module(
        monkeypatch,
        "homeassistant.helpers.selector",
        TextSelector=lambda config: SimpleNamespace(config=config),
        TextSelectorConfig=SimpleNamespace,
        TextSelectorType=SimpleNamespace(PASSWORD="password"),
    )
    install_module(
        monkeypatch,
        "homeassistant.helpers.update_coordinator",
        DataUpdateCoordinator=FakeCoordinator,
        CoordinatorEntity=FakeCoordinatorEntity,
        UpdateFailed=FakeUpdateFailed,
    )
    install_module(monkeypatch, "homeassistant.helpers.device_registry", DeviceInfo=dict)
    install_module(monkeypatch, "homeassistant.helpers.entity_platform", AddEntitiesCallback=object)
    install_module(
        monkeypatch,
        "homeassistant.components.sensor",
        SensorEntity=object,
        SensorDeviceClass=SimpleNamespace(WEIGHT="weight"),
        SensorStateClass=SimpleNamespace(MEASUREMENT="measurement"),
    )

    # tests/conftest.py exposes the package without executing HA setup imports.
    # Load the real entry point now that the required boundaries are in place.
    package_name = PACKAGE.rsplit(".", 1)[-1]
    monkeypatch.setattr(
        sys.modules["custom_components"], package_name, sys.modules[PACKAGE], raising=False
    )
    monkeypatch.delitem(sys.modules, PACKAGE)
    suffixes = ("coordinator", "config_flow", "diagnostics", "sensor")
    for suffix in suffixes:
        monkeypatch.delitem(sys.modules, f"{PACKAGE}.{suffix}", raising=False)
    try:
        entry_point = importlib.import_module(PACKAGE)
        modules = {suffix: importlib.import_module(f"{PACKAGE}.{suffix}") for suffix in suffixes}
        yield SimpleNamespace(entry_point=entry_point, session_getter=session_getter, **modules)
    finally:
        sys.modules.pop(PACKAGE, None)
        for suffix in suffixes:
            sys.modules.pop(f"{PACKAGE}.{suffix}", None)


def entry():
    return SimpleNamespace(
        data=ENTRY_DATA.copy(),
        entry_id="scale-entry",
        runtime_data=None,
        async_on_unload=Mock(),
        unique_id="account-a",
    )


def record(timestamp=TIMESTAMP, *, profile=PROFILE, **values):
    return {
        "product_code": "T9149",
        "customer_id": profile,
        "update_time": timestamp,
        "scale_data": values,
    }


def test_setup_refreshes_before_forwarding_and_unload_returns_result(integration, monkeypatch):
    test_entry = entry()
    raw = [record(weight=725)]
    client = Mock(measurements=AsyncMock(return_value=raw))
    client_factory = Mock(return_value=client)
    monkeypatch.setattr(integration.entry_point, "Client", client_factory)

    async def forward(forwarded, platforms):
        assert forwarded is test_entry
        assert platforms == ["sensor"]
        assert test_entry.runtime_data.data == {
            PROFILE: {"timestamp": TIMESTAMP, "values": {"weight": 725}}
        }

    manager = SimpleNamespace(
        async_forward_entry_setups=AsyncMock(side_effect=forward),
        async_unload_platforms=AsyncMock(side_effect=[False, True]),
    )
    hass = SimpleNamespace(config_entries=manager)
    assert asyncio.run(integration.entry_point.async_setup_entry(hass, test_entry)) is True
    client_factory.assert_called_once_with(
        integration.session_getter.return_value, EMAIL, PASSWORD, "IE"
    )
    integration.session_getter.assert_called_once_with(hass)
    client.measurements.assert_awaited_once()
    manager.async_forward_entry_setups.assert_awaited_once_with(test_entry, ["sensor"])
    assert asyncio.run(integration.entry_point.async_unload_entry(hass, test_entry)) is False
    assert asyncio.run(integration.entry_point.async_unload_entry(hass, test_entry)) is True
    assert manager.async_unload_platforms.await_count == 2


def test_setup_does_not_forward_or_keep_runtime_on_failed_first_refresh(integration, monkeypatch):
    test_entry = entry()
    cloud_error = AuthenticationError("synthetic rejection")
    client = Mock(measurements=AsyncMock(side_effect=cloud_error))
    monkeypatch.setattr(integration.entry_point, "Client", Mock(return_value=client))
    manager = SimpleNamespace(async_forward_entry_setups=AsyncMock())
    hass = SimpleNamespace(config_entries=manager)

    with pytest.raises(FakeAuthFailed, match="authentication failed") as raised:
        asyncio.run(integration.entry_point.async_setup_entry(hass, test_entry))
    assert raised.value.__cause__ is cloud_error
    assert test_entry.runtime_data is None
    manager.async_forward_entry_setups.assert_not_awaited()


def make_flow(integration, monkeypatch, *, country="DE", error=None):
    flow = integration.config_flow.ScaleFlow()
    flow.hass = SimpleNamespace(config=SimpleNamespace(country=country))
    flow.async_show_form = Mock(side_effect=lambda **kwargs: {"type": "form", **kwargs})
    flow.async_create_entry = Mock(side_effect=lambda **kwargs: {"type": "entry", **kwargs})
    flow.async_set_unique_id = AsyncMock()
    flow._abort_if_unique_id_configured = Mock()
    flow._get_reauth_entry = Mock(return_value=entry())
    flow._abort_if_unique_id_mismatch = Mock()
    flow.async_update_reload_and_abort = Mock(
        return_value={"type": "abort", "reason": "reauth_successful"}
    )
    client = Mock(user_id="account-a", login=AsyncMock(side_effect=error))
    factory = Mock(return_value=client)
    monkeypatch.setattr(integration.config_flow, "Client", factory)
    return flow, factory


@pytest.mark.parametrize(("country", "expected"), [("DE", "DE"), (None, "IE")])
def test_config_initial_form_default_and_password_selector(
    integration, monkeypatch, country, expected
):
    flow, factory = make_flow(integration, monkeypatch, country=country)

    form = asyncio.run(flow.async_step_user())

    assert form["step_id"] == "user"
    assert form["errors"] == {}
    schema = form["data_schema"].schema
    assert schema[Required("country", expected)] is str
    assert schema[Required("email")] is str
    assert schema[Required("password")].config.type == "password"
    factory.assert_not_called()


@pytest.mark.parametrize(
    ("country", "reason", "error"),
    [
        ("Ireland", "invalid_country", None),
        ("1e", "invalid_country", None),
        ("ＩＥ", "invalid_country", None),  # full-width lookalikes
        ("ıe", "invalid_country", None),  # uppercase folds the first character to ASCII
        ("ß", "invalid_country", None),  # uppercase expands to two letters
        ("IE", "invalid_auth", AuthenticationError("synthetic rejection")),
        ("IE", "cannot_connect", CloudError("synthetic outage")),
    ],
)
def test_config_rejects_bad_country_or_cloud_login(
    integration, monkeypatch, country, reason, error
):
    flow, factory = make_flow(integration, monkeypatch, error=error)

    form = asyncio.run(flow.async_step_user({**ENTRY_DATA, "country": country}))

    assert form["type"] == "form"
    assert form["step_id"] == "user"
    assert form["errors"] == {"base": reason}
    if error is None:
        factory.assert_not_called()
        integration.session_getter.assert_not_called()
    else:
        factory.return_value.login.assert_awaited_once()
    flow.async_set_unique_id.assert_not_awaited()
    flow.async_create_entry.assert_not_called()


def test_config_normalizes_inputs_and_checks_duplicate_before_creating(integration, monkeypatch):
    flow, factory = make_flow(integration, monkeypatch)
    input_data = {"email": f" {EMAIL}  ", "password": PASSWORD, "country": " ie "}
    flow._abort_if_unique_id_configured.side_effect = FakeAbortFlow("already_configured")

    with pytest.raises(FakeAbortFlow, match="already_configured"):
        asyncio.run(flow.async_step_user(input_data))
    flow.async_create_entry.assert_not_called()
    flow._abort_if_unique_id_configured.side_effect = None

    result = asyncio.run(flow.async_step_user(input_data))

    assert result == {"type": "entry", "title": "Eufy Smart Scale P2 Pro", "data": ENTRY_DATA}
    factory.assert_called_with(integration.session_getter.return_value, EMAIL, PASSWORD, "IE")
    flow.async_set_unique_id.assert_awaited_with("account-a")


def test_reauth_prompts_and_updates_only_password_for_same_account(integration, monkeypatch):
    flow, factory = make_flow(integration, monkeypatch)
    test_entry = flow._get_reauth_entry.return_value

    form = asyncio.run(flow.async_step_reauth(ENTRY_DATA))
    assert form["step_id"] == "reauth_confirm"
    assert form["errors"] == {}
    assert form["description_placeholders"] == {"email": EMAIL}
    assert form["data_schema"].schema[Required("password")].config.type == "password"
    factory.assert_not_called()

    result = asyncio.run(flow.async_step_reauth_confirm({"password": "replacement"}))
    assert result == {"type": "abort", "reason": "reauth_successful"}
    factory.assert_called_once_with(
        integration.session_getter.return_value, EMAIL, "replacement", "IE"
    )
    flow.async_set_unique_id.assert_awaited_once_with(test_entry.unique_id)
    flow._abort_if_unique_id_mismatch.assert_called_once()
    flow.async_update_reload_and_abort.assert_called_once_with(
        test_entry, data_updates={"password": "replacement"}
    )
    assert test_entry.data == ENTRY_DATA


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (AuthenticationError("synthetic rejection"), "invalid_auth"),
        (CloudError("synthetic outage"), "cannot_connect"),
    ],
)
def test_reauth_failure_does_not_update_entry(integration, monkeypatch, error, reason):
    flow, _ = make_flow(integration, monkeypatch, error=error)

    form = asyncio.run(flow.async_step_reauth_confirm({"password": "replacement"}))

    assert form["errors"] == {"base": reason}
    flow.async_set_unique_id.assert_not_awaited()
    flow.async_update_reload_and_abort.assert_not_called()


def test_reauth_does_not_replace_account(integration, monkeypatch):
    flow, factory = make_flow(integration, monkeypatch)
    factory.return_value.user_id = "another-account"
    flow._abort_if_unique_id_mismatch.side_effect = FakeAbortFlow("wrong_account")

    with pytest.raises(FakeAbortFlow, match="wrong_account"):
        asyncio.run(flow.async_step_reauth_confirm({"password": "replacement"}))

    flow.async_set_unique_id.assert_awaited_once_with("another-account")
    flow.async_update_reload_and_abort.assert_not_called()


@pytest.mark.parametrize(
    ("error", "translated", "message"),
    [
        (AuthenticationError("synthetic rejection"), FakeAuthFailed, "authentication failed"),
        (CloudError("synthetic outage"), FakeUpdateFailed, "is unavailable"),
    ],
)
def test_coordinator_translates_cloud_errors(integration, error, translated, message):
    client = Mock(measurements=AsyncMock(side_effect=error))
    coordinator = integration.coordinator.ScaleCoordinator(object(), client)

    with pytest.raises(translated, match=message) as raised:
        asyncio.run(coordinator._async_update_data())

    assert raised.value.__cause__ is error
    assert coordinator.last_raw_records == []


def test_coordinator_retains_raw_records_and_filters_unsupported_models(integration):
    raw = [record(weight=725), {**record(weight=999), "product_code": "T9148"}]
    coordinator = integration.coordinator.ScaleCoordinator(
        object(), Mock(measurements=AsyncMock(return_value=raw))
    )

    assert asyncio.run(coordinator._async_update_data()) == {
        PROFILE: {"timestamp": TIMESTAMP, "values": {"weight": 725}}
    }
    assert coordinator.last_raw_records is raw
    assert coordinator.options["name"] == DOMAIN
    assert coordinator.options["update_interval"] == timedelta(minutes=15)


def install_recorder(monkeypatch):
    importer = Mock()
    install_module(monkeypatch, "homeassistant.components.recorder")
    install_module(
        monkeypatch,
        "homeassistant.components.recorder.models",
        StatisticData=dict,
        StatisticMetaData=dict,
        StatisticMeanType=SimpleNamespace(ARITHMETIC="arithmetic"),
    )
    install_module(
        monkeypatch,
        "homeassistant.components.recorder.statistics",
        async_import_statistics=importer,
    )
    return importer


def test_history_skips_empty_and_unmatched_records(integration, monkeypatch):
    importer = install_recorder(monkeypatch)
    coordinator = integration.coordinator.ScaleCoordinator(object(), Mock())

    coordinator.import_entity_history("sensor.weight", PROFILE, "weight")
    coordinator.last_raw_records = [record(profile="other-profile", weight=700)]
    coordinator.import_entity_history("sensor.weight", PROFILE, "weight")

    importer.assert_not_called()
    assert coordinator.imported_stat_points == 0


def test_history_skips_without_recorder_then_can_import(integration, monkeypatch, caplog):
    coordinator = integration.coordinator.ScaleCoordinator(object(), Mock())
    coordinator.last_raw_records = [record(weight=720)]
    monkeypatch.setitem(sys.modules, "homeassistant.components.recorder", None)

    with caplog.at_level("DEBUG", logger=integration.coordinator.__name__):
        coordinator.import_entity_history("sensor.weight", PROFILE, "weight")

    assert "Recorder statistics unavailable" in caplog.text
    assert coordinator.imported_stat_points == 0
    importer = install_recorder(monkeypatch)
    coordinator.import_entity_history("sensor.weight", PROFILE, "weight")
    importer.assert_called_once()
    assert coordinator.imported_stat_points == 1


def test_history_groups_points_deduplicates_and_retries_failed_import(
    integration, monkeypatch, caplog
):
    importer = install_recorder(monkeypatch)
    hass = object()
    coordinator = integration.coordinator.ScaleCoordinator(hass, Mock())
    coordinator.last_raw_records = [
        record(TIMESTAMP + 60, weight=740, body_fat=18),
        record(weight=720, body_fat=20),
    ]
    importer.side_effect = [RuntimeError("recorder offline"), None, None, None]

    coordinator.import_entity_history("sensor.weight", PROFILE, "weight")

    assert "recorder offline" in caplog.text
    assert coordinator.imported_stat_points == 0

    coordinator.import_entity_history("sensor.weight", PROFILE, "weight")
    coordinator.import_entity_history("sensor.weight", PROFILE, "weight")
    assert importer.call_count == 2
    recorder_hass, metadata, rows = importer.call_args.args
    assert recorder_hass is hass
    assert metadata == {
        "has_sum": False,
        "mean_type": "arithmetic",
        "name": None,
        "source": "recorder",
        "statistic_id": "sensor.weight",
        "unit_class": "mass",
        "unit_of_measurement": "kg",
    }
    assert rows == [{"start": HOUR, "mean": 73.0, "min": 72.0, "max": 74.0, "state": 74.0}]
    assert coordinator.imported_stat_points == 1

    coordinator.last_raw_records.append(record(TIMESTAMP + 3600, weight=730, body_fat=19))
    coordinator.import_entity_history("sensor.weight", PROFILE, "weight")
    assert importer.call_args.args[2] == [
        {"start": HOUR + timedelta(hours=1), "mean": 73.0, "min": 73.0, "max": 73.0, "state": 73.0}
    ]
    coordinator.import_entity_history("sensor.body_fat", PROFILE, "body_fat")
    metadata = importer.call_args.args[1]
    assert metadata["unit_of_measurement"] == "%"
    assert metadata["unit_class"] is None
    assert importer.call_args.args[2] == [
        {"start": HOUR, "mean": 19.0, "min": 18.0, "max": 20.0, "state": 18.0},
        {"start": HOUR + timedelta(hours=1), "mean": 19.0, "min": 19.0, "max": 19.0, "state": 19.0},
    ]
    assert coordinator.imported_stat_points == 4


def test_history_reimports_only_the_changed_hour_and_retries_rejected_updates(
    integration, monkeypatch
):
    importer = install_recorder(monkeypatch)
    coordinator = integration.coordinator.ScaleCoordinator(object(), Mock())
    coordinator.last_raw_records = [
        record(TIMESTAMP - 3600, weight=720),
        record(weight=740),
    ]
    coordinator.import_entity_history("sensor.weight", PROFILE, "weight")
    assert [row["start"] for row in importer.call_args.args[2]] == [
        HOUR - timedelta(hours=1),
        HOUR,
    ]

    coordinator.last_raw_records.append(record(TIMESTAMP + 900, weight=760))
    importer.side_effect = [RuntimeError("recorder offline"), None]
    coordinator.import_entity_history("sensor.weight", PROFILE, "weight")
    assert coordinator.imported_stat_points == 2

    coordinator.import_entity_history("sensor.weight", PROFILE, "weight")
    coordinator.import_entity_history("sensor.weight", PROFILE, "weight")

    coordinator.last_raw_records = coordinator.last_raw_records[:1]
    coordinator.import_entity_history("sensor.weight", PROFILE, "weight")

    expected = [{"start": HOUR, "mean": 75.0, "min": 74.0, "max": 76.0, "state": 76.0}]
    assert importer.call_count == 3
    assert [args.args[2] for args in importer.call_args_list[1:]] == [expected, expected]
    assert coordinator.imported_stat_points == 3


def test_history_rejects_truncated_same_hour_snapshots_but_accepts_corrections(
    integration, monkeypatch
):
    importer = install_recorder(monkeypatch)
    coordinator = integration.coordinator.ScaleCoordinator(object(), Mock())
    earlier = record(weight=740)
    later = record(TIMESTAMP + 900, weight=760)
    coordinator.last_raw_records = [earlier, record(weight=750), later]
    coordinator.import_entity_history("sensor.weight", PROFILE, "weight")

    for truncated in ([earlier], [later], [earlier, later]):
        coordinator.last_raw_records = truncated
        coordinator.import_entity_history("sensor.weight", PROFILE, "weight")
    assert importer.call_count == 1

    coordinator.last_raw_records = [record(weight=780), record(weight=770), later]
    coordinator.import_entity_history("sensor.weight", PROFILE, "weight")
    assert importer.call_count == 2
    assert importer.call_args.args[2] == [
        {"start": HOUR, "mean": 77.0, "min": 76.0, "max": 78.0, "state": 76.0}
    ]


def test_history_rollovers_preserve_accepted_hours_and_retry_new_hours(integration, monkeypatch):
    importer = install_recorder(monkeypatch)
    coordinator = integration.coordinator.ScaleCoordinator(object(), Mock())
    earlier_hour = HOUR - timedelta(hours=1)
    first = record(weight=740)
    second = record(TIMESTAMP + 900, weight=760)
    coordinator.last_raw_records = [record(TIMESTAMP - 3600, weight=720), first, second]
    coordinator.import_entity_history("sensor.weight", PROFILE, "weight")
    assert importer.call_args.args[2] == [
        {"start": earlier_hour, "mean": 72.0, "min": 72.0, "max": 72.0, "state": 72.0},
        {"start": HOUR, "mean": 75.0, "min": 74.0, "max": 76.0, "state": 76.0},
    ]

    next_hour = HOUR + timedelta(hours=1)
    next_record = record(TIMESTAMP + 3600, weight=780)
    next_extra = record(TIMESTAMP + 4500, weight=800)
    coordinator.last_raw_records = [second, next_record, next_extra]
    importer.side_effect = [RuntimeError("recorder offline"), None, None]
    coordinator.import_entity_history("sensor.weight", PROFILE, "weight")
    assert coordinator.imported_stat_points == 2

    coordinator.import_entity_history("sensor.weight", PROFILE, "weight")
    expected = [{"start": next_hour, "mean": 79.0, "min": 78.0, "max": 80.0, "state": 80.0}]
    assert [call.args[2] for call in importer.call_args_list[1:]] == [expected, expected]
    assert coordinator.imported_stat_points == 3

    final_hour = HOUR + timedelta(hours=2)
    coordinator.last_raw_records = [second, next_extra, record(TIMESTAMP + 7200, weight=820)]
    coordinator.import_entity_history("sensor.weight", PROFILE, "weight")
    assert importer.call_args.args[2] == [
        {"start": final_hour, "mean": 82.0, "min": 82.0, "max": 82.0, "state": 82.0}
    ]
    assert coordinator.imported_stat_points == 4


def test_diagnostics_reports_counts_and_times_without_profile_data(integration):
    test_entry = entry()
    coordinator = integration.coordinator.ScaleCoordinator(
        object(), SimpleNamespace(customer_names={PROFILE: "Synthetic profile"})
    )
    test_entry.runtime_data = coordinator
    empty = asyncio.run(
        integration.diagnostics.async_get_config_entry_diagnostics(None, test_entry)
    )
    assert empty == {
        "raw_record_count": 0,
        "oldest_time": None,
        "newest_time": None,
        "parsed_profile_count": 0,
        "named_profile_count": 1,
        "imported_stat_points": 0,
    }

    coordinator.data = {PROFILE: {"timestamp": TIMESTAMP, "values": {"weight": 725}}}
    coordinator.last_raw_records = [
        {**record(weight=725), "create_time": 1},
        {"update_time": 0, "create_time": TIMESTAMP - 7, "customer_id": PROFILE},
        {"update_time": "invalid", "create_time": 2, "sample": "private payload"},
        {},
    ]
    coordinator.imported_stat_points = 3

    assert asyncio.run(
        integration.diagnostics.async_get_config_entry_diagnostics(None, test_entry)
    ) == {
        "raw_record_count": 4,
        "oldest_time": TIMESTAMP - 7,
        "newest_time": TIMESTAMP,
        "parsed_profile_count": 1,
        "named_profile_count": 1,
        "imported_stat_points": 3,
    }


@pytest.mark.parametrize(
    "unusable",
    [True, float("nan"), float("inf"), 10**20],
    ids=["boolean", "nan", "infinity", "out-of-range"],
)
def test_diagnostics_exports_only_usable_dates_as_strict_json(integration, unusable):
    test_entry = entry()
    coordinator = integration.coordinator.ScaleCoordinator(
        object(), SimpleNamespace(customer_names={PROFILE: "Synthetic profile"})
    )
    test_entry.runtime_data = coordinator
    coordinator.last_raw_records = [
        {"update_time": unusable, "customer_id": PROFILE, "scale_data": {"weight": 725}}
    ]
    coordinator.data = {PROFILE: {"timestamp": TIMESTAMP, "values": {"weight": 725}}}

    def export():
        report = asyncio.run(
            integration.diagnostics.async_get_config_entry_diagnostics(None, test_entry)
        )
        return json.loads(json.dumps(report, allow_nan=False))

    unavailable = {
        "raw_record_count": 1,
        "oldest_time": None,
        "newest_time": None,
        "parsed_profile_count": 1,
        "named_profile_count": 1,
        "imported_stat_points": 0,
    }
    assert export() == unavailable

    coordinator.last_raw_records.extend([
        record(TIMESTAMP, weight=725),
        {"create_time": TIMESTAMP - 7, "customer_id": PROFILE},
    ])
    assert export() == (unavailable | {
        "raw_record_count": 3,
        "oldest_time": TIMESTAMP - 7,
        "newest_time": TIMESTAMP,
    })


def test_sensor_setup_registers_each_profile_once_as_data_arrives(integration):
    test_entry = entry()
    coordinator = integration.coordinator.ScaleCoordinator(
        object(), SimpleNamespace(customer_names={PROFILE: "Synthetic profile"})
    )
    test_entry.runtime_data = coordinator
    added = []
    asyncio.run(integration.sensor.async_setup_entry(None, test_entry, added.extend))
    callback = coordinator.async_add_listener.call_args.args[0]
    test_entry.async_on_unload.assert_called_once_with(coordinator.async_add_listener.return_value)
    assert added == []

    coordinator.data = {PROFILE: {}}
    callback()
    callback()
    assert len(added) == len(FIELDS)
    assert {(sensor.customer, sensor.key) for sensor in added} == {(PROFILE, key) for key in FIELDS}

    coordinator.data = {PROFILE: {}, "second-profile": {}}
    callback()
    assert {sensor.customer for sensor in added[len(FIELDS) :]} == {"second-profile"}
    assert len(added) == len(FIELDS) * 2


def test_sensor_exposes_metadata_values_and_utc_timestamp(integration):
    coordinator = integration.coordinator.ScaleCoordinator(
        object(), SimpleNamespace(customer_names={PROFILE: "Synthetic profile"})
    )
    weight = integration.sensor.ScaleSensor(coordinator, entry(), PROFILE, "weight")
    bmi = integration.sensor.ScaleSensor(coordinator, entry(), "unnamed-987654", "bmi")
    assert weight._attr_unique_id == f"scale-entry_{PROFILE}_weight"
    assert weight._attr_name == "Weight"
    assert weight._attr_native_unit_of_measurement == "kg"
    assert weight._attr_device_class == "weight"
    assert weight._attr_device_info == {
        "identifiers": {(DOMAIN, f"scale-entry_{PROFILE}")},
        "name": "P2 Pro Synthetic profile",
        "manufacturer": "eufy",
        "model": "Smart Scale P2 Pro (T9149)",
    }
    assert bmi._attr_device_info["name"] == "P2 Pro profile 987654"
    assert bmi._attr_native_unit_of_measurement is None
    assert not hasattr(bmi, "_attr_device_class")
    assert weight.native_value is None
    assert weight.extra_state_attributes == {}

    coordinator.data = {PROFILE: {"timestamp": TIMESTAMP, "values": {"weight": 725}}}
    assert weight.native_value == 72.5
    assert weight.extra_state_attributes == {"measurement_time": "2026-01-02T08:01:00+00:00"}
    assert bmi.native_value is None


def test_registered_body_composition_sensors_distinguish_mass_from_percentage(integration):
    coordinator = integration.coordinator.ScaleCoordinator(
        object(), SimpleNamespace(customer_names={})
    )
    readings = {
        "body_fat_mass": 14.2,
        "muscle_mass": 50.6,
        "skeletal_muscle_mass": 28.1,
        "bone_mass": 3.2,
        "body_fat": 19.8,
    }
    coordinator.data = {PROFILE: {"timestamp": TIMESTAMP, "values": readings}}
    test_entry = entry()
    test_entry.runtime_data = coordinator
    added = []
    asyncio.run(integration.sensor.async_setup_entry(None, test_entry, added.extend))
    sensors = {sensor.key: sensor for sensor in added}

    mass_keys = ("body_fat_mass", "muscle_mass", "skeletal_muscle_mass", "bone_mass")
    expected = {key: (readings[key], "kg", "weight", "measurement") for key in mass_keys}
    expected["body_fat"] = (19.8, "%", None, "measurement")
    assert {
        key: (
            sensors[key].native_value,
            sensors[key]._attr_native_unit_of_measurement,
            getattr(sensors[key], "_attr_device_class", None),
            sensors[key]._attr_state_class,
        )
        for key in expected
    } == expected


def test_sensor_only_timestamps_a_usable_reading_for_its_own_field(integration):
    coordinator = integration.coordinator.ScaleCoordinator(
        object(), SimpleNamespace(customer_names={})
    )
    weight = integration.sensor.ScaleSensor(coordinator, entry(), PROFILE, "weight")
    body_fat = integration.sensor.ScaleSensor(coordinator, entry(), PROFILE, "body_fat")
    cases = [
        ({"weight": 725, "body_fat": 18.4}, 18.4),
        ({"weight": 726}, None),
        ({"weight": 727, "body_fat": True}, None),
        ({"weight": 728, "body_fat": 0.001}, 0.0),
        ({"weight": 729, "body_fat": 0}, None),
        ({"weight": 730, "body_fat": 18.1}, 18.1),
    ]
    for index, (values, expected) in enumerate(cases):
        timestamp = TIMESTAMP + index
        coordinator.data = {PROFILE: {"timestamp": timestamp, "values": values}}
        attributes = {"measurement_time": datetime.fromtimestamp(timestamp, UTC).isoformat()}
        assert weight.extra_state_attributes == attributes
        assert body_fat.native_value == expected
        assert body_fat.extra_state_attributes == (attributes if expected is not None else {})


def test_sensor_imports_history_when_identified_and_preserves_coordinator_lifecycle(integration):
    coordinator = integration.coordinator.ScaleCoordinator(
        object(), SimpleNamespace(customer_names={})
    )
    coordinator.import_entity_history = Mock()
    sensor = integration.sensor.ScaleSensor(coordinator, entry(), PROFILE, "weight")

    asyncio.run(sensor.async_added_to_hass())
    sensor._handle_coordinator_update()
    coordinator.import_entity_history.assert_not_called()
    assert sensor.lifecycle == ["added", "updated"]

    sensor.entity_id = "sensor.scale_weight"
    asyncio.run(sensor.async_added_to_hass())
    sensor._handle_coordinator_update()

    assert coordinator.import_entity_history.call_count == 2
    assert all(
        call.args == ("sensor.scale_weight", PROFILE, "weight")
        for call in coordinator.import_entity_history.call_args_list
    )
    assert sensor.lifecycle == ["added", "updated", "added", "updated"]
