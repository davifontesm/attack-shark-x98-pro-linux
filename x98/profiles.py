"""Profiles and macros saved on this computer (JSON in ~/.config/attack-shark-x98)."""
import json
import os

from .model import Config, Macro, MacroEvent

DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "attack-shark-x98")
FILE = os.path.join(DIR, "profiles.json")
MACROS_FILE = os.path.join(DIR, "macros.json")
STATE_FILE = os.path.join(DIR, "last.json")     # last configuration edited (the keyboard may be away)
APPLIED_FILE = os.path.join(DIR, "applied.json")  # what was last written to the keyboard (it cannot be read back)


def _load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _save(path, data):
    os.makedirs(DIR, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def load_all():
    return _load(FILE, {})


def save_all(profiles):
    _save(FILE, profiles)


def load_last():
    d = _load(STATE_FILE, None)
    try:
        return Config.from_dict(d) if d else Config()
    except (TypeError, ValueError, KeyError):
        return Config()


def save_last(cfg):
    _save(STATE_FILE, cfg.to_dict())


def load_applied():
    return _load(APPLIED_FILE, None)


def save_applied(snapshot):
    _save(APPLIED_FILE, snapshot)


def macro_to_dict(m):
    return {"name": m.name, "repeat": m.repeat, "events": [[e.usage, int(e.down), e.delay_ms] for e in m.events]}


def macro_from_dict(d):
    return Macro(str(d.get("name", "Macro")), [MacroEvent(int(u), bool(dn), int(t)) for u, dn, t in d.get("events", [])],
                 int(d.get("repeat", 1)))


def load_macros():
    return [macro_from_dict(m) for m in _load(MACROS_FILE, [])]


def save_macros(macros):
    _save(MACROS_FILE, [macro_to_dict(m) for m in macros])
