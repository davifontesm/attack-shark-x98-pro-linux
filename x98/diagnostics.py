"""Text report about the X98 PRO as Linux sees it (no personal data: no serial numbers, no paths of your files)."""
import glob
import os
import platform

from .hid import VID


def _read(p, binary=False):
    try:
        with open(p, "rb" if binary else "r") as f:
            return f.read()
    except OSError:
        return None


def report():
    out = ["Attack Shark X98 PRO for Linux - diagnostics", f"kernel: {platform.release()}", ""]
    found = False
    for node in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        dev = os.path.realpath(os.path.join(node, "device"))
        ue = _read(os.path.join(dev, "uevent")) or ""
        if f"HID_ID=0003:{VID:08X}:" not in ue.upper():
            continue
        found = True
        name = os.path.basename(node)
        iface = (_read(os.path.join(dev, "..", "bInterfaceNumber")) or "?").strip()
        lines = [l for l in ue.splitlines() if l.startswith(("HID_ID=", "HID_NAME="))]
        desc = _read(os.path.join(dev, "report_descriptor"), binary=True) or b""
        out.append(f"== /dev/{name}  interface {iface}  access: {'yes' if os.access('/dev/' + name, os.R_OK | os.W_OK) else 'no'}")
        out += lines
        out.append(f"report descriptor ({len(desc)} bytes):")
        for i in range(0, len(desc), 32):
            out.append("  " + desc[i:i + 32].hex(" "))
        out.append("")
    if not found:
        out.append(f"No device with vendor {VID:04x} found. Is the keyboard plugged in (cable) or the receiver?")
    return "\n".join(out) + "\n"
