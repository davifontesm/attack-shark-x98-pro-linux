"""Layout of the Attack Shark X98 PRO (98 keys, screen and knob).

Key order, matrix slots and factory entries come from sharkfin's `Common98_SG9012` layout
(https://github.com/dniminenn/sharkfin, GPL-3.0-or-later), which carries the vendor's own data. The rectangles are
in pixels of `x98/keyboard.png` and were measured on that picture.

Each key: (hid_usage, label, slot, x, y, w, h, locked). `slot` is the matrix position the firmware uses
(column * 6 + row) for key functions and per-key colours. `locked` keys are not offered for remapping (Fn)."""

KEYS = [
    (0x29, 'Esc', 0, 44, 50, 84, 88, False),  # Escape
    (0x3A, 'F1', 12, 221, 50, 84, 88, False),  # F1
    (0x3B, 'F2', 18, 310, 50, 83, 88, False),  # F2
    (0x3C, 'F3', 24, 399, 50, 83, 88, False),  # F3
    (0x3D, 'F4', 30, 488, 50, 83, 88, False),  # F4
    (0x3E, 'F5', 36, 620, 50, 83, 88, False),  # F5
    (0x3F, 'F6', 42, 709, 50, 83, 88, False),  # F6
    (0x40, 'F7', 48, 799, 50, 82, 88, False),  # F7
    (0x41, 'F8', 54, 887, 50, 83, 88, False),  # F8
    (0x42, 'F9', 60, 1019, 50, 83, 88, False),  # F9
    (0x43, 'F10', 66, 1108, 50, 83, 88, False),  # F10
    (0x44, 'F11', 72, 1197, 50, 82, 88, False),  # F11
    (0x45, 'F12', 78, 1285, 50, 84, 88, False),  # F12
    (0x4C, 'Del', 84, 1397, 50, 84, 88, False),  # Delete
    (0x35, '`~', 1, 54, 171, 71, 87, False),  # Backquote
    (0x1E, '1!', 7, 137, 171, 77, 87, False),  # Digit1
    (0x1F, '2@', 13, 225, 171, 79, 87, False),  # Digit2
    (0x20, '3#', 19, 313, 171, 78, 87, False),  # Digit3
    (0x21, '4$', 25, 403, 171, 78, 87, False),  # Digit4
    (0x22, '5%', 31, 493, 171, 77, 87, False),  # Digit5
    (0x23, '6^', 37, 581, 171, 77, 87, False),  # Digit6
    (0x24, '7&', 43, 672, 171, 75, 87, False),  # Digit7
    (0x25, '8*', 49, 764, 171, 71, 87, False),  # Digit8
    (0x26, '9(', 55, 848, 171, 75, 87, False),  # Digit9
    (0x27, '0)', 61, 935, 171, 78, 87, False),  # Digit0
    (0x2D, '-_', 67, 1024, 171, 77, 87, False),  # Minus
    (0x2E, '=+', 73, 1113, 171, 75, 87, False),  # Equal
    (0x2A, '⌫', 79, 1205, 171, 164, 87, False),  # Backspace
    (0x4A, 'Home', 85, 1410, 171, 70, 87, False),  # Home
    (0x53, 'Num', 91, 1522, 171, 70, 87, False),  # NumLock
    (0x54, '/', 97, 1601, 171, 79, 87, False),  # NumpadDivide
    (0x55, '*', 103, 1692, 171, 76, 87, False),  # NumpadMultiply
    (0x56, '-', 109, 1783, 171, 75, 87, False),  # NumpadSubtract
    (0x2B, 'Tab', 2, 54, 261, 117, 87, False),  # Tab
    (0x14, 'Q', 8, 187, 261, 72, 87, False),  # KeyQ
    (0x1A, 'W', 14, 276, 261, 72, 87, False),  # KeyW
    (0x08, 'E', 20, 365, 261, 71, 87, False),  # KeyE
    (0x15, 'R', 26, 454, 261, 70, 87, False),  # KeyR
    (0x17, 'T', 32, 543, 261, 69, 87, False),  # KeyT
    (0x1C, 'Y', 38, 632, 261, 69, 87, False),  # KeyY
    (0x18, 'U', 44, 721, 261, 70, 87, False),  # KeyU
    (0x0C, 'I', 50, 809, 261, 71, 87, False),  # KeyI
    (0x12, 'O', 56, 898, 261, 71, 87, False),  # KeyO
    (0x13, 'P', 62, 986, 261, 71, 87, False),  # KeyP
    (0x2F, '[{', 68, 1076, 261, 70, 87, False),  # BracketLeft
    (0x30, ']}', 74, 1164, 261, 70, 87, False),  # BracketRight
    (0x31, '\\|', 80, 1254, 261, 114, 87, False),  # Backslash
    (0x4B, 'PgUp', 86, 1410, 261, 70, 87, False),  # PageUp
    (0x5F, '7', 92, 1522, 261, 70, 87, False),  # Numpad7
    (0x60, '8', 98, 1611, 261, 69, 87, False),  # Numpad8
    (0x61, '9', 104, 1700, 261, 68, 87, False),  # Numpad9
    (0x57, '+', 111, 1788, 261, 70, 171, False),  # NumpadAdd
    (0x39, 'Caps', 3, 55, 351, 133, 81, False),  # CapsLock
    (0x04, 'A', 9, 210, 351, 68, 81, False),  # KeyA
    (0x16, 'S', 15, 299, 351, 67, 81, False),  # KeyS
    (0x07, 'D', 21, 388, 351, 66, 81, False),  # KeyD
    (0x09, 'F', 27, 477, 351, 66, 81, False),  # KeyF
    (0x0A, 'G', 33, 566, 351, 65, 81, False),  # KeyG
    (0x0B, 'H', 39, 654, 351, 65, 81, False),  # KeyH
    (0x0D, 'J', 45, 743, 351, 66, 81, False),  # KeyJ
    (0x0E, 'K', 51, 832, 351, 66, 81, False),  # KeyK
    (0x0F, 'L', 57, 921, 351, 66, 81, False),  # KeyL
    (0x33, ';:', 63, 1009, 351, 68, 81, False),  # Semicolon
    (0x34, '\'"', 69, 1098, 351, 66, 81, False),  # Quote
    (0x28, 'Enter', 81, 1187, 351, 181, 81, False),  # Enter
    (0x4E, 'PgDn', 87, 1410, 351, 70, 81, False),  # PageDown
    (0x5C, '4', 93, 1523, 351, 66, 81, False),  # Numpad4
    (0x5D, '5', 99, 1611, 351, 67, 81, False),  # Numpad5
    (0x5E, '6', 105, 1700, 351, 65, 81, False),  # Numpad6
    (0xE1, 'Shift', 4, 54, 441, 176, 69, False),  # ShiftLeft
    (0x1D, 'Z', 16, 255, 441, 64, 69, False),  # KeyZ
    (0x1B, 'X', 22, 343, 441, 64, 69, False),  # KeyX
    (0x06, 'C', 28, 432, 441, 64, 69, False),  # KeyC
    (0x19, 'V', 34, 521, 441, 63, 69, False),  # KeyV
    (0x05, 'B', 40, 610, 441, 62, 69, False),  # KeyB
    (0x11, 'N', 46, 699, 441, 63, 69, False),  # KeyN
    (0x10, 'M', 52, 788, 441, 62, 69, False),  # KeyM
    (0x36, ',<', 58, 876, 441, 62, 69, False),  # Comma
    (0x37, '.>', 64, 965, 441, 64, 69, False),  # Period
    (0x38, '/?', 70, 1054, 441, 64, 69, False),  # Slash
    (0xE5, 'Shift', 76, 1144, 441, 133, 69, False),  # ShiftRight
    (0x52, '↑', 82, 1321, 462, 70, 71, False),  # ArrowUp
    (0x59, '1', 94, 1523, 441, 62, 69, False),  # Numpad1
    (0x5A, '2', 100, 1611, 441, 65, 69, False),  # Numpad2
    (0x5B, '3', 106, 1700, 441, 63, 69, False),  # Numpad3
    (0x58, '↵', 113, 1789, 441, 70, 159, False),  # NumpadEnter
    (0xE0, 'Ctrl', 5, 54, 531, 82, 69, False),  # ControlLeft
    (0xE3, 'Win', 17, 165, 531, 82, 69, False),  # MetaLeft
    (0xE2, 'Alt', 23, 276, 531, 83, 69, False),  # AltLeft
    (0x2C, '', 41, 388, 531, 524, 69, False),  # Space
    (0xE6, 'Alt', 59, 943, 531, 59, 69, False),  # AltRight
    (0x00, 'Fn', 65, 1032, 531, 59, 69, True),  # Fn
    (0xE4, 'Ctrl', 71, 1121, 531, 64, 69, False),  # ControlRight
    (0x50, '←', 77, 1233, 553, 59, 68, False),  # ArrowLeft
    (0x51, '↓', 83, 1321, 553, 59, 68, False),  # ArrowDown
    (0x4F, '→', 89, 1410, 553, 62, 68, False),  # ArrowRight
    (0x62, '0', 101, 1522, 531, 148, 69, False),  # Numpad0
    (0x63, '.', 107, 1700, 531, 59, 69, False),  # NumpadDecimal
]

# Factory entry of each slot: [type, a, b, c] (type 0 = keyboard usage, 3 = consumer, 10 = special; Fn = [10, 1, 0, 0]).
DEFAULT_ENTRY = {0: [0, 0, 41, 0], 1: [0, 0, 53, 0], 2: [0, 0, 43, 0], 3: [0, 0, 57, 0], 4: [0, 0, 225, 0], 5: [0, 0, 224, 0], 7: [0, 0, 30, 0], 8: [0, 0, 20, 0], 9: [0, 0, 4, 0], 12: [0, 0, 58, 0], 13: [0, 0, 31, 0], 14: [0, 0, 26, 0], 15: [0, 0, 22, 0], 16: [0, 0, 29, 0], 17: [0, 0, 227, 0], 18: [0, 0, 59, 0], 19: [0, 0, 32, 0], 20: [0, 0, 8, 0], 21: [0, 0, 7, 0], 22: [0, 0, 27, 0], 23: [0, 0, 226, 0], 24: [0, 0, 60, 0], 25: [0, 0, 33, 0], 26: [0, 0, 21, 0], 27: [0, 0, 9, 0], 28: [0, 0, 6, 0], 30: [0, 0, 61, 0], 31: [0, 0, 34, 0], 32: [0, 0, 23, 0], 33: [0, 0, 10, 0], 34: [0, 0, 25, 0], 36: [0, 0, 62, 0], 37: [0, 0, 35, 0], 38: [0, 0, 28, 0], 39: [0, 0, 11, 0], 40: [0, 0, 5, 0], 41: [0, 0, 44, 0], 42: [0, 0, 63, 0], 43: [0, 0, 36, 0], 44: [0, 0, 24, 0], 45: [0, 0, 13, 0], 46: [0, 0, 17, 0], 48: [0, 0, 64, 0], 49: [0, 0, 37, 0], 50: [0, 0, 12, 0], 51: [0, 0, 14, 0], 52: [0, 0, 16, 0], 54: [0, 0, 65, 0], 55: [0, 0, 38, 0], 56: [0, 0, 18, 0], 57: [0, 0, 15, 0], 58: [0, 0, 54, 0], 59: [0, 0, 230, 0], 60: [0, 0, 66, 0], 61: [0, 0, 39, 0], 62: [0, 0, 19, 0], 63: [0, 0, 51, 0], 64: [0, 0, 55, 0], 65: [10, 1, 0, 0], 66: [0, 0, 67, 0], 67: [0, 0, 45, 0], 68: [0, 0, 47, 0], 69: [0, 0, 52, 0], 70: [0, 0, 56, 0], 71: [0, 0, 228, 0], 72: [0, 0, 68, 0], 73: [0, 0, 46, 0], 74: [0, 0, 48, 0], 76: [0, 0, 229, 0], 77: [0, 0, 80, 0], 78: [0, 0, 69, 0], 79: [0, 0, 42, 0], 80: [0, 0, 49, 0], 81: [0, 0, 40, 0], 82: [0, 0, 82, 0], 83: [0, 0, 81, 0], 84: [0, 0, 76, 0], 85: [0, 0, 74, 0], 86: [0, 0, 75, 0], 87: [0, 0, 78, 0], 89: [0, 0, 79, 0], 91: [0, 0, 83, 0], 92: [0, 0, 95, 0], 93: [0, 0, 92, 0], 94: [0, 0, 89, 0], 97: [0, 0, 84, 0], 98: [0, 0, 96, 0], 99: [0, 0, 93, 0], 100: [0, 0, 90, 0], 101: [0, 0, 98, 0], 103: [0, 0, 85, 0], 104: [0, 0, 97, 0], 105: [0, 0, 94, 0], 106: [0, 0, 91, 0], 107: [0, 0, 99, 0], 109: [0, 0, 86, 0], 111: [0, 0, 87, 0], 113: [0, 0, 88, 0]}

# The slots above are the app's own ("logical") numbering, which is revision 1996's wiring. The other revisions wire
# some keys to other slots: BOARD_SLOTS maps logical -> board slot where they differ. From each revision's factory
# key map in the vendor's web driver (defaultMatrix of Yc3121_sg9012_3m_soc, Yc3123_sg_sg9012_3m_1k,
# Ry6602_sg_9012_3m_1k).
BOARD_SLOTS = {
    1996: {},
    2934: {12: 6, 17: 11, 18: 12, 23: 17, 24: 18, 30: 24, 36: 30, 42: 36, 48: 42, 54: 48, 60: 54, 66: 60, 72: 66, 78: 72, 84: 78, 101: 95, 107: 101, 109: 84, 111: 90, 113: 107},
    4109: {12: 6, 17: 11, 18: 12, 23: 17, 24: 18, 30: 24, 36: 30, 42: 36, 48: 42, 54: 48, 60: 54, 66: 60, 72: 66, 78: 72, 101: 95, 107: 101, 109: 96, 111: 102, 113: 107},
}

# The knob, as logical slots: turn right, turn left, press. KNOB_BOARD maps them to each revision's board slots (same
# source). The vendor offers knob settings on 2934 and 4109 only.
KNOB_SLOTS = {"up": 102, "down": 108, "press": 120}
KNOB_DEFAULT = {102: [3, 0, 233, 0], 108: [3, 0, 234, 0], 120: [3, 0, 226, 0]}
KNOB_NAMES = {102: "Botão giratório: girar para a direita", 108: "Botão giratório: girar para a esquerda",
              120: "Botão giratório: apertar"}
KNOB_BOARD = {
    1996: {102: 102, 108: 108},
    2934: {102: 109, 108: 108, 120: 102},
    4109: {102: 115, 108: 114, 120: 116},
}

# Picture geometry (pixels of keyboard.png)
PHOTO_SIZE = (1902, 671)
SCREEN_RECT = (1576, 58, 116, 69)          # the display on the picture
SCREEN_SIZE = (240, 135)                   # the real display, RGB565
SCREEN_SLOTS = 5
KNOB_CENTER, KNOB_R = (1827, 95), 42
LED_Y = {"N": 57.5, "C": 81.0, "W": 103.5, "B": 127.0}   # B = battery indicator
LED_X, LED_LETTER_X = 155.4, 173.7

# Light modes: (mode, name, options, has_colour, has_speed). 13 is the per-key picture ("Custom").
LIGHT_MODES = [
    (1, "Estático", [], True, False),
    (2, "Respiração", [], True, True),
    (3, "Ciclo do espectro", [], False, True),
    (4, "Onda", ["Para a direita", "Para a esquerda", "Para baixo", "Para cima"], True, True),
    (5, "Ondulação", [], True, True),
    (6, "Pontos estrelados", [], True, True),
    (7, "Fluxo", ["Zigue-zague", "Espiral"], True, True),
    (8, "Rastro das teclas", [], True, True),
    (9, "Camadas", [], True, True),
    (10, "Senoide", [], True, True),
    (11, "Mola", ["Para fora", "Para dentro"], True, True),
    (12, "Neon", ["Para a direita", "Para a esquerda"], True, True),
    (14, "Radiante", [], True, True),
    (15, "Volta", ["Anti-horário", "Horário"], True, True),
    (16, "Grade de cores", [], True, True),
    (17, "Neve caindo", [], True, True),
    (18, "Meteoro", [], True, True),
    (19, "Neve silenciosa", [], True, True),
    (13, "Personalizado", [], False, False),
]
CUSTOM_MODE = 13
REACTIVE_MODES = {8}
BRIGHTNESS_MAX = SPEED_MAX = 4

# Known revisions (sharkfin devices.json). family picks the command set. draw: True = picture upload evidenced in
# firmware (sharkfin); "experimental" = the vendor record declares the same 240x135 RGB565 screen with 5 slots and the
# vendor's web uploader sends the same packets, but no firmware image of this lineage was read.
DEVICES = {
    1996: dict(pid=0x4015, family="yc500", draw=True, knob=False, infer_slots=False, name="X98 PRO (1996)"),
    2934: dict(pid=0x5002, family="gen2", draw=True, knob=True, infer_slots=False, name="X98 PRO (2934)",
               screen_lang=True),                 # the vendor offers the screen language switch on 2934 only
    4109: dict(pid=0x5056, family="gen2", draw="experimental", knob=True, infer_slots=False, name="X98 PRO (4109)"),
}
VID = 0x3151
DEFAULT_MODE, DEFAULT_BRIGHTNESS, DEFAULT_SPEED = 4, 4, 2
