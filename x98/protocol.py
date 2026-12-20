"""Wire protocol of the Attack Shark X98 PRO (ROYUAN controller), as documented and implemented by sharkfin
(https://github.com/dniminenn/sharkfin, docs/PROTOCOL.md and app/src-tauri/src/protocol, GPL-3.0-or-later).

NOT TESTED ON A REAL X98 PRO YET. Every packet below follows sharkfin, which has run these on other ROYUAN boards.

Transport: 64-byte HID feature reports, report ID 0, on the vendor collection (usage page 0xFFFF). Checksum
"Bit7": byte 7 = 0xFF - sum(bytes 0..6); "Bit8" (LEDPARAM only): byte 8 = 0xFF - sum(bytes 0..7).
Two command families share opcodes that mean different things, so the family always comes from the device ID that
the identify command returns, never from a guess: 1996 is "yc500", 2934 and 4109 are "gen2".

Never sent by this app: 0xAC / 0x2C (flash and display erase), 0x7F / 0x30 / 0x31 (boot and firmware update)."""
from .layout import CUSTOM_MODE  # noqa: F401  (re-exported for the UI)

REPORT_LEN = 64

FAMILY = {
    "yc500": dict(set_profile=0x05, get_profile=0x85, get_keys=0x89, set_key=0x13, set_fn_key=0x15, get_fn=0x90,
                  bulk_keys=0x09, bulk_fn=0x10, set_debounce=0x11, get_debounce=0x91, debounce_at=2,
                  set_sleep=0x12, get_sleep=0x92, sleep_at=1, set_macro=0x16, reset=0x02, speed_max=5,
                  kboption=(0x06, 0x86)),
    # gen2 has a keyboard-options pair too (0x09/0x89), but its bits are not decoded: not used (as in sharkfin).
    "gen2": dict(set_profile=0x04, get_profile=0x84, get_keys=0x8A, set_key=0x0A, set_fn_key=0x10, get_fn=0x90,
                 bulk_keys=0x0A, bulk_fn=None, set_debounce=0x06, get_debounce=0x86, debounce_at=1,
                 set_sleep=0x11, get_sleep=0x91, sleep_at=8, set_macro=0x0B, reset=0x01, speed_max=4,
                 kboption=None),
}
IDENTIFY, GET_LED, SET_LED, SET_USERPIC, GET_MACRO, SET_CLOCK = 0x8F, 0x87, 0x07, 0x0C, 0x8B, 0x28
SET_AUTO_OS, GET_AUTO_OS = 0x17, 0x97               # [op, 0|1] / reply[1] == 1, both families
SCREEN_ANNOUNCE, SCREEN_PAGE = 0xA5, 0x25          # mode-16 (RGB565) displays
FLAG_FIXED, FLAG_RAINBOW = 7, 8                    # X98 PRO: not the swapped lineage (vendor table)
MACRO_SLOTS, MACRO_BYTES = 50, 256
FORBIDDEN = {0xAC, 0x2C, 0x7F, 0x30, 0x31, 0xBA}


class Unsupported(Exception):
    pass


def checksum(buf, mode=7):
    if mode == 7:
        buf[7] = (0xFF - (sum(buf[:7]) & 0xFF)) & 0xFF
    elif mode == 8:
        buf[8] = (0xFF - (sum(buf[:8]) & 0xFF)) & 0xFF
    return buf


def packet(op, payload=(), mode=7):
    if op in FORBIDDEN:
        raise Unsupported(f"opcode 0x{op:02X} is never sent by this app")
    buf = bytearray(REPORT_LEN)
    buf[0] = op
    buf[1:1 + len(payload)] = bytes(payload)
    return checksum(buf, mode)


def parse_device_id(reply):
    refused = packet(IDENTIFY)
    refused[3] = 0xFF
    if bytes(reply) == bytes(refused) or len(reply) < 5 or reply[0] != IDENTIFY:
        return None
    return int.from_bytes(reply[1:5], "little")


# ------------------------------------------------------------------ lighting
def led_packet(light, family):
    """LEDPARAM: [07, mode, speed (inverted), brightness, option<<4 | flags, R, G, B, ck8]."""
    r, g, b = light.rgb
    if max(r, g, b) < 8:                 # near-black renders as all-off; off is an option bit, not a colour
        r = g = b = 8
    if (r, g, b) == (255, 255, 255):
        r = g = b = 0xFA
    if light.mode == CUSTOM_MODE:        # per-key picture, slot 0 (gen2 reads the slot from the option nibble)
        r, g, b = 0, 200, 200
        flags = 0
    else:
        flags = ((light.option & 0x0F) << 4) | (FLAG_RAINBOW if light.rainbow else FLAG_FIXED)
    speed = FAMILY[family]["speed_max"] - max(0, min(4, light.speed))
    return packet(SET_LED, [light.mode, speed, max(0, min(4, light.brightness)), flags, r, g, b], mode=8)


PRESETS = [(255, 0, 0), (255, 128, 0), (255, 255, 0), (0, 255, 0), (0, 255, 255), (0, 0, 255), (255, 0, 255)]


def parse_led(reply, family):
    """-> dict(mode, speed, brightness, option, rainbow, rgb) or None."""
    if len(reply) < 8 or reply[0] != GET_LED:
        return None
    nib = reply[4] & 0x0F
    rgb = (reply[5], reply[6], reply[7])
    if rgb == (0xFA, 0xFA, 0xFA):
        rgb = (255, 255, 255)
    rainbow = nib == FLAG_RAINBOW
    if not rainbow and nib != FLAG_FIXED and nib < len(PRESETS) and reply[1] != CUSTOM_MODE:
        rgb = PRESETS[nib]
    return dict(mode=reply[1], speed=max(0, min(4, FAMILY[family]["speed_max"] - reply[2])),
                brightness=min(4, reply[3]), option=reply[4] >> 4, rainbow=rainbow, rgb=rgb)


# ------------------------------------------------------------------ key map (128 slots x 4 bytes per layer)
def keymap_read(family, profile, page, fn=False):
    if family == "yc500":
        return packet(FAMILY[family]["get_fn" if fn else "get_keys"], [profile, page])
    if fn:
        return packet(0x90, [0, profile, 0xFF, page])
    return packet(0x8A, [profile, 0xFF, page, 0])


def key_write(family, profile, slot, entry, fn=False):
    f = FAMILY[family]
    if family == "yc500":
        buf = packet(f["set_fn_key" if fn else "set_key"], [profile, slot])
    elif fn:
        buf = packet(0x10, [0, profile, slot])
    else:
        buf = packet(0x0A, [profile, slot, 0, 0, 1, 0])
    buf[8:12] = bytes(entry)
    return buf


def yc500_bulk_layer(profile, matrix, fn=False):
    """Whole layer on yc500 boards without single-slot writes: 9 pages of 56 bytes, commit on page 8."""
    out = []
    for page in range(9):
        buf = bytearray(REPORT_LEN)
        buf[0:5] = bytes([0x10 if fn else 0x09, profile, 0xF8, 1, page])
        checksum(buf)
        chunk = matrix[page * 56:page * 56 + 56]
        buf[8:8 + len(chunk)] = chunk
        out.append(buf)
    return out


def gen2_bulk_layer(profile, matrix):
    out = []
    pages = (len(matrix) + 55) // 56
    for page in range(pages):
        chunk = matrix[page * 56:page * 56 + 56]
        buf = bytearray(REPORT_LEN)
        buf[0:6] = bytes([0x0A, profile, 0xFF, page, len(chunk), 1 if page == pages - 1 else 0])
        checksum(buf)
        buf[8:8 + len(chunk)] = chunk
        out.append(buf)
    return out


# ------------------------------------------------------------------ per-key colours (light mode 13)
def userpic_packets(family, colors):
    """colors: {slot: (r, g, b)} -> pages. yc500 carries 128 slots (384 bytes), gen2 126 (378 bytes)."""
    n = 128 if family == "yc500" else 126
    blob = bytearray(n * 3)
    for slot, rgb in colors.items():
        if 0 <= slot < n:
            blob[slot * 3:slot * 3 + 3] = bytes(rgb)
    out = []
    pages = (len(blob) + 55) // 56
    for page in range(pages):
        chunk = blob[page * 56:page * 56 + 56]
        buf = bytearray(REPORT_LEN)
        if family == "yc500":
            buf[0:7] = bytes([SET_USERPIC, 0, len(blob) & 0xFF, len(blob) >> 8, page, 0, 0])
        else:
            buf[0:6] = bytes([SET_USERPIC, 0, 0xFF, page, len(chunk), 1 if page == pages - 1 else 0])
        checksum(buf)
        buf[8:8 + len(chunk)] = chunk
        out.append(buf)
    return out


# ------------------------------------------------------------------ macros (50 slots x 256 bytes)
MOUSE_MOVE = 0xF9


def macro_blob(events, repeat):
    """events: [(code, down, delay_ms[, dx, dy])]: HID usages 0x04..0xEF, mouse buttons 0xF0..0xF4, and pointer
    moves 0xF9 [0xF9, delay, dx, dy]. Keys/buttons use the short form when 1 <= delay <= 127, long otherwise."""
    s = bytearray()
    for ev in events:
        usage, down, delay = ev[0], ev[1], ev[2]
        if usage == MOUSE_MOVE:
            dx, dy = (ev[3], ev[4]) if len(ev) >= 5 else (0, 0)
            s += bytes([MOUSE_MOVE, max(0, min(255, int(delay))), int(dx) & 0xFF, int(dy) & 0xFF])
            continue
        if not (0x04 <= usage <= 0xEF or 0xF0 <= usage <= 0xF4):
            continue
        hi = 0x80 if down else 0
        delay = max(0, min(0xFFFF, int(delay)))
        if 1 <= delay <= 127:
            s += bytes([usage, hi | delay])
        else:
            s += bytes([usage, hi]) + delay.to_bytes(2, "little")
    if len(s) > MACRO_BYTES - 6:
        raise Unsupported("macro too long")
    blob = bytearray(MACRO_BYTES)
    blob[0:2] = max(1, min(0xFFFF, int(repeat))).to_bytes(2, "little")
    blob[2:2 + len(s)] = s
    return blob


def parse_macro(blob):
    """-> (repeat, [(code, down, delay_ms, dx, dy)]), keys, mouse buttons and pointer moves."""
    repeat = int.from_bytes(blob[0:2], "little")
    ev, i = [], 2
    while i + 1 < MACRO_BYTES:
        code = blob[i]
        if code == 0:
            break
        if code == MOUSE_MOVE:
            if i + 3 >= MACRO_BYTES:
                break
            sx = lambda b: b - 256 if b > 127 else b  # noqa: E731
            ev.append((MOUSE_MOVE, False, blob[i + 1], sx(blob[i + 2]), sx(blob[i + 3])))
            i += 4
            continue
        down, low = bool(blob[i + 1] & 0x80), blob[i + 1] & 0x7F
        if low:
            delay, i = low, i + 2
        else:
            if i + 3 >= MACRO_BYTES:
                break
            delay, i = int.from_bytes(blob[i + 2:i + 4], "little"), i + 4
        if 0x04 <= code <= 0xEF or 0xF0 <= code <= 0xF4:
            ev.append((code, down, delay, 0, 0))
        else:
            break
    return repeat, ev


def macro_packets(family, slot, blob):
    last = max((p for p in range(5) if any(blob[p * 56:p * 56 + 56])), default=0)
    out = []
    for page in range(last + 1):
        buf = packet(FAMILY[family]["set_macro"], [slot, page, 56, 1 if page == last else 0, 0])
        chunk = blob[page * 56:page * 56 + 56]
        buf[8:8 + len(chunk)] = chunk
        out.append(buf)
    return out


def macro_read(slot, page):
    return packet(GET_MACRO, [slot, page])


# ------------------------------------------------------------------ settings
def debounce_packet(family, value):
    f = FAMILY[family]
    pl = [0, value] if f["debounce_at"] == 2 else [value]
    return packet(f["set_debounce"], pl)


def sleep_packet(family, times):
    """times: (sleep BT, sleep 2.4G, deep BT, deep 2.4G) in seconds, written at bytes 8..15 in both families."""
    buf = packet(FAMILY[family]["set_sleep"])
    for i, v in enumerate(times):
        buf[8 + i * 2:10 + i * 2] = int(v).to_bytes(2, "little")
    return buf


def parse_sleep(reply, family):
    at = FAMILY[family]["sleep_at"]
    if reply[0] != FAMILY[family]["get_sleep"]:
        return None
    return tuple(int.from_bytes(reply[at + i * 2:at + i * 2 + 2], "little") for i in range(4))


def auto_os_packet(on):
    return packet(SET_AUTO_OS, [1 if on else 0])


def parse_kboption(reply, family):
    """yc500 keyboard options (reply[2] bits: 1 Win lock, 2 macOS mode (read-only), 8 WASD swap, 16 backlight off;
    reply[3] Fn matrix and reply[4] power save are kept as read). -> dict or None."""
    kb = FAMILY[family]["kboption"]
    if not kb or len(reply) < 5 or reply[0] != kb[1]:
        return None
    f = reply[2]
    return dict(win_lock=bool(f & 1), mac=bool(f & 2), wasd=bool(f & 8), led_off=bool(f & 16), raw=bytes(reply[2:5]))


def kboption_packet(family, opts, raw):
    """raw: bytes 2..4 of the last read; the high bits, side light, Fn matrix and power save are written back."""
    kb = FAMILY[family]["kboption"]
    if not kb:
        raise Unsupported("keyboard options are not decoded for this revision")
    flags = (raw[0] & 0xE0) | (1 if opts.get("win_lock") else 0) | (8 if opts.get("wasd") else 0) | \
        (16 if opts.get("led_off") else 0)
    return packet(kb[0], [0, flags, raw[1], raw[2]])


def clock_packet(now):
    buf = packet(SET_CLOCK)
    buf[8:15] = bytes([now.year >> 8, now.year & 0xFF, now.month, now.day, now.hour, now.minute, now.second])
    return buf


# ------------------------------------------------------------------ screen (240 x 135, RGB565)
def screen_pixels(rgb, w, h):
    """Row-major RGB bytes -> the display's order: column major, RGB565 high byte first."""
    out = bytearray(w * h * 2)
    o = 0
    for x in range(w):
        for y in range(h):
            i = (y * w + x) * 3
            r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
            v = ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
            out[o], out[o + 1] = v >> 8, v & 0xFF
            o += 2
    return out


def screen_announce(frame, length, w, h, count=1, delay=0, box=None, layer=0):
    """[A5, frame, frame count, delay ms, len lo, len hi, 0, ck] + box (left, top, right, bottom; right/bottom
    exclusive) low bytes at 8..11, high bytes at 12..15, length bytes 2-3 at 16-17, layer at 18. A still picture is
    frame = its slot, count 1, delay 0; an animation is announced once with frame 0, its count and delay, the
    length of one frame and layer 0 (the vendor's gifLayer, never changed by its UI)."""
    left, top, right, bottom = box or (0, 0, w, h)
    buf = packet(SCREEN_ANNOUNCE, [frame, count, delay, length & 0xFF, (length >> 8) & 0xFF, 0])
    buf[8:12] = bytes([left & 0xFF, top & 0xFF, right & 0xFF, bottom & 0xFF])
    buf[12:16] = bytes([left >> 8, top >> 8, right >> 8, bottom >> 8])
    buf[16], buf[17], buf[18] = (length >> 16) & 0xFF, (length >> 24) & 0xFF, layer
    return buf


def screen_pages(frame, data, count=1, delay=0):
    out = []
    for page in range((len(data) + 55) // 56):
        chunk = data[page * 56:page * 56 + 56]
        buf = packet(SCREEN_PAGE, [frame, count, delay, page & 0xFF, page >> 8, len(chunk)])
        buf[8:8 + len(chunk)] = chunk
        out.append(buf)
    return out


SET_SCREEN_LANG = 0x27        # [27, 1]: the vendor's "Chinese/English switch" button (revision 2934 only)
GIF_MEMORY = 7 * 1024 * 1024  # the vendor's default screen flash for boards without a memorySize (the X98 PRO)


def gif_max_frames(w, h):
    """The vendor's limit: frames of 4 KiB-rounded size that fit after 4 KiB reserved, minus the 5 still slots."""
    per = ((w * h * 2) // 4096 + 1) * 4096
    return min(255, (GIF_MEMORY - 4096) // per - 5)


def gif_box(frames, w, h):
    """Union of the non-black pixels' bounding boxes over all frames (rgb bytes, row major), as the vendor crops."""
    left, top, right, bottom = w, h, 0, 0
    for rgb in frames:
        for y in range(h):
            row = rgb[y * w * 3:(y + 1) * w * 3]
            if not any(row):
                continue
            xs = [x for x in range(w) if row[x * 3] or row[x * 3 + 1] or row[x * 3 + 2]]
            left, right = min(left, xs[0]), max(right, xs[-1] + 1)
            top, bottom = min(top, y), max(bottom, y + 1)
    return (0, 0, w, h) if right <= left else (left, top, right, bottom)


def screen_pixels_box(rgb, w, box):
    """The pixels inside box, column major, RGB565 high byte first."""
    left, top, right, bottom = box
    out = bytearray((right - left) * (bottom - top) * 2)
    o = 0
    for x in range(left, right):
        for y in range(top, bottom):
            i = (y * w + x) * 3
            v = ((rgb[i] >> 3) << 11) | ((rgb[i + 1] >> 2) << 5) | (rgb[i + 2] >> 3)
            out[o], out[o + 1] = v >> 8, v & 0xFF
            o += 2
    return out


# ------------------------------------------------------------------ 2.4 GHz receiver relay
R_STATUS, R_SELECT, R_RELEASE = 0xF7, 0xF6, 0xFC


def parse_receiver_status(reply):
    if len(reply) < 9 or reply[6] not in (1, 2, 3):
        return None
    return dict(reply_ready=reply[0] == 1, battery=reply[1], online=reply[3] == 0, can_send=reply[5] == 1,
                has_keyboard=reply[6] in (1, 3))
