"""Crystal orbitals (Bloch functions) on a grid (OrbiTUS 0.3, stage SF).

ψ_nk is evaluated only in the home cell (``cell.pbc_eval_gto("PBCGTOval", r0,
kpt=k)``) and continued to the other cells of the displayed region with the Bloch
phase, ψ(r0 + T) = e^{ik·T} ψ(r0): evaluating directly in neighbouring cells breaks
the Bloch condition by a few per cent (scout, section 7). The grid is orthogonal
(the viewer's isosurface needs orthogonal cube axes) and covers the bounding box of
the displayed region (1×1×1 or 2×2×2 cells, one cell along vacuum directions);
points outside the region are 0.

After fixing the global phase so that the largest value is real, the real part is
written when the function is real within 2 % (Γ, zone-boundary points such as X),
otherwise |ψ|² (genuinely complex Bloch functions, e.g. on the lines between the
special points).
"""

from __future__ import annotations

import numpy as np

from . import crystal_calc as cc

BOHR = 0.52917721092
REAL_TOL = 0.02
BLOCK = 20000


def region_cells(periodic, cells):
    n = int(cells)
    return [n if p else 1 for p in periodic]


def orbital_grid(rc, kfrac, coeff, cells=1, points=48, cell=None):
    """(values (nx, ny, nz), origin (Bohr), h (Bohr), info)."""
    cell = cell or cc.build_cell(rc)
    L = np.asarray(rc["lattice"], float) / BOHR          # rows, Bohr
    ncell = np.array(region_cells(rc["periodic"], cells))
    corners = np.array([[i, j, k] for i in (0, 1) for j in (0, 1) for k in (0, 1)], float) * ncell
    pts = corners @ L
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    h = float((hi - lo).max() / max(8, int(points) - 1))
    shape = [int(np.ceil((hi[i] - lo[i]) / h)) + 1 for i in range(3)]
    axes = [lo[i] + h * np.arange(shape[i]) for i in range(3)]
    g = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1).reshape(-1, 3)
    Linv = np.linalg.inv(L)
    f = g @ Linv                                           # fractional coordinates
    eps = 1e-9
    inside = np.all((f > -eps) & (f < ncell[None, :] + eps), axis=1)
    T = np.floor(f + 1e-12)
    T = np.clip(T, 0, ncell[None, :] - 1)
    r0 = (f - T) @ L                                       # the point moved into the home cell
    k = np.asarray(kfrac, float)
    kabs = cell.get_abs_kpts(k[None, :])[0]
    psi = np.zeros(len(g), complex)
    idx = np.flatnonzero(inside)
    c = np.asarray(coeff)
    for i0 in range(0, len(idx), BLOCK):
        sel = idx[i0:i0 + BLOCK]
        ao = np.asarray(cell.pbc_eval_gto("PBCGTOval", r0[sel], kpt=kabs))
        psi[sel] = (ao @ c) * np.exp(2j * np.pi * (T[sel] @ k))
    imax = int(np.argmax(np.abs(psi)))
    if np.abs(psi[imax]) > 0:
        psi *= np.exp(-1j * np.angle(psi[imax]))
    re_max = float(np.abs(psi.real).max()) or 1e-30
    im_max = float(np.abs(psi.imag).max())
    ratio = im_max / re_max
    real = ratio < REAL_TOL
    vals = psi.real if real else np.abs(psi) ** 2
    info = {"shape": shape, "origin": lo.tolist(), "spacing": h, "cells": ncell.tolist(),
            "shown": "real" if real else "density", "imag_over_real": ratio,
            "norm_home_cell": float(np.sum(np.abs(psi[inside]) ** 2) * h ** 3 / max(1, int(np.prod(ncell))))}
    return vals.reshape(shape), lo, h, info


def bloch_check(rc, kfrac, coeff, cell=None, n=6):
    """max |ψ(r + a_i) − e^{2πi k_i} ψ(r)| / max |ψ| over random home-cell points, for
    the construction used here (evaluate in the home cell, then the phase) and for a
    direct evaluation in the neighbouring cell."""
    cell = cell or cc.build_cell(rc)
    rng = np.random.default_rng(1)
    L = np.asarray(rc["lattice"], float) / BOHR
    f = rng.random((200, 3))
    r = f @ L
    k = np.asarray(kfrac, float)
    kabs = cell.get_abs_kpts(k[None, :])[0]
    c = np.asarray(coeff)
    psi0 = np.asarray(cell.pbc_eval_gto("PBCGTOval", r, kpt=kabs)) @ c
    out = {}
    for i in range(3):
        if not rc["periodic"][i]:
            continue
        direct = np.asarray(cell.pbc_eval_gto("PBCGTOval", r + L[i], kpt=kabs)) @ c
        ph = np.exp(2j * np.pi * k[i])
        out["abc"[i]] = float(np.abs(direct - ph * psi0).max() / np.abs(psi0).max())
    return out


def region_atoms(rc, cells):
    """Symbols and Cartesian positions (Å) of the atoms inside the displayed region."""
    L = np.asarray(rc["lattice"], float)
    f = np.asarray(rc["frac"], float) % 1.0
    ncell = region_cells(rc["periodic"], cells)
    syms, pos = [], []
    for i in range(ncell[0]):
        for j in range(ncell[1]):
            for k in range(ncell[2]):
                for s, x in zip(rc["symbols"], f):
                    syms.append(s)
                    pos.append((x + [i, j, k]) @ L)
    return syms, np.array(pos)


def cube_text(rc, kfrac, coeff, cells=1, points=48, comment="", cell=None):
    from .xyzio import Z_OF, ascii_text
    vals, origin, h, info = orbital_grid(rc, kfrac, coeff, cells, points, cell)
    nx, ny, nz = vals.shape
    syms, pos = region_atoms(rc, cells)
    lines = [ascii_text(comment.replace("\n", " "))[:200] or "OrbiTUS crystal orbital",
             f"Generated by OrbiTUS (PySCF PBC); {'Re psi' if info['shown'] == 'real' else '|psi|^2'}; units Bohr"]
    lines.append(f"{len(syms):5d} {origin[0]:12.6f} {origin[1]:12.6f} {origin[2]:12.6f}")
    lines.append(f"{nx:5d} {h:12.6f} {0.0:12.6f} {0.0:12.6f}")
    lines.append(f"{ny:5d} {0.0:12.6f} {h:12.6f} {0.0:12.6f}")
    lines.append(f"{nz:5d} {0.0:12.6f} {0.0:12.6f} {h:12.6f}")
    for s, p in zip(syms, pos / BOHR):
        z = Z_OF.get(s, 0)
        lines.append(f"{z:5d} {float(z):12.6f} {p[0]:12.6f} {p[1]:12.6f} {p[2]:12.6f}")
    head = "\n".join(lines) + "\n"
    v = vals.reshape(nx * ny, nz)
    full, rest = divmod(nz, 6)
    parts = [" ".join(["%13.5E"] * 6)] * full + ([" ".join(["%13.5E"] * rest)] if rest else [])
    row_fmt = "\n".join(parts) + "\n"
    body = "".join(row_fmt % tuple(row) for row in v)
    return head + body, info
