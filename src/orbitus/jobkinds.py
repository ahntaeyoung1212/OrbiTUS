"""Registry of job kinds (``POST /api/jobs {kind}``).

A job kind says how a request is checked and turned into a payload
(``validate``, server process), which function runs it (``runner``, a
``"package.module:function"`` string imported inside the worker process) and how
its output is stored in the session (``apply``, server process). Feature
modules register their kinds at import; ``orbitus.features.load_all()`` imports
them (server process at start, every worker at its start).

This module must stay cheap to import (no numpy, no PySCF): workers and the
server both import it.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Callable

from .i18n import Text

# structure kinds and their names (for the "wrong_structure_kind" refusal)
STRUCTURE_KIND_NAMES = {"molecule": Text("分子", "molecule"), "crystal": Text("結晶", "crystal")}


@dataclass(frozen=True)
class JobKind:
    kind: str                        # "scf", "optimize", ...
    runner: str                      # "package.module:function"; resolved inside the worker;
                                     # fn(payload: dict, emit) -> dict (the worker's ``out``)
    validate: Callable | None = None  # fn(app, structure, settings, options) -> dict of payload extras;
                                     # raises orbitus.errors.ApiError for refusals
    apply: Callable | None = None    # fn(session, out, revision) -> result sent to the page;
                                     # default: session.results[result_key] = out[result_key]
    result_key: str | None = None    # key in Session.results and state.results on the page
    list_max: int = 0                # > 0: the result is a list of at most N entries (like the scans)
    cleared_by_new_geometry: bool = True   # dropped by Session.replace_geometry (scans are kept)
    structure_kinds: tuple = ("molecule",)  # structure["kind"] values the kind accepts
    estimate_key: str | None = None  # key in the cost summary of /api/estimate, if any
    json_view: Callable | None = None  # fn(result) -> result for results_json (e.g. drop large HTML)


_KINDS: dict = {}


def register(jk: JobKind) -> JobKind:
    """Add a job kind. Registering the same kind name again replaces the entry
    (a module imported twice registers equal objects)."""
    if not isinstance(jk, JobKind):
        raise TypeError("register() needs a JobKind")
    if not isinstance(jk.runner, str) or ":" not in jk.runner:
        raise ValueError(f"runner of {jk.kind!r} must be 'package.module:function'")
    _KINDS[jk.kind] = jk
    return jk


def unregister(kind: str) -> None:
    """Remove a job kind (used by tests)."""
    _KINDS.pop(kind, None)


def get(kind):
    """The JobKind of ``kind`` or None (also for a non-string)."""
    if not isinstance(kind, str):
        return None
    return _KINDS.get(kind)


def all_kinds() -> list:
    """Registered kinds in registration order."""
    return list(_KINDS.values())


def result_keys() -> list:
    """``[(result_key, list_max, cleared_by_new_geometry)]`` in registration order, one entry per key.

    A key shared by several kinds takes ``list_max`` from the first kind and is
    kept on a new geometry only if no kind with that key asks to clear it.
    """
    out = {}
    for jk in _KINDS.values():
        k = jk.result_key
        if k is None:
            continue
        if k not in out:
            out[k] = [k, jk.list_max, jk.cleared_by_new_geometry]
        else:
            out[k][2] = out[k][2] or jk.cleared_by_new_geometry
    return [tuple(v) for v in out.values()]


def json_view(result_key):
    """The ``json_view`` of the first kind with this result key, or None."""
    for jk in _KINDS.values():
        if jk.result_key == result_key and jk.json_view is not None:
            return jk.json_view
    return None


def resolve_runner(spec: str) -> Callable:
    """Import ``"package.module:function"`` and return the function."""
    mod, _, name = spec.partition(":")
    fn = importlib.import_module(mod)
    for part in name.split("."):
        fn = getattr(fn, part)
    return fn
