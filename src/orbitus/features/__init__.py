"""Feature modules: each registers job kinds, exports, routes and settings at import.

Add a feature = add its module name to ``FEATURES`` (one line). Plain
submodules of ``orbitus`` are bundled by PyInstaller (``collect_submodules``);
no entry points, no directory listing.
"""

from __future__ import annotations

import importlib

FEATURES = [
    "orbitus.features.core",
    "orbitus.features.vibspec",
    "orbitus.features.environment",
    "orbitus.features.dispersion",
    "orbitus.features.excited",
    "orbitus.features.reaction",
    "orbitus.features.casscf",
    "orbitus.features.orbdiagram",
    "orbitus.features.ligandfield",
    "orbitus.features.crystal",
]

_loaded = False


def load_all() -> None:
    """Import every feature module once (server process at start, every worker at its start)."""
    global _loaded
    if _loaded:
        return
    for name in FEATURES:
        importlib.import_module(name)
    _loaded = True
