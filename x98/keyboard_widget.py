"""The X98 PRO drawn from its picture. Click a key to select it; keys can show a colour (custom lighting) or a
small mark when they were remapped. The N/C/W/battery LEDs follow the real state and the little screen shows the
live date, time, battery and connection, like the keyboard's own display. Everything is in picture pixels."""
import datetime
import glob
import math
import os

import cairo

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import GObject, Gtk, Pango, PangoCairo  # noqa: E402

from .layout import KEYS, KNOB_CENTER, KNOB_R, LED_LETTER_X, LED_X, LED_Y, PHOTO_SIZE, SCREEN_RECT

PHOTO = os.path.join(os.path.dirname(__file__), "keyboard.png")
LED_TIPS = {"N": "Num Lock", "C": "Caps Lock", "W": "Win travada (Modo jogo)", "B": "Bateria"}
U = 3.2                       # picture pixels per old layout unit: scales text and strokes
KNOB_UP, KNOB_DOWN, KNOB_PRESS = 102, 108, 120


def lock_states():
    """Real Num Lock / Caps Lock state from the kernel's keyboard LEDs (any keyboard; the desktop keeps them
    in sync). Readable by any user."""
    out = {}
    for name, key in (("numlock", "N"), ("capslock", "C")):
        on = False
        for f in glob.glob(f"/sys/class/leds/input*::{name}/brightness"):
            try:
                if int(open(f).read().strip() or 0) > 0:
                    on = True
                    break
            except (OSError, ValueError):
                pass
        out[key] = on
    return out


SHORT = {"Backspace": "⌫", "CapsLock": "Caps", "Space": "", "Num": "Num"}


def _rr(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


class KeyboardView(Gtk.DrawingArea):
    __gsignals__ = {"tecla-clicada": (GObject.SignalFlags.RUN_FIRST, None, (int,))}

    def __init__(self):
        super().__init__()
        self.set_hexpand(True)
        self.set_draw_func(self._draw)
        self.selected = set()        # slots selecionados
        self.colors = {}             # slot -> (r, g, b) 0..255  (modo personalizado)
        self.marked = {}             # slot -> texto curto (tecla remapeada)
        self.labels = {}             # slot -> rótulo alternativo (ex.: camada Fn)
        self.dim = False
        self.leds = {}               # "N"/"C"/"W"/"B" -> aceso?
        self.glow = None             # prévia do efeito: slot -> (r, g, b, intensidade) 0..1
        self.screen = None           # o que a telinha mostra: dict(battery, charging, link, profile) ou None (apagada)
        self.knob = False            # o knob pode ser configurado (revisões 2934 e 4109)
        self._hover = None
        self._lum = {}
        self._photo = None
        try:
            self._photo = cairo.ImageSurface.create_from_png(PHOTO)
            self._sample_keycaps()
        except (OSError, cairo.Error, MemoryError):
            self._photo = None
        self._box = (0, 0) + PHOTO_SIZE
        self.set_content_width(1000)
        self.set_content_height(int(1000 * PHOTO_SIZE[1] / PHOTO_SIZE[0]))
        self.set_has_tooltip(True)
        self.connect("query-tooltip", self._on_tooltip)
        click = Gtk.GestureClick()
        click.connect("pressed", self._on_click)
        self.add_controller(click)
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self._on_motion)
        motion.connect("leave", lambda *_: self._set_hover(None))
        self.add_controller(motion)
        self.set_cursor_from_name("pointer")

    def _sample_keycaps(self):
        """Brightness of each keycap in the picture, to pick dark or light label text."""
        img = self._photo
        stride, data = img.get_stride(), img.get_data()
        for k in KEYS:
            px, py = int(k[3] + k[5] / 2), int(k[4] + k[6] * 0.35)
            o = py * stride + px * 4
            b, g, r = data[o], data[o + 1], data[o + 2]
            self._lum[k[2]] = 0.299 * r + 0.587 * g + 0.114 * b

    def set_leds(self, states):
        if states != self.leds:
            self.leds = dict(states)
            self.queue_draw()

    def set_screen(self, info):
        if info != self.screen:
            self.screen = None if info is None else dict(info)
            self.queue_draw()

    # --- geometria
    def _xf(self):
        w, h = self.get_width(), self.get_height()
        bx, by, bw, bh = self._box
        s = min(w / bw, h / bh)
        return s, (w - bw * s) / 2 - bx * s, (h - bh * s) / 2 - by * s

    def _to_photo(self, px, py):
        s, ox, oy = self._xf()
        return (px - ox) / s, (py - oy) / s

    def _led_at(self, x, y):
        for name, cy in LED_Y.items():
            if 140 <= x <= 186 and abs(y - cy) < 11:
                return name
        return None

    def _knob_at(self, x, y):
        cx, cy = KNOB_CENTER
        d = math.hypot(x - cx, y - cy)
        if d <= KNOB_R * 0.45:
            return KNOB_PRESS
        if d <= KNOB_R + 6:
            return KNOB_UP if x >= cx else KNOB_DOWN
        return None

    def _on_tooltip(self, _w, px, py, _kb, tip):
        from .i18n import tr
        x, y = self._to_photo(px, py)
        name = self._led_at(x, y)
        if name is not None:
            if name == "B":
                txt = tr("Indicador de bateria: acende carregando ou com bateria fraca")
                state = tr("aceso") if self.leds.get("B") else tr("apagado")
                tip.set_text(f"{txt} ({state})")
            else:
                state = tr("ligado") if self.leds.get(name) else tr("desligado")
                tip.set_text(f"{tr(LED_TIPS[name])}: {state}")
            return True
        sx, sy, sw, sh = SCREEN_RECT
        if sx <= x <= sx + sw and sy <= y <= sy + sh:
            tip.set_text(tr("Tela do teclado (240 × 135). Imagens e relógio: aba Tela."))
            return True
        k = self._knob_at(x, y)
        if k is not None:
            tip.set_text(tr("Botão giratório: clique no lado direito ou esquerdo para mudar o que cada giro faz, "
                            "ou no meio para mudar o que o aperto faz.")
                         if self.knob else tr("Botão giratório: volume (fixo nesta revisão)."))
            return True
        return False

    def key_at(self, px, py):
        x, y = self._to_photo(px, py)
        for k in KEYS:
            if k[3] <= x <= k[3] + k[5] and k[4] <= y <= k[4] + k[6]:
                return k[2]
        if self.knob:
            return self._knob_at(x, y)
        return None

    def _on_click(self, _g, _n, x, y):
        k = self.key_at(x, y)
        if k is not None:
            self.emit("tecla-clicada", k)

    def _on_motion(self, _c, x, y):
        self._set_hover(self.key_at(x, y))

    def _set_hover(self, k):
        if k != self._hover:
            self._hover = k
            self.queue_draw()

    def refresh(self):
        self.queue_draw()

    # --- desenho
    def _draw(self, _a, cr, w, h):
        s, ox, oy = self._xf()
        cr.translate(ox, oy)
        cr.scale(s, s)
        if self._photo:
            cr.set_source_surface(self._photo, 0, 0)
            cr.get_source().set_filter(cairo.FILTER_GOOD)
            cr.paint()
            if self.glow is not None:        # lights on: the room goes darker so the backlight stands out
                cr.set_source_rgba(0, 0, 0, 0.55)
                cr.mask_surface(self._photo, 0, 0)
        else:
            _rr(cr, 4, 4, PHOTO_SIZE[0] - 8, PHOTO_SIZE[1] - 8, 40)
            cr.set_source_rgb(0.32, 0.32, 0.33)
            cr.fill()
            for k in KEYS:
                _rr(cr, k[3], k[4], k[5], k[6], 10)
                cr.set_source_rgb(0.86, 0.86, 0.88)
                cr.fill()
        if self.glow is not None:
            self._draw_glow(cr)
        self._draw_keys(cr)
        self._draw_knob(cr)
        self._draw_leds(cr)
        self._draw_screen(cr)

    def _draw_keys(self, cr):
        for code, name, idx, x, y, kw, kh, _fn in KEYS:
            col = self.colors.get(idx)
            sel = idx in self.selected
            hov = idx == self._hover
            _rr(cr, x + 3, y + 2, kw - 6, kh - 6, 9)
            if col is not None:
                r, g, b = (c / 255 for c in col)
                cr.set_source_rgba(r, g, b, 0.62 if not self.dim else 0.3)
                cr.fill_preserve()
            elif self.dim:
                cr.set_source_rgba(0, 0, 0, 0.45)
                cr.fill_preserve()
            if hov:
                cr.set_source_rgba(1, 0.55, 0.2, 0.14)
                cr.fill_preserve()
            if sel:
                cr.set_source_rgb(1.0, 0.42, 0.10)
                cr.set_line_width(6)
                cr.stroke()
            else:
                cr.new_path()
            if self.glow is not None:
                continue
            label = self.labels.get(idx, SHORT.get(name, name))
            mark = self.marked.get(idx)
            lum = self._lum.get(idx, 200)
            if col is not None:
                lum = 0.5 * lum + 0.5 * (0.299 * col[0] + 0.587 * col[1] + 0.114 * col[2])
            a = 0.78 if not self.dim else 0.35
            cr.set_source_rgba(0.1, 0.1, 0.12, a) if lum > 140 else cr.set_source_rgba(1, 1, 1, a)
            fs = 17 if len(label) <= 3 else (15 if len(label) <= 5 else 13)
            self._text(cr, label, fs, x + kw / 2, y + kh * 0.38 - (5 if mark else 0))
            if mark:
                half = min(kw / 2 - 6, len(mark) * 5 + 8)
                _rr(cr, x + kw / 2 - half, y + kh - 30, 2 * half, 18, 7)
                cr.set_source_rgb(1.0, 0.42, 0.10)
                cr.fill()
                cr.set_source_rgb(1, 1, 1)
                self._text(cr, mark, 11.5, x + kw / 2, y + kh - 21)

    def _draw_knob(self, cr):
        cx, cy = KNOB_CENTER
        for slot, sign in ((KNOB_UP, 1), (KNOB_DOWN, -1)):
            sel, hov, mark = slot in self.selected, slot == self._hover, self.marked.get(slot)
            if not (sel or hov or mark):
                continue
            cr.new_path()
            a0, a1 = (-math.pi / 2, math.pi / 2) if sign > 0 else (math.pi / 2, 3 * math.pi / 2)
            cr.arc(cx, cy, KNOB_R + 4, a0 + 0.12, a1 - 0.12)
            cr.set_line_width(7)
            cr.set_source_rgba(1.0, 0.42, 0.10, 1.0 if sel else 0.75 if mark else 0.45)
            cr.stroke()
            if mark:
                cr.set_source_rgb(1, 1, 1)
                self._text(cr, mark, 11, cx + sign * (KNOB_R + 26), cy, bold=True)
        sel, hov, mark = KNOB_PRESS in self.selected, KNOB_PRESS == self._hover, self.marked.get(KNOB_PRESS)
        if sel or hov or mark:
            cr.new_path()
            cr.arc(cx, cy, KNOB_R * 0.45, 0, 2 * math.pi)
            cr.set_line_width(5)
            cr.set_source_rgba(1.0, 0.42, 0.10, 1.0 if sel else 0.75 if mark else 0.45)
            cr.stroke()
            if mark:
                cr.set_source_rgb(1, 1, 1)
                self._text(cr, mark, 11, cx, cy + KNOB_R + 18, bold=True)

    def _draw_leds(self, cr):
        """Indicator LEDs, drawn a bit larger than the real ones so they read at window size. Off by default:
        the picture shows them lit, so an off LED is painted over."""
        for name, cy in LED_Y.items():
            lx, lw, lh = LED_X, 19.0, 8.0
            on = self.leds.get(name)
            if on:
                g = cairo.RadialGradient(lx, cy, 2, lx, cy, 24)
                g.add_color_stop_rgba(0, 1, 1, 1, 0.7)
                g.add_color_stop_rgba(0.45, 0.85, 0.92, 1, 0.22)
                g.add_color_stop_rgba(1, 1, 1, 1, 0)
                cr.set_source(g)
                cr.save()
                cr.translate(lx, cy)
                cr.scale(1.0, 0.62)
                cr.arc(0, 0, 24, 0, 2 * math.pi)
                cr.restore()
                cr.fill()
                cr.set_source_rgb(1, 1, 1)
            else:
                cr.set_source_rgb(0.20, 0.20, 0.21)
            _rr(cr, lx - lw / 2, cy - lh / 2, lw, lh, lh / 2)
            cr.fill_preserve()
            cr.set_source_rgba(1, 1, 1, 0.9 if on else 0.15)
            cr.set_line_width(1.2)
            cr.stroke()
            if on:                           # the symbol next to a lit LED turns bright white
                cr.set_source_rgb(1, 1, 1)
                if name == "B":
                    self._battery_glyph(cr, LED_LETTER_X, cy)
                else:
                    self._text(cr, name, 15, LED_LETTER_X, cy, bold=True)

    @staticmethod
    def _battery_glyph(cr, cx, cy):
        cr.set_line_width(1.8)
        _rr(cr, cx - 4.5, cy - 7, 9, 14, 1.5)
        cr.stroke()
        cr.rectangle(cx - 2, cy - 9, 4, 2)
        cr.rectangle(cx - 2, cy - 4, 4, 8)
        cr.fill()

    def _draw_screen(self, cr):
        """The keyboard's display, live: date, time, battery and link, laid out like its home screen."""
        sx, sy, sw, sh = SCREEN_RECT
        cr.save()
        _rr(cr, sx, sy, sw, sh, 2.5)
        cr.clip()
        info = self.screen
        cr.set_source_rgb(0.03, 0.035, 0.04) if info is None else cr.set_source_rgb(0.07, 0.075, 0.085)
        cr.paint()
        if info is None:                     # keyboard not connected: the screen is dark
            cr.set_source_rgba(1, 1, 1, 0.08)
            self._text(cr, "X98 PRO", 9, sx + sw / 2, sy + sh / 2, bold=True)
            cr.restore()
            return
        now = datetime.datetime.now()
        cr.set_source_rgb(0.93, 0.93, 0.93)
        self._text(cr, now.strftime("%Y/%m/%d"), 8.0, sx + 23, sy + 11.5)
        cr.set_source_rgb(0.93, 0.89, 0.55)
        self._text(cr, now.strftime("%H:%M:%S"), 17.5, sx + sw / 2 - 4, sy + sh * 0.47)
        # battery, top right
        bx, by, bw, bh = sx + sw - 21, sy + 7.5, 13, 7
        bat, charging = info.get("battery"), info.get("charging")
        level = 1.0 if bat is None else max(0, min(100, bat)) / 100
        green = (0.36, 0.85, 0.55) if level > 0.2 else (0.95, 0.35, 0.3)
        cr.set_source_rgb(*green)
        cr.set_line_width(0.9)
        _rr(cr, bx, by, bw, bh, 1.2)
        cr.stroke()
        cr.rectangle(bx + bw, by + 2, 1.4, bh - 4)
        cr.fill()
        cr.rectangle(bx + 1.3, by + 1.3, (bw - 2.6) * level, bh - 2.6)
        cr.fill()
        if charging:
            cr.set_source_rgb(1, 1, 1)
            self._text(cr, "⚡", 6.0, bx + bw / 2, by + bh / 2, bold=True)
        # chips, bottom left: link and profile
        chips = [(info.get("link", ""), (0.55, 0.55, 0.57), (1, 1, 1))]
        if info.get("profile") is not None:
            chips.append((f"P{info['profile'] + 1}", (0.36, 0.85, 0.55), (0.05, 0.2, 0.1)))
        x = sx + 6
        for text, bg, fg in chips:
            w = max(13, len(text) * 4.4 + 5)
            cr.set_source_rgb(*bg)
            cr.rectangle(x, sy + sh - 17, w, 12)
            cr.fill()
            cr.set_source_rgb(*fg)
            self._text(cr, text, 6.4, x + w / 2, sy + sh - 11, bold=True)
            x += w + 2
        cr.restore()

    def _draw_glow(self, cr):
        """Backlight preview. The RGB sits under the keys: the light comes out around each keycap, on the
        plate and in the gaps, while the top of the keycap stays its own colour (lit a little at the edges)."""
        lit = [(k, self.glow.get(k[2], (0, 0, 0, 0))) for k in KEYS]
        cr.save()
        cr.set_operator(cairo.OPERATOR_ADD)
        for (code, name, idx, x, y, kw, kh, _fn), (r, g, b, a) in lit:
            if a < 0.02:
                continue
            for grow, alpha in ((16.0, 0.10), (11.0, 0.16), (6.5, 0.24), (2.5, 0.34)):
                _rr(cr, x - grow, y - grow, kw + 2 * grow, kh + 2 * grow, 11 + grow)
                cr.set_source_rgba(r, g, b, alpha * a)
                cr.fill()
        cr.restore()
        if self._photo:                      # the keycaps on top, from the picture, darkened like the room
            cr.save()
            for k in KEYS:
                _rr(cr, k[3] + 4, k[4] + 2.5, k[5] - 8, k[6] - 6.5, 9)
            cr.clip()
            cr.set_source_surface(self._photo, 0, 0)
            cr.get_source().set_filter(cairo.FILTER_GOOD)
            cr.paint()
            cr.set_source_rgba(0, 0, 0, 0.38)
            cr.mask_surface(self._photo, 0, 0)
            cr.restore()
        for (code, name, idx, x, y, kw, kh, _fn), (r, g, b, a) in lit:
            if a < 0.02:
                continue
            _rr(cr, x + 4, y + 2.5, kw - 8, kh - 6.5, 9)
            cr.set_source_rgba(r, g, b, 0.75 * a)
            cr.set_line_width(3.5)
            cr.stroke()
            grad = cairo.LinearGradient(0, y + kh * 0.55, 0, y + kh - 4)
            grad.add_color_stop_rgba(0, r, g, b, 0)
            grad.add_color_stop_rgba(1, r, g, b, 0.30 * a)
            _rr(cr, x + 4, y + 2.5, kw - 8, kh - 6.5, 9)
            cr.set_source(grad)
            cr.fill()

    @staticmethod
    def _text(cr, text, size, cx, cy, bold=False):
        """Texto centrado em (cx, cy) com Pango (tem fonte reserva para setas e símbolos)."""
        lay = PangoCairo.create_layout(cr)
        fd = Pango.FontDescription.from_string("Sans Bold" if bold else "Sans")
        fd.set_absolute_size(size * Pango.SCALE)
        lay.set_font_description(fd)
        lay.set_text(text, -1)
        _ink, log = lay.get_pixel_extents()
        cr.move_to(cx - log.width / 2 - log.x, cy - log.height / 2 - log.y)
        PangoCairo.show_layout(cr, lay)
