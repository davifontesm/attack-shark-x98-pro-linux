"""Idiomas: inglês (padrão) e português do Brasil. Os textos do código estão em português;
tr() devolve a versão em inglês, a menos que o idioma escolhido seja o português."""
import json
import os

_CFG = os.path.join(os.path.expanduser("~/.config/attack-shark-x98"), "settings.json")
LANGS = {"en": "English", "pt": "Português (Brasil)"}


def _load():
    try:
        v = json.load(open(_CFG)).get("language", "en")
        return v if v in LANGS else "en"
    except (OSError, ValueError):
        return "en"


LANG = _load()


def set_language(code):
    global LANG
    if code not in LANGS:
        return
    os.makedirs(os.path.dirname(_CFG), exist_ok=True)
    try:
        data = json.load(open(_CFG))
    except (OSError, ValueError):
        data = {}
    data["language"] = code
    json.dump(data, open(_CFG, "w"), indent=1)
    LANG = code


def get_setting(key, default=None):
    try:
        return json.load(open(_CFG)).get(key, default)
    except (OSError, ValueError):
        return default


def set_setting(key, value):
    os.makedirs(os.path.dirname(_CFG), exist_ok=True)
    try:
        data = json.load(open(_CFG))
    except (OSError, ValueError):
        data = {}
    data[key] = value
    json.dump(data, open(_CFG, "w"), indent=1)


def tr(text):
    if LANG == "pt":
        return text
    from .lang_en import EN
    return EN.get(text, text)
