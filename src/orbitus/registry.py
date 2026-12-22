"""Registries of ``POST /api/export`` kinds and of extra API routes.

Both are filled at import of feature modules (``orbitus.features``) and used
only in the server process.

- ``register_export(what, fn)``: ``fn(app, body) -> path`` (str, answered as
  ``{"path": path}``) or a dict (answered as it is). ``App.export`` checks that a
  structure is loaded and creates the results folder first, as for every export.
- ``register_structure_loader(fn)``: ``fn(app, body)`` claims a ``POST /api/structure``
  request of another structure kind (crystal files and samples) or returns None.
- ``register_route(method, path, fn)``: exact path such as ``"/api/thermo"``.
  GET: ``fn(app, query)`` with ``query: dict[str, str]`` (first value of each
  parameter); POST: ``fn(app, body)`` with the JSON object of the request.
  ``fn`` returns ``(status, obj)`` (JSON) or ``(status, (bytes, content_type))``.
  Built-in routes win; token and Host are checked before any route is reached.
  Raise ``orbitus.errors.ApiError`` for the usual ``{error: {code, message, detail}}`` answer.
"""

from __future__ import annotations

from typing import Callable

EXPORTS: dict = {}
ROUTES: dict = {}
SETTINGS_CHECKS: dict = {}
ESTIMATORS: dict = {}


def register_export(what: str, fn: Callable) -> None:
    EXPORTS[str(what)] = fn


def unregister_export(what: str) -> None:
    EXPORTS.pop(what, None)


def get_export(what):
    return EXPORTS.get(what) if isinstance(what, str) else None


def register_route(method: str, path: str, fn: Callable) -> None:
    method = method.upper()
    if method not in ("GET", "POST"):
        raise ValueError("method must be GET or POST")
    if not path.startswith("/api/"):
        raise ValueError("a feature route must start with /api/")
    ROUTES[(method, path)] = fn


def unregister_route(method: str, path: str) -> None:
    ROUTES.pop((method.upper(), path), None)


def get_route(method: str, path: str):
    return ROUTES.get((method, path))


# ---------------------------------------------------- per structure kind
# structure kind = structure["kind"] ("molecule" when absent; "crystal" later)

def register_settings_check(structure_kind: str, fn: Callable) -> None:
    """``fn(app, structure, settings) -> None``; raise ApiError to refuse. Run by
    ``App.settings_for`` (every job and the estimate) after normalize_settings.
    No check registered for a kind = no extra check."""
    SETTINGS_CHECKS[structure_kind] = fn


def unregister_settings_check(structure_kind: str) -> None:
    SETTINGS_CHECKS.pop(structure_kind, None)


def get_settings_check(structure_kind: str):
    return SETTINGS_CHECKS.get(structure_kind)


def register_estimator(structure_kind: str, fn: Callable) -> None:
    """``fn(app, body) -> dict``: the whole answer of ``POST /api/estimate`` for
    structures of this kind (molecule: features/core.py)."""
    ESTIMATORS[structure_kind] = fn


def unregister_estimator(structure_kind: str) -> None:
    ESTIMATORS.pop(structure_kind, None)


def get_estimator(structure_kind: str):
    return ESTIMATORS.get(structure_kind)


# ------------------------------------------------------ structure loaders
# POST /api/structure: a loader claims a request of its structure kind (a crystal
# file, a crystal sample, ...). Molecules (XYZ / SDF / MOL and the molecular
# examples) are read by the built-in path when no loader claims the request.

STRUCTURE_LOADERS: list = []


def register_structure_loader(fn: Callable) -> None:
    """``fn(app, body) -> structure | None``: return the new Structure (after loading it
    into ``app.session``, e.g. with ``Session.load_kind``) or None to leave the request
    to the next loader / the molecular path. Raise ApiError to refuse."""
    if fn not in STRUCTURE_LOADERS:
        STRUCTURE_LOADERS.append(fn)


def unregister_structure_loader(fn: Callable) -> None:
    if fn in STRUCTURE_LOADERS:
        STRUCTURE_LOADERS.remove(fn)


def structure_loaders() -> list:
    return list(STRUCTURE_LOADERS)
