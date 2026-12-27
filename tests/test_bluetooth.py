"""Receiving the grill's broadcasts, which come in two halves."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from custom_components.ninja_woodfire.bluetooth import (
    COMPANY_ID,
    NinjaWoodfireScanner,
    extract_halves,
    extract_single_half,
)

HALF1, HALF2 = bytes(range(20)), bytes(range(100, 123))
ADDRESS = "AA:BB:CC:DD:EE:FF"


def ad(payload: bytes, company: int = COMPANY_ID, kind: int = 0xFF) -> bytes:
    data = company.to_bytes(2, "little") + payload
    return bytes([len(data) + 1, kind]) + data


def info(raw: bytes | None = None, md: dict | None = None):
    return SimpleNamespace(raw=raw, manufacturer_data=md)


@pytest.mark.parametrize(
    ("service_info", "both", "single"),
    [
        (info(ad(HALF1) + ad(HALF2)), (HALF1, HALF2), HALF1),
        (info(ad(HALF2) + ad(HALF1)), (HALF1, HALF2), HALF2),
        (info(ad(b"x", kind=0x09) + ad(b"y", company=0x004C) + ad(HALF1)), None, HALF1),
        (info(ad(HALF1) + b"\0\0\0" + ad(HALF2)), None, HALF1),  # zero length ends the data
        # Without raw data: from the dictionary, together or one half.
        (info(md={COMPANY_ID: HALF1 + HALF2}), (HALF1, HALF2), None),
        (info(md={COMPANY_ID: HALF2}), None, HALF2),
        (info(md={COMPANY_ID: b"short"}), None, None),
        (info(), None, None),
    ],
)
def test_halves(service_info, both, single) -> None:
    assert extract_halves(service_info) == both
    assert extract_single_half(service_info) == single


def test_scanner_registers_once_and_passes_on_broadcasts() -> None:
    both, single, unregister = MagicMock(), MagicMock(), MagicMock()
    scanner = NinjaWoodfireScanner(None, ADDRESS, both, single)
    with patch(
        "custom_components.ninja_woodfire.bluetooth.bluetooth.async_register_callback", return_value=unregister
    ) as register:
        scanner.start()
        scanner.start()
        assert register.call_count == 1
        assert register.call_args.args[2]["address"] == ADDRESS

        on_advert = register.call_args.args[1]
        on_advert(info(ad(HALF1) + ad(HALF2)), None)
        both.assert_called_once_with(HALF1, HALF2)
        on_advert(info(ad(HALF1)), None)
        single.assert_called_once_with(HALF1)
        on_advert(info(), None)
        assert both.call_count == single.call_count == 1

        scanner.stop()
        scanner.stop()
        unregister.assert_called_once()
