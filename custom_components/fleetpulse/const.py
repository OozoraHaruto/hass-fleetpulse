"""Constants for the FleetPulse integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "fleetpulse"
MANUFACTURER = "FleetPulse"
PLATFORMS = ["sensor"]

DEFAULT_PORT = 35338
DEFAULT_SCAN_INTERVAL = timedelta(seconds=30)
DEFAULT_TIMEOUT = 10

CONF_NAME = "name"
CONF_IP = "ip"
CONF_PORT = "port"
CONF_TOKEN = "token"
CONF_SSL = "ssl"

CONF_SENSOR_FILTER_MODE = "sensor_filter_mode"
CONF_SELECTED_SENSOR_GROUP_KEYS = "selected_sensor_group_keys"
CONF_SELECTED_SENSOR_KEYS = "selected_sensor_keys"
FILTER_EXCLUDE = "exclude"
FILTER_INCLUDE = "include"
