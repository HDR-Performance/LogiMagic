"""Fixed-width HID++ request serialization."""

import struct

SHORT, LONG, VERY_LONG = 0x10, 0x11, 0x12
SHORT_LEN, LONG_LEN, VERY_LONG_LEN = 7, 20, 64
_HEADER = struct.Struct("4B")


def encode_request(
    index: int, feature: int, function: int, software_id: int, payload: bytes, *, force_long: bool = False
) -> bytes:
    """Build a padded HID++ request with the length required by its payload."""
    if not 0 <= function <= 0xF or not 0 <= software_id <= 0xF:
        raise ValueError("HID++ function and software ID must fit in four bits")
    if len(payload) > VERY_LONG_LEN - _HEADER.size:
        raise ValueError("HID++ payload exceeds 60 bytes")
    if len(payload) > LONG_LEN - _HEADER.size:
        report_id, length = VERY_LONG, VERY_LONG_LEN
    elif force_long or len(payload) > SHORT_LEN - _HEADER.size:
        report_id, length = LONG, LONG_LEN
    else:
        report_id, length = SHORT, SHORT_LEN
    header = _HEADER.pack(report_id, index, feature, (function << 4) | software_id)
    return (header + payload).ljust(length, b"\x00")
