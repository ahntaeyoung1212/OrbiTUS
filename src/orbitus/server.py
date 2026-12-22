"""HTTP server: the web UI (static files) and the JSON API of docs/API.md.

Standard library only (``http.server.ThreadingHTTPServer``), bound to
127.0.0.1. Every ``/api/`` request needs the header ``X-ORBITUS-Token``; the
``Host`` header must be ``127.0.0.1:<port>`` or ``localhost:<port>``.
"""

from __future__ import annotations

import json
import mimetypes
import os
import platform
import secrets
import socketserver
import subprocess
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

import numpy as np

from . import __version__, features, jobkinds, registry
from . import i18n
from . import settings as settings_mod
from .engine import options, xyzio
from .errors import ApiError
from .i18n import Text, tr
from .jobs import Busy, JobManager, PreviousJobEnding, traceback_text
from .session import Session, json_part, safe_name

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
MAX_BODY = 20 * 1024 * 1024

MIME = {
    ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml",
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
    ".ico": "image/x-icon", ".woff": "font/woff", ".woff2": "font/woff2", ".ttf": "font/ttf",
    ".txt": "text/plain; charset=utf-8", ".map": "application/json; charset=utf-8",
    ".wasm": "application/wasm",
}

PLACEHOLDER = ("<!DOCTYPE html><html lang=\"__ORBITUS_LANG__\"><head><meta charset=\"utf-8\">"
               "<meta name=\"orbitus-token\" content=\"__ORBITUS_TOKEN__\"><title>OrbiTUS</title></head>"
               "<body><p>OrbiTUS: {text}</p></body></html>")
PLACEHOLDER_TEXT = Text("画面（web/index.html）はまだありません．API は動いています．",
                        "The page (web/index.html) does not exist yet. The API is running.")


def _json_default(o):
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, Text):
        return str(o)
    raise TypeError(type(o))


def _clean(o):
    """NaN / inf are not JSON: make them null."""
    if isinstance(o, float):
        return o if np.isfinite(o) else None
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    return o


def _versions():
    out = {"python": platform.python_version()}
    for mod in ("pyscf", "crystod", "geometric", "numpy", "scipy", "webview"):
        try:
            from importlib.metadata import version
            dist = {"crystod": "CrystOD", "webview": "pywebview"}.get(mod, mod)
            out[mod] = version(dist)
        except Exception:
            out[mod] = None
    return out


PREWARM_WAIT_S = 300      # a load waits at most this long for the imports of the start


class App:
    """State shared by the request handlers."""

    def __init__(self, workspace_root=None, port=0, selftest=None, settings_file=None, language=None):
        self.token = secrets.token_urlsafe(24)
        features.load_all()
        self.settings_file = os.path.abspath(settings_file) if settings_file else settings_mod.settings_path()
        # language: --lang > $ORBITUS_LANG > settings file > edition (first: the texts below use it)
        code, self.language_source = i18n.resolve_language(language, settings_mod.load(self.settings_file))
        i18n.set_language(code)
        # results folder: --workspace / $ORBITUS_WORKSPACE > settings file > ~/OrbiTUS
        self._workspace_option = workspace_root
        ws = settings_mod.resolve_workspace(workspace_root, self.settings_file)
        self.workspace_source = ws["source"]
        self.workspace_locked = ws["locked"]
        self.workspace_warning = ws["warning"]
        self.session = Session(ws["root"])
        self.selftest = selftest
        self.window = None            # the pywebview window (set by __main__), for the folder dialog
        self.prewarm = None           # thread that imports the heavy modules (serve_in_thread), None without one
        self._settings_lock = threading.Lock()
        self._pick_lock = threading.Lock()
        if self.workspace_warning:
            self.log(self.workspace_warning)
            try:
                print(f"OrbiTUS: {self.workspace_warning}", file=sys.stderr, flush=True)
            except Exception:
                pass
        self.jobs = JobManager(self._on_result, self._on_event if selftest else None)
        self.port = port
        self._meta = {}               # the fixed part of meta() per language
        self._versions = None

    # ------------------------------------------------------------ helpers

    def _on_event(self, job, ev):
        if self.selftest and ev.get("type") in ("stage", "error"):
            self.selftest.log(f"[{job.id} {job.kind}] {ev['type']}: {ev.get('text', '')}")
        if self.selftest and isinstance(ev.get("worker"), dict):
            # the worker's own figures (first event of every worker), printed by the Windows CI
            w = ev["worker"]
            self.selftest.log(f"[{job.id} {job.kind}] worker plan: attempt={job.attempt} "
                              + " ".join(f"{k}={w.get(k)}" for k in ("commit_available_mb", "available_mb",
                                                                      "omp_threads", "thread_source",
                                                                      "max_memory_mb", "safe_mode", "cpus")))

    def log(self, text):
        if self.selftest:
            self.selftest.log(text)

    def _on_result(self, job, out):
        return json_part(self.session.apply(job.kind, out, job.revision))

    def job_summary(self):
        j = self.jobs.current or self.jobs.last
        return j.summary() if j else None

    def meta(self):
        if self._versions is None:
            self._versions = _versions()
        lang = i18n.get_language()
        if lang not in self._meta:
            self._meta[lang] = {"app": {"name": "OrbiTUS", "version": __version__},
                                **options.meta_lists(),
                                "defaults": {"settings": None, "symmetrize": True,
                                             "tolerance": options.DEFAULT_TOLERANCE},
                                "examples": options.example_list(),
                                "example_groups": options.example_groups()}
        m = dict(self._meta[lang])
        # settings may be registered after the first call: not cached
        m["defaults"] = dict(m["defaults"], settings=options.default_settings())
        m["setting_keys"] = options.setting_keys()
        m["setting_keys_by_kind"] = {k: options.setting_keys(k) for k in options.structure_kinds()}
        m["defaults_by_kind"] = {k: options.default_settings(k) for k in options.structure_kinds()}
        m["estimate_keys"] = {jk.kind: jk.estimate_key for jk in jobkinds.all_kinds()
                              if jk.estimate_key and not jk.kind.startswith("_")}
        m["versions"] = self._versions
        m["workspace"] = self.session.workspace_root
        m["platform"] = sys.platform
        m["language"] = lang
        m["edition_language"] = i18n.edition_language()
        return m

    def require_structure(self):
        s = self.session
        if s.structure is None:
            raise ApiError(400, "no_structure", tr("先に分子の構造を読み込んでください．",
                                                   "Load a molecule first."))
        return s

    def settings_for(self, raw):
        try:
            st = options.normalize_settings(raw, self.session.structure_kind)
        except options.SettingsError as e:
            raise ApiError(400, e.code, e.message, e.detail)
        s = self.require_structure()
        check = registry.get_settings_check(s.structure_kind)
        if check is not None:
            check(self, s.structure, st)
        return st

    # ------------------------------------------------------------ actions

    def load_structure(self, body):
        if self.prewarm is not None:        # before any lock: the other requests are answered meanwhile
            self.prewarm.join(PREWARM_WAIT_S)
        if self.jobs.busy():
            raise ApiError(409, "busy", tr("計算中は新しい構造を読み込めません．計算が終わるのを待つか，計算を中止してください．",
                                           "A new structure cannot be loaded while a calculation is running. Wait until it finishes, or cancel it."))
        symmetrize = bool(body.get("symmetrize", True))
        try:
            tolerance = float(body.get("tolerance", options.DEFAULT_TOLERANCE))
        except (TypeError, ValueError, OverflowError):
            raise ApiError(400, "bad_tolerance", tr("許容誤差は数値で指定してください．",
                                                    "The tolerance must be a number."))
        if not 0.0 < tolerance <= 1.0:
            raise ApiError(400, "bad_tolerance", tr("許容誤差は 0 より大きく 1 Å 以下にしてください．",
                                                    "The tolerance must be greater than 0 and at most 1 Å."))
        # other structure kinds (crystals) first; molecules below when no loader claims the request
        for loader in registry.structure_loaders():
            loaded = loader(self, body)
            if loaded is not None:
                return loaded
        overrides = {}
        if body.get("example"):
            path = options.example_path(str(body["example"]))
            if path is None or not os.path.exists(path):
                raise ApiError(404, "no_example", tr(f"例題「{body['example']}」はありません．",
                                                     f"There is no sample '{body['example']}'."))
            with open(path, encoding="utf-8") as f:
                text = f.read()
            name = str(body["example"])
            filename = os.path.basename(path)
            example_id = name
        else:
            text = body.get("text")
            filename = str(body.get("filename") or "molecule.xyz")
            name = os.path.splitext(os.path.basename(filename))[0] or "molecule"
            if not isinstance(text, str):
                raise ApiError(400, "bad_file", tr("ファイルの内容（text）がありません．",
                                                   "The content of the file (text) is missing."))
        try:
            symbols, coords, _ = xyzio.parse_structure(text, filename)
        except xyzio.StructureError as e:
            raise ApiError(400, "bad_file", str(e))
        if len(symbols) > 500:
            raise ApiError(400, "too_large", tr(f"原子が {len(symbols)} 個あります．このアプリで扱えるのは 500 個までです．",
                                                f"The structure has {len(symbols)} atoms. This app handles at most 500."))
        if body.get("example"):
            overrides = {"formula": options.example_formula(example_id, symbols),
                         "spin": options.example_spin(example_id, symbols), "example": example_id,
                         "charge": options.example_charge(example_id)}
        return self.session.load(symbols, coords, safe_name(name), symmetrize, tolerance, **overrides)

    def estimate(self, body):
        """Answer of POST /api/estimate, from the estimator registered for the structure kind."""
        s = self.require_structure()
        fn = registry.get_estimator(s.structure_kind)
        if fn is None:
            return {"nao": None, "n_electrons": None, "ok": False, "code": "no_estimate",
                    "message": tr("この構造では計算時間を見積もれません．",
                                  "The calculation time cannot be estimated for this structure."), "cost": None, "hint": ""}
        return fn(self, body)

    def start_job(self, body):
        kind = body.get("kind")
        jk = jobkinds.get(kind)
        if jk is None or kind.startswith("_"):    # "_sleep", "_crash": tests of the job manager only
            raise ApiError(400, "bad_kind", tr(f"計算の種類「{kind}」はありません．",
                                               f"There is no calculation of the kind '{kind}'."))
        if self.jobs.busy():
            raise ApiError(409, "busy", tr("ほかの計算が実行中です．終わるのを待つか，中止してから実行してください．",
                                           "Another calculation is running. Wait until it finishes, or cancel it, and then try again."))
        s = self.session
        if s.structure is not None and s.structure_kind not in jk.structure_kinds:
            names = tr("，".join(str(jobkinds.STRUCTURE_KIND_NAMES.get(k, k)) for k in jk.structure_kinds),
                       " and ".join(f"{k}s" for k in jk.structure_kinds))      # molecules, crystals
            raise ApiError(400, "wrong_structure_kind", tr(f"この計算は{names}でだけ使えます．",
                                                           f"This calculation is available only for {names}."))
        st = self.settings_for(body.get("settings"))
        opts = body.get("options") or {}
        if not isinstance(opts, dict):
            raise ApiError(400, "bad_options", tr("計算のオプション（options）は JSON のオブジェクトで指定してください．",
                                                  "The options of the calculation (options) must be a JSON object."))
        # refusals and options of the kind (may read self.session, e.g. stored arrays)
        extras = jk.validate(self, s.structure, st, opts) if jk.validate is not None else None
        with s.lock:
            payload = {"symbols": list(s.symbols), "coords": s.coords.copy(), "settings": st, "sym": s.sym,
                       "tolerance": s.load_options["tolerance"], "symmetrize": s.load_options["symmetrize"]}
            revision = s.revision
        payload.update(extras or {})
        try:
            job = self.jobs.start(kind, payload, revision)
        except PreviousJobEnding:
            raise ApiError(409, "previous_job_ending",
                           tr("前の計算プロセスがまだ終了していません．少し待ってから実行してください．",
                              "The process of the previous calculation has not ended yet. Wait a moment and try again."))
        except Busy:
            raise ApiError(409, "busy", tr("ほかの計算が実行中です．終わるのを待つか，中止してから実行してください．",
                                           "Another calculation is running. Wait until it finishes, or cancel it, and then try again."))
        return job

    def export(self, body):
        """Write a file into the results folder; returns its path (or the dict of a feature export)."""
        self.require_structure()
        what = body.get("what")
        self.session.workspace_dir()
        fn = registry.get_export(what)
        if fn is None:
            raise ApiError(400, "bad_export", tr(f"書き出しの種類「{what}」はありません．",
                                                 f"There is no export of the kind '{what}'."))
        return fn(self, body)

    @staticmethod
    def _scan_options(opts):
        from .features.core import scan_options
        return scan_options(opts)

    def require_molecule(self):
        """The molecular routes (orbital cubes, DOS) refuse other structure kinds."""
        s = self.require_structure()
        if s.structure_kind != "molecule":
            raise ApiError(400, "wrong_structure_kind", tr("この機能は分子でだけ使えます．",
                                                           "This function is available only for molecules."))
        return s

    def dos(self, projection):
        from .engine import dos as dos_mod
        s = self.require_molecule()
        try:
            out = s.dos(projection)
        except dos_mod.DosError as e:
            raise ApiError(400, e.code, e.message)
        if out is None:
            raise ApiError(404, "no_result", tr(
                "この構造の SCF の結果がありません．先に ① エネルギー準位を計算してください．",
                "There is no SCF result for this structure. Run ① Calculate energy levels first."))
        return out

    def clear_scans(self, body):
        s = self.require_structure()
        sid = body.get("id")
        if sid is not None and not any(sc["id"] == sid for sc in s.results["scans"]):
            raise ApiError(404, "no_result", tr(f"走査「{sid}」はありません．",
                                                f"There is no scan '{sid}'."))
        return {"scans": s.clear_scans(None if sid is None else str(sid))}

    @staticmethod
    def _int(v, what):
        try:
            return int(v)
        except (TypeError, ValueError, OverflowError):
            raise ApiError(400, "bad_options", tr(f"{what} は整数で指定してください．",
                                                  f"{what} must be an integer."))

    @staticmethod
    def _points(v):
        try:
            p = int(v)
        except (TypeError, ValueError, OverflowError):
            raise ApiError(400, "bad_options", tr("points は整数で指定してください．",
                                                  "points must be an integer."))
        if not 30 <= p <= 120:
            raise ApiError(400, "bad_options", tr("格子点の数（points）は 30 から 120 の間にしてください．",
                                                  "The number of grid points (points) must be between 30 and 120."))
        return p

    def _cube(self, channel, index, points):
        s = self.require_molecule()
        try:
            out = s.cube(channel, index, points)
        except KeyError:
            raise ApiError(400, "bad_options", tr(f"スピンチャネル「{channel}」はありません．",
                                                  f"There is no spin channel '{channel}'."))
        except IndexError:
            raise ApiError(400, "bad_options", tr(f"軌道番号 {index} は範囲外です．",
                                                  f"The orbital number {index} is out of range."))
        if out is None:
            raise ApiError(404, "no_result", tr(
                "この構造の SCF の結果がありません．先に ① エネルギー準位を計算してください．",
                "There is no SCF result for this structure. Run ① Calculate energy levels first."))
        return out

    # ----------------------------------------------------------- settings

    def settings_info(self):
        root = self.session.workspace_root
        default = settings_mod.default_workspace()
        return {"workspace": root, "default": default, "is_default": settings_mod.same_path(root, default),
                "locked": self.workspace_locked, "source": self.workspace_source,
                "settings_file": self.settings_file, "can_pick": self.window is not None,
                "warning": self.workspace_warning,
                "language": i18n.get_language(), "language_source": self.language_source,
                "edition_language": i18n.edition_language(), "languages": list(i18n.LANGUAGES)}

    def set_language(self, body):
        """Change the interface language (``{"language": "ja" | "en"}``) and save it. Allowed while a
        calculation runs (its workers keep the language the job was started with, also in a safe-mode retry)."""
        code = body.get("language")
        if code not in i18n.LANGUAGES:
            raise ApiError(400, "bad_language", tr("言語は ja か en で指定してください．", "The language must be ja or en."))
        with self._settings_lock:
            data = settings_mod.load(self.settings_file)
            data[i18n.SETTINGS_KEY] = code
            try:
                settings_mod.save(data, self.settings_file)
            except OSError as exc:
                raise ApiError(500, "settings_not_saved",
                               tr(f"設定を保存できませんでした（{exc.strerror or exc}）．言語は変わっていません．",
                                  f"The settings could not be saved ({exc.strerror or exc}). The language has not changed."),
                               f"{self.settings_file}: {type(exc).__name__}: {exc}")
            i18n.set_language(code)
            self.language_source = "settings"
            if self.workspace_warning:       # the same warning in the new language
                self.workspace_warning = (settings_mod.resolve_workspace(self._workspace_option, self.settings_file)["warning"]
                                          or self.workspace_warning)
        self.log(f"language changed to {code}")
        return self.settings_info()

    def set_workspace(self, body):
        """Change the results folder (``{"path": ...}`` or ``{"reset": true}``) and save it."""
        if self.workspace_locked:
            raise ApiError(409, "locked",
                           tr("保存先は起動オプション（--workspace または環境変数 ORBITUS_WORKSPACE）で決められているため，"
                              "この画面では変更できません．",
                              "The results folder is fixed by a start option (--workspace or the environment variable "
                              "ORBITUS_WORKSPACE), so it cannot be changed here."))
        reset = body.get("reset") is True
        if not reset and not isinstance(body.get("path"), str):
            raise ApiError(400, "bad_path", tr("保存先のフォルダ（path）を文字列で指定してください．",
                                               "The results folder (path) must be a string."))
        with self._settings_lock:
            if self.jobs.busy():
                raise ApiError(409, "busy", tr("計算中は保存先を変更できません．計算が終わるのを待つか，計算を中止してから変更してください．",
            "The results folder cannot be changed while a calculation is running. Wait until it finishes, or cancel it first."))
            try:
                new = settings_mod.validate_folder(settings_mod.default_workspace() if reset else body["path"])
            except settings_mod.WorkspaceError as e:
                raise ApiError(400, e.code, e.message, e.detail)
            data = settings_mod.load(self.settings_file)
            if reset:
                data.pop("workspace", None)
            else:
                data["workspace"] = new
            try:
                settings_mod.save(data, self.settings_file)
            except OSError as exc:
                raise ApiError(500, "settings_not_saved",
                               tr(f"設定を保存できませんでした（{exc.strerror or exc}）．保存先は変わっていません．",
                                  f"The settings could not be saved ({exc.strerror or exc}). The results folder has not changed."),
                               f"{self.settings_file}: {type(exc).__name__}: {exc}")
            with self.session.lock:
                self.session.workspace_root = new
            self.workspace_source = "default" if reset else "settings"
            self.workspace_warning = None
        self.log(f"results folder changed to {new}")
        return self.settings_info()

    def pick_folder(self):
        """Open the native folder dialog of the window; blocks until it is closed."""
        window = self.window
        if window is None:
            raise ApiError(409, "no_dialog", tr("この画面ではフォルダを選ぶ画面を開けません．フォルダの場所を入力してください．",
                                                "The folder dialog is not available here. Type the location of the folder."))
        if not self._pick_lock.acquire(blocking=False):
            raise ApiError(409, "dialog_open", tr("フォルダを選ぶ画面がすでに開いています．",
                                                  "The folder dialog is already open."))
        try:
            start = self.session.workspace_root
            if not os.path.isdir(start):
                start = os.path.expanduser("~")
            try:
                try:
                    import webview
                    folder = int(webview.FileDialog.FOLDER)
                except Exception:      # pragma: no cover - pywebview < 5 has no FileDialog
                    folder = 20
                chosen = window.create_file_dialog(folder, directory=start)
            except Exception as exc:  # noqa: BLE001
                self.log(f"folder dialog failed: {type(exc).__name__}: {exc}")
                raise ApiError(500, "dialog_failed",
                               tr("フォルダを選ぶ画面を開けませんでした．フォルダの場所を入力してください．",
                                  "The folder dialog could not be opened. Type the location of the folder."),
                               f"{type(exc).__name__}: {exc}")
        finally:
            self._pick_lock.release()
        if isinstance(chosen, str):
            path = chosen
        elif chosen:
            path = chosen[0]
        else:
            path = None
        return {"path": str(path) if path else None}

    def open_workspace(self):
        s = self.session
        path = s.workspace_dir() if s.structure else s.workspace_root
        os.makedirs(path, exist_ok=True)
        if os.environ.get("ORBITUS_NO_OPEN"):
            return path
        try:
            if sys.platform == "darwin":
                subprocess.Popen(["open", path])
            elif sys.platform.startswith("win"):
                os.startfile(path)  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception as exc:
            raise ApiError(500, "open_failed", tr("フォルダを開けませんでした．",
                                                  "The folder could not be opened."), str(exc))
        return path


def _decode_png(data):
    """PNG bytes from a data URL or bare base64; ApiError if it is not a PNG."""
    import base64
    import binascii
    if not isinstance(data, str) or not data:
        raise ApiError(400, "bad_options", tr("画像のデータ（data）がありません．",
                                              "The image data (data) is missing."))
    if data.startswith("data:"):
        head, _, data = data.partition(",")
        if not head.startswith("data:image/png;base64"):
            raise ApiError(400, "bad_options", tr("画像は PNG（data:image/png;base64,…）で送ってください．",
                                                  "The image must be sent as PNG (data:image/png;base64,…)."))
    try:
        raw = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError):
        raise ApiError(400, "bad_options", tr("画像のデータを読めません（base64 ではありません）．",
                                              "The image data cannot be read (it is not base64)."))
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ApiError(400, "bad_options", tr("画像のデータが PNG ではありません．",
                                              "The image data is not a PNG."))
    return raw


class Handler(BaseHTTPRequestHandler):
    server_version = "OrbiTUS"
    protocol_version = "HTTP/1.1"

    @property
    def app(self) -> App:
        return self.server.app  # type: ignore[attr-defined]

    def address_string(self):  # never a reverse lookup
        return str(self.client_address[0])

    def log_message(self, fmt, *args):  # quiet unless ORBITUS_HTTP_LOG is set
        if os.environ.get("ORBITUS_HTTP_LOG"):
            sys.stderr.write("%s - %s\n" % (self.client_address[0], fmt % args))

    # ------------------------------------------------------------ output

    def _send(self, status, body: bytes, ctype, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj, status=200):
        body = json.dumps(_clean(obj), ensure_ascii=False, default=_json_default, allow_nan=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _error(self, status, code, message, detail=""):
        self._json({"error": {"code": code, "message": message, "detail": detail}}, status)

    # ------------------------------------------------------------ checks

    def _host_ok(self):
        host = (self.headers.get("Host") or "").strip().lower()
        port = self.server.server_address[1]
        return host in (f"127.0.0.1:{port}", f"localhost:{port}")

    def _token_ok(self):
        return secrets.compare_digest(self.headers.get("X-ORBITUS-Token", ""), self.app.token)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ApiError(413, "too_large", tr("送られたデータが大きすぎます（20 MB まで）．",
                                                "The data sent is too large (at most 20 MB)."))
        raw = self.rfile.read(n) if n else b""
        if not raw:
            return {}
        try:
            obj = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ApiError(400, "bad_json", tr("リクエストを読めません（JSON ではありません）．",
                                               "The request cannot be read (it is not JSON)."))
        if not isinstance(obj, dict):
            raise ApiError(400, "bad_json", tr("リクエストは JSON のオブジェクトでなければなりません．",
                                               "The request must be a JSON object."))
        return obj

    # ------------------------------------------------------------ routing

    def do_GET(self):
        self._dispatch("GET")

    def do_HEAD(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def _dispatch(self, method):
        try:
            if not self._host_ok():
                self._error(403, "bad_host", tr("このアドレスからは接続できません．",
                                                "Connections from this address are not accepted."))
                return
            url = urlsplit(self.path)
            path = unquote(url.path)
            if path.startswith("/api/"):
                if not self._token_ok():
                    self._error(403, "bad_token", tr("アクセスが許可されていません（トークンがありません）．",
                                                     "Access denied (the token is missing)."))
                    return
                self._api(method, path, parse_qs(url.query))
            elif method == "GET":
                self._static(path)
            else:
                self._error(405, "method", tr("この操作はできません．",
                                              "This operation is not possible."))
        except ApiError as e:
            self._error(e.status, e.code, e.message, e.detail)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:  # noqa: BLE001
            try:
                self.app.log(f"500 {self.command} {self.path}\n{traceback_text(exc)}")
            except Exception:
                pass
            try:
                self._error(500, "internal", tr("内部エラーが起きました．アプリを再起動してください．",
                                                "An internal error occurred. Restart the app."),
                            f"{type(exc).__name__}: {exc}\n{traceback_text(exc, 8)}")
            except Exception:
                pass

    def _api(self, method, path, query):
        app = self.app
        parts = [p for p in path.split("/") if p][1:]  # drop "api"
        if method == "GET" and parts == ["meta"]:
            return self._json(app.meta())
        if method == "GET" and parts == ["state"]:
            return self._json(json_part(app.session.state(app.job_summary())))
        if method == "POST" and parts == ["structure"]:
            return self._json(app.load_structure(self._body()))
        if method == "POST" and parts == ["estimate"]:
            return self._json(app.estimate(self._body()))
        if method == "POST" and parts == ["jobs"]:
            job = app.start_job(self._body())
            return self._json({"job_id": job.id}, 202)
        if len(parts) == 2 and parts[0] == "jobs" and method == "GET":
            job = app.jobs.get(parts[1])
            if job is None:
                raise ApiError(404, "no_job", tr("その計算はありません．", "There is no such calculation."))
            since = (query.get("since") or ["0"])[0]
            try:
                since = int(since)
            except ValueError:
                since = 0
            return self._json(job.snapshot(since))
        if len(parts) == 3 and parts[0] == "jobs" and parts[2] == "cancel" and method == "POST":
            self._body()
            job = app.jobs.cancel(parts[1])
            if job is None:
                raise ApiError(404, "no_job", tr("その計算はありません．", "There is no such calculation."))
            return self._json({"status": job.status})
        if method == "GET" and parts == ["orbital"]:
            channel = (query.get("channel") or ["restricted"])[0]
            index = App._int((query.get("index") or [""])[0], "index")
            points = App._points((query.get("points") or ["60"])[0])
            text, info = app._cube(channel, index, points)
            return self._send(200, text.encode("utf-8"), "text/plain; charset=utf-8",
                              {"X-Cube-Shape": ",".join(str(n) for n in info["shape"])})
        if method == "GET" and parts == ["dos"]:
            projection = (query.get("projection") or ["lowdin"])[0]
            return self._json(app.dos(projection))
        if method == "POST" and parts == ["scans", "clear"]:
            return self._json(app.clear_scans(self._body()))
        if method == "POST" and parts == ["export"]:
            out = app.export(self._body())
            return self._json(out if isinstance(out, dict) else {"path": out})
        if method == "GET" and parts == ["settings"]:
            return self._json(app.settings_info())
        if method == "POST" and parts == ["settings", "language"]:
            return self._json(app.set_language(self._body()))
        if method == "POST" and parts == ["settings", "workspace"]:
            return self._json(app.set_workspace(self._body()))
        if method == "POST" and parts == ["settings", "workspace", "pick"]:
            self._body()
            return self._json(app.pick_folder())
        if method == "POST" and parts == ["workspace", "open"]:
            self._body()
            return self._json({"path": app.open_workspace()})
        if method == "POST" and parts == ["selftest", "report"]:
            if app.selftest is None:
                raise ApiError(404, "not_found", tr("その API はありません．", "There is no such API."))
            from .selftest import ReportError
            body = self._body()
            try:
                written = app.selftest.write_report(body, app.meta())
            except ReportError as e:
                app.log(f"bad self-test report: {e}")
                raise ApiError(400, "bad_report", tr("自己テストの報告を受け取れません．",
                                                     "The self-test report cannot be accepted."), str(e))
            return self._json({"written": written})
        if method == "GET" and len(parts) == 2 and parts[0] == "examples":
            p = options.example_path(parts[1])
            if p is None or not os.path.exists(p):
                raise ApiError(404, "no_example", tr(f"例題「{parts[1]}」はありません．",
                                                     f"There is no sample '{parts[1]}'."))
            with open(p, "rb") as f:
                return self._send(200, f.read(), "text/plain; charset=utf-8")
        fn = registry.get_route(method, path)
        if fn is not None:
            arg = {k: v[0] for k, v in query.items()} if method == "GET" else self._body()
            status, obj = fn(app, arg)
            if isinstance(obj, tuple):
                data, ctype = obj
                return self._send(status, data, ctype)
            return self._json(obj, status)
        raise ApiError(404, "not_found", tr("その API はありません．", "There is no such API."))

    def _static(self, path):
        if path in ("", "/"):
            path = "/index.html"
        # No web file has ":" or "\" in its name. On Windows they would mean a
        # drive ("/C:/..."), an alternate data stream ("x.js:s") or a second
        # separator; a NUL byte makes realpath raise.
        if ":" in path or "\\" in path or "\x00" in path:
            return self._error(404, "not_found", tr("ファイルがありません．", "File not found."))
        root = os.path.realpath(WEB_DIR)
        try:
            full = os.path.realpath(os.path.join(root, path.lstrip("/").replace("/", os.sep)))
            inside = os.path.commonpath([root, full]) == root
        except ValueError:     # Windows: other drive, or a device name such as CON ("\\.\CON")
            inside = False
        if not inside:
            return self._error(404, "not_found", tr("ファイルがありません．", "File not found."))
        if path == "/index.html":
            if os.path.isfile(full):
                with open(full, encoding="utf-8") as f:
                    html = f.read()
            else:
                html = PLACEHOLDER.replace("{text}", str(PLACEHOLDER_TEXT))
            html = html.replace("__ORBITUS_TOKEN__", self.app.token).replace("__ORBITUS_LANG__", i18n.get_language())
            return self._send(200, html.encode("utf-8"), MIME[".html"])
        if not os.path.isfile(full):
            return self._error(404, "not_found", tr("ファイルがありません．", "File not found."))
        ext = os.path.splitext(full)[1].lower()
        ctype = MIME.get(ext) or mimetypes.guess_type(full)[0] or "application/octet-stream"
        with open(full, "rb") as f:
            data = f.read()
        return self._send(200, data, ctype)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # restart on the same port at once (TIME_WAIT); on Windows SO_REUSEADDR
    # would let two servers share a port, so it stays off there
    allow_reuse_address = sys.platform != "win32"

    def server_bind(self):
        # HTTPServer.server_bind calls socket.getfqdn(host), a reverse DNS
        # lookup that can hang ~35 s in mDNS when the app is started from
        # Finder. The name is known: bind without resolving anything.
        socketserver.TCPServer.server_bind(self)
        self.server_name = "127.0.0.1"
        self.server_port = self.server_address[1]


def make_server(port=0, workspace=None, selftest=None, settings_file=None, language=None):
    """Bind 127.0.0.1:port (0 = free port). Returns the server; ``server.app`` holds the state.

    ``workspace`` is an override for this run (like ``--workspace``); without it the
    folder comes from ``$ORBITUS_WORKSPACE``, the settings file or the default.
    ``language`` likewise (``--lang``; without it ``i18n.resolve_language`` decides).
    """
    httpd = Server(("127.0.0.1", int(port)), Handler)
    httpd.app = App(workspace, httpd.server_address[1], selftest, settings_file, language)  # type: ignore[attr-defined]
    return httpd


def serve_in_thread(port=0, workspace=None, selftest=None, settings_file=None, language=None, prewarm=None):
    """``prewarm``: a function that imports the heavy modules. It runs in a thread of its own from before the
    first request is answered, and loading a structure waits for its end: two threads that import pymatgen
    at the same time can get half-made modules (KeyError, point group "?")."""
    httpd = make_server(port, workspace, selftest, settings_file, language)
    if prewarm is not None:
        httpd.app.prewarm = threading.Thread(target=prewarm, daemon=True, name="prewarm")
        httpd.app.prewarm.start()
    t = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True,
                         name="orbitus-http")
    t.start()
    return httpd, t


def url_of(httpd):
    return f"http://127.0.0.1:{httpd.server_address[1]}/"


def shutdown(httpd):
    if getattr(httpd, "_orbitus_closed", False):
        return
    httpd._orbitus_closed = True
    try:
        httpd.app.jobs.cancel_all()
    except Exception:
        pass
    httpd.shutdown()
    httpd.server_close()


def wait_forever():
    while True:
        time.sleep(3600)
