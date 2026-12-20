"""Interface (GTK4 + libadwaita). Source strings are in Portuguese; tr() gives English unless the user picked pt."""
import json
import os
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from . import i18n  # noqa: E402
from . import keycodes as KC  # noqa: E402
from . import profiles as prof  # noqa: E402
from .device import ASLEEP, CONNECTED, NO_PERMISSION, NOT_FOUND, UNSUPPORTED, Worker  # noqa: E402
from .i18n import LANGS, get_setting, set_language, set_setting, tr  # noqa: E402
from .keyboard_widget import KeyboardView, lock_states  # noqa: E402
from . import effects, pictures, protocol  # noqa: E402
from .layout import BRIGHTNESS_MAX, KEYS, KNOB_DEFAULT, KNOB_NAMES, LIGHT_MODES, SCREEN_SIZE, SCREEN_SLOTS, SPEED_MAX  # noqa: E402
from .model import (MOUSE_MOVE, BY_INDEX, DEFAULT, FACTORY, FN_LOCKED, LAYER_FN, LAYER_NORMAL, Action, Config, Macro,  # noqa: E402
                    MacroEvent)

esc = GLib.markup_escape_text   # rows and toasts parse Pango markup; user text must be escaped
HID_TO_INDEX = {k[0]: k[2] for k in KEYS}
WIN_KEY = next(k[2] for k in KEYS if k[0] == 0xE3)  # Win (only one on the X98 PRO)

APP_ID = "io.github.attacksharkx98"
MODE_INFO = {m[0]: m for m in LIGHT_MODES}       # mode -> (mode, name, options, has_colour, has_speed)
SLEEP_CHOICES = [60, 120, 300, 600, 900, 1800, 3600]            # seconds: light off / sleep
DEEP_CHOICES = [600, 1800, 3600, 7200, 14400, 28800]            # seconds: deep sleep


def _dur(sec):
    return tr("{} min").format(sec // 60) if sec < 3600 or sec % 3600 else tr("{} h").format(sec // 3600)


def key_name_of(slot):
    if slot in BY_INDEX:
        return BY_INDEX[slot][1]
    return tr(KNOB_NAMES.get(slot, "?"))
PRESET_COLORS = [(255, 0, 0), (255, 106, 26), (255, 214, 0), (0, 220, 90), (0, 200, 255), (40, 90, 255),
                 (170, 60, 255), (255, 60, 170), (255, 255, 255)]


def rgba(c):
    r = Gdk.RGBA()
    r.red, r.green, r.blue, r.alpha = c[0] / 255, c[1] / 255, c[2] / 255, 1.0
    return r


def from_rgba(r):
    return (round(r.red * 255), round(r.green * 255), round(r.blue * 255))


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Attack Shark X98 PRO", default_width=1180, default_height=860)
        self.add_css_class("x98")
        self.set_icon_name(APP_ID)
        self.macros = prof.load_macros()
        self._profiles = prof.load_all()
        # What the keyboard held the last time it was seen. When it connects, the app reads it again and shows
        # that; edits made while it is away are not possible (the controls are locked), so nothing waits to be written.
        self._applied = prof.load_applied() or self._snapshot(Config(), [])
        try:
            self.cfg = Config.from_dict(self._applied)
        except (TypeError, ValueError, KeyError):
            self.cfg = Config()
        self._customs = get_setting("custom_colors", {}) or {}          # per on-board profile (not readable back)
        self.info = {}
        self.unmapped = set()
        self._inflight = None
        self._write_timer = None
        self._failed = False
        self._loading = False
        self.layer = LAYER_NORMAL
        self.sel = None                 # tecla selecionada (key_index)
        self.paint = (255, 106, 26)     # cor do pincel no modo personalizado
        self.state = NOT_FOUND
        self.kind = None
        self._lockable = []             # widgets that change the keyboard: usable only while it is connected
        self._load_btns = []
        self.worker = Worker(lambda *a: GLib.idle_add(self._on_state, *a),
                             lambda ok, msg: GLib.idle_add(self._on_write, ok, msg),
                             lambda info: GLib.idle_add(self._on_info, info),
                             lambda data: GLib.idle_add(self._on_sync, data))
        self.worker.sync_clock = bool(get_setting("clock_on_connect", True))
        self.worker.slot_cache = get_setting("slot_cache", {}) or {}
        self._build()
        self._load_ui()
        self._on_state(NOT_FOUND, None, None)
        if os.environ.get("X98_PAGE"):
            self.stack.set_visible_child_name(os.environ["X98_PAGE"])
        self.connect("close-request", self._close)
        self.worker.start()
        self._poll_leds()
        self._led_timer = GLib.timeout_add(300, self._poll_leds)
        self._t0 = time.monotonic()
        self._presses, self._last_press, self._last_auto = [], -10.0, 0.0
        self._anim_timer = GLib.timeout_add(40, self._anim_tick)
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._on_any_key)
        self.add_controller(keys)

    def _on_any_key(self, _c, keyval, _code, _state):
        """Keys typed while the app is open light up the reactive effects in the preview (nothing is consumed)."""
        name = Gdk.keyval_name(keyval) or ""
        usage = KC.GDK_TO_HID.get(name, KC.GDK_TO_HID.get(name.lower()))
        idx = HID_TO_INDEX.get(usage)
        if usage == 0xE7:
            idx = WIN_KEY
        if idx is not None:
            t = time.monotonic() - self._t0
            self._presses.append((idx, t))
            self._last_press = t
        return False

    def _on_preview_toggle(self, sw, _p):
        set_setting("preview_light", sw.get_active())
        if not sw.get_active():
            self.kv_paint.glow = None
            self.kv_paint.queue_draw()

    def _anim_tick(self):
        """Animated preview of the chosen effect on the Lighting page (only while that page is shown)."""
        if self.stack.get_visible_child_name() != "luz" or not self.get_mapped():
            return True
        mode = self.cfg.light.mode
        if mode == protocol.CUSTOM_MODE or not self.preview_sw.get_active():   # Custom shows the painted colours
            if self.kv_paint.glow is not None:
                self.kv_paint.glow = None
                self.kv_paint.queue_draw()
            return True
        t = time.monotonic() - self._t0
        self._presses = [p for p in self._presses if t - p[1] < 2.0]
        if mode in effects.REACTIVE and t - self._last_press > 2.0:
            self._last_auto = effects.auto_press(self._presses, t, self._last_auto)
        self.kv_paint.glow = effects.frame(self.cfg.light, t, self._presses)
        self.kv_paint.queue_draw()
        return True

    def _poll_leds(self):
        """Indicator LEDs and screen on the picture: N/C = the computer's real Num/Caps Lock, W = Win disabled
        (game mode), battery = charging by cable or low; the screen shows the clock, battery and link."""
        on = self.state == CONNECTED
        st = lock_states() if on else {}
        if on:
            st["W"] = self.cfg.action(LAYER_NORMAL, WIN_KEY).kind == KC.KIND_OFF
            bat = self.info.get("battery")
            st["B"] = self.kind == "cable" or (bat is not None and bat <= 20)
        screen = None
        if on:
            screen = {"battery": self.info.get("battery") if self.kind != "cable" else None,
                      "charging": self.kind == "cable", "link": "USB" if self.kind == "cable" else "2.4G",
                      "profile": self.cfg.profile, "tick": int(time.time())}
        for kv in (self.kv, self.kv_paint):
            kv.set_leds(st)
            kv.set_screen(screen)
        return True

    # ------------------------------------------------------------------ estrutura
    def _build(self):
        self.toasts = Adw.ToastOverlay()
        self.set_content(self.toasts)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.toasts.set_child(outer)

        header = Adw.HeaderBar()
        header.add_css_class("flat")
        self.stack = Adw.ViewStack()
        self.tabs = Gtk.Box(spacing=4)
        self.tabs.add_css_class("x98-tabs")
        header.set_title_widget(self.tabs)
        menu = Gio.Menu()
        lang_menu = Gio.Menu()
        for code, name in LANGS.items():
            lang_menu.append(name, f"app.idioma('{code}')")
        menu.append_submenu(tr("Idioma"), lang_menu)
        menu.append(tr("Salvar diagnóstico…"), "app.diagnostico")
        menu.append(tr("Sobre"), "app.sobre")
        header.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu, tooltip_text=tr("Menu")))

        top = Gtk.Box(spacing=16)
        top.add_css_class("x98-top")
        brand = Gtk.Box(spacing=12, margin_top=14, margin_bottom=14, margin_start=24)
        bar = Gtk.Box()
        bar.add_css_class("x98-accent")
        bar.set_size_request(4, -1)
        nm = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        t1 = Gtk.Label(label="ATTACK SHARK", xalign=0)
        t1.add_css_class("x98-brand")
        t2 = Gtk.Label(label="X98 PRO", xalign=0)
        t2.add_css_class("x98-model")
        nm.append(t1)
        nm.append(t2)
        brand.append(bar)
        brand.append(nm)
        sub = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, valign=Gtk.Align.CENTER)
        s1 = Gtk.Label(label=tr("Configurador para Linux"), xalign=0)
        s1.add_css_class("x98-sub")
        self.status = Gtk.Label(label="", xalign=0, halign=Gtk.Align.START)
        self.status.add_css_class("pill")
        self.save_lbl = Gtk.Label(label="", xalign=0)
        self.save_lbl.add_css_class("x98-sub")
        st_row = Gtk.Box(spacing=10)
        st_row.append(self.status)
        st_row.append(self.save_lbl)
        sub.append(s1)
        sub.append(st_row)
        self.info_lbl = Gtk.Label(label="", xalign=1, hexpand=True)
        self.info_lbl.add_css_class("x98-sub")
        pbox = Gtk.Box(spacing=8, valign=Gtk.Align.CENTER, margin_end=24)
        pl = Gtk.Label(label=tr("Perfil no teclado"))
        pl.add_css_class("x98-sub")
        pbtns = Gtk.Box()
        pbtns.add_css_class("linked")
        self.onboard_btns = []
        for i in range(3):
            b = Gtk.ToggleButton(label=str(i + 1), tooltip_text=tr("Troca o perfil ativo no teclado (Fn+1/2/3 no teclado faz o mesmo)"))
            if self.onboard_btns:
                b.set_group(self.onboard_btns[0])
            b.connect("toggled", self._on_onboard, i)
            pbtns.append(b)
            self.onboard_btns.append(b)
        pbox.append(pl)
        pbox.append(pbtns)
        self._lockable.append(pbox)
        top.append(brand)
        top.append(sub)
        top.append(self.info_lbl)
        top.append(pbox)

        outer.append(header)
        outer.append(top)
        self.banner = Adw.Banner(revealed=False)
        self.banner.connect("button-clicked", self._banner_clicked)
        outer.append(self.banner)
        outer.append(self.stack)
        self.stack.set_vexpand(True)

        self._page_keys()
        self._page_light()
        self._page_macros()
        self._page_screen()
        self._page_settings()
        self._page_profiles()
        for w in self._lockable:        # locked until the worker reports the keyboard
            w.set_sensitive(False)
        self._build_tabs()

    def _build_tabs(self):
        self.tab_btns = {}
        first = None
        pages = self.stack.get_pages()
        for i in range(pages.get_n_items()):
            pg = pages.get_item(i)
            btn = Gtk.ToggleButton()
            box = Gtk.Box(spacing=6)
            box.append(Gtk.Image.new_from_icon_name(pg.get_icon_name()))
            box.append(Gtk.Label(label=pg.get_title()))
            btn.set_child(box)
            btn.add_css_class("x98-tab")
            if first:
                btn.set_group(first)
            else:
                first = btn
            btn.connect("toggled", lambda b, n=pg.get_name(): b.get_active() and self.stack.set_visible_child_name(n))
            self.tabs.append(btn)
            self.tab_btns[pg.get_name()] = btn
        self.stack.connect("notify::visible-child-name", self._sync_tabs)
        self._sync_tabs()

    def _sync_tabs(self, *_):
        n = self.stack.get_visible_child_name()
        if n in self.tab_btns:
            self.tab_btns[n].set_active(True)
        if n in ("teclas", "luz"):
            self._refresh_keyboard()

    def _page(self, name, title, icon, content, width=680):
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        clamp = Adw.Clamp(maximum_size=width, margin_top=14, margin_bottom=24, margin_start=18, margin_end=18)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        for c in content:
            box.append(c)
        clamp.set_child(box)
        scroll.set_child(clamp)
        p = self.stack.add_titled(scroll, name, title)
        p.set_icon_name(icon)

    @staticmethod
    def _note(text, css="card-note"):
        lbl = Gtk.Label(label=text, wrap=True, xalign=0)
        lbl.add_css_class(css)
        return lbl

    def _kbd_frame(self, view):
        f = Gtk.Box()
        f.add_css_class("x98-kbd")
        f.append(view)
        return f

    # ------------------------------------------------------------------ Teclas
    def _page_keys(self):
        lay = Gtk.Box(spacing=0, halign=Gtk.Align.START)
        lay.add_css_class("linked")
        self.layer_btns = []
        for i, t in enumerate((tr("Camada normal"), tr("Camada Fn (segurando Fn)"))):
            b = Gtk.ToggleButton(label=t)
            b.add_css_class("x98-layer")
            if self.layer_btns:
                b.set_group(self.layer_btns[0])
            b.connect("toggled", lambda btn, n=i: btn.get_active() and self._set_layer(n))
            lay.append(b)
            self.layer_btns.append(b)

        self.kv = KeyboardView()
        self.kv.connect("tecla-clicada", self._on_key_clicked)

        card = Gtk.Box(spacing=14)
        card.add_css_class("x98-card")
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, hexpand=True)
        self.key_title = Gtk.Label(label=tr("Clique numa tecla"), xalign=0)
        self.key_title.add_css_class("x98-keyinfo")
        self.key_func = Gtk.Label(label=tr("Escolha a tecla no desenho para trocar a função dela."), xalign=0, wrap=True)
        self.key_func.add_css_class("x98-sub")
        col.append(self.key_title)
        col.append(self.key_func)
        self.btn_change = Gtk.Button(label=tr("Trocar função…"), valign=Gtk.Align.CENTER)
        self.btn_change.add_css_class("suggested-action")
        self.btn_change.connect("clicked", lambda *_: self._function_dialog())
        self.btn_default = Gtk.Button(label=tr("Voltar ao padrão"), valign=Gtk.Align.CENTER)
        self.btn_default.connect("clicked", lambda *_: self._set_sel_action(DEFAULT))
        card.append(col)
        card.append(self.btn_default)
        card.append(self.btn_change)

        reset_row = Gtk.Box(spacing=8)
        rl = Gtk.Button(label=tr("Restaurar todas as teclas desta camada"))
        rl.add_css_class("flat")
        rl.connect("clicked", self._reset_layer)
        reset_row.append(rl)

        note = self._note(tr("A camada Fn é o que a tecla faz enquanto você segura Fn; vazia, a tecla faz o mesmo que na "
                             "camada normal. A tecla Fn não pode ser trocada. Nas revisões com botão giratório "
                             "configurável, clique no lado direito ou esquerdo dele para mudar o que cada giro faz."))
        kf = self._kbd_frame(self.kv)
        self._lockable += [lay, kf, card, reset_row]
        self._page("teclas", tr("Teclas"), "input-keyboard-symbolic", [lay, kf, card, reset_row, note], width=1080)
        self.layer_btns[0].set_active(True)
        self._update_key_card()

    def _set_layer(self, n):
        self.layer = n
        self._update_key_card()
        self._refresh_keyboard()

    def _on_key_clicked(self, _w, idx):
        self.sel = idx
        self._update_key_card()
        self._refresh_keyboard()

    def _update_key_card(self):
        has = self.sel is not None
        unknown = has and self.sel in self.unmapped
        locked = has and (self.sel in FN_LOCKED or unknown)
        self.btn_change.set_sensitive(has and not locked)
        self.btn_default.set_sensitive(has and not locked and self.cfg.action(self.layer, self.sel) != DEFAULT)
        if not has:
            return
        self.key_title.set_label(tr("Tecla {}").format(key_name_of(self.sel)) if self.sel in BY_INDEX
                                 else key_name_of(self.sel))
        if unknown:
            self.key_func.set_label(tr("O app não achou esta tecla na memória do teclado (ela foi trocada antes). "
                                       "Restaure o padrão de fábrica para editá-la aqui."))
            return
        if locked:
            self.key_func.set_label(tr("A tecla Fn não pode ser trocada."))
            return
        act = self.cfg.action(self.layer, self.sel)
        if act == DEFAULT:
            orig = KC.describe(KC.from_entry(FACTORY.get(self.sel, (0, 0, 0, 0)), None))
            self.key_func.set_label(tr("Função original ({}).").format(orig) if self.layer == LAYER_NORMAL
                                    else tr("Na camada Fn faz o mesmo que na camada normal (padrão de fábrica)."))
        else:
            self.key_func.set_label(tr("Agora: {}").format(KC.describe(act)))

    def _set_sel_action(self, act):
        if self.sel is None:
            return
        self.cfg.set_action(self.layer, self.sel, act)
        self._touch("keys")
        self._update_key_card()
        self._refresh_keyboard()

    def _reset_layer(self, _b):
        self.cfg.layers[self.layer] = {}
        self._touch("keys")
        self._update_key_card()
        self._refresh_keyboard()

    def _function_dialog(self):
        if self.sel is None:
            return
        dlg = Adw.Dialog(title=tr("Função: {}").format(key_name_of(self.sel)), content_width=480, content_height=680)
        tv = Adw.ToolbarView()
        tv.add_top_bar(Adw.HeaderBar())
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=12, margin_bottom=18,
                      margin_start=18, margin_end=18)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True)
        scroller.set_child(box)
        tv.set_content(scroller)
        dlg.set_child(tv)
        result = {"act": self.cfg.action(self.layer, self.sel)}

        # 1) capturar uma tecla
        g1 = Adw.PreferencesGroup(title=tr("Tecla ou atalho"),
                                  description=tr("Clique em “Capturar” e aperte a tecla ou o atalho (ex.: Ctrl+C). "
                                                 "O teclado guarda até dois modificadores por tecla."))
        cap_row = Adw.ActionRow(title=tr("Capturar do teclado"))
        cap_btn = Gtk.Button(label=tr("Capturar"), valign=Gtk.Align.CENTER)
        cap_row.add_suffix(cap_btn)
        g1.add(cap_row)
        mods = {}
        for bit, name in KC.MOD_NAMES:
            r = Adw.SwitchRow(title=name)
            g1.add(r)
            mods[bit] = r

        # 2) escolher de uma lista
        g2 = Adw.PreferencesGroup(title=tr("Ou escolha da lista"))
        groups = [tr(n) for n, _, _ in KC.GROUPS]
        grp_row = Adw.ComboRow(title=tr("Categoria"), model=Gtk.StringList.new(groups))
        item_row = Adw.ComboRow(title=tr("Função"))
        g2.add(grp_row)
        g2.add(item_row)

        def fill_items(*_):
            _, _, items = KC.GROUPS[grp_row.get_selected()]
            item_row.set_model(Gtk.StringList.new([tr(it[1]) for it in items]))
        grp_row.connect("notify::selected", fill_items)
        fill_items()

        # 3) macro / desativar
        g3 = Adw.PreferencesGroup(title=tr("Outros"))
        macro_names = [m.name for m in self.macros] or [tr("(nenhum macro criado)")]
        macro_row = Adw.ComboRow(title=tr("Macro"), model=Gtk.StringList.new(macro_names))
        macro_row.set_sensitive(bool(self.macros))
        g3.add(macro_row)
        mmode_row = Adw.ComboRow(title=tr("Como o macro toca"), model=Gtk.StringList.new(
            [tr("Repete o número de vezes do macro"), tr("Liga/desliga a cada toque"), tr("Enquanto a tecla estiver apertada")]))
        mmode_row.set_sensitive(bool(self.macros))
        g3.add(mmode_row)

        preview = Gtk.Label(xalign=0)
        preview.add_css_class("x98-keyinfo")

        def show():
            preview.set_label(tr("Nova função: {}").format(KC.describe(result["act"])))
        show()

        def pick_list(*_):
            gi_, kind, items = KC.GROUPS[grp_row.get_selected()]
            sel = item_row.get_selected()
            if sel >= len(items):
                return
            code = items[sel][0]
            if kind == KC.KIND_PRESET:
                kind, m = KC.KIND_KEY, items[sel][2]
                result["act"] = Action(kind, code, m)
                for b, r in mods.items():
                    r.set_active(bool(m & b))
            m = sum(b for b, r in mods.items() if r.get_active()) if kind == KC.KIND_KEY else 0
            result["act"] = Action(kind, code, m)
            show()
        list_btn = Gtk.Button(label=tr("Usar a função da lista"), halign=Gtk.Align.END)
        list_btn.connect("clicked", pick_list)
        for r in mods.values():
            r.connect("notify::active", lambda *_: result["act"].kind == KC.KIND_KEY and (
                result.__setitem__("act", Action(KC.KIND_KEY, result["act"].code,
                                                 sum(b for b, rr in mods.items() if rr.get_active()))), show()))

        def pick_macro(*_):
            if self.macros:
                result["act"] = Action(KC.KIND_MACRO, macro_row.get_selected(), mmode_row.get_selected())
                show()
        macro_btn = Gtk.Button(label=tr("Usar o macro"), halign=Gtk.Align.END)
        macro_btn.set_sensitive(bool(self.macros))
        macro_btn.connect("clicked", pick_macro)
        off_btn = Gtk.Button(label=tr("Desativar a tecla"), halign=Gtk.Align.START)
        off_btn.add_css_class("destructive-action")
        off_btn.connect("clicked", lambda *_: (result.__setitem__("act", Action(KC.KIND_OFF)), show()))

        # captura
        ctl = Gtk.EventControllerKey()
        capturing = {"on": False}

        def kp(_c, keyval, _code, st):
            if not capturing["on"]:
                return False
            name = Gdk.keyval_name(keyval) or ""
            usage = KC.GDK_TO_HID.get(name)
            if usage is None:
                return True
            if usage >= 0xE0:          # só um modificador: ainda esperando a tecla principal
                return True
            m = 0
            if st & Gdk.ModifierType.CONTROL_MASK:
                m |= KC.MOD_CTRL
            if st & Gdk.ModifierType.SHIFT_MASK:
                m |= KC.MOD_SHIFT
            if st & Gdk.ModifierType.ALT_MASK:
                m |= KC.MOD_ALT
            if st & Gdk.ModifierType.SUPER_MASK:
                m |= KC.MOD_WIN
            for bit, r in mods.items():
                r.set_active(bool(m & bit))
            result["act"] = Action(KC.KIND_KEY, usage, m)
            capturing["on"] = False
            cap_btn.set_label(tr("Capturar"))
            show()
            return True
        ctl.connect("key-pressed", kp)
        dlg.add_controller(ctl)

        def start_cap(_b):
            capturing["on"] = True
            cap_btn.set_label(tr("Aperte a tecla…"))
        cap_btn.connect("clicked", start_cap)

        ok = Gtk.Button(label=tr("Aplicar à tecla"))
        ok.add_css_class("suggested-action")
        ok.connect("clicked", lambda *_: (self._set_sel_action(result["act"]), dlg.close()))
        bottom = Gtk.Box(spacing=8)
        bottom.append(off_btn)
        bottom.append(Gtk.Box(hexpand=True))
        bottom.append(ok)
        for w in (g1, g2, list_btn, g3, macro_btn, preview, bottom):
            box.append(w)
        dlg.present(self)

    # ------------------------------------------------------------------ Iluminação
    def _page_light(self):
        g = Adw.PreferencesGroup(title=tr("Efeito"))
        self.mode_flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=5,
                                     min_children_per_line=3, column_spacing=8, row_spacing=8, homogeneous=True)
        self.mode_btns = {}
        first = None
        for mode, name, _opts, _col, _spd in LIGHT_MODES:
            b = Gtk.ToggleButton(label=tr(name))
            b.add_css_class("x98-mode")
            if first:
                b.set_group(first)
            else:
                first = b
            b.connect("toggled", self._on_mode, mode)
            self.mode_flow.append(b)
            self.mode_btns[mode] = b
        g.add(self.mode_flow)

        g2 = Adw.PreferencesGroup(title=tr("Ajustes do efeito"))
        self.bright = self._scale_row(g2, tr("Brilho"), 0, BRIGHTNESS_MAX, self._on_bright)
        self.speed = self._scale_row(g2, tr("Velocidade"), 0, SPEED_MAX, self._on_speed)
        self.dir_row = Adw.ComboRow(title=tr("Direção"))
        self.dir_row.connect("notify::selected", self._on_option)
        g2.add(self.dir_row)
        self.rainbow_row = Adw.SwitchRow(title=tr("Arco-íris"), subtitle=tr("Desligado, o efeito usa a cor abaixo"))
        self.rainbow_row.connect("notify::active", self._on_rainbow)
        g2.add(self.rainbow_row)
        self.color_row = Adw.ActionRow(title=tr("Cor"))
        cbox = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
        for c in PRESET_COLORS:
            b = Gtk.Button()
            b.add_css_class("x98-swatch")
            prov = Gtk.CssProvider()
            prov.load_from_string(f"button {{ background: rgb{c}; }}")
            b.get_style_context().add_provider(prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            b.connect("clicked", lambda _b, cc=c: self.light_color_btn.set_rgba(rgba(cc)))
            cbox.append(b)
        self.light_color_btn = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False),
                                                     rgba=rgba(self.cfg.light.rgb), valign=Gtk.Align.CENTER)
        self.light_color_btn.connect("notify::rgba", self._on_light_color)
        cbox.append(self.light_color_btn)
        self.color_row.add_suffix(cbox)
        g2.add(self.color_row)
        self.light_g2 = g2

        # personalizado: pintar tecla a tecla
        self.custom_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        ch = Gtk.Box(spacing=10)
        lbl = Gtk.Label(label=tr("Personalizado: escolha a cor e clique nas teclas para pintar."), xalign=0, hexpand=True,
                        wrap=True)
        lbl.add_css_class("x98-sub")
        self.paint_btn = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False), rgba=rgba(self.paint),
                                               valign=Gtk.Align.CENTER)
        self.paint_btn.connect("notify::rgba", lambda b, _p: setattr(self, "paint", from_rgba(b.get_rgba())))
        pal = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
        for c in PRESET_COLORS:
            b = Gtk.Button()
            b.add_css_class("x98-swatch")
            prov = Gtk.CssProvider()
            prov.load_from_string(f"button {{ background: rgb{c}; }}")
            b.get_style_context().add_provider(prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            b.connect("clicked", lambda _b, cc=c: self.paint_btn.set_rgba(rgba(cc)))
            pal.append(b)
        all_b = Gtk.Button(label=tr("Pintar todas"))
        all_b.connect("clicked", self._paint_all)
        clr = Gtk.Button(label=tr("Apagar todas"))
        clr.connect("clicked", self._paint_clear)
        for w in (lbl, pal, self.paint_btn, all_b, clr):
            ch.append(w)
        self.kv_paint = KeyboardView()       # preview of the effect; in Custom mode, the canvas to paint on
        self.kv_paint.connect("tecla-clicada", self._on_paint_key)
        self.custom_box.append(ch)
        preview = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        pv_bar = Gtk.Box(spacing=10)
        pv_lbl = Gtk.Label(label=tr("Mostrar a luz no desenho"), xalign=1, hexpand=True)
        pv_lbl.add_css_class("x98-sub")
        self.preview_sw = Gtk.Switch(active=bool(get_setting("preview_light", False)), valign=Gtk.Align.CENTER,
                                     tooltip_text=tr("Só muda a tela do app; o teclado não é afetado"))
        self.preview_sw.connect("notify::active", self._on_preview_toggle)
        pv_bar.append(pv_lbl)
        pv_bar.append(self.preview_sw)
        preview.append(pv_bar)
        pf = self._kbd_frame(self.kv_paint)
        preview.append(pf)
        note = self._note(tr("A prévia no desenho é uma aproximação: as animações rodam no próprio teclado. As cores "
                             "do modo Personalizado ficam guardadas neste computador, porque o teclado não as devolve "
                             "de forma confiável. Cada envio delas grava na memória do teclado, então o app espera uns "
                             "segundos entre um envio e outro."))
        self._lockable += [pf, self.custom_box, g, g2]
        self._page("luz", tr("Iluminação"), "weather-clear-symbolic", [preview, self.custom_box, g, g2, note], width=1080)

    def _scale_row(self, group, title, lo, hi, cb):
        row = Adw.ActionRow(title=title)
        sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, 1)
        sc.set_hexpand(True)
        sc.set_size_request(320, -1)
        sc.set_draw_value(True)
        sc.set_digits(0)
        for v in range(lo, hi + 1):
            sc.add_mark(v, Gtk.PositionType.BOTTOM, None)
        sc.connect("value-changed", cb)
        row.add_suffix(sc)
        group.add(row)
        sc.row = row
        return sc

    def _update_light_sensitivity(self):
        li = self.cfg.light
        _m, _n, opts, has_col, has_speed = MODE_INFO.get(li.mode, (0, "", [], True, True))
        custom = li.mode == protocol.CUSTOM_MODE
        self.custom_box.set_visible(custom)
        self.speed.row.set_visible(has_speed and not custom)
        self.rainbow_row.set_visible(has_col and not custom)
        self.color_row.set_visible(has_col and not custom and not li.rainbow)
        was, self._loading = self._loading, True
        self.dir_row.set_model(Gtk.StringList.new([tr(o) for o in opts]))
        self.dir_row.set_visible(bool(opts) and not custom)
        if opts:
            self.dir_row.set_selected(min(li.option, len(opts) - 1))
        self._loading = was

    def _on_mode(self, btn, mode):
        if not btn.get_active() or self._loading:
            return
        self.cfg.light.mode = mode
        opts = MODE_INFO[mode][2]
        self.cfg.light.option = 0 if not opts else min(self.cfg.light.option, len(opts) - 1)
        self._update_light_sensitivity()
        self._refresh_keyboard()
        self._touch("light")

    def _on_bright(self, sc):
        if not self._loading:
            self.cfg.light.brightness = int(sc.get_value())
            self._touch("light")

    def _on_speed(self, sc):
        if not self._loading:
            self.cfg.light.speed = int(sc.get_value())
            self._touch("light")

    def _on_option(self, row, _p):
        if not self._loading and row.get_visible():
            self.cfg.light.option = row.get_selected()
            self._touch("light")

    def _on_rainbow(self, row, _p):
        if not self._loading:
            self.cfg.light.rainbow = row.get_active()
            self._update_light_sensitivity()
            self._touch("light")

    def _on_light_color(self, btn, _p):
        if not self._loading:
            self.cfg.light.rgb = from_rgba(btn.get_rgba())
            self._touch("light")

    def _on_paint_key(self, _w, idx):
        if idx not in BY_INDEX:                  # the knob has no light
            return
        if self.cfg.light.mode != protocol.CUSTOM_MODE:
            self._presses.append((idx, time.monotonic() - self._t0))   # a click acts like a key press
            return
        if self.cfg.custom_colors.get(idx) == self.paint:
            self.cfg.custom_colors.pop(idx)
        else:
            self.cfg.custom_colors[idx] = self.paint
        self._touch("custom")
        self._refresh_keyboard()

    def _paint_all(self, _b):
        self.cfg.custom_colors = {i: self.paint for i in BY_INDEX}
        self._touch("custom")
        self._refresh_keyboard()

    def _paint_clear(self, _b):
        self.cfg.custom_colors = {}
        self._touch("custom")
        self._refresh_keyboard()

    # ------------------------------------------------------------------ Macros
    def _page_macros(self):
        self.macro_group = Adw.PreferencesGroup(title=tr("Seus macros"),
                                                description=tr("Grave uma sequência de teclas com os tempos reais e depois "
                                                               "atribua a uma tecla (aba Teclas → Trocar função)."))
        new = Gtk.Button(label=tr("Novo macro…"), halign=Gtk.Align.START)
        new.add_css_class("suggested-action")
        new.connect("clicked", lambda *_: self._macro_editor(None))
        self.macro_rows = []
        self._lockable += [self.macro_group, new]
        self._page("macros", tr("Macros"), "media-record-symbolic", [self.macro_group, new])
        self._render_macros()

    def _render_macros(self):
        for r in self.macro_rows:
            self.macro_group.remove(r)
        self.macro_rows = []
        if not self.macros:
            r = Adw.ActionRow(title=tr("Nenhum macro ainda"), subtitle=tr("Clique em “Novo macro…” para gravar um."))
            self.macro_group.add(r)
            self.macro_rows.append(r)
            return
        for i, m in enumerate(self.macros):
            keys = [KC.key_name(e.usage) for e in m.events if e.down or e.usage == MOUSE_MOVE]
            r = Adw.ActionRow(title=esc(f"M{i + 1} · {m.name}"),
                              subtitle=esc((" → ".join(keys[:8]) + (" …" if len(keys) > 8 else "")) or tr("vazio")))
            ed = Gtk.Button(icon_name="document-edit-symbolic", valign=Gtk.Align.CENTER, tooltip_text=tr("Editar"))
            ed.add_css_class("flat")
            ed.connect("clicked", lambda _b, n=i: self._macro_editor(n))
            de = Gtk.Button(icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER, tooltip_text=tr("Apagar"))
            de.add_css_class("flat")
            de.connect("clicked", lambda _b, n=i: self._macro_delete(n))
            r.add_suffix(ed)
            r.add_suffix(de)
            self.macro_group.add(r)
            self.macro_rows.append(r)

    def _macro_delete(self, n):
        del self.macros[n]
        # ajusta teclas que apontavam para macros
        for lay in self.cfg.layers:
            for k, a in list(lay.items()):
                if a.kind == KC.KIND_MACRO:
                    if a.code == n:
                        del lay[k]
                    elif a.code > n:
                        lay[k] = Action(KC.KIND_MACRO, a.code - 1, a.mods)
        prof.save_macros(self.macros)
        self._touch("keys", "macros")
        self._render_macros()

    def _macro_editor(self, n):
        m = self.macros[n] if n is not None else Macro(tr("Macro {}").format(len(self.macros) + 1))
        events = list(m.events)
        dlg = Adw.Dialog(title=tr("Editar macro") if n is not None else tr("Novo macro"), content_width=520,
                         content_height=520)
        tv = Adw.ToolbarView()
        tv.add_top_bar(Adw.HeaderBar())
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=12, margin_bottom=18,
                      margin_start=18, margin_end=18)
        tv.set_content(box)
        dlg.set_child(tv)
        g = Adw.PreferencesGroup()
        name = Adw.EntryRow(title=tr("Nome"), text=m.name)
        rep = Adw.SpinRow.new_with_range(1, 255, 1)
        rep.set_title(tr("Repetir"))
        rep.set_value(m.repeat)
        g.add(name)
        g.add(rep)
        rec = Gtk.ToggleButton(label=tr("● Gravar"))
        clear = Gtk.Button(label=tr("Limpar"))
        tools = Gtk.Box(spacing=8)
        tools.append(rec)
        tools.append(clear)
        listing = Gtk.Label(xalign=0, yalign=0, wrap=True, selectable=True)
        listing.add_css_class("monospace")
        sc = Gtk.ScrolledWindow(vexpand=True, min_content_height=200)
        sc.set_child(listing)
        last = {"t": None}

        def redraw():
            if not events:
                listing.set_label(tr("Clique em Gravar e digite. Os tempos entre as teclas são guardados."))
                return
            def name(e):
                return f"{KC.key_name(e.usage)} ({e.dx:+d}, {e.dy:+d})" if e.usage == MOUSE_MOVE else KC.key_name(e.usage)
            arrow = {True: "↓", False: "↑"}
            lines = [f"{'→' if e.usage == MOUSE_MOVE else arrow[bool(e.down)]} {name(e):<24} {e.delay_ms:>5} ms"
                     for e in events]
            listing.set_label("\n".join(lines))
        redraw()

        def now():
            return time.monotonic()

        def add(usage, down):
            t = now()
            if events and last["t"] is not None:
                ev = events[-1]
                cap = 255 if ev.usage == MOUSE_MOVE else 65535
                events[-1] = MacroEvent(ev.usage, ev.down, min(cap, int((t - last["t"]) * 1000)), ev.dx, ev.dy)
            last["t"] = t
            events.append(MacroEvent(usage, down, 10))
            redraw()

        # mouse buttons: clicked on this pad while recording (GTK 1 left, 2 middle, 3 right, 8 back, 9 forward)
        pad = Gtk.Label(label=tr("Clique aqui (com qualquer botão do mouse) para gravar cliques"), height_request=44)
        pad.add_css_class("card")
        pad.add_css_class("dim-label")
        click = Gtk.GestureClick(button=0)
        btn_code = {1: 0xF0, 3: 0xF1, 2: 0xF2, 8: 0xF3, 9: 0xF4}

        def on_click(g, _n, _x, _y, down):
            code = btn_code.get(g.get_current_button())
            if rec.get_active() and code is not None:
                add(code, down)
        click.connect("pressed", lambda g, n, x, y: on_click(g, n, x, y, True))
        click.connect("released", lambda g, n, x, y: on_click(g, n, x, y, False))
        pad.add_controller(click)
        # pointer moves: typed in (recording every motion would make huge macros), -127..127 per move
        mv = Gtk.Box(spacing=6)
        dx = Gtk.SpinButton.new_with_range(-127, 127, 1)
        dy = Gtk.SpinButton.new_with_range(-127, 127, 1)
        dx.set_value(0)
        dy.set_value(0)
        mvb = Gtk.Button(label=tr("Adicionar movimento"))

        def add_move(*_):
            if dx.get_value_as_int() or dy.get_value_as_int():
                last["t"] = None
                events.append(MacroEvent(MOUSE_MOVE, False, 10, dx.get_value_as_int(), dy.get_value_as_int()))
                redraw()
        mvb.connect("clicked", add_move)
        for wdg in (Gtk.Label(label=tr("Mover o mouse")), Gtk.Label(label="x"), dx, Gtk.Label(label="y"), dy, mvb):
            mv.append(wdg)
        ctl = Gtk.EventControllerKey()

        def kp(_c, keyval, _code, _st):
            if not rec.get_active():
                return False
            u = KC.GDK_TO_HID.get(Gdk.keyval_name(keyval) or "")
            if u is not None:
                add(u, True)
            return True

        def kr(_c, keyval, _code, _st):
            if not rec.get_active():
                return False
            u = KC.GDK_TO_HID.get(Gdk.keyval_name(keyval) or "")
            if u is not None:
                add(u, False)
            return True
        ctl.connect("key-pressed", kp)
        ctl.connect("key-released", kr)
        dlg.add_controller(ctl)
        rec.connect("toggled", lambda b: (b.set_label(tr("■ Parar") if b.get_active() else tr("● Gravar")),
                                          last.__setitem__("t", None)))
        clear.connect("clicked", lambda *_: (events.clear(), redraw()))
        save = Gtk.Button(label=tr("Salvar macro"), halign=Gtk.Align.END)
        save.add_css_class("suggested-action")

        def do_save(*_):
            mm = Macro(name.get_text().strip() or m.name, list(events), int(rep.get_value()))
            if n is None:
                self.macros.append(mm)
            else:
                self.macros[n] = mm
            prof.save_macros(self.macros)
            self._touch("macros")
            self._render_macros()
            dlg.close()
        save.connect("clicked", do_save)
        for w in (g, tools, pad, mv, sc, save):
            box.append(w)
        dlg.present(self)

    # ------------------------------------------------------------------ Tela
    def _page_screen(self):
        g = Adw.PreferencesGroup(title=tr("Relógio"),
                                 description=tr("A tela mostra data, hora e bateria. O relógio do teclado é acertado "
                                                "pelo computador."))
        self.clock_row = Adw.SwitchRow(title=tr("Acertar o relógio ao conectar pelo cabo"),
                                       subtitle=tr("Como o app oficial faz"),
                                       active=bool(get_setting("clock_on_connect", True)))
        self.clock_row.connect("notify::active", self._on_clock_auto)
        g.add(self.clock_row)
        now_row = Adw.ActionRow(title=tr("Acertar agora"), subtitle=tr("Usa a hora deste computador"))
        nb = Gtk.Button(label=tr("Acertar"), valign=Gtk.Align.CENTER)
        nb.connect("clicked", lambda *_: self.worker.set_clock())
        now_row.add_suffix(nb)
        g.add(now_row)
        self._clock_btn = nb
        self.lang_row = Adw.ActionRow(title=tr("Idioma da tela"),
                                      subtitle=tr("Alterna entre inglês e chinês, como o botão do site oficial"))
        lb = Gtk.Button(label=tr("Trocar"), valign=Gtk.Align.CENTER)
        lb.connect("clicked", lambda *_: self.worker.switch_screen_language())
        self.lang_row.add_suffix(lb)
        self.lang_row.set_visible(False)
        g.add(self.lang_row)

        w, h = SCREEN_SIZE
        self.pic_group = Adw.PreferencesGroup(
            title=tr("Imagens da tela"),
            description=tr("O teclado guarda {} imagens de {} × {}. A imagem escolhida é recortada no centro para "
                           "caber. Só pelo cabo USB.").format(SCREEN_SLOTS, w, h))
        self.pic_rows = []
        for slot in range(SCREEN_SLOTS):
            r = Adw.ActionRow(title=tr("Imagem {}").format(slot + 1))
            thumb = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True)
            thumb.set_size_request(96, 54)
            thumb.add_css_class("x98-thumb")
            path = self._pic_path(slot)
            if os.path.exists(path):
                thumb.set_filename(path)
            r.add_prefix(thumb)
            b = Gtk.Button(label=tr("Escolher imagem…"), valign=Gtk.Align.CENTER)
            b.connect("clicked", lambda _b, n=slot: self._choose_picture(n))
            r.add_suffix(b)
            r.thumb = thumb
            self.pic_group.add(r)
            self.pic_rows.append(r)
        self.gif_group = Adw.PreferencesGroup(
            title=tr("Animação (GIF)"),
            description=tr("Um GIF de 2 a {} quadros, recortado no centro como as imagens. O teclado guarda uma "
                           "animação; as teclas do próprio teclado escolhem o que a tela mostra. Só pelo cabo USB.")
            .format(protocol.gif_max_frames(w, h)))
        self.gif_row = Adw.ActionRow(title=tr("Animação"))
        self.gif_thumb = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True)
        self.gif_thumb.set_size_request(96, 54)
        self.gif_thumb.add_css_class("x98-thumb")
        if os.path.exists(self._pic_path("gif")):
            self.gif_thumb.set_filename(self._pic_path("gif"))
        self.gif_row.add_prefix(self.gif_thumb)
        gb = Gtk.Button(label=tr("Escolher GIF…"), valign=Gtk.Align.CENTER)
        gb.connect("clicked", self._choose_gif)
        self.gif_row.add_suffix(gb)
        self.gif_group.add(self.gif_row)
        self.pic_note = self._note("", "x98-warn")
        self._lockable += [g, self.pic_group, self.gif_group]
        self._page("tela", tr("Tela"), "video-display-symbolic", [g, self.pic_group, self.gif_group, self.pic_note])

    @staticmethod
    def _pic_path(slot):
        base = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "attack-shark-x98")
        return os.path.join(base, f"screen-{slot + 1 if isinstance(slot, int) else slot}.png")

    def _on_clock_auto(self, row, _p):
        set_setting("clock_on_connect", row.get_active())
        self.worker.sync_clock = row.get_active()

    def _update_screen_page(self):
        can = self.state == CONNECTED and bool(self.info.get("draw"))
        for r in self.pic_rows:
            r.set_sensitive(can)
        self.gif_row.set_sensitive(can)
        self.lang_row.set_visible(self.state == CONNECTED and bool(self.info.get("screen_lang")))
        self._clock_btn.set_sensitive(self.state == CONNECTED)
        if self.state != CONNECTED:
            txt = ""
        elif self.kind != "cable":
            txt = tr("Para mandar imagens, conecte o teclado pelo cabo USB.")
        elif not self.info.get("draw"):
            txt = tr("Mandar imagens para esta revisão do X98 PRO ({}) ainda não foi confirmado por ninguém, então o "
                     "app não tenta.").format(self.info.get("device_id", "?"))
        elif self.info.get("draw_experimental"):
            txt = tr("Experimental nesta revisão ({}): ela declara a mesma tela das outras e o site oficial manda as "
                     "imagens do mesmo jeito, mas ninguém confirmou ainda. O app só manda a imagem se o teclado "
                     "responder que está pronto; se não aparecer na tela, avise.").format(self.info.get("device_id", "?"))
        else:
            txt = tr("Ainda não testado num X98 PRO de verdade. O envio leva alguns segundos; não desconecte o cabo.")
        self.pic_note.set_label(txt)
        self.pic_note.set_visible(bool(txt))

    def _choose_picture(self, slot):
        fd = Gtk.FileDialog(title=tr("Imagem para a tela"))
        flt = Gtk.FileFilter(name=tr("Imagens"))
        flt.add_pixbuf_formats()
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(flt)
        fd.set_filters(store)

        def done(d, res):
            try:
                f = d.open_finish(res)
            except GLib.Error:
                return
            try:
                rgb, png = self._fit_picture(f.get_path())
            except (GLib.Error, OSError, ValueError) as e:
                self.toasts.add_toast(Adw.Toast(title=esc(tr("Não consegui abrir a imagem ({}).").format(e))))
                return
            self._confirm_picture(slot, rgb, png)
        fd.open(self, None, done)

    @staticmethod
    def _fit_picture(path):
        """Scale and centre-crop to the screen size -> (RGB bytes row-major, pixbuf for the thumbnail)."""
        return pictures.fit_file(path, *SCREEN_SIZE)

    def _choose_gif(self, _b):
        fd = Gtk.FileDialog(title=tr("Animação para a tela"))
        flt = Gtk.FileFilter(name="GIF")
        flt.add_pattern("*.gif")
        flt.add_pattern("*.GIF")
        flt.add_mime_type("image/gif")
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(flt)
        fd.set_filters(store)

        def done(d, res):
            try:
                path = d.open_finish(res).get_path()
                anim = pictures.read_animation(path, *SCREEN_SIZE, protocol.gif_max_frames(*SCREEN_SIZE))
            except (GLib.Error, OSError, ValueError) as e:
                self.toasts.add_toast(Adw.Toast(title=esc(tr("Não consegui abrir a imagem ({}).").format(e))))
                return
            if anim is None:
                self.toasts.add_toast(Adw.Toast(title=tr("Esse arquivo não é um GIF animado; para uma imagem parada, "
                                                         "use os espaços de imagem acima.")))
                return
            self._confirm_gif(*anim)
        fd.open(self, None, done)

    def _confirm_gif(self, frames, delay, first, total):
        n = len(frames)
        gap = 0.015 if self.info.get("draw_experimental") else 0.005
        minutes = max(1, round(n * 1158 * (gap + 0.002) / 60))
        body = tr("{} quadros, {} ms cada. A animação que estiver no teclado será substituída. Pode levar até uns {} "
                  "min; não desconecte o cabo.").format(n, delay, minutes)
        if total > n:
            body += "\n\n" + tr("O GIF tem {} quadros; o teclado só tem espaço para os primeiros {}.").format(total, n)
        if self.info.get("draw_experimental"):
            body += "\n\n" + tr("Nesta revisão o envio é experimental.")
        d = Adw.AlertDialog(heading=tr("Mandar a animação para a tela?"), body=body)
        pic = Gtk.Picture.new_for_pixbuf(first)
        pic.set_size_request(240, 135)
        d.set_extra_child(pic)
        d.add_response("cancel", tr("Cancelar"))
        d.add_response("send", tr("Mandar"))
        d.set_response_appearance("send", Adw.ResponseAppearance.SUGGESTED)

        def done(dlg, res):
            if dlg.choose_finish(res) != "send":
                return
            path = self._pic_path("gif")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            first.savev(path, "png", [], [])
            self.gif_thumb.set_filename(path)
            self.toasts.add_toast(Adw.Toast(title=tr("Mandando a animação para a tela…")))
            self.worker.upload_gif(frames, delay)
        d.choose(self, None, done)

    def _confirm_picture(self, slot, rgb, pb):
        body = tr("A imagem que estiver nesse espaço do teclado será substituída.")
        if self.info.get("draw_experimental"):
            body += "\n\n" + tr("Nesta revisão o envio é experimental e leva uns 20 segundos.")
        d = Adw.AlertDialog(heading=tr("Mandar para a Imagem {}?").format(slot + 1), body=body)
        pic = Gtk.Picture.new_for_pixbuf(pb)
        pic.set_size_request(240, 135)
        d.set_extra_child(pic)
        d.add_response("cancel", tr("Cancelar"))
        d.add_response("send", tr("Mandar"))
        d.set_response_appearance("send", Adw.ResponseAppearance.SUGGESTED)

        def done(dlg, res):
            if dlg.choose_finish(res) != "send":
                return
            path = self._pic_path(slot)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            pb.savev(path, "png", [], [])
            self.pic_rows[slot].thumb.set_filename(path)
            self.toasts.add_toast(Adw.Toast(title=tr("Mandando a imagem para a tela…")))
            self.worker.upload_screen(slot, rgb)
        d.choose(self, None, done)

    # ------------------------------------------------------------------ Ajustes
    def _page_settings(self):
        g = Adw.PreferencesGroup(title=tr("Energia"),
                                 description=tr("Sem uso por esse tempo, no 2.4G e no Bluetooth."))
        self.sleep_row = Adw.ComboRow(title=tr("Apagar a luz e descansar após"))
        self.sleep_row.connect("notify::selected", self._on_sleep)
        self.deep_row = Adw.ComboRow(title=tr("Dormir profundamente após"),
                                     subtitle=tr("Para acordar, aperte uma tecla e espere um instante"))
        self.deep_row.connect("notify::selected", self._on_sleep)
        g.add(self.sleep_row)
        g.add(self.deep_row)
        g2 = Adw.PreferencesGroup(title=tr("Teclado"))
        self.game_row = Adw.SwitchRow(title=tr("Modo jogo"),
                                      subtitle=tr("Desativa a tecla Win (fica gravado no próprio teclado)"))
        self.game_row.connect("notify::active", self._on_game)
        g2.add(self.game_row)
        self.debounce_row = Adw.SpinRow.new_with_range(1, 10, 1)
        self.debounce_row.set_title(tr("Debounce"))
        self.debounce_row.set_subtitle(tr("Tempo que o teclado espera para aceitar um toque. Menor responde mais "
                                          "rápido; aumente se alguma tecla repetir sozinha"))
        self.debounce_row.connect("notify::value", self._on_debounce)
        g2.add(self.debounce_row)
        reset = Adw.ActionRow(title=tr("Restaurar padrão de fábrica"),
                              subtitle=tr("Apaga remapeamentos, macros e luz gravados no teclado (só pelo cabo)"))
        rb = Gtk.Button(label=tr("Restaurar…"), valign=Gtk.Align.CENTER)
        rb.add_css_class("destructive-action")
        rb.connect("clicked", self._factory_reset)
        reset.add_suffix(rb)
        g2.add(reset)
        g3 = Adw.PreferencesGroup(title=tr("Sistema"))
        self.autoos_row = Adw.SwitchRow(title=tr("Detectar Windows ou macOS sozinho"),
                                        subtitle=tr("O teclado escolhe sozinho a camada de Windows ou de Mac"))
        self.autoos_row.connect("notify::active", self._on_options)
        self.macmode_row = Adw.ActionRow(title=tr("Modo atual"), subtitle=tr("Trocado no próprio teclado"))
        self.macmode_lbl = Gtk.Label(valign=Gtk.Align.CENTER)
        self.macmode_lbl.add_css_class("dim-label")
        self.macmode_row.add_suffix(self.macmode_lbl)
        g3.add(self.autoos_row)
        g3.add(self.macmode_row)
        self.opt_group = Adw.PreferencesGroup(title=tr("Opções do próprio teclado"),
                                              description=tr("Só nesta revisão (1996); nas outras ninguém decifrou "
                                                             "ainda onde ficam."))
        self.winlock_row = Adw.SwitchRow(title=tr("Travar a tecla Win"),
                                         subtitle=tr("Pelo firmware; o Modo jogo acima faz isso desativando a tecla"))
        self.wasd_row = Adw.SwitchRow(title=tr("Trocar WASD com as setas"))
        self.ledoff_row = Adw.SwitchRow(title=tr("Desligar a luz de fundo"))
        for r in (self.winlock_row, self.wasd_row, self.ledoff_row):
            r.connect("notify::active", self._on_options)
            self.opt_group.add(r)
        g4 = Adw.PreferencesGroup(title=tr("Backup do teclado"),
                                  description=tr("Os 3 perfis (teclas normais e Fn), os macros usados, a luz e os "
                                                 "ajustes, lidos do teclado num arquivo. As cores tecla a tecla não "
                                                 "entram: o teclado não deixa lê-las."))
        exp = Adw.ActionRow(title=tr("Salvar backup…"), subtitle=tr("Pelo cabo ou pelo receptor"))
        eb = Gtk.Button(label=tr("Salvar…"), valign=Gtk.Align.CENTER)
        eb.connect("clicked", self._export_backup)
        exp.add_suffix(eb)
        imp = Adw.ActionRow(title=tr("Restaurar backup…"),
                            subtitle=tr("Grava no teclado só o que for diferente (só pelo cabo)"))
        ib = Gtk.Button(label=tr("Restaurar…"), valign=Gtk.Align.CENTER)
        ib.connect("clicked", self._import_backup)
        imp.add_suffix(ib)
        g4.add(exp)
        g4.add(imp)
        note = self._note(tr("Este app ainda não foi testado num X98 PRO de verdade: o protocolo vem do projeto sharkfin. "
                             "Quando o teclado conecta, o app lê as configurações dele e mostra o que ele tem; cada "
                             "mudança é gravada logo depois de feita."), "x98-warn")
        self._lockable += [g, g2, g3, self.opt_group, g4]
        self._page("ajustes", tr("Ajustes"), "emblem-system-symbolic", [g, g2, g3, self.opt_group, g4, note])

    def _on_options(self, *_):
        if self._loading:
            return
        if self.cfg.auto_os is not None:
            self.cfg.auto_os = self.autoos_row.get_active()
        if self.cfg.options is not None:
            self.cfg.options = {"win_lock": self.winlock_row.get_active(), "wasd": self.wasd_row.get_active(),
                                "led_off": self.ledoff_row.get_active()}
        self._touch("options")

    def _export_backup(self, _b):
        fd = Gtk.FileDialog(title=tr("Salvar backup do teclado"),
                            initial_name=f"x98-pro-{self.info.get('device_id', '')}-backup.json")

        def done(d, res):
            try:
                f = d.save_finish(res)
            except GLib.Error:
                return
            self.worker.export_backup(f.get_path())
            self.toasts.add_toast(Adw.Toast(title=tr("Lendo o teclado…"), timeout=2))
        fd.save(self, None, done)

    def _import_backup(self, _b):
        fd = Gtk.FileDialog(title=tr("Restaurar backup do teclado"))
        flt = Gtk.FileFilter(name="JSON")
        flt.add_pattern("*.json")
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(flt)
        fd.set_filters(store)

        def done(d, res):
            try:
                f = d.open_finish(res)
                with open(f.get_path()) as fh:
                    data = json.load(fh)
            except GLib.Error:
                return
            except (OSError, ValueError) as e:
                self.toasts.add_toast(Adw.Toast(title=esc(tr("Não consegui abrir o arquivo ({}).").format(e))))
                return
            a = Adw.AlertDialog(heading=tr("Restaurar este backup?"),
                                body=tr("Teclas, macros, luz e ajustes dos 3 perfis do teclado ficam iguais aos do "
                                        "arquivo. Pode levar um minuto."))
            a.add_response("cancel", tr("Cancelar"))
            a.add_response("go", tr("Restaurar"))
            a.set_response_appearance("go", Adw.ResponseAppearance.DESTRUCTIVE)
            a.connect("response", lambda _d, r: r == "go" and self.worker.import_backup(data))
            a.present(self)
        fd.open(self, None, done)

    @staticmethod
    def _fill_times(row, choices, value):
        opts = sorted(set(choices) | {value}) if value else list(choices)
        row.set_model(Gtk.StringList.new([_dur(v) for v in opts]))
        row.choices = opts
        row.set_selected(opts.index(value) if value in opts else 0)

    def _on_game(self, row, _p):
        if self._loading:
            return
        self.cfg.set_action(LAYER_NORMAL, WIN_KEY, Action(KC.KIND_OFF) if row.get_active() else DEFAULT)
        self._touch("keys")
        self._update_key_card()
        self._refresh_keyboard()

    def _on_sleep(self, _row, _p):
        if self._loading:
            return
        a = self.sleep_row.choices[self.sleep_row.get_selected()]
        b = self.deep_row.choices[self.deep_row.get_selected()]
        self.cfg.sleep = (a, a, max(a, b), max(a, b))
        self._touch("settings")

    def _on_debounce(self, row, _p):
        if not self._loading:
            self.cfg.debounce = int(row.get_value())
            self._touch("settings")

    def _factory_reset(self, _b):
        d = Adw.AlertDialog(heading=tr("Restaurar o padrão de fábrica?"),
                            body=tr("O teclado volta à luz e às teclas originais. Seus perfis no computador não são apagados."))
        d.add_response("cancel", tr("Cancelar"))
        d.add_response("reset", tr("Restaurar"))
        d.set_response_appearance("reset", Adw.ResponseAppearance.DESTRUCTIVE)

        def done(dlg, res):
            if dlg.choose_finish(res) == "reset":
                self.worker.factory_reset()
        d.choose(self, None, done)

    # ------------------------------------------------------------------ Perfis
    def _page_profiles(self):
        self.prof_group = Adw.PreferencesGroup(title=tr("Perfis salvos"),
                                               description=tr("Guarde a configuração inteira (luz, teclas e ajustes) "
                                                              "para trocar depois."))
        bar = Gtk.Box(spacing=8)
        sv = Gtk.Button(label=tr("Salvar configuração atual…"))
        sv.add_css_class("suggested-action")
        sv.connect("clicked", self._save_profile_dialog)
        imp = Gtk.Button(label=tr("Importar…"))
        imp.connect("clicked", self._import_profile)
        bar.append(sv)
        bar.append(imp)
        self.prof_rows = []
        self._page("perfis", tr("Perfis"), "folder-symbolic", [self.prof_group, bar])
        self._render_profiles()

    def _render_profiles(self):
        for r in self.prof_rows:
            self.prof_group.remove(r)
        self.prof_rows = []
        self._load_btns = []
        if not self._profiles:
            r = Adw.ActionRow(title=tr("Nenhum perfil ainda"))
            self.prof_group.add(r)
            self.prof_rows.append(r)
            return
        for name in sorted(self._profiles):
            d = self._profiles[name]
            nk = sum(len(v) for v in d.get("layers", []))
            r = Adw.ActionRow(title=esc(name), subtitle=tr("{} teclas trocadas").format(nk))
            for icon, tip, cb in (("document-open-symbolic", tr("Carregar"), self._apply_profile),
                                  ("document-save-as-symbolic", tr("Exportar"), self._export_profile),
                                  ("user-trash-symbolic", tr("Apagar"), self._delete_profile)):
                b = Gtk.Button(icon_name=icon, valign=Gtk.Align.CENTER, tooltip_text=tip)
                b.add_css_class("flat")
                b.connect("clicked", lambda _b, n=name, f=cb: f(n))
                if cb == self._apply_profile:
                    b.set_sensitive(self.state == CONNECTED)
                    self._load_btns.append(b)
                r.add_suffix(b)
            self.prof_group.add(r)
            self.prof_rows.append(r)

    def _save_profile_dialog(self, _b):
        d = Adw.AlertDialog(heading=tr("Salvar perfil"))
        e = Gtk.Entry(placeholder_text=tr("Nome do perfil"))
        d.set_extra_child(e)
        d.add_response("cancel", tr("Cancelar"))
        d.add_response("save", tr("Salvar"))
        d.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)

        def done(dlg, res):
            if dlg.choose_finish(res) == "save" and e.get_text().strip():
                self._profiles[e.get_text().strip()] = self.cfg.to_dict()
                prof.save_all(self._profiles)
                self._render_profiles()
        d.choose(self, None, done)

    def _apply_profile(self, name):
        cur = self.cfg.profile
        self.cfg = Config.from_dict(self._profiles[name])
        self.cfg.profile = cur
        self._load_ui()
        self._touch("light", "custom", "keys", "settings")
        self.toasts.add_toast(Adw.Toast(title=tr("Perfil “{}” carregado.").format(esc(name))))

    def _delete_profile(self, name):
        self._profiles.pop(name, None)
        prof.save_all(self._profiles)
        self._render_profiles()

    def _export_profile(self, name):
        fd = Gtk.FileDialog(initial_name=f"{name}.json")

        def done(d, res):
            try:
                f = d.save_finish(res)
            except GLib.Error:
                return
            with open(f.get_path(), "w") as fh:
                json.dump({"name": name, "x98": self._profiles[name]}, fh, indent=2, ensure_ascii=False)
        fd.save(self, None, done)

    def _import_profile(self, _b):
        fd = Gtk.FileDialog()

        def done(d, res):
            try:
                f = d.open_finish(res)
                data = json.load(open(f.get_path()))
                cfg = Config.from_dict(data.get("x98", data))
            except (GLib.Error, OSError, ValueError, TypeError, KeyError):
                self.toasts.add_toast(Adw.Toast(title=tr("Arquivo de perfil inválido")))
                return
            name = data.get("name") or os.path.splitext(os.path.basename(f.get_path()))[0]
            self._profiles[name] = cfg.to_dict()
            prof.save_all(self._profiles)
            self._render_profiles()
        fd.open(self, None, done)

    # ------------------------------------------------------------------ estado e gravação
    def _load_ui(self):
        self._loading = True
        li = self.cfg.light
        if li.mode not in self.mode_btns:
            li.mode = LIGHT_MODES[0][0]
        self.mode_btns[li.mode].set_active(True)
        self.bright.set_value(li.brightness)
        self.speed.set_value(li.speed)
        self.rainbow_row.set_active(li.rainbow)
        self.light_color_btn.set_rgba(rgba(li.rgb))
        self.debounce_row.set_value(self.cfg.debounce)
        self._fill_times(self.sleep_row, SLEEP_CHOICES, self.cfg.sleep[1])
        self._fill_times(self.deep_row, DEEP_CHOICES, self.cfg.sleep[3])
        if 0 <= self.cfg.profile < 3:
            self.onboard_btns[self.cfg.profile].set_active(True)
        self.autoos_row.set_visible(self.cfg.auto_os is not None)
        self.autoos_row.set_active(bool(self.cfg.auto_os))
        mac = getattr(self, "mac_mode", None)
        self.macmode_row.set_visible(mac is not None)
        self.macmode_lbl.set_label("macOS" if mac else "Windows")
        self.opt_group.set_visible(self.cfg.options is not None)
        op = self.cfg.options or {}
        self.winlock_row.set_active(bool(op.get("win_lock")))
        self.wasd_row.set_active(bool(op.get("wasd")))
        self.ledoff_row.set_active(bool(op.get("led_off")))
        self._loading = False
        self._update_light_sensitivity()
        self._update_key_card()
        self._refresh_keyboard()
        self._update_save_state()

    def _refresh_keyboard(self):
        if hasattr(self, "game_row"):
            was, self._loading = self._loading, True
            self.game_row.set_active(self.cfg.action(LAYER_NORMAL, WIN_KEY).kind == KC.KIND_OFF)
            self._loading = was
        acts = self.cfg.layers[self.layer]
        self.kv.selected = {self.sel} if self.sel is not None else set()
        self.kv.marked = {k: KC.short(a) for k, a in acts.items()}
        self.kv.colors = {k: (60, 40, 30) for k in FN_LOCKED | self.unmapped}
        self.kv.dim = False
        self.kv.knob = bool(self.info.get("knob"))
        self.kv.refresh()
        if hasattr(self, "kv_paint"):
            custom = self.cfg.light.mode == protocol.CUSTOM_MODE
            self.kv_paint.colors = dict(self.cfg.custom_colors) if custom else {}
            self.kv_paint.refresh()

    def _touch(self, *_sections):
        """Every change is written to the keyboard shortly after (debounced, so dragging a slider or painting
        several keys becomes one write)."""
        if self.state != CONNECTED:     # the controls are locked then; never keep changes for later
            return
        prof.save_last(self.cfg)
        self._failed = False
        self._schedule_write()

    def _schedule_write(self, delay=450):
        if self._write_timer:
            GLib.source_remove(self._write_timer)
        self._write_timer = GLib.timeout_add(delay, self._write_now)
        self._update_save_state()

    @staticmethod
    def _snapshot(cfg, macros):
        """Normalised copy of everything that gets written (with the macros that keys use)."""
        d = cfg.to_dict()
        d["profile"] = cfg.profile
        used = sorted({a.code for lay in cfg.layers for a in lay.values() if a.kind == KC.KIND_MACRO})
        d["macros"] = {str(i): prof.macro_to_dict(macros[i]) for i in used if i < len(macros)}
        return json.loads(json.dumps(d, sort_keys=True))

    def _pending(self):
        """Sections whose current value differs from what the keyboard holds."""
        a, b = self._snapshot(self.cfg, self.macros), self._applied
        out = set()
        if a["light"] != b.get("light"):
            out.add("light")
        if self.cfg.light.mode == protocol.CUSTOM_MODE and a["custom_colors"] != b.get("custom_colors"):
            out.add("custom")
        if a["layers"] != b.get("layers"):
            out.add("keys")
        if a["macros"] != b.get("macros"):
            out.add("macros")
        if a["debounce"] != b.get("debounce") or a["sleep"] != b.get("sleep"):
            out.add("settings")
        if a.get("auto_os") != b.get("auto_os") or a.get("options") != b.get("options"):
            out.add("options")
        return out

    def _write_now(self):
        self._write_timer = None
        if self.state != CONNECTED or self._inflight is not None or self._failed:
            self._update_save_state()
            return False                    # _on_write / _on_state try again when it makes sense
        pend = self._pending()
        if pend:
            self._inflight = self._snapshot(self.cfg, self.macros)
            self.worker.apply(self.cfg, sorted(pend), self.macros)
        self._update_save_state()
        return False

    def _update_save_state(self):
        if not hasattr(self, "save_lbl"):
            return
        pend = bool(self._pending())
        if self._inflight is not None or (pend and self.state == CONNECTED and not self._failed):
            txt = tr("Gravando…")
        elif pend:
            txt = tr("⚠ Não gravado")
        elif self.state == CONNECTED:
            txt = tr("✓ Gravado no teclado")
        else:
            txt = ""
        self.save_lbl.set_label(txt)
        busy = self._inflight is not None or pend
        for b in getattr(self, "onboard_btns", []):
            b.set_sensitive(not busy)

    def _remember_custom(self):
        self._customs[str(self.cfg.profile)] = {str(k): list(v) for k, v in self.cfg.custom_colors.items()}
        set_setting("custom_colors", self._customs)

    def _on_write(self, ok, msg):
        if ok and self._inflight is not None:
            self._applied = self._inflight
            prof.save_applied(self._applied)
            self._remember_custom()
        if self._inflight is not None:
            self._inflight = None
            self._failed = not ok
        if not ok or msg != tr("Gravado no teclado"):
            self.toasts.add_toast(Adw.Toast(title=esc(msg), timeout=3 if ok else 6))
        if ok and self._pending():
            self._schedule_write(100)       # something changed while the last write was running
        self._update_save_state()

    def _on_sync(self, data):
        """The keyboard's own settings, read when it connects or changes profile: they replace what is shown."""
        if self._write_timer:
            GLib.source_remove(self._write_timer)
            self._write_timer = None
        d = dict(data.get("config", {}))
        d["custom_colors"] = self._customs.get(str(data.get("profile", 0)), {})
        cfg = Config.from_dict(d)
        cfg.profile = data.get("profile", 0)
        for slot, (repeat, events) in sorted(data.get("macros", {}).items()):
            evs = [MacroEvent(*ev) for ev in events]
            while len(self.macros) <= slot:
                self.macros.append(Macro(tr("Macro {}").format(len(self.macros) + 1)))
            m = self.macros[slot]
            if [e.key() for e in m.events] != [e.key() for e in evs] or m.repeat != repeat:
                self.macros[slot] = Macro(m.name, evs, repeat)
        prof.save_macros(self.macros)
        self._render_macros()
        self.unmapped = set(data.get("unmapped", []))
        self.mac_mode = data.get("mac_mode")
        self.cfg = cfg
        self._applied = self._snapshot(cfg, self.macros)
        prof.save_applied(self._applied)
        self._inflight, self._failed = None, False
        self._load_ui()

    def _on_onboard(self, btn, n):
        if not btn.get_active() or self._loading or self.state != CONNECTED or n == self.cfg.profile:
            return
        self.worker.set_profile(n)

    def _on_info(self, info):
        if "slot_cache" in info:
            set_setting("slot_cache", info.pop("slot_cache"))
        self.info.update(info)
        parts = []
        if self.state == CONNECTED and self.info.get("device"):
            parts.append(self.info["device"])
        bat = self.info.get("battery")
        if self.state == CONNECTED and self.kind == "dongle" and bat is not None:
            parts.append(tr("Bateria {}%").format(bat))
        elif self.state == CONNECTED and self.kind == "cable":
            parts.append(tr("Carregando pelo cabo"))
        self.info_lbl.set_label(" · ".join(parts))
        self._update_screen_page()
        self._refresh_keyboard()

    def _on_state(self, state, kind, path):
        self.state, self.kind = state, kind
        for c in ("ok", "warn", "bad"):
            self.status.remove_css_class(c)
        if state == CONNECTED:
            self.status.set_label(tr("● Conectado pelo cabo") if kind == "cable" else tr("● Conectado pelo receptor 2.4G"))
            self.status.add_css_class("ok")
            self.banner.set_revealed(False)
        elif state == NO_PERMISSION:
            self.status.set_label(tr("● Sem permissão de acesso"))
            self.status.add_css_class("bad")
            self.banner.set_title(tr("O sistema não deixou o app acessar o teclado. Instale a regra de acesso (udev)."))
            self.banner.set_button_label(tr("Como instalar"))
            self.banner.set_revealed(True)
        elif state == ASLEEP:
            self.status.set_label(tr("● Teclado dormindo"))
            self.status.add_css_class("warn")
            self.banner.set_title(tr("O receptor está conectado, mas o teclado está dormindo ou desligado. Aperte uma tecla."))
            self.banner.set_button_label("")
            self.banner.set_revealed(True)
        elif state == UNSUPPORTED:
            self.status.set_label(tr("● Teclado não reconhecido"))
            self.status.add_css_class("bad")
            self.banner.set_title(tr("Este teclado respondeu com um modelo que o app não conhece ({}). Por segurança, "
                                     "nada é gravado nele.").format(self.info.get("device_id", "?")))
            self.banner.set_button_label("")
            self.banner.set_revealed(True)
        else:
            self.status.set_label(tr("● Teclado não encontrado"))
            self.status.add_css_class("warn")
            self.banner.set_title(tr("Conecte o X98 PRO pelo cabo USB ou pelo receptor 2.4G para mudar as configurações."))
            self.banner.set_button_label("")
            self.banner.set_revealed(True)
        for w in self._lockable + self._load_btns:
            w.set_sensitive(state == CONNECTED)
        if state == CONNECTED:
            self._failed = False
            self._schedule_write(300)
        else:
            self._update_save_state()
        self._on_info({})
        self._poll_leds()
        return False

    def _banner_clicked(self, _b):
        d = Adw.AlertDialog(heading=tr("Permissão de acesso"),
                            body=tr("Rode no terminal, dentro da pasta onde você baixou o repositório:\n\n    ./install.sh\n\n"
                                    "Ele pede sua senha uma vez para copiar a regra udev. Depois desconecte e reconecte o "
                                    "teclado ou o receptor."))
        d.add_response("ok", "OK")
        d.present(self)

    def _close(self, *_):
        GLib.source_remove(self._led_timer)
        GLib.source_remove(self._anim_timer)
        prof.save_last(self.cfg)
        self.worker.shutdown()
        return False


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=os.environ.get("X98_APP_ID", APP_ID), flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_startup(self):
        Adw.Application.do_startup(self)
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        css = Gtk.CssProvider()
        css.load_from_path(os.path.join(os.path.dirname(__file__), "style.css"))
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        for name, cb in (("sobre", self._about), ("diagnostico", self._diagnostic)):
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", cb)
            self.add_action(a)
        la = Gio.SimpleAction.new_stateful("idioma", GLib.VariantType.new("s"), GLib.Variant.new_string(i18n.LANG))
        la.connect("activate", self._change_lang)
        self.add_action(la)

    def _change_lang(self, action, value):
        code = value.get_string()
        if code == i18n.LANG:
            return
        action.set_state(value)
        set_language(code)
        win = self.props.active_window
        d = Adw.AlertDialog(heading=tr("Reiniciar para aplicar o idioma"),
                            body=tr("O app precisa reabrir para trocar o idioma. Nada no teclado muda."))
        d.add_response("later", tr("Depois"))
        d.add_response("now", tr("Reiniciar agora"))
        d.set_response_appearance("now", Adw.ResponseAppearance.SUGGESTED)

        def done(dlg, res):
            if dlg.choose_finish(res) == "now":
                import sys
                if win:
                    win.worker.shutdown()
                os.execv(sys.executable, [sys.executable] + sys.argv)
        d.choose(win, None, done)

    def _diagnostic(self, *_):
        from . import diagnostics
        win = self.props.active_window
        fd = Gtk.FileDialog(initial_name="x98-diagnostico.txt")

        def done(d, res):
            try:
                f = d.save_finish(res)
            except GLib.Error:
                return
            with open(f.get_path(), "w") as fh:
                fh.write(diagnostics.report())
            win.toasts.add_toast(Adw.Toast(title=tr("Diagnóstico salvo")))
        fd.save(win, None, done)

    def do_activate(self):
        w = self.props.active_window or Window(self)
        w.present()

    def _about(self, *_):
        d = Adw.AboutDialog(application_name="Attack Shark X98 PRO", application_icon=APP_ID, version="0.2.0",
                            comments=tr("Configurador não oficial para o teclado Attack Shark X98 PRO no Linux."),
                            developer_name=tr("Projeto da comunidade"), license_type=Gtk.License.GPL_3_0)
        d.present(self.props.active_window)


def main():
    return App().run(None)
