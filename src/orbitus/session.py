"""The single in-memory session: current structure, results and arrays.

One student, one molecule at a time. The working geometry (centred, standard
orientation, symmetrised) is the frame of every result. Loading a structure
discards all results; an optimisation replaces the structure (new revision)
and keeps only its own results.

The result keys come from the job-kind registry (``orbitus.jobkinds``);
``Session.store[result_key]`` holds numpy arrays of a feature and is dropped
together with the result of the same key (load, new geometry, ``drop_result``).
"""

from __future__ import annotations

import collections
import json
import os
import re
import sys
import threading
import time

import numpy as np

from . import features, jobkinds
from .engine import options, symmetry, xyzio
from .i18n import Text, tr

HARTREE_TO_EV = 27.211386245988


def default_workspace_root():
    env = os.environ.get("ORBITUS_WORKSPACE")
    if env:
        return os.path.abspath(os.path.expanduser(env))
    return os.path.join(os.path.expanduser("~"), "OrbiTUS")


_WINDOWS_RESERVED = re.compile(r"^(CON|PRN|AUX|NUL|COM[0-9¹²³]|LPT[0-9¹²³])$", re.IGNORECASE)


def safe_name(name: str, windows: bool | None = None) -> str:
    """A file / folder name made of word characters, "-", "." and "+".

    On Windows (or with ``windows=True``) a device name such as CON or COM1 gets
    a leading "_": Windows cannot create a folder ``CON`` (or ``con.data``).
    """
    if windows is None:
        windows = sys.platform == "win32"
    # Not os.path.basename(): on Windows it would also cut a "drive" off a name
    # like "a:b.xyz", so the result would depend on the platform.
    name = os.path.splitext(re.split(r"[\\/]", name or "")[-1])[0]
    name = re.sub(r"[^\w\-.+]", "_", name, flags=re.UNICODE).strip("._") or "molecule"
    name = name[:80]
    if windows:
        name = name.rstrip(".") or "molecule"   # Windows drops a trailing dot
    if windows and _WINDOWS_RESERVED.match(name.split(".")[0]):
        name = "_" + name[:79]
    return name


def json_part(o):
    """``o`` without numpy arrays (dict entries / list items holding an array are
    left out). Results go to the page as JSON; the arrays of a feature belong in
    ``Session.store``. A ``Text`` becomes a string in the current language."""
    if isinstance(o, Text):
        return str(o)
    if isinstance(o, dict):
        return {k: json_part(v) for k, v in o.items() if not isinstance(v, np.ndarray)}
    if isinstance(o, list):
        return [json_part(v) for v in o if not isinstance(v, np.ndarray)]
    if isinstance(o, tuple):
        return tuple(json_part(v) for v in o if not isinstance(v, np.ndarray))
    return o


def _atoms_json(symbols, coords):
    return [{"el": s, "x": round(float(x), 6), "y": round(float(y), 6), "z": round(float(z), 6)}
            for s, (x, y, z) in zip(symbols, np.asarray(coords, float))]


def make_structure(revision, name, symbols, input_coords, coords, point_group, extra_warnings=(),
                   formula=None, spin=None, example=None, charge=None):
    """``formula``, ``spin`` and ``charge`` override the displayed formula, the
    suggested 2S and the suggested charge (bundled examples: H2SO4 instead of H2O4S,
    triplet S2, [TiF6]2−); ``example`` is the id of a bundled example (None for a file)."""
    charge = int(charge or 0)
    f = formula or xyzio.display_formula(symbols)
    bonds, angles = xyzio.bonds_and_angles(symbols, coords)
    warnings = list(extra_warnings) + xyzio.geometry_warnings(symbols, coords)
    pg = dict(point_group)
    if pg.get("symmetrized") and pg.get("max_shift", 0) > 0.01:
        # Text, not tr: the structure outlives a change of the language
        warnings.append(Text(f"対称化で原子が最大 {pg['max_shift']:.3f} Å 動きました．",
                             f"Symmetrization moved the atoms by up to {pg['max_shift']:.3f} Å."))
    return {
        "revision": revision, "name": name, "formula": f, "formula_html": xyzio.formula_html(f),
        "natoms": len(symbols), "n_electrons": xyzio.n_electrons(symbols, 0),
        "atoms": _atoms_json(symbols, coords), "input_atoms": _atoms_json(symbols, input_coords),
        "point_group": pg, "bonds": bonds, "angles": angles,
        "suggested_spin": int(spin) if spin is not None else xyzio.suggested_spin(symbols, charge),
        "suggested_charge": charge,
        "example": example,
        "warnings": warnings,
    }


class Session:
    CUBE_CACHE = 8
    MAX_SCANS = 8

    def __init__(self, workspace_root=None):
        self.lock = threading.RLock()
        self.workspace_root = os.path.abspath(workspace_root or default_workspace_root())
        self._revision = 0
        features.load_all()
        self.clear()

    def clear(self):
        with self.lock:
            self.structure = None
            self.symbols = None
            self.coords = None
            self.sym = None
            self.overrides = {}     # formula / spin / charge of a bundled example
            self.load_options = {"symmetrize": True, "tolerance": options.DEFAULT_TOLERANCE}
            self.results = self.empty_results()
            self.store = {}             # numpy arrays of features, keyed by result key
            self.arrays = None          # mo coefficients etc. of the current ScfResult
            self.cubes = collections.OrderedDict()
            self.dos_cache = {}
            self._scan_ids = 0
            self._list_ids = {}
            self.kind_data = None       # data of a non-molecular structure kind (crystal: cells)

    @staticmethod
    def empty_results():
        """``{result_key: None or []}`` for every registered result key, in registration order."""
        return {key: ([] if list_max > 0 else None) for key, list_max, _ in jobkinds.result_keys()}

    def _ensure_result_keys(self):
        """Add keys registered after the last clear (empty)."""
        for key, value in self.empty_results().items():
            self.results.setdefault(key, value)

    def drop_result(self, key):
        """Empty the result ``key`` and drop ``store[key]``."""
        with self.lock:
            lists = {k for k, n, _ in jobkinds.result_keys() if n > 0}
            self.results[key] = [] if key in lists else None
            self.store.pop(key, None)

    # ---------------------------------------------------------- structure

    def next_revision(self):
        self._revision += 1
        return self._revision

    def load(self, symbols, coords, name, symmetrize=True, tolerance=options.DEFAULT_TOLERANCE,
             formula=None, spin=None, example=None, charge=None):
        tolerance = float(tolerance)
        if not 0.0 < tolerance <= 1.0:
            raise ValueError(tr("許容誤差は 0 より大きく 1 Å 以下にしてください．",
                                "The tolerance must be greater than 0 and at most 1 Å."))
        working, pg, sym = symmetry.analyze(symbols, coords, tolerance, bool(symmetrize))
        with self.lock:
            self.clear()
            self.load_options = {"symmetrize": bool(symmetrize), "tolerance": tolerance}
            rev = self.next_revision()
            self.symbols = list(symbols)
            self.coords = np.asarray(working, float)
            self.input_coords = np.asarray(coords, float)
            self.sym = sym
            self.overrides = {"formula": formula, "spin": spin, "example": example, "charge": charge}
            self.structure = make_structure(rev, safe_name(name), self.symbols, coords, working, pg,
                                            **self.overrides)
            return self.structure

    def load_kind(self, structure, symbols, coords, kind_data):
        """Load a structure of another kind (``structure["kind"]``, e.g. "crystal") made
        by a structure loader (``registry.register_structure_loader``): all results are
        cleared as for a molecule; ``kind_data`` keeps what the kind needs (no ``sym``)."""
        with self.lock:
            self.clear()
            self.load_options = {"symmetrize": False, "tolerance": options.DEFAULT_TOLERANCE}
            rev = self.next_revision()
            self.symbols = list(symbols)
            self.coords = np.asarray(coords, float)
            self.input_coords = self.coords.copy()
            self.sym = None
            self.kind_data = kind_data
            self.structure = dict(structure, revision=rev)
            return self.structure

    def replace_geometry(self, coords, pg, sym, input_coords=None):
        """After an optimisation: new working geometry, new revision."""
        with self.lock:
            rev = self.next_revision()
            self.coords = np.asarray(coords, float)
            self.sym = sym
            inp = self.input_coords if input_coords is None else input_coords
            self.structure = make_structure(rev, self.structure["name"], self.symbols, inp, coords, pg,
                                            **self.overrides)
            # results registered with cleared_by_new_geometry=False (the scans:
            # they belong to the molecule, not to one geometry) are kept
            keep = {key for key, _, cleared in jobkinds.result_keys() if not cleared}
            new = self.empty_results()
            for key in keep:
                if key in self.results:
                    new[key] = self.results[key]
            self.results = new
            self.store = {k: v for k, v in self.store.items() if k in keep}
            self.arrays = None
            self.cubes.clear()
            self.dos_cache = {}
            return self.structure

    @property
    def revision(self):
        return self.structure["revision"] if self.structure else None

    @property
    def structure_kind(self):
        """``structure["kind"]``; absent (every structure of 0.2.3) = "molecule"."""
        return (self.structure or {}).get("kind") or "molecule"

    # --------------------------------------------------------- workspace

    def workspace_dir(self, create=True):
        name = self.structure["name"] if self.structure else None
        path = os.path.join(self.workspace_root, name) if name else self.workspace_root
        if create:
            os.makedirs(path, exist_ok=True)
        return path

    # ----------------------------------------------------------- results

    def set_scf(self, scf, arrays, settings):
        with self.lock:
            scf["revision"] = self.revision
            self.results["scf"] = scf
            self.arrays = dict(arrays, revision=self.revision, settings=dict(settings),
                               symbols=list(self.symbols), coords=self.coords.copy(),
                               scf_id=time.time_ns())
            self.cubes.clear()
            self.dos_cache = {}

    def apply(self, kind, out, job_revision):
        """Store the output of a finished job. Returns the API result object."""
        with self.lock:
            if job_revision != self.revision:
                raise RuntimeError("structure changed while the job was running")
            jk = jobkinds.get(kind)
            if jk is None:
                raise ValueError(kind)
            self._ensure_result_keys()
            if jk.apply is not None:
                return jk.apply(self, out, job_revision)
            return self.apply_default(jk, out)

    def apply_default(self, jk, out):
        """``results[result_key] = out[result_key]`` (with ``revision``); a list
        result gets the entry appended (with ``id`` = result key + number) and is
        cut to ``list_max`` entries."""
        key = jk.result_key
        if key is None:
            raise ValueError(jk.kind)
        res = out[key]
        if isinstance(res, dict):
            res["revision"] = self.revision
        if jk.list_max > 0:
            n = self._list_ids.get(key, 0) + 1
            self._list_ids[key] = n
            if isinstance(res, dict):
                res["id"] = f"{key}{n}"
            lst = self.results[key]
            lst.append(res)
            del lst[:-jk.list_max]
        else:
            self.results[key] = res
        return res

    def state(self, job=None):
        with self.lock:
            self._ensure_result_keys()
            return {"structure": self.structure, "load_options": dict(self.load_options),
                    "results": dict(self.results), "job": job}

    # --------------------------------------------------------------- cubes

    def cube(self, channel, index, points):
        from .engine import calc, orbitals
        with self.lock:
            a = self.arrays
            if a is None or self.results["scf"] is None or a["revision"] != self.revision:
                return None
            if channel not in a["channels"]:
                raise KeyError(channel)
            C = a["mo_coeff"][channel]
            if not 1 <= index <= C.shape[1]:
                raise IndexError(index)
            key = (a["scf_id"], channel, index, points)
            if key in self.cubes:
                self.cubes.move_to_end(key)
                return self.cubes[key]
            symbols, coords, settings = a["symbols"], a["coords"], a["settings"]
            coeff = C[:, index - 1].copy()
            orb = self.results["scf"]["orbitals"][channel][index - 1]
        mol = calc.build_mol(symbols, coords, settings)
        lab = orb["label"] or f"MO {index}"
        comment = (f"{self.structure['formula']} {self.results['scf']['method_label']}/{settings['basis']} "
                   f"{channel} orbital {index} ({lab}) E = {orb['energy_ev']:.4f} eV")
        text, info = orbitals.cube_text(mol, coeff, points, comment)
        with self.lock:
            self.cubes[key] = (text, info)
            while len(self.cubes) > self.CUBE_CACHE:
                self.cubes.popitem(last=False)
        return text, info

    # ----------------------------------------------------------------- DOS

    def dos(self, projection="lowdin"):
        """The DOS object of the current ScfResult, or None."""
        from .engine import dos as dos_mod
        with self.lock:
            a = self.arrays
            scf = self.results["scf"]
            if a is None or scf is None or a["revision"] != self.revision or "ovlp" not in a:
                return None
            key = (a["scf_id"], str(projection).lower())
            if key not in self.dos_cache:
                self.dos_cache[key] = dos_mod.dos_data(a, scf, projection)
            return self.dos_cache[key]

    # --------------------------------------------------------------- scans

    def clear_scans(self, scan_id=None):
        with self.lock:
            if scan_id is None:
                self.drop_result("scans")
            else:
                self.results["scans"] = [sc for sc in self.results["scans"] if sc["id"] != scan_id]
            return list(self.results["scans"])

    def scan_csv(self):
        with self.lock:
            scans = list(self.results["scans"])
        lines = ["series,label,r_A,E_Ha,E_eV,converged"]
        for sc in scans:
            label = '"' + sc["label"].replace('"', '""') + '"'
            for p in sc["points"]:
                lines.append(f"{sc['id']},{label},{p['r']:.6f},{p['e_tot_ha']:.10f},{p['e_tot_ev']:.6f},"
                             f"{'true' if p['converged'] else 'false'}")
        return "\n".join(lines) + "\n"

    # -------------------------------------------------------------- export

    def results_json(self):
        with self.lock:
            self._ensure_result_keys()
            res = dict(self.results)
            for key in res:
                view = jobkinds.json_view(key)
                if view is not None:
                    res[key] = view(res[key])
            return json.dumps({"app": "OrbiTUS", "structure": json_part(self.structure), "results": json_part(res)},
                              ensure_ascii=False, indent=1)
