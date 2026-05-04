"""Config flow for Aurora ABB PowerOne integration."""

from collections.abc import Mapping
import logging
from typing import TYPE_CHECKING, Any

from aurorapy.client import AuroraError, AuroraSerialClient, AuroraTCPClient
import voluptuous as vol

from homeassistant.components import usb
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import ATTR_SERIAL_NUMBER, CONF_ADDRESS, CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant

from .const import (
    ATTR_FIRMWARE,
    ATTR_MODEL,
    CONF_CONNECTION_TYPE,
    CONNECTION_TYPE_SERIAL,
    CONNECTION_TYPE_TCP,
    DEFAULT_ADDRESS,
    DEFAULT_INTEGRATION_TITLE,
    DEFAULT_TCP_PORT,
    DOMAIN,
    MAX_ADDRESS,
    MIN_ADDRESS,
)

_LOGGER = logging.getLogger(__name__)


def validate_and_connect(
    hass: HomeAssistant, data: Mapping[str, Any]
) -> dict[str, str]:
    """Validate the user input allows us to connect.

    Data has the keys from DATA_SCHEMA with values provided by the user.
    """
    connection_type = data[CONF_CONNECTION_TYPE]
    address = data[CONF_ADDRESS]

    _LOGGER.debug("Initialising connection_type=%s", connection_type)

    ret = {}
    ret["title"] = DEFAULT_INTEGRATION_TITLE

    if connection_type == CONNECTION_TYPE_SERIAL:
        comport = data[CONF_PORT]
        _LOGGER.debug("Initialising com port=%s", comport)
        client = AuroraSerialClient(address, comport, parity="N", timeout=1)

    elif connection_type == CONNECTION_TYPE_TCP:
        host = data[CONF_HOST]
        port = data[CONF_PORT]
        _LOGGER.debug("Initialising TCP host=%s port=%s address=%s", host, port, address)
        client = AuroraTCPClient(ip=host, port=port, address=address)

    else:
        raise ValueError(f"Unknown connection type: {connection_type}")

    try:
        client.connect()
        ret[ATTR_SERIAL_NUMBER] = client.serial_number()
        ret[ATTR_MODEL] = f"{client.version()} ({client.pn()})"
        ret[ATTR_FIRMWARE] = client.firmware(1)
        _LOGGER.debug("Returning device info=%s", ret)

    except AuroraError:
        _LOGGER.warning("Could not connect to device")
        raise

    finally:
        try:
            if connection_type == CONNECTION_TYPE_SERIAL:
                if client.serline.isOpen():
                    client.close()

            elif connection_type == CONNECTION_TYPE_TCP:
                client.close()

        except Exception as error:
            _LOGGER.debug("Error closing client: %s", error)

    return ret


async def async_scan_comports(
    hass: HomeAssistant,
) -> tuple[list[str] | None, str | None]:
    """Find and store available com ports for the GUI dropdown."""
    com_ports = await usb.async_scan_serial_ports(hass)
    com_ports_list = []
    for port in com_ports:
        com_ports_list.append(port.device)
        _LOGGER.debug("COM port option: %s", port.device)
    if len(com_ports_list) > 0:
        return com_ports_list, com_ports_list[0]
    _LOGGER.warning("No com ports found.  Need a valid RS485 device to communicate")
    return None, None


class AuroraABBConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Aurora ABB PowerOne."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialise the config flow."""
        self._com_ports_list: list[str] | None = None
        self._default_com_port: str | None = None
        self._connection_type: str | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a flow initialised by the user."""

        if user_input is not None:
            self._connection_type = user_input[CONF_CONNECTION_TYPE]

            if self._connection_type == CONNECTION_TYPE_SERIAL:
                return await self.async_step_serial()

            elif self._connection_type == CONNECTION_TYPE_TCP:
                return await self.async_step_tcp()

        config_options = {
            vol.Required(
                CONF_CONNECTION_TYPE,
                default=CONNECTION_TYPE_SERIAL,
            ): vol.In(
                {
                    CONNECTION_TYPE_SERIAL: "Seriale",
                    CONNECTION_TYPE_TCP: "TCP",
                }
            ),
        }

        schema = vol.Schema(config_options)

        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_serial(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle serial configuration."""

        errors = {}

        if self._com_ports_list is None:
            result = await async_scan_comports(self.hass)
            self._com_ports_list, self._default_com_port = result
            if self._default_com_port is None:
                return self.async_abort(reason="no_serial_ports")
            if TYPE_CHECKING:
                assert isinstance(self._com_ports_list, list)

        if user_input is not None:
            user_input[CONF_CONNECTION_TYPE] = CONNECTION_TYPE_SERIAL

            try:
                info = await self.hass.async_add_executor_job(
                    validate_and_connect, self.hass, user_input
                )
            except OSError as error:
                if error.errno == 19:
                    errors["base"] = "invalid_serial_port"

            except AuroraError as error:
                if "could not open port" in str(error):
                    errors["base"] = "cannot_open_serial_port"
                elif "No response after" in str(error):
                    errors["base"] = "cannot_connect"
                else:
                    _LOGGER.error(
                        "Unable to communicate with Aurora ABB Inverter at %s: %s %s",
                        user_input[CONF_PORT],
                        type(error),
                        error,
                    )
                    errors["base"] = "cannot_connect"

            else:
                info.update(user_input)
                device_unique_id = info["serial_number"]
                await self.async_set_unique_id(device_unique_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=info["title"], data=info)

        config_options = {
            vol.Required(CONF_PORT, default=self._default_com_port): vol.In(
                self._com_ports_list
            ),
            vol.Required(CONF_ADDRESS, default=DEFAULT_ADDRESS): vol.In(
                range(MIN_ADDRESS, MAX_ADDRESS + 1)
            ),
        }

        schema = vol.Schema(config_options)

        return self.async_show_form(
            step_id="serial",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_tcp(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle TCP configuration."""

        errors = {}

        if user_input is not None:
            user_input[CONF_CONNECTION_TYPE] = CONNECTION_TYPE_TCP

            try:
                info = await self.hass.async_add_executor_job(
                    validate_and_connect, self.hass, user_input
                )

            except OSError:
                errors["base"] = "cannot_connect"

            except AuroraError as error:
                _LOGGER.error(
                    "Unable to communicate with Aurora ABB Inverter at %s:%s: %s %s",
                    user_input[CONF_HOST],
                    user_input[CONF_PORT],
                    type(error),
                    error,
                )
                errors["base"] = "cannot_connect"

            else:
                info.update(user_input)
                device_unique_id = info["serial_number"]
                await self.async_set_unique_id(device_unique_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=info["title"], data=info)

        config_options = {
            vol.Required(CONF_HOST): str,
            vol.Required(CONF_PORT, default=DEFAULT_TCP_PORT): int,
            vol.Required(CONF_ADDRESS, default=DEFAULT_ADDRESS): vol.In(
                range(MIN_ADDRESS, MAX_ADDRESS + 1)
            ),
        }

        schema = vol.Schema(config_options)

        return self.async_show_form(
            step_id="tcp",
            data_schema=schema,
            errors=errors,
        )