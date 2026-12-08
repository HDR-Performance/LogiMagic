"""Lossless HID++ 8081 staging packets for per-key animation frames."""

from collections import Counter
from itertools import groupby

Zone = tuple[int, bytes]
Range = tuple[int, int, bytes]
Packet = tuple[int, bytes]


def _ranges(zones: list[Zone]) -> list[Range]:
    ranges: list[Range] = []
    for zone, color in zones:
        if ranges and ranges[-1][1] + 1 == zone and ranges[-1][2] == color:
            first, _, _ = ranges[-1]
            ranges[-1] = (first, zone, color)
        else:
            ranges.append((zone, zone, color))
    return ranges


def _range_packets(ranges: list[Range]) -> list[Packet]:
    return [
        (5, b"".join(bytes([first, last]) + color for first, last, color in ranges[offset : offset + 3]))
        for offset in range(0, len(ranges), 3)
    ]


def _consecutive_packets(zones: list[Zone]) -> list[Packet]:
    packets: list[Packet] = []
    remaining: list[Zone] = []
    for _, entries in groupby(enumerate(zones), key=lambda item: item[1][0] - item[0]):
        group = [zone for _, zone in entries]
        full = len(group) // 5 * 5
        for i in range(0, full, 5):
            chunk = group[i : i + 5]
            packets.append((2, bytes([chunk[0][0]]) + b"".join(color for _, color in chunk)))
        remaining.extend(group[full:])
    packets.extend(_range_packets(_ranges(remaining)))
    return packets


def animation_packets(colors: dict[int, bytes], *, consecutive: bool = True) -> list[Packet]:
    """Encode exactly the supplied zones using the shortest supported packet plan."""
    zones = sorted(colors.items())
    if not zones:
        return []
    ranges = _range_packets(_ranges(zones))
    if len(ranges) == 1:
        return ranges
    background = Counter(colors.values()).most_common(1)[0][0]
    fill = _ranges([(zone, background) for zone, _ in zones])
    overlay = _ranges([(zone, color) for zone, color in zones if color != background])
    plans = [ranges, _range_packets(fill + overlay)]
    if consecutive:
        plans.append(_consecutive_packets(zones))
    return min(plans, key=len)
