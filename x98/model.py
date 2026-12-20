"""What the app edits: lighting, key functions per layer, macros and settings of the active on-board profile.
Pure data, no I/O. The X98 PRO answers reads, so this is filled from the keyboard when it connects."""
import copy
from dataclasses import asdict, dataclass, field

from .keycodes import KIND_DEFAULT
from .layout import DEFAULT_BRIGHTNESS, DEFAULT_MODE, DEFAULT_SPEED, DEFAULT_ENTRY, KEYS, KNOB_DEFAULT

LAYER_NORMAL, LAYER_FN = 0, 1
KEY_INDEXES = [k[2] for k in KEYS]
FN_LOCKED = {k[2] for k in KEYS if k[7]}
BY_INDEX = {k[2]: k for k in KEYS}
FACTORY = {**DEFAULT_ENTRY, **KNOB_DEFAULT}          # slot -> factory entry (normal layer)
SLEEP_DEFAULT = (300, 300, 1800, 1800)               # seconds: sleep BT, sleep 2.4G, deep BT, deep 2.4G


@dataclass(frozen=True)
class Action:
    kind: str = KIND_DEFAULT
    code: int = 0
    mods: int = 0

    def to_list(self):
        return [self.kind, self.code, self.mods]

    @staticmethod
    def from_list(v):
        return Action(str(v[0]), int(v[1]), int(v[2]) if len(v) > 2 else 0)


DEFAULT = Action()


@dataclass
class Light:
    mode: int = DEFAULT_MODE
    brightness: int = DEFAULT_BRIGHTNESS     # 0..4
    speed: int = DEFAULT_SPEED               # 0..4 (4 = fastest)
    option: int = 0                          # direction / variant, per effect
    rainbow: bool = True
    rgb: tuple = (255, 106, 26)


MOUSE_MOVE = 0xF9                  # MacroEvent.usage of a pointer move (dx, dy); 0xF0..0xF4 are mouse buttons


@dataclass
class MacroEvent:
    usage: int                     # HID usage (keyboard), 0xF0..0xF4 mouse button, MOUSE_MOVE
    down: bool
    delay_ms: int                  # pause before the next event (a move keeps at most 255 ms)
    dx: int = 0                    # pointer moves only, -127..127
    dy: int = 0

    def key(self):
        return (self.usage, bool(self.down), int(self.delay_ms), int(self.dx), int(self.dy))


@dataclass
class Macro:
    name: str
    events: list = field(default_factory=list)
    repeat: int = 1


@dataclass
class Config:
    profile: int = 0                                              # on-board profile 0..2
    light: Light = field(default_factory=Light)
    custom_colors: dict = field(default_factory=dict)            # slot -> (r, g, b)
    layers: list = field(default_factory=lambda: [{}, {}])        # [normal, Fn]: slot -> Action
    debounce: int = 5                                             # 1..10
    sleep: tuple = SLEEP_DEFAULT
    auto_os: object = None                                        # host-OS auto-detect; None = not reported
    options: object = None                                        # revision 1996: {"win_lock", "wasd", "led_off"}

    def copy(self):
        return copy.deepcopy(self)

    def action(self, layer, idx):
        return self.layers[layer].get(idx, DEFAULT)

    def set_action(self, layer, idx, act):
        if act == DEFAULT:
            self.layers[layer].pop(idx, None)
        else:
            self.layers[layer][idx] = act

    # ---- JSON (profiles saved on the computer)
    def to_dict(self):
        li = asdict(self.light)
        li["rgb"] = list(self.light.rgb)
        return {
            "light": li,
            "custom_colors": {str(k): list(v) for k, v in self.custom_colors.items()},
            "layers": [{str(k): a.to_list() for k, a in lay.items()} for lay in self.layers],
            "debounce": self.debounce,
            "sleep": list(self.sleep),
            "auto_os": self.auto_os,
            "options": dict(self.options) if self.options is not None else None,
        }

    @staticmethod
    def from_dict(d):
        c = Config()
        li = d.get("light", {})
        c.light = Light(int(li.get("mode", DEFAULT_MODE)), max(0, min(4, int(li.get("brightness", DEFAULT_BRIGHTNESS)))),
                        max(0, min(4, int(li.get("speed", DEFAULT_SPEED)))), int(li.get("option", 0)) & 0x0F,
                        bool(li.get("rainbow", True)), tuple(int(x) & 0xFF for x in li.get("rgb", (255, 106, 26))[:3]))
        c.custom_colors = {int(k): tuple(int(x) for x in v) for k, v in d.get("custom_colors", {}).items()
                           if int(k) in BY_INDEX}
        lays = d.get("layers", [{}, {}])
        c.layers = [{int(k): Action.from_list(v) for k, v in (lays[i] if i < len(lays) else {}).items()
                     if int(k) in FACTORY} for i in range(2)]
        c.debounce = max(1, min(10, int(d.get("debounce", 5))))
        sl = d.get("sleep", SLEEP_DEFAULT)
        c.sleep = tuple(int(x) for x in sl[:4]) if len(sl) >= 4 else SLEEP_DEFAULT
        ao = d.get("auto_os")
        c.auto_os = None if ao is None else bool(ao)
        op = d.get("options")
        c.options = None if not isinstance(op, dict) else {k: bool(op.get(k, False)) for k in ("win_lock", "wasd", "led_off")}
        return c
