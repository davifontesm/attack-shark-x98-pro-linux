"""Low-level access to the X98 PRO's configuration channel (hidraw).

The keyboard (USB ID 3151:4015, 3151:5002 or 3151:5056 by revision) and its 2.4 GHz receiver expose a vendor HID
collection (usage page 0xFFFF, usage 2) that takes 64-byte feature reports with report ID 0. Typing goes through
other collections, which are never opened. Which board it is comes from the identify command, not the USB ID."""
import fcntl
import glob
import os

VID = 0x3151
REPORT_LEN = 64


def _ioc(direction, nr, size):
    return (direction << 30) | (size << 16) | (ord("H") << 8) | nr


def HIDIOCSFEATURE(n):
    return _ioc(3, 0x06, n)


def HIDIOCGFEATURE(n):
    return _ioc(3, 0x07, n)


class DeviceNotFound(Exception):
    pass


class NoPermission(Exception):
    def __init__(self, path):
        super().__init__(path)
        self.path = path


def report_descriptor(path):
    node = os.path.basename(path)
    with open(f"/sys/class/hidraw/{node}/device/report_descriptor", "rb") as f:
        return f.read()


def _vendor_collection(desc):
    """Usage Page (0xFFFF) followed by Usage 1 or 2: the settings collection."""
    return b"\x06\xff\xff\x09\x02" in desc or b"\x06\xff\xff\x09\x01" in desc


def has_settings_report(desc):
    """True when the descriptor declares 64 bytes of feature data without a report ID (as sharkfin checks)."""
    size = count = rid = bits = 0
    stack = []
    i = 0
    while i < len(desc):
        tag = desc[i]
        if tag == 0xFE:                       # long item
            if i + 2 >= len(desc):
                return False
            i += 3 + desc[i + 1]
            continue
        n = (0, 1, 2, 4)[tag & 3]
        if i + 1 + n > len(desc):
            return False
        value = int.from_bytes(desc[i + 1:i + 1 + n], "little")
        i += 1 + n
        t = tag & 0xFC
        if t == 0x74:
            size = value
        elif t == 0x94:
            count = value
        elif t == 0x84:
            rid = value
        elif t == 0xA4:
            stack.append((size, count, rid))
        elif t == 0xB4:
            if not stack:
                return False
            size, count, rid = stack.pop()
        elif t == 0xB0 and rid == 0:
            bits += size * count
    return bits == REPORT_LEN * 8 and not stack


def candidates():
    """hidraw nodes of VID 3151 that carry the settings collection: [(path, pid)]."""
    out = []
    for node in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        dev = os.path.realpath(os.path.join(node, "device"))
        try:
            uevent = open(os.path.join(dev, "uevent")).read().upper()
            desc = open(os.path.join(dev, "report_descriptor"), "rb").read()
        except OSError:
            continue
        hid_id = next((ln.split("=", 1)[1] for ln in uevent.splitlines() if ln.startswith("HID_ID=")), "")
        parts = hid_id.split(":")
        if len(parts) != 3 or int(parts[1], 16) != VID or not (_vendor_collection(desc) and has_settings_report(desc)):
            continue
        out.append(("/dev/" + os.path.basename(node), int(parts[2], 16)))
    return out


class Hidraw:
    def __init__(self, path):
        self.path = path
        try:
            self.fd = os.open(path, os.O_RDWR)
        except PermissionError as e:
            raise NoPermission(path) from e

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def set_feature(self, pkt: bytes):
        """One 64-byte report, report ID 0 in front."""
        buf = bytearray(b"\x00" + bytes(pkt[:REPORT_LEN]).ljust(REPORT_LEN, b"\x00"))
        fcntl.ioctl(self.fd, HIDIOCSFEATURE(len(buf)), buf)

    def get_feature(self) -> bytes:
        buf = bytearray(REPORT_LEN + 1)
        n = fcntl.ioctl(self.fd, HIDIOCGFEATURE(len(buf)), buf)
        n = n if isinstance(n, int) and n > 0 else len(buf)
        if n < REPORT_LEN:
            raise OSError(5, f"short feature report ({n} bytes)")
        return bytes(buf[1:REPORT_LEN + 1]) if n > REPORT_LEN else bytes(buf[:REPORT_LEN])
