"""Shared dbus-next plumbing for the xdg-desktop-portal.

The portal answers every method that shows UI or does slow work through a
Request object: the method returns a request handle, and the actual answer
arrives as a ``Response(code, results)`` signal on that handle's path.
"""

from __future__ import annotations

import asyncio
import os
import re
from typing import Any

from dbus_next import Message, MessageType, Variant
from dbus_next.aio import MessageBus
from dbus_next.introspection import Node

PORTAL = "org.freedesktop.portal.Desktop"
OBJECT = "/org/freedesktop/portal/desktop"
REQUEST = "org.freedesktop.portal.Request"


class PortalError(RuntimeError):
    """The portal refused or did not answer; the message says what."""


def result_string(results: dict, name: str) -> str | None:
    """A string result value (Variant-unwrapped), or None when absent/empty."""
    value = results.get(name) if results else None
    if isinstance(value, Variant):
        value = value.value
    return str(value) if value else None


async def introspect(bus: MessageBus, name: str, path: str) -> Node:
    """Introspect over raw D-Bus and repair names dbus-next rejects.

    xdg-desktop-portal exports properties whose names contain '-' (e.g.
    power-saver-enabled), which are not valid D-Bus member names.
    """
    reply = await bus.call(
        Message(
            destination=name,
            path=path,
            interface="org.freedesktop.DBus.Introspectable",
            member="Introspect",
        )
    )
    xml = re.sub(
        r'name="([A-Za-z0-9_-]+)"',
        lambda match: f'name="{match.group(1).replace("-", "_")}"',
        reply.body[0],
    )
    return Node.parse(xml)


class PortalConnection:
    """One session-bus connection with Request/Response tracking."""

    def __init__(self, bus: MessageBus):
        self.bus = bus
        self._responses: asyncio.Queue = asyncio.Queue()
        self._token = 0

    @classmethod
    async def connect(cls) -> "PortalConnection":
        bus = await MessageBus().connect()
        conn = cls(bus)
        bus.add_message_handler(conn._on_message)
        await bus.call(
            Message(
                destination="org.freedesktop.DBus",
                path="/org/freedesktop/DBus",
                interface="org.freedesktop.DBus",
                member="AddMatch",
                signature="s",
                body=[f"type='signal',interface='{REQUEST}',member='Response'"],
            )
        )
        return conn

    def disconnect(self) -> None:
        self.bus.disconnect()

    async def proxy(self, name: str = PORTAL, path: str = OBJECT):
        introspection = await introspect(self.bus, name, path)
        return self.bus.get_proxy_object(name, path, introspection)

    def next_token(self) -> str:
        self._token += 1
        return f"freefall_{os.getpid()}_{self._token}"

    async def request(
        self,
        iface: Any,
        method: str,
        *args: Any,
        options: dict | None = None,
        timeout_s: float = 300.0,
    ) -> dict:
        """Call a Request-answering portal method and return its results.

        The 300 s default is for interactive calls where a human must answer
        a GNOME consent dialog; pass a short ``timeout_s`` for
        non-interactive calls (see observe.SCREENSHOT_TIMEOUT_S).
        """
        token = self.next_token()
        opts = dict(options or {})
        opts["handle_token"] = Variant("s", token)
        await getattr(iface, f"call_{method}")(*args, opts)
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout_s
        while True:
            remaining = deadline - loop.time()
            if remaining <= 0:
                raise PortalError(f"no answer for {method} within {timeout_s:.0f} s")
            try:
                path, code, results = await asyncio.wait_for(self._responses.get(), remaining)
            except asyncio.TimeoutError:
                raise PortalError(f"no answer for {method} within {timeout_s:.0f} s") from None
            if not path.endswith("/" + token):
                continue  # a late answer to an earlier request
            if code != 0:
                raise PortalError(f"{method} failed: response {code} (1 = cancelled, 2 = error)")
            return results

    def _on_message(self, msg: Any) -> bool:
        if (
            msg.message_type == MessageType.SIGNAL
            and msg.interface == REQUEST
            and msg.member == "Response"
        ):
            code, results = msg.body
            self._responses.put_nowait((msg.path, code, results))
            return True
        return False
