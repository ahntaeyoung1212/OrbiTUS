"""English texts of the core files: exit codes, thread choice, Windows runtime check, page helpers."""

import itertools
import json
import os
import re
import shutil
import subprocess

import pytest

import _i18n_scan as scan
from orbitus import i18n, jobkinds, jobs, sysinfo, winsupport
from orbitus.engine import options, xyzio

NODE = shutil.which("node")
JSDIR = os.path.join(scan.SRC, "web", "js")
JAPANESE = re.compile("[\u3000-\u30ff\u4e00-\u9fff\uff00-\uffef]")
CODES = [None, "x", 0, 1, 3, 7, 0xC0001234, *(-n for n in range(1, 32)), *sysinfo._NTSTATUS]


def test_exit_codes_in_english(english):
    seen = {}
    for code, platform in itertools.product(CODES, ("win32", "darwin", "linux")):
        d = sysinfo.decode_exit_code(code, platform)
        text = jobs._sentence(jobs._explanation(d))
        assert not JAPANESE.search(d["en"]) and d["en"] != d["name"]
        assert text[0].isupper() and text.endswith(".") and not text.endswith("..")
        assert JAPANESE.search(d["ja"])
        seen.setdefault(d["ja"], set()).add(d["en"])
    assert all(len(v) == 1 for v in seen.values())       # one Japanese text, one English text
    assert "memory" in sysinfo.decode_exit_code(-9, "darwin")["en"]       # a possible cause, as in Japanese
    assert "from outside" in sysinfo.decode_exit_code(1, "win32")["en"]
    assert "virtual memory" in sysinfo.decode_exit_code(0xC000012D, "win32")["en"]


def test_thread_plan_in_english(english):
    info = {"thread_source": "commit", "omp_threads": 1, "commit_available_mb": 9216, "cpus": 8, "low_commit": True}
    lines = sysinfo.thread_plan_text(info, "win32")
    assert lines[0] == "This calculation runs with 1 thread (9.0 GB of virtual memory free, 8 CPUs)."
    assert "C:" in lines[1] and "page file" in lines[1]
    user = sysinfo.thread_plan_text({"thread_source": "user", "omp_threads": 4, "available_mb": 2048, "cpus": 1}, "linux")
    assert user == ["This calculation runs with 4 threads (2.0 GB of memory free, 1 CPU, set by OMP_NUM_THREADS)."]
    safe = sysinfo.thread_plan_text({"thread_source": "safe"}, "darwin")
    assert safe == ["This calculation runs in safe mode with 1 thread (? CPUs)."]
    library = sysinfo.thread_plan_text({"thread_source": "library", "cpus": 2}, "linux")
    assert not any(JAPANESE.search(x) for x in lines + library)


def test_windows_runtime_message_in_english(english):
    old = winsupport.missing_runtime(lambda hive, path, name: 1 if name == "Release" else None)
    none = winsupport.missing_runtime(lambda hive, path, name: None)
    assert ".NET Framework 4.7.2" in old[0] and "WebView2" in none[0] and '"Yes"' in none[0]
    assert not JAPANESE.search(old[0] + none[0])
    assert [str(jobkinds.STRUCTURE_KIND_NAMES[k]) for k in ("molecule", "crystal")] == ["molecule", "crystal"]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_texts_agree_with_the_code(tmp_path):
    """④ is blocked only for unrestricted calculations (features/core.js); ⑤ scans any molecule."""
    script = tmp_path / "check.mjs"
    script.write_text(f"""
globalThis.ORBITUS_LANG = process.argv[2];
const {{ S }} = await import({json.dumps('file://' + os.path.join(JSDIR, 'strings.js'))});
console.log(JSON.stringify(S));
""", encoding="utf-8")
    for lang, rohf, angle, gone in (("ja", "開殻は ROHF / ROKS", "二面角", "2 原子"), ("en", "ROHF / ROKS for open shells", "dihedral angle", "diatomic")):
        out = subprocess.run([NODE, str(script), lang], capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert out.returncode == 0, out.stderr
        s = json.loads(out.stdout)
        assert rohf in s["modRestrictedOnly"] and angle in s["scanEmpty"]
        assert not [k for k, v in s.items() if k.startswith(("scan", "actScan")) and isinstance(v, str) and gone in v]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_page_helpers_in_both_languages(tmp_path):
    script = tmp_path / "check.mjs"
    script.write_text(f"""
const base = {json.dumps('file://' + JSDIR + '/')};
globalThis.ORBITUS_LANG = process.argv[2];
const store = {{}};
globalThis.sessionStorage = {{ getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => {{ store[k] = v; }}, removeItem: (k) => {{ delete store[k]; }} }};
const f = await import(base + 'format.js');
const s = await import(base + 'strings.js');
const v = await import(base + 'handover.js');
const st = () => ({{ structure: {{ revision: 3 }}, settings: {{ basis: '6-31g', spin: 2 }}, symmetrize: false, tolerance: 0.2, tab: 'dos' }});
const fresh = () => ({{ structure: {{ revision: 3 }}, settings: {{ basis: 'sto-3g', xc: 'pbe' }}, symmetrize: true, tolerance: 0.1, tab: 'levels' }});
v.keepForReload(st());
const a = fresh(); const first = v.restoreAfterReload(a); const second = v.restoreAfterReload(fresh());
v.keepForReload(st());
const other = fresh(); other.structure.revision = 4; const changed = v.restoreAfterReload(other);
v.keepForReload(st());
const busy = fresh(); busy.job = {{ status: 'running' }}; v.restoreAfterReload(busy);
const KEY = 'orbitus.languageReload';
const odd = [];
for (const text of ['not JSON', '5', JSON.stringify({{ ...JSON.parse((v.keepForReload(st()), store[KEY])), time: Date.now() + 3600000 }}),
  JSON.stringify({{ ...JSON.parse((v.keepForReload(st()), store[KEY])), time: Date.now() - 61000 }})]) {{
  store[KEY] = text;
  odd.push(v.restoreAfterReload(fresh()), KEY in store);
}}
console.log(JSON.stringify({{ odd, mult: [f.multName(3), f.multName(11)], comma: s.COMMA, a, first, second, changed, other: other.settings, busy: busy.settings }}));
""", encoding="utf-8")

    def run(lang):
        r = subprocess.run([NODE, str(script), lang], capture_output=True, text=True, encoding="utf-8", timeout=30)
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)

    en, ja = run("en"), run("ja")
    assert en["mult"] == ["triplet", "multiplicity 11"] and en["comma"] == ", "
    assert ja["mult"] == ["三重項", "11 重項"] and ja["comma"] == "，"
    # settings kept over the reload of a language change: once, and only for the same structure
    assert en["odd"] == [False] * 8       # not used, and not left behind either
    assert en["first"] is True and en["second"] is False and en["changed"] is False
    assert en["a"]["settings"] == {"basis": "6-31g", "xc": "pbe", "spin": 2}
    assert (en["a"]["tab"], en["a"]["symmetrize"], en["a"]["tolerance"]) == ("dos", False, 0.2)
    assert en["other"] == en["busy"] == {"basis": "sto-3g", "xc": "pbe"}


def test_wrong_types_are_refused(server, english):
    """A setting or option of the wrong type is a refusal (400), not an internal error (500)."""
    assert server.post("/api/structure", {"example": "H2O"})[0] == 200
    refused = [({"settings": v}, "bad_settings") for v in ("x", ["a"], [], 1, True)]
    refused += [({"settings": {k: float("inf")}}, "bad_settings") for k in ("charge", "spin")]
    refused += [({"options": v}, "bad_options") for v in ("x", ["a"], 1)]
    for body, code in refused:
        st, r = server.post("/api/jobs", {"kind": "scf", **body})
        assert (st, r["error"]["code"]) == (400, code), body
        assert not JAPANESE.search(r["error"]["message"])
    st, r = server.post("/api/estimate", {"settings": "x"})
    assert st == 200 and r["ok"] is False and "JSON object" in r["message"]
    st, r = server.post("/api/export", {"what": "orbital_cube", "index": float("inf")})
    assert st == 400


def test_modiagram_advice_fits_the_spin(server):
    for name, auto in (("H2O", True), ("O2", False)):
        assert server.post("/api/structure", {"example": name})[0] == 200
        for lang, words in (("ja", ("「自動」", "「制限」")), ("en", ('"Automatic"', '"Restricted"'))):
            i18n.set_language(lang)
            st, r = server.post("/api/jobs", {"kind": "modiagram", "settings": {"method": "unrestricted", "spin": 0 if auto else 2}})
            assert (st, r["error"]["code"]) == (400, "needs_restricted")
            assert (words[0] in r["error"]["message"]) is auto and words[1] in r["error"]["message"]
    i18n.set_language("ja")


def test_samples_give_2s_and_not_the_spin():
    given = 0
    for ex in options.EXAMPLES:
        assert "スピン" not in ex["label"].ja
        two_s = [re.findall(r"2S = (\d)", x) for x in (ex["label"].ja, ex["label"].en)]
        assert two_s[0] == two_s[1]
        if two_s[0]:
            given += 1
            symbols = xyzio.read_file(options.example_path(ex["id"]))[0]
            assert int(two_s[0][0]) == options.example_spin(ex["id"], symbols), ex["id"]
    assert given == 17


@pytest.mark.skipif(NODE is None, reason="node not available")
@pytest.mark.parametrize("lang, word", [("ja", "スピン"), ("en", "spin")])
def test_sample_search_finds_the_spin_by_word(tmp_path, lang, word):
    """The labels say "2S = 1"; the words of the earlier labels still find the samples."""
    i18n.set_language(lang)
    examples = options.example_list()
    i18n.set_language("ja")
    script = tmp_path / "search.mjs"
    script.write_text("""
import { pathToFileURL } from 'node:url';
import { readFileSync } from 'node:fs';
const [, , file, lang, input, word] = process.argv;
globalThis.ORBITUS_LANG = lang;
const { filterExamples } = await import(pathToFileURL(file).href);
const examples = JSON.parse(readFileSync(input, 'utf8'));
const find = (q) => filterExamples(examples, q).map((e) => e.id);
console.log(JSON.stringify([find(word), find(`${word} 1`), find('2S = 1')]));
""", encoding="utf-8")
    data = tmp_path / "examples.json"        # 35 000 characters: over the limit of a Windows command line (32 767)
    data.write_text(json.dumps(examples), encoding="utf-8")
    picker = os.path.join(os.path.dirname(options.__file__), "..", "web", "js", "sample-picker.js")
    r = subprocess.run([NODE, str(script), picker, lang, str(data), word], capture_output=True, text=True,
                       encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    every, one, two_s = json.loads(r.stdout)
    assert len(every) == 17 and {"O2", "FeH2O6_2plus", "OH"} <= set(every)
    assert len(one) == 9 and one == two_s
