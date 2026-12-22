"""Guards of the two languages (docs/API.md section 10.14): fast, no calculation, no node.

The findings are printed as path:line grouped by file. For one file:
``.venv/bin/python tests/_i18n_scan.py <part of the path>``."""

import pytest

import _i18n_scan as scan


def _check(kind):
    found = scan.findings(kind)
    if found:
        pytest.fail(scan.report(found), pytrace=False)


def test_js_dictionaries_have_the_same_keys_and_placeholders():
    _check("dict")


def test_python_has_no_japanese_without_english():
    _check("py")


def test_js_has_no_japanese_without_english():
    _check("js")


def test_index_html_has_no_text_of_one_language():
    import os
    import re
    with open(os.path.join(scan.SRC, "web", "index.html"), encoding="utf-8") as f:
        html = f.read()
    assert not scan.JAPANESE.search(re.sub(r"<!--.*?-->", "", html, flags=re.S))
    assert '<html lang="__ORBITUS_LANG__">' in html and 'name="orbitus-lang" content="__ORBITUS_LANG__"' in html


# ------------------------------------------------- the scanner finds what it should

@pytest.mark.parametrize("source, problems", [
    ('"""説明"""\nx = 1  # 注\n', []),
    ('def f():\n    "説明"\n    return "結果"\n', ["no English partner"]),
    ('x = tr("原子", "atom")\ny = i18n.Text(f"原子 {n} 個", f"{n} atoms")\n', []),
    ('x = tr("原子", "atom，")\n', ["Japanese in English text"]),
    ('x = tr("原子。", "Atom.")\n', ["、 or 。 in Japanese text"]),
    ('x = tr(f"{n} と {m} 個", f"{n} atoms")\n', ["the English text does not use m"]),
    ('x = tr("{n} 個", "{k} atoms")\n', ["different {placeholders}"]),
    ('x = f"原子 {n}"\n', ["no English partner"]),
    ('x = "名前"  # i18n-ok: a file name\ny = "名前"  # i18n-ok:\n', ["no English partner"]),
])
def test_python_scanner(source, problems):
    assert [p for _, p, _ in scan.scan_python(source)] == problems


@pytest.mark.parametrize("source, literals, dictionaries", [
    ("// 注\n/* 注 */ const a = b / c; // 注 '\n", [], []),
    ("const a = '結果';", ["no English partner"], []),
    ("const a = L('結果', 'Result'); const b = L(`${n} 個`, `${n} atoms`);", [], []),
    ("const a = L('結果', 'Result．');", ["Japanese in English text"], []),
    ("const a = L(`${n} と ${m}`, `${n}`);", ["the English text does not use m"], []),
    ("const a = `<b>${x ? `軌道 ${y}` : 'a'}</b>`;", ["no English partner"], []),
    ("const ok = /結合角/.test(x) && a / 2 > b / 3;", ["no English partner"], []),
    ("registerStrings({ ja: { a: '軌道 {n}' }, en: { a: 'orbital {n}' } });", [], []),
    ("registerStrings({ ja: { a: '軌道 {n}' }, en: { a: '{n} {n|orbital|orbitals}' } });", [], []),
    ("registerStrings({ ja: { a: '軌道 {n}', b: '軌道' }, en: { a: 'orbital {m}' } });", [],
     ["different {placeholders}", "key only in ja"]),
    ("registerStrings({ ja: { a: ['一', '二'] }, en: { a: ['one'] } });", [], ["list of 2 in ja, 1 in en"]),
    ("registerStrings({ ja: { a: '軌道', b: ['一'], c: '分子' }, en: { a: '', b: [' '], c: `` } });", [], ["empty English text"] * 3),
    ("const ja = { a: { b: '軌道' }, c: '' }; const en = { a: { b: '  ' }, c: '' };", [], ["empty English text"]),
    ("registerStrings({ a: '軌道' });", ["no English partner"], ["registerStrings without { ja: {…}, en: {…} }"]),
    ("registerStrings({ ja: { a: '軌道、' }, en: { a: 'orbital' } });", ["、 or 。 in Japanese text"], []),
    ("const NAMES = { hf: { ja: '平均場', en: 'mean field' } };", [], []),
    ("const N = '日本語'; // i18n-ok: its own name", [], []),
])
def test_js_scanner(source, literals, dictionaries):
    lit, dic = scan.scan_js(source)
    assert ([p for _, p, _ in lit], sorted(p for _, p, _ in dic)) == (literals, dictionaries)
