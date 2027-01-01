"""Select platform for EX-CommandStation direction and signal control."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, LOGGER
from .coordinator import SignalsUpdateCoordinator
from .entity import EXCSEntity, EXCSRosterEntity
from .roster import EXCSLocoDirection, EXCSRosterEntry
from .signals_manager import SIGNAL_ASPECTS

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .coordinator import LocoUpdateCoordinator
    from .excs_client import EXCSClient

from .excs_client import EXCSError

DIRECTION_FORWARD: Final[str] = str(EXCSLocoDirection.FORWARD)
DIRECTION_REVERSE: Final[str] = str(EXCSLocoDirection.REVERSE)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the EX-CommandStation select platform."""
    data = hass.data[DOMAIN][entry.entry_id]
    client = data["client"]
    coordinators = data["coordinators"]

    # Add locomotive direction select entities
    entities = []
    for loco in client.roster_entries:
        coordinator = coordinators[loco.id]
        entities.append(LocoDirectionSelect(client, coordinator, loco))

    # Add signal select entities
    if client.signals:
        signals_coordinator = SignalsUpdateCoordinator(hass, client)
        entities.extend(
            SignalSelect(client, signals_coordinator, signal_id)
            for signal_id in client.signals
        )

    if entities:
        async_add_entities(entities)


class LocoDirectionSelect(EXCSRosterEntity, SelectEntity):
    """Representation of a locomotive direction control."""

    def __init__(
        self,
        client: EXCSClient,
        coordinator: LocoUpdateCoordinator,
        loco: EXCSRosterEntry,
    ) -> None:
        """Initialize the locomotive direction select entity."""
        super().__init__(client, coordinator, loco)
        self._attr_name = "Direction"

        # Set entity properties
        self.entity_description = SelectEntityDescription(
            key=f"direction_{loco.id}",
            icon="mdi:swap-horizontal-bold",
        )
        self._attr_unique_id = f"{client.entry_id}_direction_{loco.id}"

        # Define available options
        self._attr_options = [DIRECTION_FORWARD, DIRECTION_REVERSE]

    @property
    def extra_state_attributes(self) -> dict:
        """Return the additional state attributes of the select entity."""
        return {"dcc_id": self._loco.id}

    @property
    def current_option(self) -> str:
        """Return the current direction as a string."""
        return str(self._loco.direction)

    async def async_select_option(self, option: str) -> None:
        """Set the locomotive direction."""
        try:
            if option == DIRECTION_FORWARD:
                await self._client.send_command(
                    self._loco.set_direction_cmd(EXCSLocoDirection.FORWARD)
                )
            elif option == DIRECTION_REVERSE:
                await self._client.send_command(
                    self._loco.set_direction_cmd(EXCSLocoDirection.REVERSE)
                )
            else:
                LOGGER.error("Invalid direction option: %s", option)
        except EXCSError:
            # Handle the error if needed
            LOGGER.exception(
                "Failed to set direction %s for loco %d", option, self._loco.id
            )


class SignalSelect(CoordinatorEntity[SignalsUpdateCoordinator], SelectEntity):
    """Representation of a signal with the aspects red, amber and green."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:traffic-light"
    _attr_options = SIGNAL_ASPECTS
    _attr_translation_key = "signal"

    def __init__(
        self,
        client: EXCSClient,
        coordinator: SignalsUpdateCoordinator,
        signal_id: int,
    ) -> None:
        """Initialize the signal select entity."""
        super().__init__(coordinator)
        self._client = client
        self._signal_id = signal_id
        self._attr_name = f"Signal {signal_id}"
        self._attr_unique_id = f"{client.entry_id}_signal_{signal_id}"
        self._attr_device_info = EXCSEntity(client).device_info
        self._attr_extra_state_attributes = {"dcc_id": signal_id}

    @property
    def available(self) -> bool:
        """Return True if the signal is known to the connected CommandStation."""
        return super().available and self._signal_id in self.coordinator.data

    @property
    def current_option(self) -> str | None:
        """Return the current aspect."""
        return self.coordinator.data.get(self._signal_id)

    async def async_select_option(self, option: str) -> None:
        """Set the aspect and read it back."""
        try:
            await self._client.signals_manager.set_signal(self._signal_id, option)
        except EXCSError as err:
            msg = f"Failed to set signal {self._signal_id} to {option}: {err}"
            raise HomeAssistantError(msg) from err
        await self.coordinator.async_refresh()
