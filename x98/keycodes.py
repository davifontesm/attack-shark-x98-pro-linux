"""Functions a key can be given, and how each becomes the 4-byte slot entry the X98 PRO stores:
  [0, mod, usage, mod2] key or shortcut (up to three keys), [1, 0, b, c] mouse, [3, 0, lo, hi] consumer (media),
  [9, mode, macro, 0] macro, [10, id, 0, 0] keyboard function (Fn...), [0, 0, 0, 0] nothing.
On the Fn layer an all-zero slot means "same as the normal layer"."""
from .i18n import tr

KIND_KEY, KIND_MEDIA, KIND_MOUSE, KIND_MACRO, KIND_OFF, KIND_DEFAULT = "key", "media", "mouse", "macro", "off", "default"

MOD_CTRL, MOD_SHIFT, MOD_ALT, MOD_WIN = 0x01, 0x02, 0x04, 0x08     # left modifiers, HID bit order
MOD_NAMES = ((MOD_CTRL, "Ctrl"), (MOD_SHIFT, "Shift"), (MOD_ALT, "Alt"), (MOD_WIN, "Super"))

_LETTERS = [(0x04 + i, chr(ord("A") + i)) for i in range(26)]
_DIGITS = [(0x1E + i, str((i + 1) % 10)) for i in range(10)]
_FKEYS = [(0x3A + i, f"F{i + 1}") for i in range(12)] + [(0x68 + i, f"F{i + 13}") for i in range(12)]
_SYMBOLS = [(0x2D, "- _"), (0x2E, "= +"), (0x2F, "[ {"), (0x30, "] }"), (0x31, "\\ |"), (0x33, "; :"),
            (0x34, "' \""), (0x35, "` ~"), (0x36, ", <"), (0x37, ". >"), (0x38, "/ ?"), (0x64, "\\ | (ISO)")]
_EDIT = [(0x29, "Esc"), (0x2B, "Tab"), (0x39, "Caps Lock"), (0x28, "Enter"), (0x2A, "Backspace"), (0x2C, "Space"),
         (0x49, "Insert"), (0x4C, "Delete"), (0x4A, "Home"), (0x4D, "End"), (0x4B, "Page Up"), (0x4E, "Page Down"),
         (0x52, "↑"), (0x51, "↓"), (0x50, "←"), (0x4F, "→"), (0x46, "Print Screen"), (0x47, "Scroll Lock"),
         (0x48, "Pause"), (0x65, "Menu")]
_MODS = [(0xE0, "Ctrl (esq.)"), (0xE1, "Shift (esq.)"), (0xE2, "Alt (esq.)"), (0xE3, "Super (esq.)"),
         (0xE4, "Ctrl (dir.)"), (0xE5, "Shift (dir.)"), (0xE6, "AltGr / Alt (dir.)"), (0xE7, "Super (dir.)")]
_NUMPAD = [(0x53, "Num Lock"), (0x54, "Num /"), (0x55, "Num *"), (0x56, "Num -"), (0x57, "Num +"), (0x58, "Num Enter"),
           (0x63, "Num ."), (0x62, "Num 0")] + [(0x59 + i, f"Num {i + 1}") for i in range(9)]

# media/app functions: consumer usages, written as [3, 0, low, high] (sharkfin's list for ROYUAN boards)
MEDIA = [(0x0CD, "Tocar/pausar"), (0x0B5, "Próxima faixa"), (0x0B6, "Faixa anterior"), (0x0B7, "Parar"),
         (0x0E2, "Mudo"), (0x0E9, "Volume +"), (0x0EA, "Volume −"), (0x0283, "Abrir player"),
         (0x018A, "E-mail"), (0x0192, "Calculadora"), (0x0194, "Meu computador / arquivos"),
         (0x006F, "Brilho da tela +"), (0x0070, "Brilho da tela −"),
         (0x0223, "Navegador: início"), (0x0221, "Navegador: pesquisar"), (0x0224, "Navegador: voltar"),
         (0x0225, "Navegador: avançar"), (0x0226, "Navegador: parar"), (0x0227, "Navegador: atualizar"),
         (0x022A, "Navegador: favoritos")]
# mouse functions: [1, 0, b, c], code = b << 8 | c
MOUSE = [(0xF000, "Clique esquerdo"), (0xF100, "Clique direito"), (0xF200, "Clique do meio"),
         (0xF300, "Voltar (botão 4)"), (0xF400, "Avançar (botão 5)"), (0xF501, "Rolar para cima"),
         (0xF5FF, "Rolar para baixo"), (0xF6FB, "Mover para a esquerda"), (0xF605, "Mover para a direita"),
         (0xF7FB, "Mover para cima"), (0xF705, "Mover para baixo")]
# keyboard functions: [10, id, 0, 0]
KIND_SPECIAL, KIND_RAW = "special", "raw"
SPECIAL = [(1, "Fn"), (3, "Travar a tecla Win"), (9, "Ligar/desligar a luz"), (8, "Mostrar a bateria"),
           (10, "Trocar WASD com as setas"), (7, "Travar o teclado")]

GROUPS = [
    ("Letras", KIND_KEY, _LETTERS), ("Números", KIND_KEY, _DIGITS), ("Teclas F", KIND_KEY, _FKEYS),
    ("Símbolos", KIND_KEY, _SYMBOLS), ("Edição e navegação", KIND_KEY, _EDIT), ("Modificadores", KIND_KEY, _MODS),
    ("Teclado numérico", KIND_KEY, _NUMPAD), ("Mídia e apps", KIND_MEDIA, MEDIA), ("Mouse", KIND_MOUSE, MOUSE),
    ("Funções do teclado", KIND_SPECIAL, SPECIAL),
]
KIND_PRESET = "preset"   # only in the catalogue: becomes KIND_KEY with modifiers
PRESETS = [
    (0x06, "Copiar (Ctrl+C)", 1), (0x19, "Colar (Ctrl+V)", 1), (0x1B, "Recortar (Ctrl+X)", 1),
    (0x04, "Selecionar tudo (Ctrl+A)", 1), (0x1D, "Desfazer (Ctrl+Z)", 1), (0x1D, "Refazer (Ctrl+Shift+Z)", 3),
    (0x16, "Salvar (Ctrl+S)", 1), (0x1A, "Fechar aba (Ctrl+W)", 1), (0x2B, "Alternar janelas (Alt+Tab)", 4),
    (0x0F, "Bloquear a tela (Super+L)", 8), (0x08, "Arquivos (Super+E)", 8), (0x07, "Área de trabalho (Super+D)", 8),
    (0x10, "Minimizar (Super+M)", 8),
]
GROUPS.insert(0, ("Atalhos prontos", KIND_PRESET, PRESETS))

_KEYNAME = {c: n for _, k, items in GROUPS if k == KIND_KEY for c, n in items}
_MEDIANAME = dict(MEDIA)
_MOUSENAME = dict(MOUSE)
_SPECIALNAME = dict(SPECIAL)


MOUSE_EVENT_NAMES = {0xF0: "Botão esquerdo", 0xF1: "Botão direito", 0xF2: "Botão do meio", 0xF3: "Botão voltar",
                     0xF4: "Botão avançar", 0xF9: "Mover o mouse"}


def key_name(usage):
    if usage in MOUSE_EVENT_NAMES:
        return tr(MOUSE_EVENT_NAMES[usage])
    return tr(_KEYNAME.get(usage, f"0x{usage:02X}"))


def describe(action):
    """Short human text for an Action (see protocol.Action)."""
    if action is None or action.kind == KIND_DEFAULT:
        return tr("Padrão")
    if action.kind == KIND_OFF:
        return tr("Desativada")
    if action.kind == KIND_KEY:
        mods = "+".join(n for b, n in MOD_NAMES if action.mods & b)
        return (mods + "+" if mods else "") + key_name(action.code)
    if action.kind == KIND_MEDIA:
        return tr(_MEDIANAME.get(action.code, f"Mídia 0x{action.code:02X}"))
    if action.kind == KIND_MACRO:
        return tr("Macro {}").format(action.code + 1)
    if action.kind == KIND_MOUSE:
        return tr(_MOUSENAME.get(action.code, "Mouse"))
    if action.kind == KIND_SPECIAL:
        return tr(_SPECIALNAME.get(action.code, "Função {}")).format(action.code)
    return tr("Função própria ({})").format(f"{action.code:08X}")


def short(action):
    """Very short text drawn on the keycap (≤ 6 chars)."""
    if action is None or action.kind == KIND_DEFAULT:
        return ""
    if action.kind == KIND_OFF:
        return "✕"
    if action.kind == KIND_MACRO:
        return f"M{action.code + 1}"
    if action.kind == KIND_MEDIA:
        return {0xCD: "⏯", 0xB5: "⏭", 0xB6: "⏮", 0xB7: "⏹", 0xE2: "Mudo", 0xE9: "Vol+", 0xEA: "Vol−"}.get(action.code, "♪")
    if action.kind == KIND_MOUSE:
        return "🖱"
    if action.kind == KIND_SPECIAL and action.code == 1:
        return "Fn"
    t = describe(action)
    return t if len(t) <= 6 else t[:5] + "…"


# GTK keyval name -> HID usage (for "press the key" capture in the remap dialog and macro recording)
GDK_TO_HID = {}
for c, n in _LETTERS:
    GDK_TO_HID[n.lower()] = c
    GDK_TO_HID[n] = c
for c, n in _DIGITS:
    GDK_TO_HID[n] = c
for i in range(24):
    GDK_TO_HID[f"F{i + 1}"] = (0x3A + i) if i < 12 else (0x68 + i - 12)
GDK_TO_HID.update({
    "Escape": 0x29, "Tab": 0x2B, "ISO_Left_Tab": 0x2B, "Caps_Lock": 0x39, "Return": 0x28, "BackSpace": 0x2A,
    "space": 0x2C, "Insert": 0x49, "Delete": 0x4C, "Home": 0x4A, "End": 0x4D, "Page_Up": 0x4B, "Prior": 0x4B,
    "Page_Down": 0x4E, "Next": 0x4E, "Up": 0x52, "Down": 0x51, "Left": 0x50, "Right": 0x4F, "Print": 0x46,
    "Scroll_Lock": 0x47, "Pause": 0x48, "Menu": 0x65, "minus": 0x2D, "equal": 0x2E, "bracketleft": 0x2F,
    "bracketright": 0x30, "backslash": 0x31, "semicolon": 0x33, "apostrophe": 0x34, "grave": 0x35,
    "dead_grave": 0x35, "dead_acute": 0x2F, "dead_tilde": 0x34, "comma": 0x36, "period": 0x37, "slash": 0x38,
    "ccedilla": 0x33, "Ccedilla": 0x33, "Control_L": 0xE0, "Shift_L": 0xE1, "Alt_L": 0xE2, "Super_L": 0xE3,
    "Control_R": 0xE4, "Shift_R": 0xE5, "Alt_R": 0xE6, "ISO_Level3_Shift": 0xE6, "Super_R": 0xE7,
    "Num_Lock": 0x53, "KP_Divide": 0x54, "KP_Multiply": 0x55, "KP_Subtract": 0x56, "KP_Add": 0x57,
    "KP_Enter": 0x58, "KP_Decimal": 0x63, "KP_Delete": 0x63, "KP_0": 0x62, "KP_Insert": 0x62,
})
for i in range(1, 10):
    GDK_TO_HID[f"KP_{i}"] = 0x59 + i - 1


# ------------------------------------------------------------------ Action <-> slot entry
_MOD_USAGE = {MOD_CTRL: 0xE0, MOD_SHIFT: 0xE1, MOD_ALT: 0xE2, MOD_WIN: 0xE3}
_USAGE_MOD = {0xE0: MOD_CTRL, 0xE1: MOD_SHIFT, 0xE2: MOD_ALT, 0xE3: MOD_WIN,
              0xE4: MOD_CTRL, 0xE5: MOD_SHIFT, 0xE6: MOD_ALT, 0xE7: MOD_WIN}
ZERO = (0, 0, 0, 0)


def to_entry(action, default_entry, fn_layer=False):
    """Action -> 4-byte entry. default_entry: the slot's factory entry (normal layer)."""
    k = action.kind
    if k == KIND_DEFAULT:
        return ZERO if fn_layer else tuple(default_entry)
    if k == KIND_OFF:
        return ZERO
    if k == KIND_KEY:
        mods = [u for b, u in _MOD_USAGE.items() if action.mods & b][:2]
        mods += [0] * (2 - len(mods))
        return (0, mods[0], action.code & 0xFF, mods[1])
    if k == KIND_MEDIA:
        return (3, 0, action.code & 0xFF, (action.code >> 8) & 0xFF)
    if k == KIND_MOUSE:
        return (1, 0, (action.code >> 8) & 0xFF, action.code & 0xFF)
    if k == KIND_MACRO:
        return (9, action.mods & 3, action.code & 0xFF, 0)
    if k == KIND_SPECIAL:
        return (10, action.code & 0xFF, 0, 0)
    return tuple(action.code.to_bytes(4, "big"))


def from_entry(entry, default_entry, fn_layer=False):
    """4-byte entry -> Action (DEFAULT when it is the factory entry, or empty on the Fn layer)."""
    from .model import Action, DEFAULT
    e = tuple(entry)
    if fn_layer and e == ZERO:
        return DEFAULT
    if not fn_layer and default_entry is not None and e == tuple(default_entry):
        return DEFAULT
    t, a, b, c = e
    if e == ZERO:
        return Action(KIND_OFF)
    if t == 0 and b and all(x == 0 or x in _USAGE_MOD for x in (a, c)):
        return Action(KIND_KEY, b, (_USAGE_MOD.get(a, 0) | _USAGE_MOD.get(c, 0)))
    if t == 3 and a == 0:
        return Action(KIND_MEDIA, b | (c << 8))
    if t == 1 and a == 0:
        return Action(KIND_MOUSE, (b << 8) | c)
    if t == 9 and c == 0:
        return Action(KIND_MACRO, b, a)
    if t == 10 and b == 0 and c == 0:
        return Action(KIND_SPECIAL, a)
    return Action(KIND_RAW, int.from_bytes(bytes(e), "big"))
