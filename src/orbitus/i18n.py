"""Interface language of the Python side: Japanese (``ja``) or English (``en``).

How to use it (docs/API.md section 10.14):

1. ``tr("日本語", "English")`` where the text is used; f-strings are fine: ``tr(f"原子 {n} 個", f"{n} atoms")``.
2. Never call ``tr`` at import time. A table or constant at module level holds ``Text("日本語", "English")``;
   take the text when it is used: ``str(TABLE[key])``, inside an f-string, or ``localize(obj)`` for a
   whole dict / list / tuple of them (returns a copy with plain strings).
3. Do not cache what ``tr`` / ``str(Text)`` returned beyond one request or one calculation.
4. Compare codes and keys, never translated text. English plurals: ``plural(n, "atom", "atoms")``.
5. A Japanese literal that has no English on purpose: comment ``# i18n-ok: reason`` on its line.

The language belongs to the process. The server sets it at start (``resolve_language``) and when the
user changes it; every worker gets it with the job (``jobs.py``) and sets it before anything else.
Until somebody calls ``set_language`` it is ``ja``.
"""

from __future__ import annotations

import os

LANGUAGES = ("ja", "en")
DEFAULT_LANGUAGE = "ja"
ENV_LANGUAGE = "ORBITUS_LANG"
SETTINGS_KEY = "language"
EDITION_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "edition.txt")

_language = DEFAULT_LANGUAGE


def normalize(code):
    """``"en"``, ``"EN"``, ``"en_US.UTF-8"`` -> ``"en"``; anything unknown -> None."""
    if not isinstance(code, str):
        return None
    head = code.strip().lower().replace("_", "-").split("-")[0]
    return head if head in LANGUAGES else None


def get_language():
    return _language


def set_language(code):
    """Set the language of this process; returns the code. ValueError for an unknown one."""
    global _language
    lang = normalize(code)
    if lang is None:
        raise ValueError(f"unknown language {code!r} (one of {', '.join(LANGUAGES)})")
    _language = lang
    return lang


def tr(ja, en):
    """The text in the current language."""
    return en if _language == "en" else ja


def plural(n, one, many):
    """English: ``one`` for exactly 1, else ``many`` (0 atoms, 1 atom, 2 atoms)."""
    return one if n == 1 else many


class Text:
    """A text in both languages, chosen when it is used (``str()``, ``format``, JSON of the server).

    Equal to a plain string when that is its text in the current language. Not hashable:
    a text is never a key."""

    __slots__ = ("ja", "en")
    __hash__ = None

    def __init__(self, ja, en):
        self.ja = ja
        self.en = en

    def __str__(self):
        return tr(self.ja, self.en)

    def __format__(self, spec):
        return format(str(self), spec)

    def __contains__(self, part):
        return part in str(self)

    def __eq__(self, other):
        if isinstance(other, Text):
            return (self.ja, self.en) == (other.ja, other.en)
        return str(self) == other if isinstance(other, str) else NotImplemented

    def __repr__(self):
        return f"Text({self.ja!r}, {self.en!r})"


def localize(obj):
    """A copy of a dict / list / tuple (nested) with every ``Text`` replaced by its string."""
    if isinstance(obj, Text):
        return str(obj)
    if isinstance(obj, dict):
        return {k: localize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [localize(v) for v in obj]
    if type(obj) is tuple:
        return tuple(localize(v) for v in obj)
    return obj


# ------------------------------------------------------------- resolution

def edition_language(path=None):
    """Language of this edition: the packaged file ``edition.txt`` (``en`` in the English
    edition; absent in the source tree and in the standard edition), else ``ja``."""
    try:
        with open(path or EDITION_FILE, encoding="utf-8-sig") as f:
            return normalize(f.read(64)) or DEFAULT_LANGUAGE
    except (OSError, ValueError):
        return DEFAULT_LANGUAGE


def resolve_language(explicit=None, settings=None, environ=None, edition_file=None):
    """``(code, source)``: the first valid one of ``explicit`` (``--lang``; source ``"option"``),
    ``$ORBITUS_LANG`` (``"environment"``), ``settings["language"]`` (``"settings"``), the edition
    (``"edition"``)."""
    env = os.environ if environ is None else environ
    saved = settings.get(SETTINGS_KEY) if isinstance(settings, dict) else None
    for value, source in ((explicit, "option"), (env.get(ENV_LANGUAGE), "environment"), (saved, "settings")):
        code = normalize(value)
        if code:
            return code, source
    return edition_language(edition_file), "edition"
