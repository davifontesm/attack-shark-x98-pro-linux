"""Approximate previews of the X98 PRO's built-in lighting effects, drawn on the keyboard picture.

The animations run in the keyboard's firmware. These are recreated from the effects' names, options and the timing
notes in sharkfin's protocol document, using the chosen colour, brightness and speed. They show the idea of each
effect, not an exact copy.

frame(light, t, presses) returns {slot: (r, g, b, intensity)} with r, g, b in 0..1 and intensity in 0..1."""
import colorsys
import math
import random

from .layout import KEYS

_X0, _X1 = min(k[3] for k in KEYS), max(k[3] + k[5] for k in KEYS)
_Y0, _Y1 = min(k[4] for k in KEYS), max(k[4] + k[6] for k in KEYS)
# key centre, normalised: u 0..1 left→right, v 0..1 top→bottom
POS = {k[2]: (((k[3] + k[5] / 2) - _X0) / (_X1 - _X0), ((k[4] + k[6] / 2) - _Y0) / (_Y1 - _Y0)) for k in KEYS}
ASPECT = (_X1 - _X0) / (_Y1 - _Y0)
ROW = {i: min(5, int(v * 5.999)) for i, (u, v) in POS.items()}
# flow path: row by row, alternating direction (zigzag), or spiralling in from the edge (spiral)
ZIGZAG = []
for _r in range(6):
    _ks = sorted((i for i in POS if ROW[i] == _r), key=lambda i: POS[i][0])
    ZIGZAG += _ks if _r % 2 == 0 else _ks[::-1]


def _spiral_rank(i):
    u, v = POS[i]
    ring = min(u * ASPECT, (1 - u) * ASPECT, v, 1 - v)
    ang = (math.atan2(v - 0.5, (u - 0.5) * ASPECT) + math.pi) / (2 * math.pi)
    return round(ring * 6) + ang * 0.99


SPIRAL = sorted(POS, key=_spiral_rank)
PATH_AT = {"zig": {k: n for n, k in enumerate(ZIGZAG)}, "spiral": {k: n for n, k in enumerate(SPIRAL)}}
_RND = random.Random(98)
SEED = {i: (_RND.random(), 0.6 + 0.8 * _RND.random(), _RND.random()) for i in POS}
COLS = 22
COL_SEED = [_RND.random() for _ in range(COLS)]
ROW_SEED = [_RND.random() for _ in range(6)]
SLOTS = list(POS)
RATE = [0.35, 0.55, 0.8, 1.1, 1.5]          # speed 0..4
REACTIVE = {8}                              # "key trail": lights the keys you press


def hue(h):
    return colorsys.hsv_to_rgb(h % 1.0, 1.0, 1.0)


def _rand(*key):
    return random.Random(hash(key) & 0xFFFFFFFF).random()


def _dots(i, t, rate, period, life):
    """A key lights at random moments and fades: (intensity 0..1, cycle number)."""
    ph, f, _ = SEED[i]
    x = t * rate / period * f + ph * 7
    n = math.floor(x)
    if _rand(i, n) > 0.18:
        return 0.0, n
    k = x - n
    return (max(0.0, 1 - k / life) if k < life else 0.0), n


def frame(light, t, presses=()):
    """presses: [(slot, time_pressed)] for the reactive effect."""
    mode = light.mode
    rate = RATE[max(0, min(4, light.speed))]
    level = 0.2 + 0.8 * (max(0, min(4, light.brightness)) / 4) if light.brightness else 0.08
    rainbow = light.rainbow or mode == 3
    fixed = tuple(c / 255 for c in light.rgb)
    opt = light.option

    def col(h):
        return hue(h) if rainbow else fixed

    out = {}
    for i, (u, v) in POS.items():
        c, a = (1, 1, 1), 0.0
        if mode == 1:      # static
            a, c = 1.0, col(u * 0.9)
        elif mode == 2:    # breathing
            cyc = t * rate * 0.35
            a = (0.5 - 0.5 * math.cos(2 * math.pi * cyc)) ** 1.6
            c = col(math.floor(cyc) * 0.17)
        elif mode == 3:    # spectrum cycle (always rainbow)
            a, c = 1.0, hue(t * rate * 0.12)
        elif mode == 4:    # wave: right, left, down, up
            d = (u, 1 - u, v, 1 - v)[opt % 4]
            a = (0.5 + 0.5 * math.sin(2 * math.pi * (d * 1.4 - t * rate * 0.6))) ** 2
            c = col(d - t * rate * 0.2)
        elif mode == 5:    # ripple: rings from random keys
            for n in range(3):
                cyc = t * rate * 0.45 + n / 3
                k = math.floor(cyc)
                cu, cv = POS[SLOTS[int(_rand(k, n) * len(SLOTS))]]
                r = math.hypot((u - cu) * ASPECT, v - cv)
                kk = math.exp(-((r - (cyc - k) * 1.6) / 0.12) ** 2) * (1 - (cyc - k))
                if kk > a:
                    a, c = kk, col(k * 0.23 + n * 0.3)
        elif mode == 6:    # star dots
            a, n = _dots(i, t, rate, 1.0, 0.7)
            c = col(SEED[i][2] + n * 0.37)
        elif mode == 7:    # flow: zigzag or spiral
            path = PATH_AT["spiral" if opt % 2 else "zig"]
            n = len(path)
            d = ((t * rate * 16) % n - path[i]) % n
            a = max(0.0, 1 - d / 14) if d < 14 else 0.0
            c = col(path[i] / n)
        elif mode == 8:    # key trail (reactive)
            for idx, t0 in presses:
                dt = t - t0
                if 0 <= dt <= 1.4 and i == idx and 1 - dt / 1.4 > a:
                    a, c = 1 - dt / 1.4, col(SEED[idx][2])
        elif mode == 9:    # layers: rows light up one after another
            step = (t * rate * 1.2) % 8
            a = max(0.0, 1 - abs(step - ROW[i] - 1) / 1.4)
            c = col(math.floor(t * rate * 1.2 / 8) * 0.21)
        elif mode == 10:   # sine: a dot runs out both ways along a row
            cyc = t * rate * 0.5
            k = math.floor(cyc)
            if ROW[i] == int(_rand(k, "row") * 6):
                d = abs(u - _rand(k, "u")) * ASPECT - (cyc - k) * 2.4
                a = math.exp(-(d / 0.18) ** 2)
            c = col(k * 0.31)
        elif mode == 11:   # spring: rings outward or inward from the centre
            r = math.hypot((u - 0.5) * ASPECT, v - 0.5) / (ASPECT / 2)
            s = -1 if opt % 2 else 1
            a = (0.5 + 0.5 * math.sin(2 * math.pi * (r * 2.2 - s * t * rate * 0.6))) ** 3
            c = col(r - s * t * rate * 0.2)
        elif mode == 12:   # neon: bands moving right or left
            d = u if opt % 2 == 0 else 1 - u
            a = 1.0
            c = hue(d * 0.9 - t * rate * 0.25) if rainbow else tuple(
                x * (0.35 + 0.65 * (0.5 + 0.5 * math.sin(2 * math.pi * (d * 2 - t * rate * 0.5)))) for x in fixed)
        elif mode == 14:   # radiant: a ring from the centre
            r = math.hypot((u - 0.5) * ASPECT, v - 0.5) / (ASPECT / 2)
            a = math.exp(-((r - (t * rate * 0.4) % 1.3) / 0.1) ** 2)
            c = col(math.floor(t * rate * 0.4 / 1.3) * 0.27)
        elif mode == 15:   # loop: a beam turning around the centre
            th = math.atan2(v - 0.5, (u - 0.5) * ASPECT)
            s = 1 if opt % 2 else -1
            a = max(0.0, math.cos(th - s * t * rate * 2.4)) ** 6
            c = col(th / (2 * math.pi))
        elif mode == 16:   # colour grid: keys take random colours and fade
            ph, f, _ = SEED[i]
            x = t * rate * 0.6 * f + ph * 5
            n = math.floor(x)
            a = 0.5 - 0.5 * math.cos(2 * math.pi * (x - n))
            c = hue(_rand(i, n)) if rainbow else fixed
        elif mode == 17:   # snowfall: dots fall down the columns
            ci = min(COLS - 1, int(u * COLS))
            d = ((t * rate * 0.4 + COL_SEED[ci]) % 1.5) - 0.25 - v
            a = math.exp(-(d / 0.07) ** 2) if d < 0 else math.exp(-(d / 0.2) ** 2)
            c = col(COL_SEED[ci])
        elif mode == 18:   # meteor: streaks across each row
            d = (t * rate * 0.5 + ROW_SEED[ROW[i]]) % 1.6 - 0.3 - u
            a = math.exp(-(d / 0.03) ** 2) if d < 0 else math.exp(-(d / 0.16) ** 2)
            c = col(ROW[i] / 6)
        elif mode == 19:   # silent snow: slow, soft dots
            k, n = _dots(i, t, rate, 2.2, 0.9)
            a = math.sin(math.pi * k) if k else 0.0
            c = col(SEED[i][2] + n * 0.11)
        out[i] = (c[0], c[1], c[2], max(0.0, min(1.0, a)) * level)
    return out


def auto_press(presses, t, last_auto):
    """Without real key presses, press a random key now and then so the reactive effect shows something."""
    if t - last_auto > 0.55:
        presses.append((_RND.choice(SLOTS), t))
        return t
    return last_auto
