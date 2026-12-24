"""Tests for the pure-Python GATT command crypto (gatt_crypto).

Synthetic data only — no real device MAC or captures (the KDF is a pure function
of the MAC, so a fake MAC + round-trips fully exercise the logic). The
byte-for-byte validation against real captured traffic lives in the local,
gitignored RE tooling / docs, not here.
"""

from __future__ import annotations

import pytest
from Crypto.Cipher import AES

from custom_components.ninja_woodfire import gatt_crypto as gc

FAKE_MAC = bytes.fromhex("001122334455")


def _decrypt_write(mac: bytes, ciphertext: bytes) -> bytes:
    """De-veiled plaintext of an app->device write (test helper)."""
    key, iv = gc.encrypt_key_iv(mac)
    return gc._xor_veil(AES.new(key, AES.MODE_CBC, iv=iv).decrypt(ciphertext))


def _make_broadcast(mac: bytes, counter: bytes, payload: bytes) -> bytes:
    """Inverse of decode_broadcast: synthesize a 64-byte device->app message."""
    flat = (
        b"\xaa\xbb\xcc\xdd"            # nonce
        + gc.MAGIC
        + counter
        + b"\x00\x00\x00\x00"          # ciphermode (device sends 0)
        + bytes([len(payload)])
        + payload
    ).ljust(64, b"\x00")
    key, iv = gc.decrypt_key_iv(mac)
    return AES.new(key, AES.MODE_CBC, iv=iv).encrypt(gc._xor_veil(flat))


def test_kdf_deterministic_and_shaped() -> None:
    slots = gc.kdf(FAKE_MAC)
    assert len(slots) == 6
    for key, iv in slots:
        assert len(key) == 32
        assert len(iv) == 16
    assert gc.kdf(FAKE_MAC) == slots  # deterministic
    with pytest.raises(ValueError):
        gc.kdf(b"\x00" * 5)  # wrong length


def test_mac_bytes_from_address() -> None:
    assert gc.mac_bytes_from_address("00:11:22:33:44:55") == FAKE_MAC
    assert gc.mac_bytes_from_address("00-11-22-33-44-55") == FAKE_MAC
    with pytest.raises(ValueError):
        gc.mac_bytes_from_address("not-a-mac")
    with pytest.raises(ValueError):
        gc.mac_bytes_from_address("00:11:22")  # too short (a macOS UUID would also fail)


def test_decode_broadcast_extracts_counter_and_payload() -> None:
    counter = bytes.fromhex("deadbeef")
    payload = b"\x0c\x26synthetic-state"
    ct = _make_broadcast(FAKE_MAC, counter, payload)
    header = gc.decode_broadcast(ct, FAKE_MAC)
    assert header is not None
    assert header["counter"] == counter
    assert header["payload"] == payload


def test_decode_broadcast_rejects_foreign_or_short() -> None:
    assert gc.decode_broadcast(b"\x00" * 64, FAKE_MAC) is None  # no magic
    assert gc.decode_broadcast(b"\x00" * 16, FAKE_MAC) is None  # too short


def test_build_cook_command_echoes_counter_and_fields() -> None:
    counter = bytes.fromhex("11223344")
    ct = gc.build_cook_command(
        FAKE_MAC, counter, mode=7, temp_c=63, seconds=21600, woodfire=True
    )
    assert len(ct) == 48
    rec = _decrypt_write(FAKE_MAC, ct)
    assert rec[4:8] == gc.MAGIC
    assert rec[8:12] == counter              # the live counter is echoed verbatim
    assert rec[16] == 23                      # length 0x17
    payload = rec[17 : 17 + 23]
    assert payload[0] == 10                   # bt_data_type = cook
    assert payload[2] == 7                    # mode
    assert payload[3] == 1                    # woodfire flag
    assert int.from_bytes(payload[4:6], "little") == 63
    assert int.from_bytes(payload[6:10], "little") == 21600


def test_build_auth_write_fields() -> None:
    ct = gc.build_auth_write(FAKE_MAC)
    assert len(ct) == 48
    rec = _decrypt_write(FAKE_MAC, ct)
    assert rec[4:8] == gc.MAGIC
    assert rec[8:12] == b"\x00\x00\x00\x00"   # fresh session
    assert rec[16] == 23
    assert rec[17] == 16                       # bt_data_type = auth


def test_counter_read_from_broadcast_is_what_gets_echoed() -> None:
    """End-to-end of the mechanism: the counter decoded from a broadcast is
    exactly the value a subsequent cook command carries."""
    counter = bytes.fromhex("a1b2c3d4")
    broadcast = _make_broadcast(FAKE_MAC, counter, b"\x0c\x26state")
    header = gc.decode_broadcast(broadcast, FAKE_MAC)
    assert header is not None
    cmd = gc.build_cook_command(
        FAKE_MAC, header["counter"], mode=1, temp_c=100, seconds=600
    )
    assert _decrypt_write(FAKE_MAC, cmd)[8:12] == counter


def test_nonce_and_padding_are_random_each_call() -> None:
    """Two identical commands differ (fresh nonce+padding) but decode the same."""
    counter = bytes.fromhex("00000000")
    a = gc.build_cook_command(FAKE_MAC, counter, mode=7, temp_c=50, seconds=60)
    b = gc.build_cook_command(FAKE_MAC, counter, mode=7, temp_c=50, seconds=60)
    assert a != b
    ra, rb = _decrypt_write(FAKE_MAC, a), _decrypt_write(FAKE_MAC, b)
    assert ra[4:40] == rb[4:40]  # magic..payload identical; nonce(0:4)+pad(40:) differ


def test_probe_targets_in_cook_command() -> None:
    """Probe bytes as live confirmed: manual 60 °C on probe 1, Beef Medium 5 on probe 2."""
    from custom_components.ninja_woodfire.gatt_crypto import ProbeCommand

    ct = gc.build_cook_command(
        FAKE_MAC, b"\x01\x02\x03\x04", mode=5, temp_c=150, seconds=1500,
        probes=(ProbeCommand(target_c=60), ProbeCommand(target_c=53, preset=True, food=1, doneness=4)),
    )
    payload = _decrypt_write(FAKE_MAC, ct)[17 : 17 + 23]
    assert payload[10:16].hex() == "3c0000000001"
    assert payload[16:22].hex() == "350001010401"
    assert payload[22] == 0


def test_no_probe_target_is_all_zero() -> None:
    ct = gc.build_cook_command(FAKE_MAC, b"\x01\x02\x03\x04", mode=5, temp_c=150, seconds=1500)
    assert _decrypt_write(FAKE_MAC, ct)[17 + 10 : 17 + 23] == bytes(13)


def test_skip_preheat_is_payload_byte_22() -> None:
    """Live confirmed 24-12-2026: byte 22 = 1 ends the preheat."""
    ct = gc.build_cook_command(FAKE_MAC, b"\x01\x02\x03\x04", mode=5, temp_c=160, seconds=600, skip_preheat=True)
    assert _decrypt_write(FAKE_MAC, ct)[17 : 17 + 23].hex() == "0a000500a0005802000000000000000000000000000001"
