"""Shared helpers: a simulated grill for Home Assistant integration tests."""

from __future__ import annotations

import asyncio

from collections.abc import Generator
from dataclasses import dataclass, field
from unittest.mock import AsyncMock, patch

import pytest
from Crypto.Cipher import AES

from custom_components.ninja_woodfire.advert_decode import (
    EXTRA_BYTE_WIDTH,
    FINAL_WIDTH,
    HEADER_WIDTHS,
    MAC_WIDTHS,
    PROBE_WIDTHS,
)
from custom_components.ninja_woodfire.crypto import IV_CONST, KEY_CONST

ADDRESS = "AA:BB:CC:DD:EE:FF"


# --------------------------------------------------------------- broadcast


def _encrypt_block(block: bytes) -> bytes:
    return AES.new(KEY_CONST, AES.MODE_CBC, iv=IV_CONST).encrypt(block)


def encrypt_advert_half(plaintext: bytes) -> bytes:
    """Inverse of crypto.decode_advert_half (17..31 bytes)."""
    n = len(plaintext)
    tail = n - 16
    window = _encrypt_block(plaintext[tail:])
    out0 = plaintext[:tail] + window[: 16 - tail]
    return _encrypt_block(out0) + window[16 - tail :]


def _pack(values: list[tuple[int, int]]) -> bytes:
    """LSB-first bit packing, the inverse of advert_decode.read_bits."""
    bits = 0
    offset = 0
    for width, value in values:
        bits |= (value & ((1 << width) - 1)) << offset
        offset += width
    return bits.to_bytes(43, "little")


@dataclass
class GrillBroadcast:
    """Fields of one grill broadcast, by meaning."""

    power: int = 4                # header[2]: 4 on, 3 off, 9 "bye"
    mode: int = 0                 # header[3]
    phase: int = 0                # header[4]: 2 igniting, 3 preheating, 4 cooking, 8 lid open
    progress: int = 0             # header[5]: igniting / preheating dots
    probe_cook: bool = False      # header[7]
    lid_open: bool = False        # header[10]
    woodfire: bool = False        # header[11]
    time_left_s: int = 0          # header[13]
    grill_temp_f: int = 70        # header[14]
    probe1_temp: int = 0          # header[15]
    probe2_temp: int = 0          # header[16]
    add_food: bool = False        # header[17] = 1
    message: int = 0              # header[17]: 6 done, 7 get food, 15/13 probe cook
    time_set_s: int = 0           # header[18]
    target_c: int = 0             # header[19] + high bit in header[9]
    probe1: dict = field(default_factory=dict)  # plugged, active, target, preset
    probe2: dict = field(default_factory=dict)

    def plaintext(self) -> bytes:
        header = [0] * len(HEADER_WIDTHS)
        header[2] = self.power
        header[3] = self.mode
        header[4] = self.phase
        header[5] = self.progress
        header[7] = int(self.probe_cook)
        header[9] = self.target_c >> 8
        header[10] = int(self.lid_open)
        header[11] = int(self.woodfire)
        header[13] = self.time_left_s
        header[14] = self.grill_temp_f
        header[15] = self.probe1_temp
        header[16] = self.probe2_temp
        header[17] = 1 if self.add_food else self.message
        header[18] = self.time_set_s
        header[19] = self.target_c & 0xFF
        values = list(zip(HEADER_WIDTHS, header))
        values += [(w, b) for w, b in zip(MAC_WIDTHS, bytes.fromhex(ADDRESS.replace(":", "")))]
        values.append((EXTRA_BYTE_WIDTH, 0))
        for probe in (self.probe1, self.probe2):
            block = [0] * len(PROBE_WIDTHS)
            block[1] = int(probe.get("plugged", False))
            block[2] = int(probe.get("active", False))
            block[3] = int(probe.get("preset", False))
            block[4] = probe.get("status", 1 if probe.get("preset") else 0)
            block[5] = probe.get("food", 0)
            block[6] = probe.get("doneness", 0)
            block[7] = probe.get("target", 75 if probe.get("preset") else 0)
            block[8] = probe.get("rest", 0)
            values += list(zip(PROBE_WIDTHS, block))
        values.append((FINAL_WIDTH, 0))
        return _pack(values)

    def halves(self) -> tuple[bytes, bytes]:
        plain = self.plaintext()
        return encrypt_advert_half(plain[:20]), encrypt_advert_half(plain[20:])


# --------------------------------------------------------------- fixtures


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(request) -> None:
    """Enable custom integrations for tests that use Home Assistant."""
    if "hass" in request.fixturenames:
        request.getfixturevalue("enable_custom_integrations")


@pytest.fixture
def mock_commands() -> Generator[AsyncMock]:
    """Record Bluetooth commands instead of connecting to a grill."""
    with patch(
        "custom_components.ninja_woodfire.control.NinjaWoodfireControl._run_command_cycle",
        new_callable=AsyncMock,
    ) as cycle:
        yield cycle


@pytest.fixture
def no_scanner() -> Generator[None]:
    """Skip registering the real Bluetooth advertisement callback."""
    with (
        patch("custom_components.ninja_woodfire.bluetooth.NinjaWoodfireScanner.start"),
        patch("custom_components.ninja_woodfire.bluetooth.NinjaWoodfireScanner.stop"),
    ):
        yield


# Newer versions of the Home Assistant test harness call
# asyncio.get_event_loop() in a plain autouse fixture, before pytest-asyncio
# has set up the loop of an async test. Once a test has run no loop is set
# anymore and that call fails. Set a placeholder loop before each test and
# close it afterwards; async tests still run on pytest-asyncio's own loop.
_PLACEHOLDER_LOOP = pytest.StashKey()


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item: pytest.Item) -> None:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    item.stash[_PLACEHOLDER_LOOP] = loop


@pytest.hookimpl(trylast=True)
def pytest_runtest_teardown(item: pytest.Item) -> None:
    loop = item.stash.get(_PLACEHOLDER_LOOP, None)
    if loop is None:
        return
    try:
        current = asyncio.get_event_loop_policy().get_event_loop()
    except RuntimeError:
        current = None
    if current is loop:
        asyncio.set_event_loop(None)
    if not loop.is_closed():
        loop.close()
