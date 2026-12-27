"""The Bluetooth connection for one command, against a simulated grill.

The simulated grill hands out a counter after the auth message, like the real
one, and decrypts what it receives.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from Crypto.Cipher import AES

from custom_components.ninja_woodfire import control as control_module
from custom_components.ninja_woodfire import gatt_crypto as gc
from custom_components.ninja_woodfire.const import STOP_MODE
from custom_components.ninja_woodfire.control import ControlNotReady, NinjaWoodfireControl
from custom_components.ninja_woodfire.protocol import NinjaState

ADDRESS = "00:11:22:33:44:55"
MAC = gc.mac_bytes_from_address(ADDRESS)
COUNTER = bytes.fromhex("a1b2c3d4")


class FakeGrill:
    """A connected Bluetooth client with the grill at the other end."""

    def __init__(self, *, answers=True, notify_fails=False, disconnect_fails=False, write_error=None):
        self.answers = answers
        self.notify_fails = notify_fails
        self.disconnect_fails = disconnect_fails
        self.write_error = write_error
        self.callbacks = []
        self.received: list[bytes] = []
        self.disconnected = False

    async def start_notify(self, uuid, on_data):
        if self.notify_fails and uuid == control_module.GATT_NOTIFY_UUID:
            raise OSError("no such characteristic")
        self.callbacks.append(on_data)

    async def write_gatt_char(self, uuid, data, response):
        assert uuid == control_module.GATT_WRITE_UUID and response is True
        if self.write_error:
            raise self.write_error
        key, iv = gc.encrypt_key_iv(MAC)
        self.received.append(gc._xor_veil(AES.new(key, AES.MODE_CBC, iv=iv).decrypt(data)))
        if self.answers and len(self.received) == 1:
            header = b"\x01\x02\x03\x04" + gc.MAGIC + COUNTER + bytes(4) + bytes([23])
            key, iv = gc.decrypt_key_iv(MAC)
            message = AES.new(key, AES.MODE_CBC, iv=iv).encrypt(gc._xor_veil(header.ljust(64, b"\0")))
            self.callbacks[0](None, bytearray(b"noise"))  # not a grill message: ignored
            self.callbacks[0](None, bytearray(message))

    async def disconnect(self):
        self.disconnected = True
        if self.disconnect_fails:
            raise OSError("already gone")


def send(grill: FakeGrill | None, action="start", address=ADDRESS):
    """Run one command; the grill is None when no adapter can connect to it."""
    state = NinjaState(state="Idle" if action == "start" else "Cooking", cook_mode_index=0 if action == "start" else 5)
    coordinator = SimpleNamespace(address=address, data=state, is_recently_seen=True)
    control = NinjaWoodfireControl(hass=None, coordinator=coordinator)

    async def connect(_client_class, _device, _address):
        return grill

    async def go():
        if action == "start":
            await control.async_start_cook(mode=5, temp_c=180, minutes=25, woodfire=True)
        else:
            await control.async_stop_cook()

    with (
        patch("homeassistant.components.bluetooth.async_ble_device_from_address", return_value=grill and object()),
        patch("bleak_retry_connector.establish_connection", connect),
        patch.object(control_module, "CONTROL_COUNTER_TIMEOUT", 0.05),
    ):
        asyncio.run(go())


def cook_fields(message: bytes) -> dict:
    payload = message[17:40]
    return {
        "counter": message[8:12],
        "mode": payload[2],
        "woodfire": payload[3],
        "temp": int.from_bytes(payload[4:6], "little"),
        "seconds": int.from_bytes(payload[6:10], "little"),
    }


@pytest.mark.parametrize("options", [{}, {"notify_fails": True}, {"disconnect_fails": True}])
def test_command_reaches_the_grill(options) -> None:
    grill = FakeGrill(**options)
    send(grill)
    auth, cook = grill.received
    assert auth[4:8] == cook[4:8] == gc.MAGIC
    assert auth[8:12] == bytes(4)
    # The counter the grill handed out is echoed.
    assert cook_fields(cook) == {"counter": COUNTER, "mode": 5, "woodfire": 1, "temp": 180, "seconds": 1500}
    assert grill.disconnected


def test_stop_reaches_the_grill() -> None:
    grill = FakeGrill()
    send(grill, "stop")
    assert cook_fields(grill.received[1]) == {"counter": COUNTER, "mode": STOP_MODE, "woodfire": 0, "temp": 0, "seconds": 0}


def test_no_command_without_the_challenge() -> None:
    grill = FakeGrill(answers=False)
    with pytest.raises(ControlNotReady, match="challenge"):
        send(grill)
    assert len(grill.received) == 1 and grill.disconnected


def test_no_adapter_that_can_connect() -> None:
    with pytest.raises(ControlNotReady, match="No Bluetooth adapter"):
        send(None)


@pytest.mark.parametrize(
    ("error", "message"), [(TimeoutError(), "Timed out"), (OSError("link lost"), "Bluetooth command failed: link lost")]
)
def test_bluetooth_errors_are_reported(error, message) -> None:
    grill = FakeGrill(write_error=error)
    with pytest.raises(ControlNotReady, match=message):
        send(grill)
    assert grill.disconnected


def test_address_that_is_not_a_mac() -> None:
    with pytest.raises(ControlNotReady, match="not a MAC"):
        send(FakeGrill(), address="0011223344556677")
