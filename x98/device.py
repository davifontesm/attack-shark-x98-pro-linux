"""Thread that talks to the X98 PRO: finds it (cable first, then the 2.4 GHz receiver), reads its settings when it
connects so the app shows what the keyboard really has, writes the changes, and reports battery and state.

Pacing follows sharkfin: 12 ms between reports, 400 ms between key writes, 1 s after lighting and settings writes,
100 ms between flash pages with a 2 s settle and 10 s between per-key colour uploads."""
import datetime
import json
import queue
import threading
import time

from . import keycodes as KC
from . import protocol as P
from .hid import NoPermission, Hidraw, candidates
from .i18n import tr
from .layout import BOARD_SLOTS, DEFAULT_ENTRY, DEVICES, KEYS, KNOB_BOARD, KNOB_DEFAULT, SCREEN_SIZE

NOT_FOUND, NO_PERMISSION, CONNECTED, ASLEEP, UNSUPPORTED = (
    "not_found", "no_permission", "connected", "asleep", "unsupported")
CABLE_PIDS = {d["pid"] for d in DEVICES.values()}

KEY_GAP, LIGHT_GAP, SETTING_GAP = 0.4, 1.0, 1.0
FLASH_PAGE_GAP, FLASH_SETTLE, FLASH_COOLDOWN = 0.1, 2.0, 10.0
BULK_THRESHOLD = 10            # more changed slots than this: send the whole layer


class LinkError(OSError):
    pass


class Link:
    """One hidraw node: the keyboard by cable, or the receiver relaying to it."""

    def __init__(self, path):
        self.dev = Hidraw(path)
        self.path = path
        self.relay = False
        self.selected = False
        self._last = 0.0

    def close(self):
        self.dev.close()

    # ---- raw reports
    def raw_send(self, pkt):
        wait = 0.012 - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        self.dev.set_feature(bytes(pkt))
        self._last = time.monotonic()

    def raw_read(self):
        return self.dev.get_feature()

    # ---- receiver
    def receiver_status(self):
        self.raw_send(P.packet(P.R_STATUS))
        time.sleep(0.010)
        return P.parse_receiver_status(self.raw_read())

    def _relay_send(self, pkt):
        deadline = time.monotonic() + 0.5
        while True:
            st = self.receiver_status()
            if st and not st["online"]:
                raise LinkError(5, "keyboard offline")
            if st and st["can_send"]:
                break
            if time.monotonic() >= deadline:
                self.selected = False
                raise LinkError(16, "receiver busy")
            time.sleep(0.005)
        if not self.selected:
            self.raw_send(P.packet(P.R_SELECT, [10]))
            time.sleep(0.010)
            self.selected = True
        self.raw_send(pkt)

    def _relay_read(self):
        deadline = time.monotonic() + 1.0
        while True:
            st = self.receiver_status()
            if st and st["reply_ready"]:
                break
            if time.monotonic() >= deadline:
                raise LinkError(62, "no reply from the keyboard")
            time.sleep(0.005)
        self.raw_send(P.packet(P.R_RELEASE))
        time.sleep(0.010)
        return self.raw_read()

    def send(self, pkt):
        if pkt[0] in P.FORBIDDEN:
            raise P.Unsupported(f"opcode 0x{pkt[0]:02X} is never sent")
        (self._relay_send if self.relay else self.raw_send)(pkt)

    def read(self):
        return self._relay_read() if self.relay else self.raw_read()

    def roundtrip(self, pkt):
        self.send(pkt)
        for attempt in range(5):
            time.sleep(0.010 * (attempt + 1))
            reply = self.read()
            if reply[0] == pkt[0]:
                return reply
        raise LinkError(62, f"no answer to 0x{pkt[0]:02X}")

    def read_page(self, pkt):
        self.send(pkt)
        time.sleep(0.010)
        return self.read()

    def _try_identify(self):
        for _ in range(3):
            try:
                dev_id = P.parse_device_id(self.roundtrip(P.packet(P.IDENTIFY)))
            except OSError:
                continue
            if dev_id is not None:
                return dev_id
        return None

    def identify(self):
        """-> device id, or None. Switches to the relay when this node is a receiver with the keyboard awake."""
        direct = self._try_identify()
        if direct in DEVICES:
            return direct
        st = self.receiver_status()
        if not st:
            return direct
        if not st["has_keyboard"] or not st["online"]:
            raise LinkError(5, "keyboard offline")
        self.relay, self.selected = True, False
        dev_id = self._try_identify()
        if dev_id is None:
            self.relay = False
        return dev_id


class Worker(threading.Thread):
    def __init__(self, on_state, on_write_result, on_info=None, on_sync=None):
        super().__init__(daemon=True)
        self.on_state = on_state                         # (state, kind "cable"/"dongle"/None, path)
        self.on_write_result = on_write_result           # (ok, message)
        self.on_info = on_info or (lambda info: None)    # dict: device, battery, ...
        self.on_sync = on_sync or (lambda data: None)    # what the keyboard holds (see _sync)
        self.jobs = queue.Queue()
        self._halt = threading.Event()
        self.link = None
        self.dev_id = None
        self.spec = None
        self.kind = None
        self.state = None
        self.profile = 0
        self.entries = [{}, {}]                          # what the keyboard holds now: layer -> slot -> entry
        self.macro_blobs = {}
        self.kbopt_raw = None                            # yc500 keyboard-option bytes as last read
        self.slot_map = {}                               # layout slot -> board slot (identity unless inferred)
        self.slot_cache = {}                             # device id -> slots found before (the wiring never changes)
        self.sync_clock = True
        self._last_poll = 0.0
        self._last_flash = -FLASH_COOLDOWN
        self._last_write = (0.0, 0.0)

    # ---- API for the UI (thread-safe: jobs go through the queue)
    def apply(self, cfg, sections, macros=None):
        self.jobs.put(("write", cfg.copy(), tuple(sections), list(macros or [])))

    def set_profile(self, profile):
        self.jobs.put(("profile", int(profile)))

    def resync(self):
        self.jobs.put(("sync",))

    def set_clock(self):
        self.jobs.put(("clock",))

    def upload_screen(self, slot, rgb):
        self.jobs.put(("screen", int(slot), bytes(rgb)))

    def upload_gif(self, frames, delay_ms):
        self.jobs.put(("gif", [bytes(f) for f in frames], int(delay_ms)))

    def switch_screen_language(self):
        self.jobs.put(("screen_lang",))

    def factory_reset(self):
        self.jobs.put(("reset",))

    def export_backup(self, path):
        self.jobs.put(("export", path))

    def import_backup(self, data):
        self.jobs.put(("import", data))

    def shutdown(self):
        self._halt.set()
        self.jobs.put(None)

    # ---- connection
    def _set_state(self, state, kind=None, path=None):
        if (state, kind, path) != self.state:
            self.state = (state, kind, path)
            self.on_state(state, kind, path)

    def _close(self):
        if self.link:
            try:
                self.link.close()
            except Exception:
                pass
        self.link, self.dev_id, self.spec, self.kind = None, None, None, None

    def _connect(self):
        if self.link:
            return True
        found = candidates()
        if not found:
            self._set_state(NOT_FOUND)
            return False
        found.sort(key=lambda c: c[1] not in CABLE_PIDS)          # cable before the receiver
        denied = asleep = unknown = None
        for path, pid in found:
            try:
                link = Link(path)
            except NoPermission:
                denied = path
                continue
            except OSError:
                continue
            try:
                dev_id = link.identify()
            except LinkError:
                asleep = path
                link.close()
                continue
            except OSError:
                link.close()
                continue
            if dev_id not in DEVICES:
                unknown = (path, dev_id)
                link.close()
                continue
            self.link, self.dev_id, self.spec = link, dev_id, DEVICES[dev_id]
            self.kind = "dongle" if link.relay else "cable"
            self._after_connect()
            return True
        if unknown:
            self.on_info({"device_id": unknown[1]})
            self._set_state(UNSUPPORTED, None, unknown[0])
        elif asleep:
            self._set_state(ASLEEP, "dongle", asleep)
        elif denied:
            self._set_state(NO_PERMISSION, None, denied)
        else:
            self._set_state(NOT_FOUND)
        return False

    def _after_connect(self):
        self._last_poll = 0.0
        info = {"device_id": self.dev_id, "device": self.spec["name"], "family": self.spec["family"],
                "kind": self.kind, "draw": bool(self.spec["draw"]) and self.kind == "cable",
                "draw_experimental": self.spec["draw"] == "experimental", "knob": self.spec["knob"],
                "screen_lang": bool(self.spec.get("screen_lang"))}
        self.on_info(info)
        if self.kind == "cable" and self.sync_clock:
            try:
                self._clock()
            except OSError:
                pass
        self._sync()
        self._set_state(CONNECTED, self.kind, self.link.path if self.link else None)

    def _poll(self):
        """Battery (receiver only) and the active profile, every 5 s: Fn+1/2/3 on the keyboard changes it."""
        if not self.link or time.monotonic() - self._last_poll < 5.0:
            return
        self._last_poll = time.monotonic()
        try:
            if self.link.relay:
                st = self.link.receiver_status()
                if st:
                    self.on_info({"battery": st["battery"]})
                    if not st["online"]:
                        self._set_state(ASLEEP, "dongle", self.link.path)
                        return
                    if self.state and self.state[0] == ASLEEP:
                        self._sync()
                        self._set_state(CONNECTED, "dongle", self.link.path)
                        return
            if self._read_profile() != self.profile:
                self._sync()
        except LinkError:
            if self.link and self.link.relay:
                self._set_state(ASLEEP, "dongle", self.link.path)
        except OSError:
            self._close()
            self._set_state(NOT_FOUND)

    # ---- pacing
    def _gap(self, minimum):
        prev, prev_min = self._last_write
        wait = prev + max(prev_min, minimum) - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last_write = (time.monotonic(), minimum)

    @property
    def family(self):
        return self.spec["family"]

    # ---- reads
    def _read_profile(self):
        reply = self.link.roundtrip(P.packet(P.FAMILY[self.family]["get_profile"]))
        return reply[1] if reply[1] < 3 else 0

    def _read_layer(self, fn, profile=None):
        profile = self.profile if profile is None else profile
        out = bytearray()
        for page in range(8):
            out += self.link.read_page(P.keymap_read(self.family, profile, page, fn))
        return out

    def _read_macro(self, slot):
        out = bytearray()
        for page in range(4):
            out += self.link.read_page(P.macro_read(slot, page))
        return out

    def _infer_slots(self, matrix):
        """Revision 4109 moved keys around and its layout has no slot numbers: find each key by its factory
        entry, as sharkfin does. Positions found once are kept (the wiring never changes), so a key remapped
        later is still known; a key already remapped the first time cannot be found until a factory reset."""
        known = {int(k): v for k, v in self.slot_cache.get(str(self.dev_id), {}).items()}
        by_entry = {}
        for s in range(128):
            e = tuple(matrix[s * 4:s * 4 + 4])
            if any(e):
                by_entry.setdefault(e, []).append(s)
        seen, out = {}, dict(known)
        taken = set(known.values())
        for k in KEYS:
            e = tuple(DEFAULT_ENTRY.get(k[2], ()))
            n = seen.get(e, 0)
            seen[e] = n + 1
            hits = [h for h in by_entry.get(e, []) if h not in taken or known.get(k[2]) == h]
            if k[2] not in out and n < len(hits) and hits[n] not in taken:
                out[k[2]] = hits[n]
                taken.add(hits[n])
        if out != known:
            self.slot_cache[str(self.dev_id)] = {str(k): v for k, v in out.items()}
            self.on_info({"slot_cache": dict(self.slot_cache)})
        return out

    def _sync(self):
        """Read the active profile from the keyboard and hand it to the UI."""
        fam = P.FAMILY[self.family]
        data = {"partial": []}
        self.profile = self._read_profile()
        data["profile"] = self.profile
        led = P.parse_led(self.link.roundtrip(P.packet(P.GET_LED)), self.family)
        base, fn = self._read_layer(False), self._read_layer(True)
        if self.spec["infer_slots"]:
            self.slot_map = self._infer_slots(base)
        else:
            moved = BOARD_SLOTS.get(self.dev_id, {})
            self.slot_map = {k[2]: moved.get(k[2], k[2]) for k in KEYS}
            if self.spec["knob"]:
                self.slot_map.update(KNOB_BOARD[self.dev_id])
        self.entries = [{}, {}]
        for ls, bs in self.slot_map.items():
            self.entries[0][ls] = tuple(base[bs * 4:bs * 4 + 4])
            self.entries[1][ls] = tuple(fn[bs * 4:bs * 4 + 4])
        cfg = {"light": led or {}, "layers": [{}, {}]}
        factory = {**DEFAULT_ENTRY, **KNOB_DEFAULT}
        for layer in (0, 1):
            for ls, e in self.entries[layer].items():
                act = KC.from_entry(e, factory.get(ls), fn_layer=layer == 1)
                if act.kind != KC.KIND_DEFAULT:
                    cfg["layers"][layer][str(ls)] = act.to_list()
        try:
            r = self.link.roundtrip(P.packet(fam["get_debounce"]))
            if 1 <= r[fam["debounce_at"]] <= 10:
                cfg["debounce"] = r[fam["debounce_at"]]
        except OSError:
            data["partial"].append("debounce")
        try:
            sl = P.parse_sleep(self.link.roundtrip(P.packet(fam["get_sleep"])), self.family)
            if sl:
                cfg["sleep"] = list(sl)
        except OSError:
            data["partial"].append("sleep")
        try:
            r = self.link.roundtrip(P.packet(P.GET_AUTO_OS))
            cfg["auto_os"] = r[1] == 1 if r[1] in (0, 1) else None
        except OSError:
            cfg["auto_os"] = None
        self.kbopt_raw, data["mac_mode"] = None, None
        if fam["kboption"]:
            try:
                o = P.parse_kboption(self.link.roundtrip(P.packet(fam["kboption"][1], [0])), self.family)
            except OSError:
                o = None
            if o:
                self.kbopt_raw = o["raw"]
                cfg["options"] = {k: o[k] for k in ("win_lock", "wasd", "led_off")}
                data["mac_mode"] = o["mac"]
        used = sorted({m[s * 4 + 2] for m in (base, fn) for s in range(128)
                       if m[s * 4] == 9 and m[s * 4 + 2] < P.MACRO_SLOTS})
        self.macro_blobs, macros = {}, {}
        for slot in used:
            try:
                blob = self._read_macro(slot)
                self.macro_blobs[slot] = bytes(blob)
                macros[slot] = P.parse_macro(blob)
            except OSError:
                data["partial"].append(f"macro {slot}")
        data["config"], data["macros"] = cfg, macros
        data["unmapped"] = sorted(k[2] for k in KEYS if k[2] not in self.slot_map)
        self.on_sync(data)

    # ---- writes
    def _write_keys(self, cfg):
        factory = {**DEFAULT_ENTRY, **KNOB_DEFAULT}
        for layer in (0, 1):
            want = {}
            for ls in self.slot_map:
                want[ls] = tuple(KC.to_entry(cfg.action(layer, ls), factory.get(ls, (0, 0, 0, 0)), layer == 1))
            changed = [ls for ls, e in want.items() if self.entries[layer].get(ls) != e]
            if not changed:
                continue
            if len(changed) <= BULK_THRESHOLD:
                for ls in changed:
                    self._gap(KEY_GAP)
                    self.link.send(P.key_write(self.family, self.profile, self.slot_map[ls], want[ls], fn=layer == 1))
                    self.entries[layer][ls] = want[ls]
                self._gap(KEY_GAP)
                back = self._read_layer(layer == 1)
                bad = [ls for ls in changed if tuple(back[self.slot_map[ls] * 4:self.slot_map[ls] * 4 + 4]) != want[ls]]
                if not bad:
                    continue
                matrix = bytearray(back)
            else:
                matrix = bytearray(self._read_layer(layer == 1))
            for ls, e in want.items():
                bs = self.slot_map[ls]
                matrix[bs * 4:bs * 4 + 4] = bytes(e)
            self._bulk_layer(matrix, layer == 1)
            self.entries[layer] = dict(want)

    def _bulk_layer(self, matrix, fn, profile=None):
        profile = self.profile if profile is None else profile
        if self.family == "yc500":
            pkts = P.yc500_bulk_layer(profile, matrix, fn)
        elif fn:
            raise P.Unsupported(tr("Este teclado não aceita gravar a camada Fn inteira de uma vez."))
        else:
            pkts = P.gen2_bulk_layer(profile, matrix)
        for pkt in pkts:
            self._gap(FLASH_PAGE_GAP)
            self.link.send(pkt)
        time.sleep(FLASH_SETTLE)
        self._last_write = (time.monotonic(), KEY_GAP)

    def _write_custom(self, cfg):
        wait = self._last_flash + FLASH_COOLDOWN - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        colors = {self.slot_map[s]: c for s, c in cfg.custom_colors.items() if s in self.slot_map}
        for pkt in P.userpic_packets(self.family, colors):
            self._gap(FLASH_PAGE_GAP)
            self.link.send(pkt)
        time.sleep(FLASH_SETTLE)
        self._last_flash = time.monotonic()

    def _write_macros(self, cfg, macros):
        used = {a.code for lay in cfg.layers for a in lay.values() if a.kind == KC.KIND_MACRO}
        for slot, m in enumerate(macros[:P.MACRO_SLOTS]):
            if slot not in used:
                continue
            blob = P.macro_blob([e.key() for e in m.events], m.repeat)
            if self.macro_blobs.get(slot) == bytes(blob):
                continue
            for pkt in P.macro_packets(self.family, slot, blob):
                self._gap(FLASH_PAGE_GAP)
                self.link.send(pkt)
            self.macro_blobs[slot] = bytes(blob)
        self._last_write = (time.monotonic(), SETTING_GAP)

    def _write(self, cfg, sections, macros):
        if cfg.profile != self.profile:
            raise P.Unsupported(tr("O perfil ativo mudou no teclado. Confira e tente de novo."))
        if "macros" in sections or "keys" in sections:
            self._write_macros(cfg, macros)
        if "custom" in sections and cfg.light.mode == P.CUSTOM_MODE:
            self._write_custom(cfg)
        if "light" in sections or "custom" in sections:
            self._gap(LIGHT_GAP)
            self.link.send(P.led_packet(cfg.light, self.family))
        if "keys" in sections:
            self._write_keys(cfg)
        if "settings" in sections:
            self._gap(SETTING_GAP)
            self.link.send(P.debounce_packet(self.family, cfg.debounce))
            self._gap(SETTING_GAP)
            self.link.send(P.sleep_packet(self.family, cfg.sleep))
        if "options" in sections:
            self._write_options(cfg.auto_os, cfg.options)

    def _write_options(self, auto_os, options):
        if auto_os is not None:
            self._gap(SETTING_GAP)
            self.link.send(P.auto_os_packet(auto_os))
        kb = P.FAMILY[self.family]["kboption"]
        if options is not None and kb:
            o = P.parse_kboption(self.link.roundtrip(P.packet(kb[1], [0])), self.family)   # keep the other bits
            if o is None:
                raise P.Unsupported(tr("O teclado não respondeu às opções; nada foi mudado."))
            self._gap(SETTING_GAP)
            self.link.send(P.kboption_packet(self.family, options, o["raw"]))
            self.kbopt_raw = o["raw"]

    # ---- whole-keyboard backup (like sharkfin's): every profile's layers, used macros, lighting and settings
    def _export(self, path):
        if self.kind != "cable":     # whether the receiver relays reads of the other profiles is not evidenced
            raise P.Unsupported(tr("Para salvar um backup, conecte o teclado pelo cabo USB."))
        fam = P.FAMILY[self.family]
        layers, fns = [], []
        for p in range(3):
            layers.append(bytes(self._read_layer(False, p)).hex())
            fns.append(bytes(self._read_layer(True, p)).hex())
        used = sorted({m[s * 4 + 2] for lay in layers + fns for m in [bytes.fromhex(lay)] for s in range(128)
                       if m[s * 4] == 9 and m[s * 4 + 2] < P.MACRO_SLOTS})
        macros = {str(s): bytes(self._read_macro(s)).hex() for s in used}
        led = P.parse_led(self.link.roundtrip(P.packet(P.GET_LED)), self.family)
        deb = self.link.roundtrip(P.packet(fam["get_debounce"]))[fam["debounce_at"]]
        sleep = P.parse_sleep(self.link.roundtrip(P.packet(fam["get_sleep"])), self.family)
        out = {"app": "attack-shark-x98-pro", "version": 1, "device_id": self.dev_id, "family": self.family,
               "active_profile": self.profile, "layers": layers, "fn_layers": fns, "macros": macros,
               "light": led, "debounce": deb, "sleep": list(sleep) if sleep else None}
        try:
            r = self.link.roundtrip(P.packet(P.GET_AUTO_OS))
            out["auto_os"] = r[1] == 1 if r[1] in (0, 1) else None
        except OSError:
            out["auto_os"] = None
        if fam["kboption"]:
            o = P.parse_kboption(self.link.roundtrip(P.packet(fam["kboption"][1], [0])), self.family)
            out["options"] = {k: o[k] for k in ("win_lock", "wasd", "led_off")} if o else None
        if out["light"]:
            out["light"]["rgb"] = list(out["light"]["rgb"])
        try:
            with open(path, "w") as f:
                json.dump(out, f, indent=1)
        except OSError as e:                # a file problem, not the keyboard's
            raise P.Unsupported(tr("Não consegui salvar o arquivo ({}).").format(e.strerror or e))

    def _apply_layer(self, profile, fn, target):
        """Make one layer of one profile equal `target` (512 raw bytes): changed slots one by one, checked;
        the whole layer when many changed or a single write did not land (where the family allows it)."""
        bulk_ok = self.family == "yc500" or not fn
        current = self._read_layer(fn, profile)
        differ = [s for s in range(128) if current[s * 4:s * 4 + 4] != target[s * 4:s * 4 + 4]]
        if not differ:
            return 0
        if len(differ) <= BULK_THRESHOLD or not bulk_ok:
            for s in differ:
                self._gap(KEY_GAP)
                self.link.send(P.key_write(self.family, profile, s, target[s * 4:s * 4 + 4], fn=fn))
            self._gap(KEY_GAP)
            back = self._read_layer(fn, profile)
            if all(back[s * 4:s * 4 + 4] == target[s * 4:s * 4 + 4] for s in differ):
                return len(differ)
            if not bulk_ok:
                raise P.Unsupported(tr("O teclado não aceitou algumas teclas da camada Fn."))
        wait = self._last_flash + FLASH_COOLDOWN - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._bulk_layer(bytearray(target), fn, profile)
        self._last_flash = time.monotonic()
        return len(differ)

    def _import(self, data):
        if self.kind != "cable":
            raise P.Unsupported(tr("Para restaurar um backup, conecte o teclado pelo cabo USB."))
        if not isinstance(data, dict) or data.get("app") != "attack-shark-x98-pro":
            raise P.Unsupported(tr("Arquivo de backup inválido"))
        if data.get("device_id") != self.dev_id:
            raise P.Unsupported(tr("Este backup é de outro teclado ou de outra revisão ({}); nada foi gravado.")
                                .format(data.get("device_id", "?")))
        try:                                # everything is checked before anything is written
            layers = [bytes.fromhex(x) for x in data["layers"]]
            fns = [bytes.fromhex(x) for x in data["fn_layers"]]
            macros = {int(k): bytes.fromhex(v) for k, v in dict(data.get("macros") or {}).items()}
            li = data.get("light")
            light = None
            if li:
                from .model import Light
                light = Light(int(li["mode"]), int(li["brightness"]), int(li["speed"]), int(li["option"]),
                              bool(li["rainbow"]), tuple(int(x) & 0xFF for x in li["rgb"][:3]))
            debounce = max(1, min(10, int(data["debounce"]))) if data.get("debounce") else None
            sleep = [int(x) for x in data["sleep"][:4]] if data.get("sleep") else None
            auto_os = None if data.get("auto_os") is None else bool(data["auto_os"])
            op = data.get("options")
            options = {k: bool(op.get(k)) for k in ("win_lock", "wasd", "led_off")} if isinstance(op, dict) else None
            active = int(data.get("active_profile", self.profile))
        except (AttributeError, KeyError, TypeError, ValueError, IndexError):
            raise P.Unsupported(tr("Arquivo de backup inválido"))
        if len(layers) != 3 or len(fns) != 3 or any(len(x) != 512 for x in layers + fns) or \
                (sleep is not None and len(sleep) != 4) or (light is not None and len(light.rgb) != 3):
            raise P.Unsupported(tr("Arquivo de backup inválido"))
        for slot, blob in sorted(macros.items()):
            if not 0 <= slot < P.MACRO_SLOTS or len(blob) != P.MACRO_BYTES:
                continue
            if bytes(self._read_macro(slot)) != blob:
                for pkt in P.macro_packets(self.family, slot, blob):
                    self._gap(FLASH_PAGE_GAP)
                    self.link.send(pkt)
        written = 0
        for p in range(3):
            written += self._apply_layer(p, False, layers[p])
            written += self._apply_layer(p, True, fns[p])
        fam = P.FAMILY[self.family]
        if active != self.profile and 0 <= active < 3:
            self._gap(SETTING_GAP)
            self.link.send(P.packet(fam["set_profile"], [active]))
            self.profile = active
            time.sleep(0.3)
        if light:
            self._gap(LIGHT_GAP)
            self.link.send(P.led_packet(light, self.family))
        if debounce:
            self._gap(SETTING_GAP)
            self.link.send(P.debounce_packet(self.family, debounce))
        if sleep:
            self._gap(SETTING_GAP)
            self.link.send(P.sleep_packet(self.family, sleep))
        self._write_options(auto_os, options)
        return written

    def _clock(self):
        self._gap(SETTING_GAP)
        self.link.send(P.clock_packet(datetime.datetime.now()))

    def _screen_checks(self):
        if self.kind != "cable":
            raise P.Unsupported(tr("Para mandar imagens para a tela, conecte o teclado pelo cabo USB."))
        if not self.spec["draw"]:
            raise P.Unsupported(tr("Mandar imagens para a tela desta versão do X98 PRO ainda não foi confirmado."))
        return self.spec["draw"] == "experimental"

    def _screen(self, slot, rgb):
        experimental = self._screen_checks()
        w, h = SCREEN_SIZE
        data = P.screen_pixels(rgb, w, h)
        if (self.family == "yc500" or experimental) and len(data) > 0xFFFF:
            raise P.Unsupported("image too large")      # these read the length as a u16
        self._send_frames(P.screen_announce(slot, len(data), w, h), [P.screen_pages(slot, data)], experimental)

    def _gif(self, frames, delay):
        """An animation the way the vendor's site sends one: one announce (frame 0, count, delay, one frame's length,
        the union box of the non-black pixels, layer 0), then every frame's pages with its own frame number."""
        experimental = self._screen_checks()
        w, h = SCREEN_SIZE
        n = len(frames)
        if not 2 <= n <= P.gif_max_frames(w, h):
            raise P.Unsupported(tr("A animação precisa ter de 2 a {} quadros.").format(P.gif_max_frames(w, h)))
        delay = max(1, min(255, int(delay)))
        box = P.gif_box(frames, w, h)
        datas = [P.screen_pixels_box(f, w, box) for f in frames]
        announce = P.screen_announce(0, len(datas[0]), w, h, count=n, delay=delay, box=box, layer=0)
        self._send_frames(announce, [P.screen_pages(i, d, count=n, delay=delay) for i, d in enumerate(datas)],
                          experimental)

    def _send_frames(self, announce, frames_pages, experimental):
        self._gap(SETTING_GAP)
        ready = False
        for _ in range(10):                 # pages go out only if the keyboard says it is ready for them
            try:
                ready = self.link.roundtrip(announce)[1] == 1
            except LinkError:
                ready = False
            if ready:
                break
            time.sleep(0.1)
        if not ready:
            raise P.Unsupported(tr("O teclado não confirmou que estava pronto para receber a imagem, então nada "
                                   "foi enviado."))
        time.sleep(0.1)
        gap = 0.015 if experimental else 0.005     # display chips drop pages while busy: more room when unproven
        for pages in frames_pages:
            for pkt in pages:
                self.link.send(pkt)
                time.sleep(gap)
        time.sleep(FLASH_SETTLE)
        self._last_write = (time.monotonic(), SETTING_GAP)

    def _reset(self):
        if self.kind != "cable":
            raise P.Unsupported(tr("Para restaurar o padrão de fábrica, conecte o teclado pelo cabo USB."))
        self._gap(SETTING_GAP)
        self.link.send(P.packet(P.FAMILY[self.family]["reset"]))
        time.sleep(4.0)

    def run(self):
        last_scan = 0.0
        while not self._halt.is_set():
            if time.monotonic() - last_scan > 2.0:
                last_scan = time.monotonic()
                try:
                    self._connect()
                except OSError:
                    self._close()
                    self._set_state(NOT_FOUND)
            self._poll()
            try:
                job = self.jobs.get(timeout=0.5)
            except queue.Empty:
                continue
            if job is None:
                break
            if not self.link or (self.state and self.state[0] != CONNECTED):
                self.on_write_result(False, tr("Teclado não encontrado: conecte o cabo USB ou o receptor 2.4G"))
                continue
            try:
                if job[0] == "write":
                    self._write(*job[1:])
                    self.on_write_result(True, tr("Gravado no teclado"))
                elif job[0] == "profile":
                    self._gap(SETTING_GAP)
                    self.link.send(P.packet(P.FAMILY[self.family]["set_profile"], [job[1]]))
                    time.sleep(0.3)
                    self._sync()
                elif job[0] == "sync":
                    self._sync()
                elif job[0] == "clock":
                    self._clock()
                    self.on_write_result(True, tr("Relógio do teclado acertado"))
                elif job[0] == "screen":
                    self._screen(job[1], job[2])
                    self.on_write_result(True, tr("Imagem enviada para a tela"))
                elif job[0] == "gif":
                    self._gif(job[1], job[2])
                    self.on_write_result(True, tr("Animação enviada para a tela"))
                elif job[0] == "screen_lang":
                    if not self.spec.get("screen_lang"):
                        raise P.Unsupported(tr("Esta revisão não tem troca de idioma da tela."))
                    self._gap(SETTING_GAP)
                    self.link.send(P.packet(P.SET_SCREEN_LANG, [1]))
                    self.on_write_result(True, tr("Idioma da tela trocado"))
                elif job[0] == "export":
                    self._export(job[1])
                    self.on_write_result(True, tr("Backup do teclado salvo"))
                elif job[0] == "import":
                    n = self._import(job[1])
                    self._sync()
                    self.on_write_result(True, tr("Backup restaurado no teclado ({} teclas mudaram)").format(n))
                elif job[0] == "reset":
                    self._reset()
                    self._sync()
                    self.on_write_result(True, tr("Teclado restaurado para o padrão de fábrica"))
            except P.Unsupported as e:
                self.on_write_result(False, str(e))
            except LinkError as e:
                self.on_write_result(False, tr("Falha ao falar com o teclado ({}). Tente de novo.").format(e.strerror or e))
            except OSError as e:
                self._close()
                self._set_state(NOT_FOUND)
                self.on_write_result(False, tr("Falha ao falar com o teclado ({}). Tente de novo.").format(e.strerror or e))
            except Exception as e:          # a bug must not stop the thread that talks to the keyboard
                import traceback
                traceback.print_exc()
                self.on_write_result(False, tr("Erro inesperado: {}").format(e))
        self._close()
