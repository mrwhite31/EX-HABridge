"""Manager for interacting with EX-CommandStation EXRAIL signals."""

from __future__ import annotations

import asyncio
import re
from typing import TYPE_CHECKING, Final

from .const import LOGGER
from .excs_exceptions import EXCSConnectionError

if TYPE_CHECKING:
    from .excs_base import EXCSBaseClient

# </> reports the EXRAIL status, including one "RED[201]" line per signal.
# EX-CommandStation does not broadcast signal changes, so this has to be polled.
CMD_EXRAIL_STATUS: Final[str] = "/"
RESP_EXRAIL_STATUS_PREFIX: Final[str] = "* EXRAIL STATUS"
CMD_SET_SIGNAL_FMT: Final[str] = "/ {aspect} {id}"

_RESP_SIGNAL_REGEX: Final[re.Pattern] = re.compile(
    r"^(?P<aspect>RED|AMBER|GREEN)\[(?P<id>\d+)\]", re.MULTILINE
)

# There is no matching reply if EXRAIL is not in use
_STATUS_TIMEOUT: Final[float] = 3.0

SIGNAL_ASPECTS: Final[list[str]] = ["red", "amber", "green"]


def parse_signals(response: str) -> dict[int, str]:
    """Extract {signal id: aspect} from an EXRAIL status response."""
    return {
        int(match["id"]): match["aspect"].lower()
        for match in _RESP_SIGNAL_REGEX.finditer(response)
    }


class EXCSSignalsManager:
    """Manager for EX-CommandStation signals."""

    def __init__(self, client: EXCSBaseClient) -> None:
        """Initialize the signals manager."""
        self.client = client
        self.signals: dict[int, str] = {}
        self._lock = asyncio.Lock()

    async def get_signals(self) -> dict[int, str]:
        """Request the aspects of all signals from the EX-CommandStation."""
        # Responses are matched by prefix, so only one request at a time
        async with self._lock:
            if not self.client.connected:
                msg = "Not connected to EX-CommandStation"
                raise EXCSConnectionError(msg)
            # An awaited response is not dispatched as a push message, which
            # keeps the polling invisible to the other entities
            async with asyncio.timeout(_STATUS_TIMEOUT):
                response = await self.client.await_command_response(
                    CMD_EXRAIL_STATUS, RESP_EXRAIL_STATUS_PREFIX
                )
        self.signals = parse_signals(response)
        return self.signals

    async def set_signal(self, signal_id: int, aspect: str) -> None:
        """Set a signal to one of SIGNAL_ASPECTS."""
        LOGGER.debug("Setting signal %d to %s", signal_id, aspect)
        await self.client.send_command(
            CMD_SET_SIGNAL_FMT.format(aspect=aspect.upper(), id=signal_id)
        )
