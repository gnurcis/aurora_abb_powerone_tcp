# Aurora ABB PowerOne Solar PV

Custom integration for Home Assistant to monitor Aurora ABB / PowerOne photovoltaic inverters.

Supports:
- Serial RS485 / USB-RS485 connection
- TCP connection through RS485-to-Ethernet converter

## Installation with HACS

1. Open HACS.
2. Go to Integrations.
3. Click the three dots in the top-right corner.
4. Select Custom repositories.
5. Add this repository URL.
6. Select category: Integration.
7. Install the integration.
8. Restart Home Assistant.

## Configuration

After restart:

Settings → Devices & services → Add integration → Aurora ABB PowerOne Solar PV

Choose:
- Serial
- TCP

For Serial:
- RS485/USB port
- inverter address

For TCP:
- host/IP
- TCP port
- inverter address