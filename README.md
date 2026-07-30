# FleetPulse for Home Assistant

FleetPulse is a HACS-installable Home Assistant custom integration that turns a
FleetPulse `GET /v1/stats` telemetry snapshot into read-only sensor entities.

## Installation With HACS

1. In HACS, open **Integrations**.
2. Choose **Custom repositories**.
3. Add this repository URL and select **Integration** as the category.
4. Install **FleetPulse**.
5. Restart Home Assistant.

## Setup

In Home Assistant, go to **Settings > Devices & services > Add integration** and
search for **FleetPulse**. The setup form requires:

- **Name**: a friendly connection name, such as `Server Room`.
- **IP address or host**: the FleetPulse agent host.
- **Port**: defaults to `35338`.
- **Bearer token**: the token configured for FleetPulse.
- **Use HTTPS**: enable when the agent is served over TLS.

Setup validates `GET /v1/stats` before creating a config entry, device, or
sensors. The integration stores the token in the Home Assistant config entry and
redacts it from integration errors.

## Sensors

FleetPulse creates sensors for scalar values in the stats payload, including:

- API timestamp and schema version.
- Target hostname, platform, architecture, and machine ID.
- System status, scope, uptime, and load averages.
- CPU model, core count, total utilization, and per-core utilization.
- Memory total, used, free, available values in MB, and percent used.
- Disk status plus per-volume capacity, usage, filesystem, and health values.
- GPU status plus per-device vendor, model, memory, utilization, and temperature.

Entity unique IDs are based on the stable FleetPulse target identity and sensor
key, not the editable connection name. Suggested entity IDs use the form
`sensor.fleetpulse_<connection_name>_<sensor_key>`.

## Sensor Filtering

Open the integration options to edit sensor filtering:

- **exclude**: show every discovered sensor except selected ignored sensors.
- **include**: show only selected sensors.
- **selected sensor groups**: hide every sensor in a discovered group, such as
  all metrics for one disk mount point.

Newly discovered sensors appear automatically in `exclude` mode. In `include`
mode, newly discovered sensors stay hidden until selected. Saved stale sensor
keys and group keys remain in the options data so switching modes does not erase
preferences.

## Troubleshooting

**Could not connect**: Check the FleetPulse host, port, protocol, and firewall.

**Invalid token**: Confirm the bearer token matches the FleetPulse agent
configuration.

**Missing sensors**: The integration only creates sensors for fields present in a
successful stats snapshot. `null`, missing values, and unavailable collector
sections make the affected sensors unavailable.

**Unsupported collectors**: Unsupported sections still expose status and scope
sensors so dashboards can explain why detailed values are unavailable.

FleetPulse entities are read-only sensors. The integration does not control or
mutate the FleetPulse agent.
