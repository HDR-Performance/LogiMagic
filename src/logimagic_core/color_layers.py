"""Background colors for reactive lighting effects."""

from .protocol.lighting import parse_color


def base_color(value: str) -> bytes:
    """Decode a selected RGB background or return black for an empty choice."""
    if not isinstance(value, str):
        raise ValueError("Base color must be an RGB hex string")
    rgb = parse_color(value) if value else bytes(3)
    if len(rgb) != 3:
        raise ValueError("Base color must contain three RGB bytes")
    return rgb


def over_base(effect: bytes, base: bytes) -> bytes:
    """Fade the base out as the effect reaches full intensity."""
    remaining = 255 - max(effect)
    return bytes(channel + (background * remaining + 127) // 255 for channel, background in zip(effect, base))
