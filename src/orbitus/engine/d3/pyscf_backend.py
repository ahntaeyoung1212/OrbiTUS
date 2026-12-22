"""The dispersion backend PySCF 2.15 looks for, provided by OrbiTUS's own D3(BJ) code.

PySCF evaluates dispersion corrections through ``pyscf.dispersion.dftd3.DFTD3Dispersion``
(package pyscf-dispersion, not shipped with OrbiTUS):

- ``pyscf/scf/dispersion.py`` (energy; module attribute ``dftd3`` bound at import),
- ``pyscf/grad/dispersion.py`` (gradient; ``from pyscf.dispersion import dftd3, dftd4`` at call),
- ``pyscf/hessian/dispersion.py`` (Hessian = central differences of the backend gradient, 1e-5 Bohr).

Each builds ``DFTD3Dispersion(mol, xc=method, version=disp_version, atm=with_3body)`` and reads
``get_dispersion(grad=...)["energy" | "gradient"]``. :func:`install` registers this module under
``pyscf.dispersion.dftd3`` (and a ``pyscf.dispersion`` package object), so ``mf.disp = "d3bj"``
makes SCF energies, analytic gradients (optimisation, TS/IRC searches) and Hessians carry the
correction through PySCF's own code paths. Only two-body D3(BJ) is provided.
"""

from __future__ import annotations

import sys
import types

import numpy as np

from ...i18n import tr
from . import d3bj

ORBITUS_BACKEND = True


def nuclear_charges(mol):
    """True atomic numbers (not ``mol.atom_charges()``, which is reduced by ECP cores)."""
    from pyscf.data import elements
    return np.array([elements.charge(mol.atom_pure_symbol(i)) for i in range(mol.natm)], int)


class DFTD3Dispersion:
    """Same constructor and ``get_dispersion`` as pyscf-dispersion's class (D3(BJ), two-body only)."""

    def __init__(self, mol, xc="hf", version="d3bj", atm=False):
        version = str(version).lower()
        if version != "d3bj":
            raise d3bj.D3Error("d3_version", tr(f"分散力補正 {version} はこのアプリでは使えません（D3(BJ) だけです）．",
                                               f"The dispersion correction {version} is not available in this app (only D3(BJ) is)."))
        if atm:
            raise d3bj.D3Error("d3_version", tr("3 体項つきの分散力補正はこのアプリでは使えません．",
                                               "A dispersion correction with the three-body term is not available in this app."))
        self.mol = mol
        self.xc = xc
        self.version = version
        self.params = d3bj.params_for(xc)

    def get_dispersion(self, grad=False):
        Z = nuclear_charges(self.mol)
        X = self.mol.atom_coords()          # Bohr
        keep = Z > 0                        # ghost / dummy atoms carry no dispersion
        if grad:
            e, g_part = d3bj.dispersion(Z[keep], X[keep], self.params, grad=True)
            g = np.zeros((len(Z), 3))
            g[keep] = g_part
            return {"energy": float(e), "gradient": g}
        return {"energy": float(d3bj.dispersion(Z[keep], X[keep], self.params))}


class _NoD4:
    def __init__(self, *a, **k):
        raise d3bj.D3Error("d4_unavailable", tr("D4 分散力補正はこのアプリでは使えません．",
                                               "The D4 dispersion correction is not available in this app."))


def install():
    """Register this module as ``pyscf.dispersion.dftd3`` (idempotent). A real pyscf-dispersion
    installation is shadowed for dftd3 so that every result comes from the same code; its dftd4
    (if any) is kept."""
    import pyscf
    from pyscf.scf import dispersion as scf_disp
    me = sys.modules[__name__]
    pkg = sys.modules.get("pyscf.dispersion")
    if pkg is not None and getattr(pkg, "dftd3", None) is me and scf_disp.dftd3 is me:
        return
    d4 = None
    if pkg is not None and not getattr(pkg, "_orbitus", False):
        d4 = getattr(pkg, "dftd4", None)
    if d4 is None:
        d4 = types.ModuleType("pyscf.dispersion.dftd4")
        d4.DFTD4Dispersion = _NoD4
    new = types.ModuleType("pyscf.dispersion")
    new.__path__ = []
    new._orbitus = True
    new.dftd3 = me
    new.dftd4 = d4
    sys.modules["pyscf.dispersion"] = new
    sys.modules["pyscf.dispersion.dftd3"] = me
    sys.modules["pyscf.dispersion.dftd4"] = d4
    pyscf.dispersion = new
    scf_disp.dispersion = new
    scf_disp.dftd3 = me
    scf_disp.dftd4 = d4
    # make sure the gradient / Hessian injections (GradientsBase / HessianBase.get_dispersion) exist
    import pyscf.grad  # noqa: F401
    import pyscf.hessian  # noqa: F401


def installed() -> bool:
    from pyscf.scf import dispersion as scf_disp
    return getattr(scf_disp, "dftd3", None) is sys.modules[__name__]
