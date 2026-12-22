"""Finds user-visible Japanese without an English partner in the sources (docs/API.md section 10.14).

Used by tests/test_i18n_guards.py; also a command for people who translate a file:

    .venv/bin/python tests/_i18n_scan.py                 # counts per file
    .venv/bin/python tests/_i18n_scan.py panel-scan      # every finding in the files whose path contains this
"""

from __future__ import annotations

import ast
import builtins
import glob
import os
import re
import sys

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "orbitus")

# kana, kanji, 「、。・〜」 and full-width forms (（），．：)
JAPANESE = re.compile("[\u3000-\u30ff\u3400-\u9fff\uff00-\uffef]")
BAD_JA_PUNCTUATION = re.compile("[\u3001\u3002]")          # 、。 (the app uses ，．)
PLACEHOLDER = re.compile(r"\{(\w+)(?:\|[^{}|]*\|[^{}|]*)?\}")
MARKER = "i18n-ok:"


def _short(text):
    return re.sub(r"\s+", " ", text).strip()[:70]


def _marked(lines, first, last):
    """A comment 「i18n-ok: reason」 on one of the literal's lines?"""
    return any(re.search(re.escape(MARKER) + r"\s*\S", lines[n - 1]) for n in range(first, last + 1) if n <= len(lines))


# ------------------------------------------------------------------ Python

def scan_python(text):
    """[(line, problem, snippet)] of a Python source."""
    tree = ast.parse(text)
    lines = text.split("\n")
    out = []
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                docstrings.add(id(first.value))

    def add(node, problem, snippet):
        if not _marked(lines, node.lineno, node.end_lineno):
            out.append((node.lineno, problem, _short(snippet)))

    def strings(node):
        return "".join(n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str))

    def names(node):
        """Variables used inside the {…} of f-strings."""
        return ({n.id for v in ast.walk(node) if isinstance(v, ast.FormattedValue) for n in ast.walk(v) if isinstance(n, ast.Name)}
                - set(dir(builtins)) - {"tr", "Text", "plural"})

    def visit(node, side):
        if isinstance(node, ast.Call):
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", None)
            if name in ("tr", "Text") and len(node.args) == 2 and not any(isinstance(a, ast.Starred) for a in node.args):
                ja, en = node.args
                visit(ja, "ja")
                visit(en, "en")
                if set(PLACEHOLDER.findall(strings(ja))) != set(PLACEHOLDER.findall(strings(en))):
                    add(node, "different {placeholders}", strings(ja))
                missing = names(ja) - names(en)
                if missing:
                    add(node, f"the English text does not use {', '.join(sorted(missing))}", strings(ja))
                return
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
            if side == "ja":
                if BAD_JA_PUNCTUATION.search(node.value):
                    add(node, "、 or 。 in Japanese text", node.value)
            elif JAPANESE.search(node.value):
                add(node, "Japanese in English text" if side == "en" else "no English partner", node.value)
        for child in ast.iter_child_nodes(node):
            visit(child, side)

    visit(tree, None)
    return sorted(out)


# -------------------------------------------------------------- JavaScript

_IDENT = re.compile(r"[A-Za-z_$\u0370-\u03ff][\w$]*")
_NUMBER = re.compile(r"\d[\w.]*")
_BEFORE_REGEX = {"return", "typeof", "case", "in", "of", "delete", "void", "throw", "new", "else", "do", "await", "yield"}


def js_tokens(text):
    """[(type, text, first line, last line)]; types: id, num, str, regex, p (punctuation) and, for a
    template, p "`(", str chunks, p "${" … p "}$", p ")`". Comments are left out."""
    out = []
    i, n = 0, len(text)
    line = 1
    templates = []            # brace depth of the ${…} we are in

    def put(kind, s, first=None):
        out.append((kind, s, first if first is not None else line, line))

    def chunk(i):
        """A template from ``i`` to the next ${ or the closing backquote; returns the new position."""
        nonlocal line
        start, first = i, line
        while i < n:
            c = text[i]
            if c == "\\":
                line += text[i + 1:i + 2] == "\n"
                i += 2
                continue
            if c == "`" or text.startswith("${", i):
                put("str", text[start:i], first)
                if c == "`":
                    put("p", ")`")
                    return i + 1
                put("p", "${")
                templates.append(0)
                return i + 2
            line += c == "\n"
            i += 1
        raise ValueError(f"template not closed (line {first})")

    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
            i += 1
        elif c.isspace():
            i += 1
        elif text.startswith("//", i):
            i = text.find("\n", i) if "\n" in text[i:] else n
        elif text.startswith("/*", i):
            j = text.index("*/", i) + 2
            line += text.count("\n", i, j)
            i = j
        elif c in "'\"":
            j = i + 1
            while text[j] != c:
                j += 2 if text[j] == "\\" else 1
            first = line
            line += text.count("\n", i, j)
            put("str", text[i + 1:j], first)
            i = j + 1
        elif c == "`":
            put("p", "`(")
            i = chunk(i + 1)
        elif c == "/" and (not out or out[-1][1] in _BEFORE_REGEX and out[-1][0] == "id"
                           or out[-1][0] == "p" and out[-1][1] not in (")", "]", ")`")):
            j, inside = i + 1, False
            while text[j] != "/" or inside:
                if text[j] == "\n":
                    raise ValueError(f"regular expression not closed (line {line})")
                inside = {"[": True, "]": False}.get(text[j], inside)
                j += 2 if text[j] == "\\" else 1
            put("regex", text[i + 1:j])
            i = j + 1
            while i < n and text[i].isalpha():
                i += 1
        elif _IDENT.match(text, i):
            m = _IDENT.match(text, i)
            put("id", m.group())
            i = m.end()
        elif c.isdigit():
            m = _NUMBER.match(text, i)
            put("num", m.group())
            i = m.end()
        else:
            if templates and c == "}" and templates[-1] == 0:
                templates.pop()
                put("p", "}$")
                i = chunk(i + 1)
                continue
            if templates and c in "{}":
                templates[-1] += 1 if c == "{" else -1
            put("p", c)
            i += 1
    return out


_OPEN = {"(": ")", "[": "]", "{": "}", "`(": ")`", "${": "}$"}
_CLOSE = set(_OPEN.values())


def _end(tok, i):
    """Index of the token that closes the bracket at ``i``."""
    depth = 0
    for j in range(i, len(tok)):
        if tok[j][0] == "p":
            depth += (tok[j][1] in _OPEN) - (tok[j][1] in _CLOSE)
            if depth == 0:
                return j
    raise ValueError(f"bracket not closed (line {tok[i][2]})")


def _split(tok, i, j):
    """Ranges between the commas of the bracket ``i`` … ``j``."""
    parts, start, depth = [], i + 1, 0
    for k in range(i + 1, j):
        if tok[k][0] == "p":
            depth += (tok[k][1] in _OPEN) - (tok[k][1] in _CLOSE)
            if depth == 0 and tok[k][1] == ",":
                parts.append((start, k))
                start = k + 1
    if start < j:
        parts.append((start, j))
    return parts


def _is(tok, i, *texts):
    return 0 <= i < len(tok) and tok[i][0] == "p" and tok[i][1] in texts


def js_object(tok, i):
    """{key: (first, last + 1) of its value} of the object literal whose "{" is at ``i``."""
    out = {}
    for a, b in _split(tok, i, _end(tok, i)):
        if tok[a][0] in ("id", "str", "num") and _is(tok, a + 1, ":"):
            out[tok[a][1]] = (a + 2, b)
        else:
            out[tok[a][1]] = (a, b)
    return out


def _compare(tok, ja, en, path, out):
    """Same structure, keys and placeholders of two values of a dictionary."""
    (a, b), (c, d) = ja, en
    line = tok[c][2] if c < len(tok) else tok[a][2]
    if _is(tok, a, "{") and _is(tok, c, "{"):
        A, B = js_object(tok, a), js_object(tok, c)
        for k in A.keys() ^ B.keys():
            out.append((line, f"key only in {'ja' if k in A else 'en'}", f"{path}{k}"))
        for k in A.keys() & B.keys():
            _compare(tok, A[k], B[k], f"{path}{k}.", out)
        return
    if _is(tok, a, "[") and _is(tok, c, "["):
        A, B = _split(tok, a, _end(tok, a)), _split(tok, c, _end(tok, c))
        if len(A) != len(B):
            out.append((line, f"list of {len(A)} in ja, {len(B)} in en", path[:-1]))
        for k, (x, y) in enumerate(zip(A, B)):
            _compare(tok, x, y, f"{path}{k}.", out)
        return
    if _placeholders(tok, a, b) != _placeholders(tok, c, d):
        out.append((line, "different {placeholders}", path[:-1]))
    if any(t[0] == "str" and t[1].strip() for t in tok[a:b]) and all(
            not t[1].strip() if t[0] == "str" else t[1] in ("`(", ")`", "+") for t in tok[c:d]):
        out.append((line, "empty English text", path[:-1]))


def _placeholders(tok, a, b):
    return {m for t in tok[a:b] if t[0] == "str" for m in PLACEHOLDER.findall(t[1])}


def _variables(tok, a, b):
    """Names used in ``a`` … ``b`` that are neither properties, keys nor functions called."""
    return {tok[k][1] for k in range(a, b) if tok[k][0] == "id" and not _is(tok, k - 1, ".") and not _is(tok, k + 1, "(", ":")}


def scan_js(text):
    """(literals, dictionaries): two lists of (line, problem, snippet)."""
    tok = js_tokens(text)
    lines = text.split("\n")
    lit, dic = [], []
    side = [None] * len(tok)

    def mark(a, b, value):
        for k in range(a, b):
            if side[k] is None:
                side[k] = value

    for i, (kind, s, line, _) in enumerate(tok):
        if kind == "id" and s == "L" and _is(tok, i + 1, "(") and not _is(tok, i - 1, "."):
            if i and tok[i - 1][1] == "function":
                continue
            args = _split(tok, i + 1, _end(tok, i + 1))
            if len(args) != 2:
                lit.append((line, "L() needs two arguments", s))
                continue
            mark(*args[0], "ja")
            mark(*args[1], "en")
            if _placeholders(tok, *args[0]) != _placeholders(tok, *args[1]):
                lit.append((line, "different {placeholders}", "L(…)"))
            missing = _variables(tok, *args[0]) - _variables(tok, *args[1])
            if missing:
                lit.append((line, f"the English text does not use {', '.join(sorted(missing))}", "L(…)"))
        elif kind == "id" and s == "registerStrings" and _is(tok, i + 1, "(") and _is(tok, i + 2, "{"):
            if set(js_object(tok, i + 2)) != {"ja", "en"}:
                dic.append((line, "registerStrings without { ja: {…}, en: {…} }", ""))
        elif kind == "p" and s == "{":
            # an object literal with ja and en: a dictionary, or a pair of texts
            obj = js_object(tok, i) if i and (tok[i - 1][0] == "p" and tok[i - 1][1] in "(=,:[") else {}
            if "ja" in obj and "en" in obj and obj["ja"] != obj["en"] and _is(tok, obj["ja"][0] - 1, ":"):
                mark(*obj["ja"], "ja")
                mark(*obj["en"], "en")
                _compare(tok, obj["ja"], obj["en"], "", dic)
        elif kind == "id" and s == "const" and i + 3 < len(tok) and tok[i + 1][1] in ("ja", "en") and _is(tok, i + 3, "{"):
            mark(i + 3, _end(tok, i + 3), tok[i + 1][1])
    tops = {tok[i + 1][1]: i + 3 for i, k in enumerate(tok)
            if k[1] == "const" and i + 3 < len(tok) and tok[i + 1][1] in ("ja", "en") and _is(tok, i + 3, "{")}
    if tops:
        if set(tops) == {"ja", "en"}:
            _compare(tok, *((tops[k], _end(tok, tops[k]) + 1) for k in ("ja", "en")), "", dic)
        else:
            dic.append((1, "only one of the dictionaries ja / en", ""))
    for (kind, s, first, last), where in zip(tok, side):
        if kind not in ("str", "regex") or _marked(lines, first, last):
            continue
        if where == "ja":
            if BAD_JA_PUNCTUATION.search(s):
                lit.append((first, "、 or 。 in Japanese text", _short(s)))
        elif JAPANESE.search(s):
            lit.append((first, "Japanese in English text" if where == "en" else "no English partner", _short(s)))
    return sorted(lit), sorted(dic)


# ------------------------------------------------------------------- files

def files(kind):
    pattern = {"py": "**/*.py", "js": "web/js/**/*.js"}[kind]
    return sorted(glob.glob(os.path.join(SRC, pattern), recursive=True))


def findings(kind):
    """{path relative to src/orbitus: [(line, problem, snippet)]}; kind: 'py', 'js' or 'dict'."""
    out = {}
    for path in files("py" if kind == "py" else "js"):
        with open(path, encoding="utf-8") as f:
            text = f.read()
        found = scan_python(text) if kind == "py" else scan_js(text)[kind == "dict"]
        if found:
            out[os.path.relpath(path, SRC).replace(os.sep, "/")] = found
    return out


def report(found):
    """The findings grouped by file, as a text."""
    out = [f"{sum(map(len, found.values()))} findings in {len(found)} files"]
    for path, items in found.items():
        out.append(f"{path}: {len(items)}")
        out += [f"  {path}:{line}: {problem}: {snippet}" for line, problem, snippet in items]
    return "\n".join(out)


def main(argv):
    total = 0
    for kind in ("py", "js", "dict"):
        found = {p: v for p, v in findings(kind).items() if not argv or any(a in p for a in argv)}
        total += sum(map(len, found.values()))
        text = report(found)
        print(f"[{kind}] " + (text if argv else "\n".join(x for x in text.split("\n") if not x.startswith("  "))))
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
