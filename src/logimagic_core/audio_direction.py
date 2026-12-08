"""Project keyboard lighting outward from the spacebar."""

import math
from collections.abc import Iterable

from .ripple import RippleKey

_SPACE = 0x2C


def spacebar_path(keys: Iterable[RippleKey], angle: int) -> dict[int, float]:
    """Map keys to normalized travel from the spacebar, clockwise from up."""
    centers = {k["usage"]: (k["x"] + k["w"] / 2, k["y"] + k["h"] / 2) for k in keys}
    if _SPACE not in centers:
        return {}
    origin_x, origin_y = centers[_SPACE]
    heading = math.radians(angle)
    east, north = math.sin(heading), math.cos(heading)
    distances = {}
    for key, (x, y) in centers.items():
        dx, dy = x - origin_x, origin_y - y
        forward = dx * east + dy * north
        side = abs(dx * north - dy * east)
        distances[key] = max(0.0, forward) + 0.16 * side + 0.25 * max(0.0, -forward)
    reach = max(distances.values(), default=1.0) or 1.0
    return {key: distance / reach for key, distance in distances.items()}
