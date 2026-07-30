"""Pure FleetPulse data and sensor modeling helpers."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

DEFAULT_FILTER_MODE = "exclude"
FILTER_MODES = {"exclude", "include"}

DEVICE_CLASS_DATA_SIZE = "data_size"
DEVICE_CLASS_DURATION = "duration"
DEVICE_CLASS_ENUM = "enum"
DEVICE_CLASS_TEMPERATURE = "temperature"
DEVICE_CLASS_TIMESTAMP = "timestamp"
STATE_CLASS_MEASUREMENT = "measurement"
ENTITY_CATEGORY_DIAGNOSTIC = "diagnostic"
UNIT_MEGABYTES = "MB"
UNIT_CELSIUS = "°C"
UNIT_PERCENT = "%"
UNIT_SECONDS = "s"
PERCENT_DISPLAY_PRECISION = 3


StatsPayload = Mapping[str, Any]
ValueGetter = Callable[[StatsPayload], Any]


@dataclass(frozen=True, slots=True)
class FleetPulseSensorDescription:
    """Description for one FleetPulse sensor entity."""

    key: str
    translation_key: str
    name: str
    category: str
    value_fn: ValueGetter
    parent_section: str | None = None
    explanation: bool = False
    optional_string: bool = False
    device_class: str | None = None
    state_class: str | None = None
    native_unit_of_measurement: str | None = None
    suggested_display_precision: int | None = None
    entity_category: str | None = None
    options: tuple[str, ...] | None = None
    filter_group_key: str | None = None
    filter_group_label: str | None = None


def slugify(value: Any, *, fallback: str = "unknown") -> str:
    """Return a stable lowercase ASCII slug."""
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = text.encode("ascii", "ignore").decode("ascii").lower()
    if text in {"", "/", "\\"}:
        text = fallback
    text = text.replace("%", "percent")
    text = re.sub(r"[^a-z0-9]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text or fallback


def mount_slug(mount_point: Any) -> str:
    """Return a deterministic slug for a disk mount point."""
    return slugify(mount_point, fallback="root")


def mount_label(mount_point: Any) -> str:
    """Return a human-readable disk mount point label."""
    text = str(mount_point or "").strip()
    return text or "unknown"


def build_device_identifier(stats: StatsPayload, *, ip: str, port: int) -> str:
    """Build the stable per-target device identifier."""
    target = _mapping(stats.get("target"))
    machine_id = _non_empty(target.get("machine_id"))
    if machine_id is not None:
        return machine_id

    parts = (
        slugify(target.get("hostname")),
        slugify(target.get("platform")),
        slugify(target.get("architecture")),
        slugify(ip),
        str(port),
    )
    return "-".join(parts)


def build_suggested_object_id(connection_name: str, sensor_key: str) -> str:
    """Return Home Assistant's suggested object ID without the ``sensor.`` prefix."""
    return f"fleetpulse_{slugify(connection_name)}_{slugify(sensor_key)}"


def apply_sensor_filter(
    discovered_keys: Iterable[str], mode: str, selected_sensor_keys: Iterable[str]
) -> list[str]:
    """Apply include/exclude sensor filtering while preserving discovered order."""
    selected = set(selected_sensor_keys)
    if mode == "include":
        return [key for key in discovered_keys if key in selected]
    return [key for key in discovered_keys if key not in selected]


def apply_sensor_description_filter(
    descriptions: Iterable[FleetPulseSensorDescription],
    mode: str,
    selected_sensor_keys: Iterable[str],
    selected_sensor_group_keys: Iterable[str],
) -> list[FleetPulseSensorDescription]:
    """Apply group and individual sensor filtering while preserving order."""
    selected_groups = set(selected_sensor_group_keys)
    group_filtered = [
        description
        for description in descriptions
        if not (
            description.filter_group_key
            and description.filter_group_key in selected_groups
        )
    ]
    active_keys = set(
        apply_sensor_filter(
            (description.key for description in group_filtered),
            mode,
            selected_sensor_keys,
        )
    )
    return [
        description for description in group_filtered if description.key in active_keys
    ]


def discover_sensor_descriptions(
    stats: StatsPayload,
) -> list[FleetPulseSensorDescription]:
    """Build sensor descriptions for all scalar fields discoverable in a snapshot."""
    descriptions = _static_descriptions()
    descriptions.extend(_cpu_core_descriptions(stats))
    descriptions.extend(_disk_descriptions(stats))
    descriptions.extend(_gpu_descriptions(stats))
    return descriptions


def get_sensor_native_value(
    description: FleetPulseSensorDescription, stats: StatsPayload
) -> Any:
    """Return a sensor value, or ``None`` when unavailable."""
    if (
        description.parent_section
        and not description.explanation
        and _section_status(stats, description.parent_section) == "unavailable"
    ):
        return None

    value = description.value_fn(stats)
    if value is None:
        return None
    if description.optional_string and isinstance(value, str) and value == "":
        return None
    return value


def _static_descriptions() -> list[FleetPulseSensorDescription]:
    descriptions = [
        _desc(
            "api_timestamp",
            "API Timestamp",
            "API",
            _timestamp_path("timestamp"),
            DEVICE_CLASS_TIMESTAMP,
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
        ),
        _desc(
            "api_schema_version",
            "API Schema Version",
            "API",
            _path("schema_version"),
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
        ),
        _desc(
            "target_hostname",
            "Target Hostname",
            "Target",
            _path("target", "hostname"),
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
        ),
        _desc(
            "target_platform",
            "Target Platform",
            "Target",
            _path("target", "platform"),
            DEVICE_CLASS_ENUM,
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
            options=("linux", "darwin", "windows", "freebsd", "openbsd", "netbsd"),
        ),
        _desc(
            "target_architecture",
            "Target Architecture",
            "Target",
            _path("target", "architecture"),
            DEVICE_CLASS_ENUM,
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
            options=("x86_64", "aarch64", "arm64", "armv7", "i386"),
        ),
        _desc(
            "target_machine_id",
            "Target Machine ID",
            "Target",
            _path("target", "machine_id"),
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
            optional_string=True,
        ),
        _desc(
            "system_uptime_seconds",
            "System Uptime",
            "System",
            _path("system", "uptime_seconds"),
            DEVICE_CLASS_DURATION,
            STATE_CLASS_MEASUREMENT,
            UNIT_SECONDS,
            ENTITY_CATEGORY_DIAGNOSTIC,
            parent_section="system",
        ),
        _desc(
            "system_load_1m",
            "System Load 1m",
            "System",
            _path("system", "load_average", "one_minute"),
            state_class=STATE_CLASS_MEASUREMENT,
            parent_section="system",
        ),
        _desc(
            "system_load_5m",
            "System Load 5m",
            "System",
            _path("system", "load_average", "five_minutes"),
            state_class=STATE_CLASS_MEASUREMENT,
            parent_section="system",
        ),
        _desc(
            "system_load_15m",
            "System Load 15m",
            "System",
            _path("system", "load_average", "fifteen_minutes"),
            state_class=STATE_CLASS_MEASUREMENT,
            parent_section="system",
        ),
        _desc(
            "cpu_model",
            "CPU Model",
            "CPU",
            _path("cpu", "model"),
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
            parent_section="cpu",
            optional_string=True,
        ),
        _desc(
            "cpu_core_count",
            "CPU Core Count",
            "CPU",
            _path("cpu", "core_count"),
            state_class=STATE_CLASS_MEASUREMENT,
            native_unit_of_measurement="cores",
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
            parent_section="cpu",
        ),
        _desc(
            "cpu_utilization_percent",
            "CPU Utilization",
            "CPU",
            _percent_path("cpu", "utilization_percent"),
            state_class=STATE_CLASS_MEASUREMENT,
            native_unit_of_measurement=UNIT_PERCENT,
            suggested_display_precision=PERCENT_DISPLAY_PRECISION,
            parent_section="cpu",
        ),
        _desc(
            "memory_total_bytes",
            "Memory Total",
            "Memory",
            _megabytes_path("memory", "total_bytes"),
            DEVICE_CLASS_DATA_SIZE,
            STATE_CLASS_MEASUREMENT,
            UNIT_MEGABYTES,
            parent_section="memory",
        ),
        _desc(
            "memory_used_bytes",
            "Memory Used",
            "Memory",
            _megabytes_path("memory", "used_bytes"),
            DEVICE_CLASS_DATA_SIZE,
            STATE_CLASS_MEASUREMENT,
            UNIT_MEGABYTES,
            parent_section="memory",
        ),
        _desc(
            "memory_free_bytes",
            "Memory Free",
            "Memory",
            _megabytes_path("memory", "free_bytes"),
            DEVICE_CLASS_DATA_SIZE,
            STATE_CLASS_MEASUREMENT,
            UNIT_MEGABYTES,
            parent_section="memory",
        ),
        _desc(
            "memory_available_bytes",
            "Memory Available",
            "Memory",
            _megabytes_path("memory", "available_bytes"),
            DEVICE_CLASS_DATA_SIZE,
            STATE_CLASS_MEASUREMENT,
            UNIT_MEGABYTES,
            parent_section="memory",
        ),
        _desc(
            "memory_percent_used",
            "Memory Percent Used",
            "Memory",
            _percent_path("memory", "percent_used"),
            state_class=STATE_CLASS_MEASUREMENT,
            native_unit_of_measurement=UNIT_PERCENT,
            suggested_display_precision=PERCENT_DISPLAY_PRECISION,
            parent_section="memory",
        ),
    ]
    for section, category in (
        ("system", "System"),
        ("cpu", "CPU"),
        ("memory", "Memory"),
        ("disks", "Disk"),
        ("gpu", "GPU"),
    ):
        descriptions.extend(_section_desc(section, category))
    return descriptions


def _section_desc(section: str, category: str) -> list[FleetPulseSensorDescription]:
    return [
        _desc(
            f"{section}_status",
            f"{category} Status",
            category,
            _path(section, "status"),
            DEVICE_CLASS_ENUM,
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
            parent_section=section,
            explanation=True,
            options=("available", "unsupported", "unavailable"),
        ),
        _desc(
            f"{section}_scope",
            f"{category} Scope",
            category,
            _path(section, "scope"),
            DEVICE_CLASS_ENUM,
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
            parent_section=section,
            explanation=True,
            options=("host", "container", "unavailable"),
        ),
        _desc(
            f"{section}_error",
            f"{category} Error",
            category,
            _path(section, "error"),
            entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
            parent_section=section,
            explanation=True,
            optional_string=True,
        ),
    ]


def _cpu_core_descriptions(stats: StatsPayload) -> list[FleetPulseSensorDescription]:
    cores = _mapping(stats.get("cpu")).get("per_core_utilization_percent")
    if not isinstance(cores, list):
        return []

    return [
        _desc(
            f"cpu_core_{index}_utilization_percent",
            f"CPU Core {index} Utilization",
            "CPU",
            _percent_path("cpu", "per_core_utilization_percent", index),
            state_class=STATE_CLASS_MEASUREMENT,
            native_unit_of_measurement=UNIT_PERCENT,
            suggested_display_precision=PERCENT_DISPLAY_PRECISION,
            parent_section="cpu",
        )
        for index in range(len(cores))
    ]


def _disk_descriptions(stats: StatsPayload) -> list[FleetPulseSensorDescription]:
    volumes = _mapping(stats.get("disks")).get("volumes")
    if not isinstance(volumes, list):
        return []

    descriptions: list[FleetPulseSensorDescription] = []
    for index, volume in enumerate(volumes):
        if not isinstance(volume, Mapping):
            continue
        prefix = f"disk_{index}_{mount_slug(volume.get('mount_point'))}"
        disk_name = f"Disk {mount_label(volume.get('mount_point'))}"
        descriptions.extend(
            [
                _desc(
                    f"{prefix}_mount_point",
                    f"{disk_name} Mount Point",
                    "Disk",
                    _path("disks", "volumes", index, "mount_point"),
                    entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
                    parent_section="disks",
                    filter_group_key=prefix,
                    filter_group_label=disk_name,
                ),
                _desc(
                    f"{prefix}_filesystem_type",
                    f"{disk_name} Filesystem Type",
                    "Disk",
                    _path("disks", "volumes", index, "filesystem_type"),
                    DEVICE_CLASS_ENUM,
                    entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
                    parent_section="disks",
                    options=_single_option(volume.get("filesystem_type")),
                    filter_group_key=prefix,
                    filter_group_label=disk_name,
                ),
                _desc(
                    f"{prefix}_total_bytes",
                    f"{disk_name} Total",
                    "Disk",
                    _megabytes_path("disks", "volumes", index, "total_bytes"),
                    DEVICE_CLASS_DATA_SIZE,
                    STATE_CLASS_MEASUREMENT,
                    UNIT_MEGABYTES,
                    parent_section="disks",
                    filter_group_key=prefix,
                    filter_group_label=disk_name,
                ),
                _desc(
                    f"{prefix}_used_bytes",
                    f"{disk_name} Used",
                    "Disk",
                    _megabytes_path("disks", "volumes", index, "used_bytes"),
                    DEVICE_CLASS_DATA_SIZE,
                    STATE_CLASS_MEASUREMENT,
                    UNIT_MEGABYTES,
                    parent_section="disks",
                    filter_group_key=prefix,
                    filter_group_label=disk_name,
                ),
                _desc(
                    f"{prefix}_free_bytes",
                    f"{disk_name} Free",
                    "Disk",
                    _megabytes_path("disks", "volumes", index, "free_bytes"),
                    DEVICE_CLASS_DATA_SIZE,
                    STATE_CLASS_MEASUREMENT,
                    UNIT_MEGABYTES,
                    parent_section="disks",
                    filter_group_key=prefix,
                    filter_group_label=disk_name,
                ),
                _desc(
                    f"{prefix}_percent_used",
                    f"{disk_name} Used Percent",
                    "Disk",
                    _percent_path("disks", "volumes", index, "percent_used"),
                    state_class=STATE_CLASS_MEASUREMENT,
                    native_unit_of_measurement=UNIT_PERCENT,
                    suggested_display_precision=PERCENT_DISPLAY_PRECISION,
                    parent_section="disks",
                    filter_group_key=prefix,
                    filter_group_label=disk_name,
                ),
            ]
        )
        descriptions.extend(
            [
                _desc(
                    f"{prefix}_health_status",
                    f"{disk_name} Health Status",
                    "Disk Health",
                    _path("disks", "volumes", index, "health", "status"),
                    DEVICE_CLASS_ENUM,
                    entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
                    parent_section="disks",
                    options=("ok", "warning", "critical", "unknown"),
                    filter_group_key=prefix,
                    filter_group_label=disk_name,
                ),
                _desc(
                    f"{prefix}_health_temperature_celsius",
                    f"{disk_name} Health Temperature",
                    "Disk Health",
                    _path("disks", "volumes", index, "health", "temperature_celsius"),
                    DEVICE_CLASS_TEMPERATURE,
                    STATE_CLASS_MEASUREMENT,
                    UNIT_CELSIUS,
                    parent_section="disks",
                    filter_group_key=prefix,
                    filter_group_label=disk_name,
                ),
                _desc(
                    f"{prefix}_health_warnings",
                    f"{disk_name} Health Warnings",
                    "Disk Health",
                    _joined_path("disks", "volumes", index, "health", "warnings"),
                    entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
                    parent_section="disks",
                    filter_group_key=prefix,
                    filter_group_label=disk_name,
                ),
            ]
        )
    return descriptions


def _gpu_descriptions(stats: StatsPayload) -> list[FleetPulseSensorDescription]:
    devices = _mapping(stats.get("gpu")).get("devices")
    if not isinstance(devices, list):
        return []

    descriptions: list[FleetPulseSensorDescription] = []
    for index, device in enumerate(devices):
        if not isinstance(device, Mapping):
            continue
        identity = slugify(device.get("model") or device.get("vendor"))
        prefix = f"gpu_{index}_{identity}"
        descriptions.extend(
            [
                _desc(
                    f"{prefix}_vendor",
                    f"GPU {index} Vendor",
                    "GPU",
                    _path("gpu", "devices", index, "vendor"),
                    DEVICE_CLASS_ENUM,
                    entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
                    parent_section="gpu",
                    options=_single_option(device.get("vendor")),
                ),
                _desc(
                    f"{prefix}_model",
                    f"GPU {index} Model",
                    "GPU",
                    _path("gpu", "devices", index, "model"),
                    entity_category=ENTITY_CATEGORY_DIAGNOSTIC,
                    parent_section="gpu",
                    optional_string=True,
                ),
                _desc(
                    f"{prefix}_memory_total_bytes",
                    f"GPU {index} Memory Total",
                    "GPU",
                    _megabytes_path("gpu", "devices", index, "memory_total_bytes"),
                    DEVICE_CLASS_DATA_SIZE,
                    STATE_CLASS_MEASUREMENT,
                    UNIT_MEGABYTES,
                    parent_section="gpu",
                ),
                _desc(
                    f"{prefix}_memory_used_bytes",
                    f"GPU {index} Memory Used",
                    "GPU",
                    _megabytes_path("gpu", "devices", index, "memory_used_bytes"),
                    DEVICE_CLASS_DATA_SIZE,
                    STATE_CLASS_MEASUREMENT,
                    UNIT_MEGABYTES,
                    parent_section="gpu",
                ),
                _desc(
                    f"{prefix}_utilization_percent",
                    f"GPU {index} Utilization",
                    "GPU",
                    _percent_path("gpu", "devices", index, "utilization_percent"),
                    state_class=STATE_CLASS_MEASUREMENT,
                    native_unit_of_measurement=UNIT_PERCENT,
                    suggested_display_precision=PERCENT_DISPLAY_PRECISION,
                    parent_section="gpu",
                ),
                _desc(
                    f"{prefix}_temperature_celsius",
                    f"GPU {index} Temperature",
                    "GPU",
                    _path("gpu", "devices", index, "temperature_celsius"),
                    DEVICE_CLASS_TEMPERATURE,
                    STATE_CLASS_MEASUREMENT,
                    UNIT_CELSIUS,
                    parent_section="gpu",
                ),
            ]
        )
    return descriptions


def _desc(
    key: str,
    name: str,
    category: str,
    value_fn: ValueGetter,
    device_class: str | None = None,
    state_class: str | None = None,
    native_unit_of_measurement: str | None = None,
    entity_category: str | None = None,
    *,
    parent_section: str | None = None,
    explanation: bool = False,
    optional_string: bool = False,
    options: tuple[str, ...] | None = None,
    suggested_display_precision: int | None = None,
    filter_group_key: str | None = None,
    filter_group_label: str | None = None,
) -> FleetPulseSensorDescription:
    return FleetPulseSensorDescription(
        key=key,
        translation_key=key,
        name=name,
        category=category,
        value_fn=value_fn,
        parent_section=parent_section,
        explanation=explanation,
        optional_string=optional_string,
        device_class=device_class,
        state_class=state_class,
        native_unit_of_measurement=native_unit_of_measurement,
        suggested_display_precision=suggested_display_precision,
        entity_category=entity_category,
        options=options,
        filter_group_key=filter_group_key,
        filter_group_label=filter_group_label,
    )


def _path(*parts: str | int) -> ValueGetter:
    def getter(stats: StatsPayload) -> Any:
        current: Any = stats
        for part in parts:
            if isinstance(current, Mapping):
                current = current.get(part)
            elif isinstance(current, list) and isinstance(part, int):
                if part >= len(current):
                    return None
                current = current[part]
            else:
                return None
        return current

    return getter


def _percent_path(*parts: str | int) -> ValueGetter:
    getter = _path(*parts)

    def percentage_getter(stats: StatsPayload) -> Any:
        value = getter(stats)
        if value is None:
            return None
        if isinstance(value, bool):
            return value
        try:
            return round(value, PERCENT_DISPLAY_PRECISION)
        except TypeError:
            return value

    return percentage_getter


def _megabytes_path(*parts: str | int) -> ValueGetter:
    getter = _path(*parts)

    def megabytes_getter(stats: StatsPayload) -> Any:
        value = getter(stats)
        if value is None:
            return None
        return value / 1_000_000

    return megabytes_getter


def _joined_path(*parts: str | int) -> ValueGetter:
    getter = _path(*parts)

    def joined(stats: StatsPayload) -> str | None:
        value = getter(stats)
        if value is None:
            return None
        if isinstance(value, list):
            return "; ".join(str(item) for item in value)
        return str(value)

    return joined


def _timestamp_path(*parts: str | int) -> ValueGetter:
    getter = _path(*parts)

    def timestamp(stats: StatsPayload) -> datetime | None:
        value = getter(stats)
        if not isinstance(value, str) or not value:
            return None
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None

    return timestamp


def _section_status(stats: StatsPayload, section: str) -> str | None:
    value = _mapping(stats.get(section)).get("status")
    return value if isinstance(value, str) else None


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _non_empty(value: Any) -> str | None:
    if isinstance(value, str) and value:
        return value
    return None


def _single_option(value: Any) -> tuple[str, ...] | None:
    if isinstance(value, str) and value:
        return (value,)
    return None
