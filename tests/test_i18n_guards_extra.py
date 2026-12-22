"""Further guards of the two languages: gaps that ``_i18n_scan.py`` does not see (fast, no calculation)."""

import ast
import os
import re

import _i18n_scan as scan

# kana and kanji written as \u7d50 or &#x7d50; (not the range ends \u30ff, \u9fff of character classes)
ESCAPED = re.compile(r"(?:\\u\{?|&#x)(?!30ff|9fff)(?:30[4-9a-f][0-9a-f]|4[ef][0-9a-f]{2}|[5-9][0-9a-f]{3})\b", re.I)
# four characters or more: a unit such as 「 個」 may well have no English counterpart
EMPTY_PAIR = re.compile(r"""\bL\(\s*(['"`])(?:(?!\1).){4,}\1\s*,\s*(['"`])\s*\2\s*\)""", re.S)
DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)


def _files(*suffixes):
    for root, _dirs, names in os.walk(scan.SRC):
        for name in names:
            path = os.path.join(root, name)
            if name.endswith(suffixes) and "vendor" not in path and ".min." not in name:
                with open(path, encoding="utf-8") as f:
                    yield os.path.relpath(path, scan.SRC), f.read()


def _name(call):
    f = call.func
    return f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""


def import_time_tr(tree):
    """Lines of tr() calls that run when the module is imported: their language would be frozen."""
    out = []

    def walk(node):
        if isinstance(node, ast.Call) and _name(node) == "tr":
            out.append(node.lineno)
        if isinstance(node, DEFS):   # the body runs later, decorators and default values now
            now = [d for d in node.args.defaults + node.args.kw_defaults if d] + getattr(node, "decorator_list", [])
        else:
            now = ast.iter_child_nodes(node)
        for child in now:
            walk(child)

    walk(tree)
    return out


def empty_english(tree):
    """Lines of tr() / Text() pairs with Japanese but an empty English text."""
    return [n.lineno for n in ast.walk(tree)
            if isinstance(n, ast.Call) and _name(n) in ("tr", "Text") and len(n.args) == 2
            and isinstance(n.args[1], ast.Constant) and isinstance(n.args[1].value, str) and not n.args[1].value.strip()
            and not (isinstance(n.args[0], ast.Constant) and not n.args[0].value)]


def test_python_pairs():
    late, empty = [], []
    for path, text in _files(".py"):
        tree = ast.parse(text)
        late += [f"{path}:{n}" for n in import_time_tr(tree)]
        empty += [f"{path}:{n}" for n in empty_english(tree)]
    assert not late, "tr() at import time (use Text): " + ", ".join(late)
    assert not empty, "no English text: " + ", ".join(empty)


def test_page_files():
    bad = []
    for path, text in _files(".js", ".mjs", ".html", ".css"):
        bad += [f"{path}: escaped Japanese {m.group(0)}" for m in ESCAPED.finditer(text)]
        bad += [f"{path}: no English text {m.group(0)[:60]}" for m in EMPTY_PAIR.finditer(text)]
        if path.endswith((".css", ".mjs")) and scan.JAPANESE.search(re.sub(r"/\*.*?\*/", "", text, flags=re.S)):
            bad.append(f"{path}: Japanese outside a comment")
    assert not bad, "\n".join(bad)


def test_these_guards_find_what_they_should():
    assert import_time_tr(ast.parse("A = tr('a', 'b')\ndef f(x=tr('a', 'b')):\n    return tr('a', 'b')\n")) == [1, 2]
    assert import_time_tr(ast.parse("A = Text('a', 'b')\nB = lambda: tr('a', 'b')\n")) == []
    assert empty_english(ast.parse("tr('a', '')\nText('a', ' ')\ntr('a', 'b')\ntr('', '')\n")) == [1, 2]
    assert ESCAPED.search("'\\u7d50\\u679c'") and ESCAPED.search("&#x7d50;") and not ESCAPED.search("'\\u00a0\\u2013'")
    assert EMPTY_PAIR.search("L('abcd', '')") and not EMPTY_PAIR.search("L('abcd', 'b')") and not EMPTY_PAIR.search("L('', 'b')")
