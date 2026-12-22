"""The interface language (orbitus/i18n.py, docs/API.md section 10.14): resolution, HTTP, workers, page."""

import json
import os
import pickle
import re
import shutil
import subprocess
import sys

import pytest

import _i18n_scan as scan
from conftest import Client
from orbitus import i18n
from orbitus import server as srv
from orbitus import settings as st_mod
from orbitus.i18n import Text, localize, plural, tr

NODE = shutil.which("node")
JSDIR = os.path.join(scan.SRC, "web", "js")


def test_tr_text_localize_plural():
    table = {"a": Text("分子", "molecule"), "b": [Text("結晶", "crystal"), 1], "c": (Text("原子", "atom"),)}
    assert tr("はい", "yes") == "はい" and f"{table['a']:>4}" == "  分子"
    i18n.set_language("en")
    assert tr("はい", "yes") == "yes" and str(table["a"]) == "molecule" == table["a"]
    assert localize(table) == {"a": "molecule", "b": ["crystal", 1], "c": ("atom",)}
    assert isinstance(table["a"], Text) and "mol" in table["a"]
    assert str(pickle.loads(pickle.dumps(table["a"]))) == "molecule"
    assert [plural(n, "atom", "atoms") for n in (0, 1, 2)] == ["atoms", "atom", "atoms"]
    with pytest.raises(ValueError):
        i18n.set_language("fr")
    with pytest.raises(TypeError):
        hash(table["a"])


def test_resolution_order(tmp_path):
    ed = tmp_path / "edition.txt"
    ed.write_text("en\n", encoding="utf-8")
    none = str(tmp_path / "absent.txt")
    r = i18n.resolve_language
    assert r("ja", {"language": "en"}, {"ORBITUS_LANG": "en"}, str(ed)) == ("ja", "option")
    assert r(None, {"language": "ja"}, {"ORBITUS_LANG": "en_US.UTF-8"}, none) == ("en", "environment")
    assert r(None, {"language": "ja"}, {}, str(ed)) == ("ja", "settings")
    assert r(None, {}, {}, str(ed)) == ("en", "edition")
    assert r(None, {"language": "fr"}, {"ORBITUS_LANG": "xx"}, none) == ("ja", "edition")
    ed.write_text("???", encoding="utf-8")
    assert i18n.edition_language(str(ed)) == "ja"
    # a build writes the file into its own copy of the package, never into the source tree
    assert not os.path.exists(i18n.EDITION_FILE)


@pytest.fixture
def start(tmp_path, settings_file):
    servers = []

    def run(**kw):
        httpd, _ = srv.serve_in_thread(0, **kw)
        servers.append(httpd)
        c = Client(srv.url_of(httpd).rstrip("/"), httpd.app.token)
        c.httpd = httpd
        return c
    yield run
    for h in servers:
        srv.shutdown(h)


def _page(c):
    _, html = c.get("/", token=False, text=True)
    assert "__ORBITUS" not in html
    return html


def test_start_language(start, settings_file, monkeypatch):
    st_mod.save({"language": "en"}, str(settings_file))
    c = start()
    r = c.get("/api/settings")[1]
    assert (r["language"], r["language_source"]) == ("en", "settings")
    assert '<html lang="en">' in _page(c) and '<meta name="orbitus-lang" content="en">' in _page(c)
    r = start(language="ja").get("/api/settings")[1]
    assert (r["language"], r["language_source"]) == ("ja", "option")
    monkeypatch.setenv("ORBITUS_LANG", "en")
    st_mod.save({}, str(settings_file))
    r = start().get("/api/settings")[1]
    assert (r["language"], r["language_source"]) == ("en", "environment")


def test_switch_changes_api_and_worker(start, settings_file, tmp_path):
    st_mod.save({"workspace": str(tmp_path / "ws")}, str(settings_file))
    c = start()
    assert c.get("/api/meta")[1]["language"] == "ja" and '<html lang="ja">' in _page(c)
    ja = c.post("/api/jobs", {"kind": "scf"})[1]["error"]
    c.post("/api/structure", {"example": "H2"})
    first = c.run_job("scf")
    stage = [e["text"] for e in first["all_events"] if e["type"] == "stage"][0]
    assert stage == "計算の準備中…" and ja["message"] == "先に分子の構造を読み込んでください．"

    s, r = c.post("/api/settings/language", {"language": "en"})
    assert s == 200 and r["language"] == "en" and r["language_source"] == "settings"
    # saved next to the results folder, which stays
    saved = json.loads(settings_file.read_text(encoding="utf-8"))
    assert saved["language"] == "en" and saved["workspace"] == str(tmp_path / "ws") == r["workspace"]
    assert c.get("/api/meta")[1]["language"] == "en" and '<html lang="en">' in _page(c)
    # structure and results are kept
    st = c.get("/api/state")[1]
    assert st["structure"]["name"] == "H2" and st["results"]["scf"]["e_tot_ha"] == first["result"]["e_tot_ha"]
    err = c.get("/api/jobs/none")[1]["error"]
    assert err == {**err, "code": "no_job", "message": "There is no such calculation."}
    second = c.run_job("scf")
    assert [e["text"] for e in second["all_events"] if e["type"] == "stage"][0] == "Preparing the calculation…"
    assert second["result"]["e_tot_ha"] == pytest.approx(first["result"]["e_tot_ha"], abs=1e-10)

    assert c.post("/api/settings/language", {"language": "ja"})[1]["language"] == "ja"
    assert c.get("/api/jobs/none")[1]["error"]["message"] == "その計算はありません．"


def test_language_refusals(start, settings_file, monkeypatch):
    c = start()
    for body in ({}, {"language": "fr"}, {"language": 1}):
        s, r = c.post("/api/settings/language", body)
        assert s == 400 and r["error"]["code"] == "bad_language"
    assert c.post("/api/settings/language", {"language": "en"}, token=False)[0] == 403

    def refuse(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(st_mod, "save", refuse)
    s, r = c.post("/api/settings/language", {"language": "en"})
    assert s == 500 and r["error"]["code"] == "settings_not_saved" and i18n.get_language() == "ja"


def test_text_of_the_structure_follows_the_language(start):
    """Notes of a structure are Text: they change with the page, without loading the file again."""
    c = start()
    c.httpd.app.session.load(["O", "H", "H"], [[0, 0, 0.12], [0, 0.76, -0.47], [0, -0.70, -0.47]], "water",
                             True, 0.3)
    assert any("対称化で原子が最大" in w for w in c.get("/api/state")[1]["structure"]["warnings"])
    c.post("/api/settings/language", {"language": "en"})
    assert any(w.startswith("Symmetrization moved the atoms") for w in c.get("/api/state")[1]["structure"]["warnings"])
    json.loads(c.httpd.app.session.results_json())


def test_unusable_folder_warning_follows_the_language(start, settings_file, tmp_path):
    f = tmp_path / "a-file"
    f.write_text("x")
    st_mod.save({"workspace": str(f)}, str(settings_file))
    c = start()
    assert "使えないため" in c.get("/api/settings")[1]["warning"]
    assert "cannot be used" in c.post("/api/settings/language", {"language": "en"})[1]["warning"]


def test_lang_option(tmp_path, monkeypatch):
    from orbitus.__main__ import main
    monkeypatch.setenv("ORBITUS_SETTINGS", "x")            # main() sets it: restored after the test
    seen = {}
    real = srv.serve_in_thread
    monkeypatch.setattr(srv, "serve_in_thread", lambda *a, **k: seen.update(k) or real(*a, **k))
    code = main(["--no-window", "--lang", "en", "--self-test", str(tmp_path / "s"), "--self-test-timeout", "0.5"])
    assert code == 2 and seen["language"] == "en" and i18n.get_language() == "en"
    for bad in ("fr", "FR", ""):
        with pytest.raises(SystemExit):
            main(["--lang", bad])


@pytest.mark.parametrize("value", ["EN", "En", "en"])
def test_letter_case_of_the_language(tmp_path, monkeypatch, capsys, value):
    """--lang and $ORBITUS_LANG take the same spellings; an unknown --lang is refused with the choices."""
    from orbitus.__main__ import main
    seen = {}

    def no_server(*a, **k):
        seen.update(k)
        raise OSError("not in this test")
    monkeypatch.setattr(srv, "serve_in_thread", no_server)
    assert main(["--no-window", "--lang", value]) == 2 and seen["language"] == "en"
    assert i18n.resolve_language(None, {}, {"ORBITUS_LANG": value}, "-") == ("en", "environment")
    with pytest.raises(SystemExit):
        main(["--lang", "FR"])
    err = capsys.readouterr().err
    assert "argument --lang: invalid choice: 'FR'" in err


def test_error_details_have_no_source_text(start):
    """The quoted source line of a traceback would show the Japanese half of tr(…) on the English page."""
    c = start(language="en")
    assert c.post("/api/structure", {"text": "1\nx\nHe 0 0 0\n", "filename": "he.xyz"})[0] == 200
    r = c.run_job("excited", settings={"basis": "sto-3g"})
    assert r["status"] == "error" and r["error"]["code"] == "no_excitation"
    detail = r["error"]["detail"]
    assert "Traceback" in detail and re.search(r'excited\.py", line \d+, in \w+', detail)
    assert not scan.JAPANESE.search(json.dumps(r, ensure_ascii=False))


def test_traceback_text():
    from orbitus.jobs import traceback_text
    try:
        try:
            raise KeyError("inner")  # 内側
        except KeyError as e:
            raise ValueError("outer") from e  # 外側
    except ValueError as exc:
        text, first = traceback_text(exc), traceback_text(exc, 1)
    assert "KeyError: 'inner'" in text and text.rstrip().endswith("ValueError: outer") and "direct cause" in text
    assert text.count(", in test_traceback_text") == 2 and "raise" not in text and not scan.JAPANESE.search(text)
    assert first.count("File ") == 2


def test_retry_keeps_the_language_of_the_job():
    from orbitus.jobs import JobManager

    class Manager(JobManager):
        def _retry_hook(self, job):
            i18n.set_language("ja")             # the student changes the language before the retry

    i18n.set_language("en")
    job = Manager(lambda job, out: out).start("scf", {}, 1, runner="_worker_runners:die_unless_safe")
    assert job.done.wait(60) and job.status == "done" and job.attempt == 2 and i18n.get_language() == "ja"
    stages = [e["text"] for e in job.events if e["type"] == "stage"]
    assert stages.count("Preparing the calculation…") == 2 and "計算の準備中…" not in stages


@pytest.mark.skipif(NODE is None, reason="node not available")
def test_page_strings(tmp_path):
    script = tmp_path / "check.mjs"
    script.write_text("""
import { pathToFileURL } from 'node:url';
globalThis.ORBITUS_LANG = process.argv[3];
const dir = process.argv[2];
const { S, t, L, LANG, dictionaries } = await import(pathToFileURL(`${dir}/strings.js`).href);
const R = await import(pathToFileURL(`${dir}/registry.js`).href);
console.error = () => {};
R.registerStrings({ ja: { x1: '一', jaOnly: '二' }, en: { x1: 'one' } });
R.registerStrings({ plain: '三' });
console.log(JSON.stringify({ LANG, open: S.openFile, one: t('atomsCount', { n: 1 }), many: t('atomsCount', { n: 3 }),
  missing: t('spinCounts', { a: 2 }), L: L('はい', 'yes'), x1: S.x1, jaOnly: S.jaOnly, plain: S.plain, problems: R.problems,
  same: S === dictionaries[LANG] }));
""", encoding="utf-8")

    def run(lang):
        out = subprocess.run([NODE, str(script), JSDIR, lang], capture_output=True, encoding="utf-8", timeout=60)
        assert out.returncode == 0, out.stderr
        return json.loads(out.stdout)
    problems = ['registry: registerStrings: key "jaOnly" is missing in en']
    assert run("ja") == {"LANG": "ja", "open": "ファイルを開く", "one": "原子 1 個", "many": "原子 3 個", "missing": "Nα = 2，Nβ = {b}",
                         "L": "はい", "x1": "一", "jaOnly": "二", "plain": "三", "problems": problems, "same": True}
    assert run("en") == {"LANG": "en", "open": "Open file", "one": "1 atom", "many": "3 atoms", "missing": "Nα\u00a0=\u00a02, Nβ\u00a0=\u00a0{b}",
                         "L": "yes", "x1": "one", "jaOnly": "二", "plain": "三", "problems": problems, "same": True}
    assert run("fr")["LANG"] == "ja"


def test_worker_env_does_not_decide(monkeypatch):
    """The process default is Japanese until somebody sets it (engine code used without a server)."""
    out = subprocess.run([sys.executable, "-c", "from orbitus import i18n; print(i18n.get_language())"],
                         env={**os.environ, "ORBITUS_LANG": "en"}, capture_output=True, text=True, timeout=60)
    assert out.stdout.strip() == "ja", out.stderr
