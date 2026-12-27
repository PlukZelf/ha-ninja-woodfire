"""Diagnostics never contain the grill's MAC address."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from custom_components.ninja_woodfire.advert_decode import decode
from custom_components.ninja_woodfire.diagnostics import async_get_config_entry_diagnostics
from custom_components.ninja_woodfire.protocol import NinjaState

MAC = bytes.fromhex("aabbccddeeff")


def test_diagnostics_mask_the_mac() -> None:
    plaintext = bytes(range(20)) + MAC + bytes(range(17))
    assert len(plaintext) == 43
    assert decode(plaintext)["mac_bytes"] == list(MAC)
    state = NinjaState(raw_indicate=plaintext, raw_notify=b"\x01" * 43)
    coordinator = SimpleNamespace(data=state, connect_enabled=True, is_recently_seen=True)
    entry = SimpleNamespace(runtime_data=coordinator)

    diag = asyncio.run(async_get_config_entry_diagnostics(None, entry))

    text = repr(diag).lower()
    assert "aa bb cc dd ee ff" not in text
    assert "aabbccddeeff" not in text
    assert str(list(MAC)) not in text
    assert diag["decoded_fields"]["mac_bytes"] == "**REDACTED**"
    assert "** ** ** ** ** **" in diag["decoded_plaintext_hex"]
    assert "raw_encrypted_hex" not in diag


def test_diagnostics_without_data() -> None:
    entry = SimpleNamespace(runtime_data=SimpleNamespace(data=None))
    assert asyncio.run(async_get_config_entry_diagnostics(None, entry)) == {"error": "No data available yet"}
