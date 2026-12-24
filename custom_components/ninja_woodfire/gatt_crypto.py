"""Pure-Python GATT command crypto for the Ninja Woodfire (app->device writes
and device->app broadcasts).

Vendored from the validated reverse-engineering tooling (tools/session_kdf_port.py
+ tools/decode_bt_command.py). Like crypto.py (the advertisement channel), this
ships the recovered algorithm constants so end users need no .so / phone / Frida.

What it provides
----------------
* ``kdf(mac)`` — the AES-based key-derivation function (FUN_002309ac). Slot 4 is
  the app->device encrypt key/IV; slot 3 is the device->app decrypt key/IV. Both
  are a pure function of the device's 6-byte MAC (live-confirmed, see
  docs/crypto-status.md).
* ``decode_broadcast(ct, mac)`` — decode an inbound broadcast/state message and
  expose its 17-byte header, crucially the per-connection **counter**.
* ``build_auth_write(mac)`` / ``build_cook_command(mac, counter, ...)`` — build
  the two outbound 48-byte writes of a command cycle.

The command mechanism (the 23 Dec 2026 breakthrough; see docs/crypto-status.md):
the grill issues a fresh per-connection **counter** in the header of every
message it broadcasts. A command (write2) is only accepted if it **echoes that
live counter**. Every pre-23-Dec attempt failed because it reused a stale
counter. This module reads the live counter (``decode_broadcast``) and echoes it
(``build_cook_command(..., counter=...)``), which is fully offline-computable.

Wire format of a 48-byte message (after AES-CBC decrypt, before de-veil):
    bytes 0-3   random nonce (NOT touched by the XOR veil)
    bytes 4-7   magic 0x019f6b4d  (little-endian 4d 6b 9f 01), device-constant
    bytes 8-11  counter   (device-issued per connection; write2 echoes it)
    bytes 12-15 ciphermode (app-side bookkeeping; grill does not validate it)
    byte  16    payload length (0x17 = 23 for auth and cook messages)
    bytes 17..  payload
    tail        random padding to 48 (writes) / message end (broadcasts)
The whole buffer past byte 3 is self-XOR-veiled: buf[i] ^= buf[i & 3] for i>=4
(self-inverse, so the same transform applies and removes it).

Do NOT modify the algorithm or constants.
"""

from __future__ import annotations

from dataclasses import dataclass

import os

from Crypto.Cipher import AES

# --- 384-byte round-constant table (48 x 8-byte LE words, index order) -------
_TABLE_WORDS = [
    0x81342011939a948c, 0x24923539727f3ff4, 0x839ee1d69b52ae72, 0x8d1e94c6613004a3,
    0x053a2ace7b6867f8, 0xa89e6f87ff13e6bb, 0x0706050403020100, 0x0f0e0d0c0b0a0908,
    0x9be6f140ec6e1720, 0x3f3258c18bb8c59c, 0xa852170ef1b056e0, 0x65f7d585ae26ec52,
    0x52f1ee80aff42063, 0x375f8bae42c2c3e2, 0x0706050403020100, 0x0f0e0d0c0b0a0908,
    0x57264fd4ce76bcf0, 0x97360e30e05818ab, 0x91211e384c244930, 0xccdade9ad28ca007,
    0x89d95d2a09a284a2, 0x289f02d2aef20f78, 0x0706050403020100, 0x0f0e0d0c0b0a0908,
    0xb349e690f70d202c, 0xd87f5d941c857685, 0xc43b3a845eecab1b, 0x8b8f3c340f5c839b,
    0x81cffa8bb18202cb, 0x6181ab9356a81a4f, 0x0706050403020100, 0x0f0e0d0c0b0a0908,
    0xdd47b4d4efa411ef, 0xecff892ed3a981e3, 0x9d0c121df897c791, 0xb13ee663002fcc52,
    0x184f80c4ea503f87, 0x5b0cb184131ae751, 0x0706050403020100, 0x0f0e0d0c0b0a0908,
    0xc0c263e2a97738f6, 0x3f31807663f3428d, 0xdbbc775c2203862f, 0x87ef2087a7782eb0,
    0xea607af18df1707f, 0xc1c9f0f356099340, 0x0706050403020100, 0x0f0e0d0c0b0a0908,
]


def _words_to_bytes(words: list[int]) -> bytes:
    return b"".join(w.to_bytes(8, "little") for w in words)


_TABLE = _words_to_bytes(_TABLE_WORDS)
_CONST32 = _words_to_bytes(
    [0xaf10698a792e3bb2, 0xbf194a022a2208fa, 0xc1f4cb00ed775a6c, 0xc8ef908ec31be1a2]
)
_CONST16 = _words_to_bytes([0x0c152485ad131018, 0x5e6ec60710979cd0])
_SLOT0_32 = _words_to_bytes(
    [0x6193b27c10bb08eb, 0x6c2f1dee3dfd3685, 0x538facbf88d8c3db, 0x7e191f0f22049783]
)
_SLOT0_16 = _words_to_bytes([0xfd68840781a29c53, 0x5b42bee11a591e90])
_SLOT5_32 = _words_to_bytes(
    [0x4b6d7683e5d95ed0, 0x66a4bbc252e3001f, 0x383a2f20ffd6e3f7, 0xe8b531b644be749e]
)
_SLOT5_16 = _words_to_bytes([0xe7b9f1d3f7e4336a, 0xc38b8d191ed0f29d])

MAGIC = bytes.fromhex("4d6b9f01")

# bt_data_type values
_BT_DATA_TYPE_AUTH = 16   # write1 ("auth"/hello) payload marker
_BT_DATA_TYPE_COOK = 10   # write2 cook-command payload marker

_MSG_LEN = 48
_HEADER_LEN = 17
_PAYLOAD_LEN = 23         # length byte 0x17 for both auth and cook messages

# Known-good ciphermode (session-id) from a real captured cycle. The grill does
# not validate this field (it sends ciphermode=0 in its own broadcasts and the
# app uses varying values that all work); reused here verbatim. See
# docs/crypto-status.md "ciphermode".
DEFAULT_CIPHERMODE = bytes.fromhex("ec218f6a")


def kdf(mac_bytes: bytes) -> list[tuple[bytes, bytes]]:
    """Return the 6-slot (key32, iv16) array for a raw 6-byte MAC.

    Slots 1..4 are genuinely input-dependent; slots 0 and 5 are fixed. Slot 4 =
    app->device encrypt key/IV, slot 3 = device->app decrypt key/IV.
    """
    if len(mac_bytes) != 6:
        raise ValueError("kdf expects exactly 6 MAC bytes")

    checksum = 0
    for i in range(32):
        b = mac_bytes[i % 6]
        c = _CONST32[i]
        checksum = (checksum + b + b * c) & 0xFFFFFFFF

    slots: list[tuple[bytes, bytes] | None] = [None] * 6
    slots[0] = (_SLOT0_32, _SLOT0_16)
    slots[5] = (_SLOT5_32, _SLOT5_16)

    for r in range(1, 5):
        base = r * 0x40
        state_a = bytearray(32)
        state_b = bytearray(16)
        i_var14 = (r * (checksum // 3)) & 0xFFFFFFFF
        for i in range(32):
            i_var14 = (i_var14 + r + 4) & 0xFFFFFFFF
            c_var6 = (i_var14 + i * r) & 0xFF
            val = (mac_bytes[i % 6] + c_var6) & 0xFF
            state_a[i] = val ^ _TABLE[base + i]
            if i < 16:
                state_b[i] = val ^ _TABLE[base + 0x20 + i]
        key32 = bytes(state_a)
        iv16 = bytes(state_b)
        out32 = AES.new(key32, AES.MODE_CBC, iv=iv16).encrypt(_CONST32)
        out16 = AES.new(key32, AES.MODE_CBC, iv=iv16).encrypt(_CONST16)
        slots[r] = (out32, out16)

    return slots  # type: ignore[return-value]


def mac_bytes_from_address(address: str) -> bytes:
    """Convert an 'AA:BB:..' BLE address to the raw 6 MAC bytes the KDF needs.

    Raises ValueError if the address is not a 6-byte colon-hex MAC (e.g. a
    macOS/CoreBluetooth per-app UUID, which cannot derive the key).
    """
    raw = bytes.fromhex(address.replace(":", "").replace("-", ""))
    if len(raw) != 6:
        raise ValueError(f"not a 6-byte MAC address: {address!r}")
    return raw


def _xor_veil(buf: bytes) -> bytes:
    r = buf[0:4]
    out = bytearray(r)
    for i in range(4, len(buf)):
        out.append(buf[i] ^ r[i & 3])
    return bytes(out)


def encrypt_key_iv(mac_bytes: bytes) -> tuple[bytes, bytes]:
    """app->device write key/IV (KDF slot 4)."""
    return kdf(mac_bytes)[4]


def decrypt_key_iv(mac_bytes: bytes) -> tuple[bytes, bytes]:
    """device->app broadcast/state key/IV (KDF slot 3)."""
    return kdf(mac_bytes)[3]


def decode_broadcast(ciphertext: bytes, mac_bytes: bytes) -> dict | None:
    """Decode an inbound device->app message (64-byte broadcast, 176-byte state).

    Returns a dict with ``counter`` (the per-connection challenge to echo),
    ``nonce``, ``ciphermode``, ``length`` and ``payload``; or None if the magic
    check fails (not a recognisable device header).
    """
    n = (len(ciphertext) // 16) * 16
    if n < _MSG_LEN:
        return None
    key, iv = decrypt_key_iv(mac_bytes)
    rec = _xor_veil(AES.new(key, AES.MODE_CBC, iv=iv).decrypt(ciphertext[:n]))
    if rec[4:8] != MAGIC:
        return None
    length = rec[16]
    return {
        "nonce": rec[0:4],
        "counter": rec[8:12],
        "ciphermode": rec[12:16],
        "length": length,
        "payload": rec[_HEADER_LEN:_HEADER_LEN + length],
    }


def _build_message(
    mac_bytes: bytes,
    counter: bytes,
    ciphermode: bytes,
    payload: bytes,
) -> bytes:
    """Assemble, veil and encrypt one 48-byte app->device write."""
    if len(counter) != 4 or len(ciphermode) != 4:
        raise ValueError("counter and ciphermode must be 4 bytes each")
    payload = payload[:_PAYLOAD_LEN].ljust(_PAYLOAD_LEN, b"\x00")
    flat = (
        os.urandom(4)            # nonce
        + MAGIC
        + counter
        + ciphermode
        + bytes([_PAYLOAD_LEN])  # length 0x17
        + payload
        + os.urandom(8)          # padding
    )
    assert len(flat) == _MSG_LEN
    key, iv = encrypt_key_iv(mac_bytes)
    return AES.new(key, AES.MODE_CBC, iv=iv).encrypt(_xor_veil(flat))


def build_auth_write(
    mac_bytes: bytes,
    ciphermode: bytes = DEFAULT_CIPHERMODE,
) -> bytes:
    """write1 of a command cycle: the auth/hello write (fresh session, counter=0)."""
    payload = bytes([_BT_DATA_TYPE_AUTH])  # rest zero-filled to 23 by _build_message
    return _build_message(mac_bytes, b"\x00\x00\x00\x00", ciphermode, payload)


@dataclass(frozen=True)
class ProbeCommand:
    """Target of one probe in a cook command (live confirmed 24-12-2026).

    Six bytes: target °C (u16 LE), kind (0 manual, 1 food/doneness preset),
    food, doneness position, configured flag. All zero = no probe target.
    """

    target_c: int = 0
    preset: bool = False
    food: int = 0
    doneness: int = 0

    @property
    def configured(self) -> bool:
        return self.preset or self.target_c > 0

    def to_bytes(self) -> bytes:
        if not self.configured:
            return bytes(6)
        return int(self.target_c).to_bytes(2, "little") + bytes(
            [1 if self.preset else 0, self.food & 0xFF, self.doneness & 0xFF, 1]
        )


NO_PROBE = ProbeCommand()


def build_cook_command(
    mac_bytes: bytes,
    counter: bytes,
    mode: int,
    temp_c: int,
    seconds: int,
    woodfire: bool = False,
    ciphermode: bytes = DEFAULT_CIPHERMODE,
    probes: tuple[ProbeCommand, ProbeCommand] = (NO_PROBE, NO_PROBE),
    skip_preheat: bool = False,
) -> bytes:
    """write2 of a command cycle: a cook command echoing the live ``counter``.

    ``mode`` is the command mode ordinal, ``temp_c`` a plain Celsius integer,
    ``seconds`` the cook duration. ``counter`` MUST be the value just read from
    this connection's broadcast via ``decode_broadcast``.
    """
    payload = (
        bytes([_BT_DATA_TYPE_COOK, 0, mode & 0xFF, 1 if woodfire else 0])
        + int(temp_c).to_bytes(2, "little")
        + int(seconds).to_bytes(4, "little")
        + probes[0].to_bytes()
        + probes[1].to_bytes()
        # Payload byte 22. Live confirmed 24-12-2026: re-sending the running
        # cook with this set during preheat ends the preheat ("add food"); set
        # in the start command it is ignored.
        + bytes([1 if skip_preheat else 0])
    )
    return _build_message(mac_bytes, counter, ciphermode, payload)
