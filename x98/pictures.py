"""Pictures for the keyboard's screen: still images and animated GIFs, fitted to the screen size. GTK only."""
import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib  # noqa: E402


def fit_pixbuf(pb, w, h):
    """Scale and centre-crop to w x h, transparent areas black -> (RGB bytes row-major, the fitted pixbuf)."""
    s = max(w / pb.get_width(), h / pb.get_height())
    sw, sh = max(w, round(pb.get_width() * s)), max(h, round(pb.get_height() * s))
    pb = pb.scale_simple(sw, sh, GdkPixbuf.InterpType.HYPER)
    pb = pb.new_subpixbuf((sw - w) // 2, (sh - h) // 2, w, h).copy()
    if pb.get_has_alpha():
        flat = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, w, h)
        flat.fill(0x000000FF)
        pb.composite(flat, 0, 0, w, h, 0, 0, 1, 1, GdkPixbuf.InterpType.NEAREST, 255)
        pb = flat
    data, stride, n = pb.get_pixels(), pb.get_rowstride(), pb.get_n_channels()
    rgb = bytearray()
    for y in range(h):
        row = data[y * stride:y * stride + w * n]
        rgb += bytes(row) if n == 3 else bytes(b for i, b in enumerate(row) if i % n < 3)
    return bytes(rgb), pb


def fit_file(path, w, h):
    return fit_pixbuf(GdkPixbuf.Pixbuf.new_from_file(path), w, h)


def gif_frame_count(path):
    """Number of images in a GIF file (GdkPixbuf does not say). 0 when it is not a GIF."""
    with open(path, "rb") as f:
        d = f.read()
    if d[:6] not in (b"GIF87a", b"GIF89a") or len(d) < 13:
        return 0
    i = 13 + (3 * 2 ** ((d[10] & 7) + 1) if d[10] & 0x80 else 0)
    frames = 0

    def skip_blocks(i):
        while i < len(d) and d[i]:
            i += d[i] + 1
        return i + 1
    while i < len(d):
        b = d[i]
        if b == 0x21:                                   # extension: label, then sub-blocks
            i = skip_blocks(i + 2)
        elif b == 0x2C:                                 # image: descriptor, colour table, LZW size, sub-blocks
            flags = d[i + 9] if i + 9 < len(d) else 0
            i += 10 + (3 * 2 ** ((flags & 7) + 1) if flags & 0x80 else 0)
            i = skip_blocks(i + 1)
            frames += 1
        else:                                           # 0x3B trailer, or anything broken
            break
    return frames


def read_animation(path, w, h, max_frames):
    """-> (frames as RGB bytes, average delay in ms, first fitted pixbuf, frames in the file), or None for a still
    image. Frames past max_frames are left out."""
    total = gif_frame_count(path)
    if total < 2:
        return None
    anim = GdkPixbuf.PixbufAnimation.new_from_file(path)
    if anim.is_static_image():
        return None
    t = GLib.TimeVal()
    it = anim.get_iter(t)
    frames, delays, first = [], [], None
    for _ in range(min(total, max_frames)):
        rgb, pb = fit_pixbuf(it.get_pixbuf(), w, h)
        frames.append(rgb)
        first = first or pb
        d = it.get_delay_time()
        if d < 0:
            break
        delays.append(d)
        t.add(d * 1000)
        it.advance(t)
    delay = round(sum(delays) / len(delays)) if delays else 100
    return frames, max(1, min(255, delay)), first, total
