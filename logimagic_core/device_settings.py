"""Device settings over HID++ 2.0: DPI, report rate, onboard mode,
FN inversion, firmware and battery.

Feature IDs are from the HID++ 2.0 feature list; the request layouts were
checked against the devices (see hidpp-protocol-notes.md).
"""
ADJUSTABLE_DPI = 0x2201
REPORT_RATE = 0x8060
ONBOARD_PROFILES = 0x8100
FN_INVERSION = 0x40A2
FIRMWARE_INFO = 0x0003
UNIFIED_BATTERY = 0x1004
LED_CONTROL = 0x1300

ONBOARD_MODE_ONBOARD, ONBOARD_MODE_HOST = 1, 2
BATTERY_LEVELS = {1: "critical", 2: "low", 4: "good", 8: "full"}


def _index(dev, feature):
    index = dev.feature_index(feature)
    if index is None:
        raise LookupError(f"device has no feature {feature:#06x}")
    return index


# ----- DPI -----------------------------------------------------------------
def dpi_range(dev, sensor=0):
    """(minimum, maximum, step) from getSensorDpiList.

    The list is big-endian words: plain DPI values, or 0xE000|step between two
    values to describe a range. The G502 HERO answers 100, step 50, 25600.
    """
    data = dev.request(_index(dev, ADJUSTABLE_DPI), 1, bytes([sensor]))[1:]
    words = [int.from_bytes(data[i:i + 2], "big") for i in range(0, len(data) - 1, 2)]
    words = words[:words.index(0)] if 0 in words else words
    values = [w for w in words if w < 0xE000]
    steps = [w & 0x1FFF for w in words if w >= 0xE000]
    return min(values), max(values), steps[0] if steps else 0


def get_dpi(dev, sensor=0):
    data = dev.request(_index(dev, ADJUSTABLE_DPI), 2, bytes([sensor]))
    return {"current": int.from_bytes(data[1:3], "big"), "default": int.from_bytes(data[3:5], "big")}


def set_dpi(dev, dpi, sensor=0):
    low, high, step = dpi_range(dev, sensor)
    dpi = max(low, min(high, int(dpi)))
    if step:
        dpi = low + round((dpi - low) / step) * step
    dev.request(_index(dev, ADJUSTABLE_DPI), 3, bytes([sensor]) + dpi.to_bytes(2, "big"))
    return dpi


# ----- report rate ------------------------------------------------------------
def report_rates(dev):
    """Supported rates in Hz. Bit n of the mask means an interval of n+1 ms."""
    mask = dev.request(_index(dev, REPORT_RATE), 0)[0]
    return sorted((1000 // (bit + 1) for bit in range(8) if mask & (1 << bit)), reverse=True)


def get_report_rate(dev):
    return 1000 // dev.request(_index(dev, REPORT_RATE), 1)[0]


def set_report_rate(dev, hz):
    ms = max(1, round(1000 / int(hz)))
    if 1000 // ms not in report_rates(dev):
        raise ValueError(f"{hz} Hz is not supported")
    dev.request(_index(dev, REPORT_RATE), 2, bytes([ms]))
    return 1000 // ms


# ----- onboard memory -----------------------------------------------------------
def get_onboard_mode(dev):
    return dev.request(_index(dev, ONBOARD_PROFILES), 2)[0]


def set_onboard_mode(dev, mode):
    dev.request(_index(dev, ONBOARD_PROFILES), 1, bytes([mode]))


# ----- FN inversion ---------------------------------------------------------------
def get_fn_inversion(dev):
    data = dev.request(_index(dev, FN_INVERSION), 0)
    return {"enabled": bool(data[0]), "default": bool(data[1])}


def set_fn_inversion(dev, enabled):
    dev.request(_index(dev, FN_INVERSION), 1, bytes([1 if enabled else 0]))


# ----- firmware and battery ----------------------------------------------------------
def firmware(dev):
    """Main application firmware, for example "U1 27.03 build 0010".

    getEntityInfo returns [type][3-letter name][major BCD][minor BCD][build].
    Type 0 is the main application; receivers also list bootloaders (1).
    """
    index = _index(dev, FIRMWARE_INFO)
    count = dev.request(index, 0)[0]
    for entity in range(count):
        try:
            data = dev.request(index, 1, bytes([entity]))
        except Exception:
            continue
        if data[0] == 0:
            name = data[1:4].decode("ascii", "replace").strip()
            return f"{name} {data[4]:02x}.{data[5]:02x} build {data[6]:02x}{data[7]:02x}"
    return ""


def battery(dev):
    data = dev.request(_index(dev, UNIFIED_BATTERY), 1)
    return {"percent": data[0], "level": BATTERY_LEVELS.get(data[1], str(data[1])),
            "charging": data[2] in (1, 2)}


def dpi_lighting_always_on(dev):
    """Read the G502's DPI indicator policy (LED_CONTROL group 0)."""
    index = _index(dev, LED_CONTROL)
    reply = dev.request(index, 6, b"\x00")
    if len(reply) < 2 or reply[0] != 0 or reply[1] not in (0x02, 0x04):
        raise ValueError("unexpected DPI indicator policy")
    return reply[1] == 0x02


def set_dpi_lighting_always_on(dev, enabled):
    """Keep the indicator lit, or let the device turn it off after a change."""
    current = dpi_lighting_always_on(dev)
    if current == enabled:
        return current
    index = _index(dev, LED_CONTROL)
    indicator = dev.request(index, 4, b"\x00")
    dev.request(index, 7, bytes([0, 0x02 if enabled else 0x04]))
    if len(indicator) >= 9 and indicator[:3] == b"\x00\x00\x02":
        dev.request(index, 5, indicator[:9])
    return dpi_lighting_always_on(dev)


def dpi_indicator_software_control(dev):
    return dev.request(_index(dev, LED_CONTROL), 2)[0] == 1


def set_dpi_indicator_software_control(dev, enabled):
    dev.request(_index(dev, LED_CONTROL), 3, bytes([int(enabled)]))


def show_dpi_level(dev, level):
    """Show DPI level 1–5, using group 0's logical ON index."""
    if not 1 <= level <= 5:
        raise ValueError("DPI indicator level must be 1–5")
    dev.request(_index(dev, LED_CONTROL), 5, bytes([0, 0, 2, 0, level, 0, 0, 0, 0]))


def read_all(dev):
    """Everything this module can read from one device; missing features are skipped."""
    info = {}
    for key, read in (("firmware", firmware), ("battery", battery), ("dpi", get_dpi),
                      ("dpi_range", dpi_range), ("report_rate", get_report_rate),
                      ("report_rates", report_rates), ("onboard_mode", get_onboard_mode),
                      ("fn_inversion", get_fn_inversion)):
        try:
            info[key] = read(dev)
        except LookupError:
            pass
        except Exception as error:
            info.setdefault("errors", {})[key] = str(error)
    return info
