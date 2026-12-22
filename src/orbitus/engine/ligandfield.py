"""Ligand-field splitting of a transition-metal complex from a stored SCF (stage SL).

Pure numpy on the arrays the session keeps for ① (MO coefficients, overlap,
AO → atom and AO → l maps), no PySCF:

* d weight of every MO on the metal: Löwdin, Σ_{μ ∈ metal d} |(S^{1/2} C)_{μi}|²
  (as the DOS panel). If a fragment analysis with the metal alone as one
  fragment exists for the same orbitals, the gross weight of the metal's
  d-type fragment orbitals is used instead (``source = "fragment"``).
* The irreps the five d functions span in the point group, from the
  characters χ_d(R) = (tr(R)² + tr(R²))/2 − 1 (symmetric square of the 3×3
  operation minus the s-like part) and the character table of the app.
* For every such irrep Γ (n_Γ times), n_Γ valence levels labelled Γ; together they are the
  d levels (5 orbitals per spin channel). They must hold the formal dⁿ electrons of the
  channel; among the choices that do, the one with the largest d weight is taken. When the
  level of an irrep with the most d is not the chosen one (filled σ-bonding below an empty
  σ* that holds less d: "inverted ligand field", strong covalency), both are reported.
  When no choice holds dⁿ electrons, no Δ is given. Without a formal count, or without
  labels, the levels with the largest d weight (the latter also checked against dⁿ).
* The two sets of the textbook diagram: from the irreps (t2g / eg in O_h, e / t2 in
  T_d, b2g + eg / a1g + b1g for a tetragonal octahedron), or, without usable labels
  (point group Th, symmetry-broken SCF), from the shape of the d part of each orbital
  in the frame of the ligands (d(z²), d(x²−y²) type against d(xy), d(yz), d(xz) type).
* Δ with its sign: Δo = ε(eg) − ε(t2g), Δt = ε(t2) − ε(e) (degeneracy-weighted means),
  square planar D4h Δ = ε(b1g) − ε(b2g); other shapes the highest level − the one
  below it. A negative Δ (order against crystal-field theory) is kept and flagged.
* Unrestricted: one Δ per spin, never one headline value; neither is the Δ of
  ligand-field theory (exchange, virtual-orbital energies), which the cautions say.
* Per d level the Löwdin composition: metal d, metal s / p, ligand σ (s, p along the
  M–atom direction) and π (p across it); the cautions are generated from it.
"""

from __future__ import annotations

import numpy as np

from . import fragments, xyzio
from ..i18n import plural, tr

HARTREE_TO_EV = 27.211386245988
EV_TO_CM1 = 8065.543937
VALENCE_WINDOW_EV = 30.0     # levels below HOMO − this are core
VIRTUAL_WINDOW_EV = 10.0     # levels above LUMO + this are diffuse-basis levels (Cr(CO)6: a 5t2g
                             # at LUMO + 21 eV has more Löwdin d weight than the occupied 2t2g)
EXTRA_RADII = {"La": 2.07, "Hf": 1.75, "Ta": 1.70, "W": 1.62, "Re": 1.51, "Os": 1.44, "Ir": 1.41,
               "Pt": 1.36, "Au": 1.36, "Hg": 1.32}
BOND_FACTOR = 1.3


class LigandFieldError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def _radius(s):
    return xyzio.COVALENT_RADII.get(s) or EXTRA_RADII.get(s, 1.5)


def find_metal(symbols):
    metals = fragments.d_block_atoms(symbols)
    if not metals:
        raise LigandFieldError("no_metal", tr("この分子には d ブロックの遷移金属の原子がありません．"
                                              "d 軌道の分裂は遷移金属錯体（例: [TiF6]2−，Cr(CO)6）で使ってください．",
                                              "This molecule has no transition-metal (d-block) atom. Use the d-orbital "
                                              "splitting for transition-metal complexes (e.g. [TiF6]2−, Cr(CO)6)."))
    if len(metals) > 1:
        names = tr("，", ", ").join(f"{symbols[i]}{i + 1}" for i in metals)
        raise LigandFieldError("several_metals", tr(f"遷移金属の原子が {len(metals)} 個あります（{names}）．"
                                                    "d 軌道の分裂は金属が 1 個の錯体でだけ表示できます．",
                                                    f"There are {len(metals)} transition-metal atoms ({names}). The d-orbital "
                                                    "splitting is available only for complexes with one metal atom."))
    return metals[0]


def coordination(symbols, coords, m):
    X = np.asarray(coords, float)
    d = np.linalg.norm(X - X[m], axis=1)
    rm = _radius(symbols[m])
    donors = [j for j in range(len(symbols)) if j != m and d[j] <= BOND_FACTOR * (rm + _radius(symbols[j]))]
    planar = False
    if len(donors) >= 3:
        P = np.vstack([X[donors] - X[m], np.zeros(3)])
        P = P - P.mean(0)
        sv = np.linalg.svd(P, compute_uv=False)
        planar = bool(sv[-1] < 0.15)
    return donors, planar


def d_characters(ops):
    out = []
    for R in ops:
        R = np.asarray(R, float)
        t1 = np.trace(R)
        t2 = np.trace(R @ R)
        out.append(0.5 * (t1 * t1 + t2) - 1.0)
    return np.array(out)


def d_irreps(sym):
    """{irrep (lower case, as the orbital labels): multiplicity} spanned by the d functions,
    or None when the point group has no table in the app."""
    from . import symmetry
    kind = (sym or {}).get("kind")
    if kind == "c1":
        return {"a": 5}
    if kind == "atom":
        return {"d": 1}
    if kind == "linear":
        return {"σg": 1, "πg": 1, "δg": 1} if sym.get("centro") else {"σ": 1, "π": 1, "δ": 1}
    info = symmetry.table_info(sym)
    if info is None:
        return None
    chi = d_characters(sym["ops"])
    h = len(sym["ops"])
    out = {}
    for name, dim, row, norm in zip(info["irreps"], info["dims"], info["characters"], info["norms"]):
        n = float(chi @ row) / (h * norm)
        k = int(round(n))
        if abs(n - k) > 1e-6:
            return None
        if k:
            out[name] = k
    if sum(out[k] * info["dims"][info["irreps"].index(k)] for k in out) != 5:
        return None
    return out


OCT_GROUPS = ("Oh", "O", "Th")
SHELL_BOND_TOL = 0.05        # M–L distances within 5 % (and angles within ~15°): an octahedral shell


def octahedral_shell(coords, m, donors):
    """True when the six donor atoms sit at the corners of a regular octahedron around the metal
    (angles within about 15°, M–L distances within 5 %), whatever the point group of the whole
    molecule: [Co(NH3)6]3+ with staggered NH3 is S6, the shell is still octahedral."""
    if len(donors) != 6 or ligand_frame(coords, m, donors, "oct") is None:
        return False
    X = np.asarray(coords, float)
    r = np.linalg.norm(X[donors] - X[m], axis=1)
    return bool(r.max() / r.min() - 1 <= SHELL_BOND_TOL)


def _sub(pg):
    """'S6' -> 'S₆', 'D3d' -> 'D₃d' (plain text)."""
    return pg[0] + pg[1:].translate(str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")) if pg else pg


def geometry_class(pg, cn, planar, oct_shell=False):
    if pg in OCT_GROUPS and cn == 6:
        return tr("正八面体", "regular octahedron")
    if oct_shell and cn == 6:
        # the first shell is octahedral, the rest of the molecule lowers the point group
        return tr("八面体配位（配位原子は正八面体の位置）",
                  "octahedral coordination (donor atoms at the corners of a regular octahedron)")
    if pg in ("Td", "T") and cn == 4:
        return tr("正四面体", "regular tetrahedron")
    if pg == "D4h" and cn == 4:
        return tr("平面四角形", "square planar")
    if pg == "D4h" and cn == 6:
        return tr("正方形の方向にひずんだ八面体", "tetragonally distorted octahedron")
    if cn == 4 and planar:
        return tr("平面四配位", "planar, four-coordinate")
    if pg == "D3h" and cn == 5:
        return tr("三方両錐", "trigonal bipyramid")
    if pg == "C4v" and cn == 5:
        return tr("四角錐", "square pyramid")
    if pg in ("D5h", "D5d") and cn == 10:
        return tr("サンドイッチ（メタロセン）", "sandwich (metallocene)")
    if pg == "D3d" and cn == 6:
        return tr("三方向にひずんだ八面体", "trigonally distorted octahedron")
    return tr(f"配位数 {cn}", f"coordination number {cn}")


def _sqrt_overlap(S):
    w, v = np.linalg.eigh(S)
    return (v * np.sqrt(np.clip(w, 0.0, None))) @ v.T


def _fragment_d(frag, frag_store, metal, mo_energy):
    """Gross weight of the metal fragment's d-type orbitals in every MO, or None."""
    if not frag or frag_store is None:
        return None, None
    for k, f in enumerate(frag["fragments"]):
        if f["atoms"] == [metal]:
            break
    else:
        return None, None
    e_ref = np.asarray(frag_store.get("mo_energy"), float)
    if e_ref.shape != np.asarray(mo_energy).shape or not np.allclose(e_ref, mo_energy, atol=1e-7):
        return None, None
    W = np.asarray(frag_store["W"])
    off = int(sum(frag_store["nfo"][:k]))
    # the valence d shell only: the five lowest d-type fragment orbitals (3d of a 3d metal);
    # diffuse d functions of the basis (4d, ...) are not "metal d" in the ligand-field sense
    dl = [j for j, o in enumerate(f["orbitals"]) if o.get("atomic", "").endswith("d")]
    if len(dl) < 5:
        return None, None
    rows = [off + j for j in sorted(dl, key=lambda j: f["orbitals"][j]["energy_ev"])[:5]]
    return W[rows].sum(0), f


def _by_weight(levels, dw, expect, homo_ev, lumo_ev=None):
    """Indices into ``levels`` of the levels with the largest d weight (per expected irrep);
    (indices, method). Candidates: HOMO − 30 eV ≤ ε ≤ LUMO + 10 eV."""
    lo = (homo_ev - VALENCE_WINDOW_EV) if homo_ev is not None else -np.inf
    hi = (lumo_ev + VIRTUAL_WINDOW_EV) if lumo_ev is not None else np.inf
    cand = [k for k, lv in enumerate(levels) if lo <= lv["energy_ev"] <= hi]

    def wt(k):
        return float(np.mean([dw[i - 1] for i in levels[k]["orbitals"]]))

    if expect:
        chosen = []
        ok = True
        for irr, n in expect.items():
            c = sorted((k for k in cand if levels[k]["irrep"] == irr), key=wt, reverse=True)
            if len(c) < n:
                ok = False
                break
            chosen += c[:n]
        if ok and sum(len(levels[k]["orbitals"]) for k in chosen) == 5:
            return sorted(chosen, key=lambda k: levels[k]["energy_ev"]), "irreps"
    # fallback: levels by d weight until five orbitals
    chosen, total = [], 0
    for k in sorted(cand, key=wt, reverse=True):
        deg = len(levels[k]["orbitals"])
        if total + deg <= 5:
            chosen.append(k)
            total += deg
        if total == 5:
            break
    return sorted(chosen, key=lambda k: levels[k]["energy_ev"]), "weights"


MIN_D = 0.20        # a level with less d than this is never taken as a d level (σ* of [AuCl4]⁻: 0.39)
POOL_PER_IRREP = 4  # candidates per irrep (by d weight) in the electron-count search
POOL_WEIGHTS = 10   # candidates without irrep labels


def _targets(formal, spin, channels):
    """Formal d electrons per spin channel: dⁿ (restricted); for UHF / UKS n_α = (n + 2S)/2 and
    n_β = (n − 2S)/2 (the unpaired electrons taken to be on the metal). Missing when unknown."""
    n = (formal or {}).get("d_count")
    if n is None:
        return {}
    if channels == ["restricted"]:
        return {"restricted": n}
    if (n + spin) % 2 or not (0 <= (n - spin) // 2 <= (n + spin) // 2 <= 5):
        return {}
    return {"alpha": (n + spin) // 2, "beta": (n - spin) // 2}


def _select(levels, dw, expect, homo_ev, lumo_ev=None, electrons=None, target=None):
    """The d levels; (indices, method, info).

    Without a formal d count (``target`` None) these are the levels with the largest d weight.
    With one, the set must hold exactly ``target`` electrons (the formal dⁿ of the spin
    channel): among all choices (one or more levels per expected irrep, five orbitals) that
    hold ``target`` electrons the one with the largest total d weight is taken. Under strong
    covalency (Au(III), Cu(III): "inverted ligand field") this is the empty σ* level, not
    the filled σ-bonding level of the same irrep that carries more d. ``info``:
    ``target``, ``matched`` (False: no choice holds ``target`` electrons; the weight choice
    is returned) and ``by_weight`` (the weight choice)."""
    import itertools
    idx_w, method_w = _by_weight(levels, dw, expect, homo_ev, lumo_ev)
    info = {"target": target, "matched": None, "by_weight": idx_w}
    if target is None or electrons is None:
        return idx_w, method_w, info
    lo = (homo_ev - VALENCE_WINDOW_EV) if homo_ev is not None else -np.inf
    hi = (lumo_ev + VIRTUAL_WINDOW_EV) if lumo_ev is not None else np.inf
    cand = [k for k, lv in enumerate(levels) if lo <= lv["energy_ev"] <= hi]

    def wt(k):
        return float(np.mean([dw[i - 1] for i in levels[k]["orbitals"]]))

    def el(k):
        return float(sum(electrons[i - 1] for i in levels[k]["orbitals"]))

    def deg(k):
        return len(levels[k]["orbitals"])

    def best(choices):
        top, score = None, -1.0
        for ch in choices:
            ks = [k for part in ch for k in part]
            if sum(deg(k) for k in ks) != 5 or abs(sum(el(k) for k in ks) - target) > 1e-4:
                continue
            s = sum(wt(k) * deg(k) for k in ks)
            if s > score + 1e-12:
                top, score = ks, s
        return top

    if method_w == "irreps":
        pools = []
        for irr, n in expect.items():
            c = sorted((k for k in cand if levels[k]["irrep"] == irr and wt(k) >= MIN_D), key=wt, reverse=True)
            pools.append(list(itertools.combinations(c[:POOL_PER_IRREP], n)))
        top = best(itertools.product(*pools)) if all(pools) else None
    else:
        c = sorted((k for k in cand if wt(k) >= MIN_D), key=wt, reverse=True)[:POOL_WEIGHTS]
        top = best(((comb,) for r in range(1, 6) for comb in itertools.combinations(c, r)))
    if top is None:
        info["matched"] = False
        return idx_w, method_w, info
    info["matched"] = True
    return sorted(top, key=lambda k: levels[k]["energy_ev"]), method_w, info


def _partners(levels, dw, chosen, by_weight, electrons):
    """Levels the weight choice takes but the electron-count choice does not, each paired
    with the chosen level it was traded for (same irrep, or same degeneracy without labels).
    Only pairs where the partner has more d than the chosen level are returned."""
    def wt(k):
        return float(np.mean([dw[i - 1] for i in levels[k]["orbitals"]]))
    out = []
    extra = [k for k in by_weight if k not in chosen]
    swapped = [k for k in chosen if k not in by_weight]
    for p in extra:
        irr = levels[p].get("irrep") or ""
        same = [k for k in swapped if (levels[k].get("irrep") or "") == irr and
                len(levels[k]["orbitals"]) == len(levels[p]["orbitals"])]
        if not same:
            continue
        k = max(same, key=wt)
        swapped.remove(k)
        if wt(p) > wt(k):
            out.append((k, p))
    return out


# ------------------------------------------------------------- d shapes

def _d_tensor_basis():
    """Traceless symmetric 3×3 tensors of PySCF's real d functions in their AO order
    (xy, yz, z², xz, x²−y²), orthonormal under the Frobenius product. Checked against
    ``mol.eval_gto``: the five functions are xy, yz, (2z²−x²−y²)/(2√3), xz, (x²−y²)/2 times
    the same radial part, all with sign +."""
    s2, s6 = np.sqrt(2.0), np.sqrt(6.0)
    B = np.zeros((5, 3, 3))
    B[0][0, 1] = B[0][1, 0] = 1 / s2
    B[1][1, 2] = B[1][2, 1] = 1 / s2
    B[2] = np.diag([-1.0, -1.0, 2.0]) / s6
    B[3][0, 2] = B[3][2, 0] = 1 / s2
    B[4] = np.diag([1.0, -1.0, 0.0]) / s2
    return B


D_TENSORS = _d_tensor_basis()


def ligand_frame(coords, m, donors, shape):
    """Rows = the three axes of the textbook frame: along the M–L bonds of an octahedron
    (``shape = "oct"``) or the three S4 axes of a tetrahedron (``"tet"``). None when the
    donors do not form that shape (within about 15°)."""
    X = np.asarray(coords, float)
    if not donors:
        return None
    U = X[donors] - X[m]
    U = U / np.linalg.norm(U, axis=1)[:, None]
    if shape == "oct" and len(donors) == 6:
        a = U[0]
        j = int(np.argmin(np.abs(U @ a)))
        b = U[j] - (U[j] @ a) * a
        if np.linalg.norm(b) < 1e-6:
            return None
        b = b / np.linalg.norm(b)
        R = np.array([a, b, np.cross(a, b)])
        return R if np.all(np.abs(U @ R.T).max(1) > 0.96) else None
    if shape == "tet" and len(donors) == 4:
        R = []
        for j in (1, 2, 3):
            v = U[0] + U[j]
            for r in R:
                v = v - (v @ r) * r
            n = np.linalg.norm(v)
            if n < 1e-6:
                return None
            R.append(v / n)
        R = np.array(R)
        return R if np.all(np.abs(np.abs(U @ R.T) - 1 / np.sqrt(3.0)) < 0.15) else None
    return None


def diagonal_fraction(Ld, R):
    """For every MO (columns of ``Ld``: Löwdin coefficients on the metal's d functions, shells
    of five in PySCF order), the fraction of its d part that is d(z²) / d(x²−y²) type in the
    frame R (eg in O_h, e in T_d); the rest is d(xy) / d(yz) / d(xz) type."""
    nd, nmo = Ld.shape
    diag = np.zeros(nmo)
    tot = np.zeros(nmo)
    for s in range(nd // 5):
        Q = np.einsum("kab,ki->iab", D_TENSORS, Ld[5 * s:5 * s + 5])
        Qr = np.einsum("pa,iab,qb->ipq", R, Q, R)
        diag += (Qr[:, [0, 1, 2], [0, 1, 2]] ** 2).sum(1)
        tot += (Qr ** 2).sum((1, 2))
    return np.where(tot > 1e-14, diag / np.where(tot > 1e-14, tot, 1.0), 0.0)


# the two sets of the textbook diagram: irrep -> "t" (t2g of O_h, t2 of T_d) or "e" (eg / e)
PARENT = {
    "Oh": {"t2g": "t", "eg": "e"}, "O": {"t2": "t", "e": "e"}, "Th": {"tg": "t", "eg": "e"},
    "Td": {"t2": "t", "e": "e"}, "T": {"t": "t", "e": "e"},
}
D4H_OCT = {"b2g": "t", "eg": "t", "a1g": "e", "b1g": "e"}   # tetragonally distorted octahedron
SET_NAMES = {"Oh": ("t2g", "eg"), "O": ("t2", "e"), "Th": ("tg", "eg"), "Td": ("t2", "e"), "T": ("t", "e")}
CUBIC = ("Oh", "O", "Th", "Td", "T")
BROKEN_EV = 0.02             # spread inside one textbook set above this: symmetry-broken SCF


def _shape(cn, planar):
    return "oct" if cn == 6 else "tet" if (cn == 4 and not planar) else None


def _set_names(pg, cn, shape, source, lowered=False):
    """(name of the "t" set, name of the "e" set)."""
    if lowered and source == "shape":
        return tr("t2g 由来", "t2g-derived"), tr("eg 由来", "eg-derived")
    if source == "irreps":
        if pg == "D4h" and cn == 6:
            return "b2g + eg", "a1g + b1g"
        if pg in SET_NAMES:
            return SET_NAMES[pg]
    if shape == "oct":
        return tr("t2g 型", "t2g-type"), tr("eg 型", "eg-type")
    return tr("t2 型", "t2-type"), tr("e 型", "e-type")


def _classes(dlv, pg, cn, method, dfrac, shape):
    """Per level, per orbital: "t" or "e" (the two sets of the textbook diagram); (classes, source)."""
    pmap = D4H_OCT if (pg == "D4h" and cn == 6) else PARENT.get(pg)
    if method == "irreps" and pmap and dlv and all(lv["irrep"] in pmap for lv in dlv):
        return [[pmap[lv["irrep"]]] * lv["degeneracy"] for lv in dlv], "irreps"
    if dfrac is not None and shape and sum(lv["degeneracy"] for lv in dlv) == 5:
        flat = sorted(((dfrac[i - 1], k, j) for k, lv in enumerate(dlv) for j, i in enumerate(lv["orbitals"])),
                      reverse=True)
        cls = [["t"] * lv["degeneracy"] for lv in dlv]
        for _, k, j in flat[:2]:
            cls[k][j] = "e"
        return cls, "shape"
    return None, None


def _fmt_ev(x, nd=2):
    return f"{x:+.{nd}f}".replace("-", "−") if x < 0 else f"{x:.{nd}f}"


def _delta(dlv, pg, cn, planar, classes=None, source=None, lowered=False):
    """Δ from the d levels (sorted by energy), defined by the sets, with its sign:
    Δo = ε(eg) − ε(t2g) (six ligands), Δt = ε(t2) − ε(e) (tetrahedron), square planar
    D4h: Δ = ε(b1g) − ε(b2g); other shapes: the highest level − the one below it."""
    if len(dlv) < 2:
        return None
    E = [lv["energy_ev"] for lv in dlv]
    shape = _shape(cn, planar)
    if classes is not None and shape:
        t = [(k, j) for k, c in enumerate(classes) for j, x in enumerate(c) if x == "t"]
        e = [(k, j) for k, c in enumerate(classes) for j, x in enumerate(c) if x == "e"]
        if len(t) == 3 and len(e) == 2:
            e_t = sum(E[k] for k, _ in t) / 3
            e_e = sum(E[k] for k, _ in e) / 2
            t_name, e_name = _set_names(pg, cn, shape, source, lowered)
            if shape == "oct":
                label, low, up, e_low, e_up, low_name, up_name = "Δo", t, e, e_t, e_e, t_name, e_name
            else:
                label, low, up, e_low, e_up, low_name, up_name = "Δt", e, t, e_e, e_t, e_name, t_name
            d = e_up - e_low
            mean = (source == "shape") or any(len(set(c)) > 1 for c in classes) or \
                len({k for k, _ in low}) > 1 or len({k for k, _ in up}) > 1
            text = tr(f"{label}{'（平均）' if mean else ''} = ε（{up_name}）− ε（{low_name}）",
                      f"{label}{' (mean)' if mean else ''} = ε({up_name}) − ε({low_name})")
            t_ir = [dlv[k]["irrep"] for k in sorted({k for k, _ in t})]
            e_ir = [dlv[k]["irrep"] for k in sorted({k for k, _ in e})]
            t_spread = max(E[k] for k, _ in t) - min(E[k] for k, _ in t)
            e_spread = max(E[k] for k, _ in e) - min(E[k] for k, _ in e)
            if lowered and source == "shape" and all(t_ir) and all(e_ir):
                # octahedral first shell, lower point group (S6, D3d, …): name the descent and the splitting
                text = tr(f"Δo（平均） = ε（eg 由来の 2 個の平均）− ε（t2g 由来の 3 個の平均）．配位原子は正八面体の位置に"
                          f"ありますが，分子全体の点群は {_sub(pg)} なので，t2g は {' + '.join(t_ir)}"
                          f"（{t_spread:.3f} eV の幅に分裂），eg は {' + '.join(e_ir)}"
                          + (f"（{e_spread:.3f} eV の幅）" if len(e_ir) > 1 else "") +
                          " になります．どの準位が t2g 由来かは，d の形（d(z²)・d(x²−y²) 型か d(xy)・d(yz)・d(xz) 型か）で決めました",
                          "Δo (mean) = ε(mean of the 2 eg-derived orbitals) − ε(mean of the 3 t2g-derived orbitals). The donor "
                          f"atoms are at the corners of a regular octahedron, but the point group of the whole molecule is {_sub(pg)}, "
                          f"so t2g becomes {' + '.join(t_ir)} (split over {t_spread:.3f} eV) and eg becomes {' + '.join(e_ir)}"
                          + (f" (split over {e_spread:.3f} eV)" if len(e_ir) > 1 else "") +
                          ". Which levels derive from t2g was decided by the shape of their d part (d(z²), d(x²−y²) type or "
                          "d(xy), d(yz), d(xz) type)")
            elif source == "shape":
                text += tr("．既約表現のラベルの代わりに d の形（d(z²)・d(x²−y²) 型か d(xy)・d(yz)・d(xz) 型か）で 3 個と 2 個に分けました",
                           ". The orbitals were divided into 3 and 2 by the shape of their d part (d(xy), d(yz), d(xz) type or d(z²), "
                           "d(x²−y²) type) instead of by irrep labels")
            return {"ev": d, "cm1": d * EV_TO_CM1, "label": label, "kind": "sets", "text": text,
                    "lower": sorted({k for k, _ in low}), "upper": sorted({k for k, _ in up}),
                    "e_lower_ev": e_low, "e_upper_ev": e_up, "lower_name": low_name, "upper_name": up_name,
                    "lower_orbitals": [dlv[k]["orbitals"][j] for k, j in low],
                    "upper_orbitals": [dlv[k]["orbitals"][j] for k, j in up],
                    "inverted": bool(d < 0), "class_source": source,
                    "lower_spread_ev": t_spread if shape == "oct" else e_spread,
                    "upper_spread_ev": e_spread if shape == "oct" else t_spread}
    if pg == "D4h" and cn == 4 and planar:
        by = {lv["irrep"]: k for k, lv in enumerate(dlv)}
        if "b1g" in by and "b2g" in by:
            up, low = by["b1g"], by["b2g"]
            d = E[up] - E[low]
            return {"ev": d, "cm1": d * EV_TO_CM1, "label": "Δ", "kind": "d4h", "class_source": "irreps",
                    "text": tr("Δ = ε（b1g）− ε（b2g）（d(x²−y²) と d(xy) の差．八面体の Δo に当たる量）",
                               "Δ = ε(b1g) − ε(b2g) (difference between d(x²−y²) and d(xy), the counterpart of Δo of an octahedron)"),
                    "lower": [low], "upper": [up], "e_lower_ev": E[low], "e_upper_ev": E[up],
                    "lower_name": "b2g", "upper_name": "b1g",
                    "lower_orbitals": list(dlv[low]["orbitals"]), "upper_orbitals": list(dlv[up]["orbitals"]),
                    "inverted": bool(d < 0)}
    low, up = len(dlv) - 2, len(dlv) - 1
    d = E[up] - E[low]
    return {"ev": d, "cm1": d * EV_TO_CM1, "label": "Δ", "kind": "top", "class_source": None,
            "text": tr("Δ = いちばん上の準位 − その下の準位（この形には教科書で決まった Δ の定義がないので目安です）",
                       "Δ = highest level − the level below it (only a guide: textbooks give no fixed definition of Δ for this shape)"),
            "lower": [low], "upper": [up], "e_lower_ev": E[low], "e_upper_ev": E[up],
            "lower_name": dlv[low]["label_irrep"], "upper_name": dlv[up]["label_irrep"],
            "lower_orbitals": list(dlv[low]["orbitals"]), "upper_orbitals": list(dlv[up]["orbitals"]),
            "inverted": False}


def _ao_parts(arrays, m, coords, n_ao):
    """Masks and p-shell directions for the Löwdin composition of an MO:
    metal d / s / p / other, ligand s (σ), ligand p (σ along the M–atom direction, π across),
    ligand other."""
    ao_atom = np.asarray(arrays["ao_atom"], int)
    ao_l = np.asarray(arrays["ao_l"])
    X = np.asarray(coords, float)
    metal = ao_atom == m
    p_shells = []   # (rows of the 3 p AOs, unit vector metal -> atom)
    k = 0
    while k < n_ao:
        a = ao_atom[k]
        if a != m and ao_l[k] == "p" and k + 2 < n_ao and ao_l[k + 1] == "p" and ao_l[k + 2] == "p" \
                and ao_atom[k + 2] == a:
            u = X[a] - X[m]
            u = u / max(np.linalg.norm(u), 1e-12)
            p_shells.append((np.arange(k, k + 3), u))
            k += 3
            continue
        k += 1
    return {
        "metal_d": metal & (ao_l == "d"), "metal_s": metal & (ao_l == "s"), "metal_p": metal & (ao_l == "p"),
        "metal_other": metal & ~np.isin(ao_l, ["s", "p", "d"]),
        "ligand_s": ~metal & (ao_l == "s"), "ligand_p": ~metal & (ao_l == "p"),
        "ligand_other": ~metal & ~np.isin(ao_l, ["s", "p"]), "p_shells": p_shells,
    }


def _composition(L, parts, cols):
    """Löwdin composition of the MOs ``cols`` (0-based) averaged: dict of fractions (sum 1)."""
    P = L[:, cols] ** 2
    out = {k: float(P[parts[k]].sum(0).mean()) for k in ("metal_d", "metal_s", "metal_p", "metal_other",
                                                          "ligand_s", "ligand_other")}
    sig = np.zeros(len(cols))
    pi = np.zeros(len(cols))
    for rows, u in parts["p_shells"]:
        c = L[np.ix_(rows, cols)]           # 3 × n
        along = (u @ c) ** 2
        sig += along
        pi += (c ** 2).sum(0) - along
    out["ligand_sigma"] = out.pop("ligand_s") + float(sig.mean())
    out["ligand_pi"] = float(pi.mean())
    out["ligand"] = out["ligand_sigma"] + out["ligand_pi"] + out["ligand_other"]
    out["metal_sp"] = out["metal_s"] + out["metal_p"]
    return out


def analyze(arrays, scf, sym, symbols, coords, point_group, frag=None, frag_store=None):
    """The ``GET /api/ligandfield`` object."""
    m = find_metal(symbols)
    donors, planar = coordination(symbols, coords, m)
    cn = len(donors)
    S = np.asarray(arrays["ovlp"], float)
    ao_atom = np.asarray(arrays["ao_atom"], int)
    ao_l = np.asarray(arrays["ao_l"])
    dmask = (ao_atom == m) & (ao_l == "d")
    if not dmask.any():
        raise LigandFieldError("no_d_basis", tr("金属の基底関数に d 関数がありません．基底を変えて SCF をやり直してください．",
                                             "The basis set has no d functions on the metal. Change the basis set and run the "
                                             "SCF again."))
    Sh = _sqrt_overlap(S)
    expect = d_irreps(sym)
    settings = scf.get("settings") or {}
    is_dft = settings.get("theory") == "dft"
    shape = _shape(cn, planar)
    frame = ligand_frame(coords, m, donors, shape) if shape else None
    oct_shell = octahedral_shell(coords, m, donors) if cn == 6 else False
    lowered = oct_shell and point_group not in OCT_GROUPS
    spherical_d = int(dmask.sum()) % 5 == 0   # the app builds spherical (not Cartesian) basis sets
    parts = _ao_parts(arrays, m, coords, S.shape[0])
    channels = []
    source = "lowdin"
    frag_used = None
    # formal dⁿ (needed first: the d levels are chosen to hold this many electrons)
    formal = None
    if "restricted" in arrays["channels"]:
        _, fpre = _fragment_d(frag, frag_store, m, np.asarray(arrays["mo_energy"]["restricted"], float))
    else:
        fpre = None
    if fpre is not None:
        formal = {"charge": fpre["charge"], "d_count": fragments.d_count(symbols[m], fpre["charge"]),
                  "source": "fragment"}
    else:
        g = fragments.guess(symbols, coords, int(settings.get("charge", 0)), int(settings.get("spin", 0)))
        if g.get("charges_known"):
            q = g["fragments"][0]["charge"]
            formal = {"charge": q, "d_count": fragments.d_count(symbols[m], q), "source": "guess"}
    if formal is not None:
        formal["ion"] = fragments.ion_name(symbols[m], formal["charge"])
    targets = _targets(formal, int(settings.get("spin", 0)), list(arrays["channels"]))
    for ch in arrays["channels"]:
        C = np.asarray(arrays["mo_coeff"][ch], float)
        e = np.asarray(arrays["mo_energy"][ch], float)
        L = Sh @ C
        dw_l = (L ** 2)[dmask].sum(0)
        dw = dw_l
        if ch == "restricted":
            dwf, fused = _fragment_d(frag, frag_store, m, e)
            if dwf is not None:
                dw, source, frag_used = dwf, "fragment", fused
        dfrac = diagonal_fraction(L[dmask], frame) if (frame is not None and spherical_d) else None
        orbs = scf["orbitals"][ch]
        levels = scf["levels"][ch]
        occd = [o["energy_ev"] for o in orbs if o["occ"] > 1e-6]
        homo_ev = max(occd) if occd else None
        virt = [o["energy_ev"] for o in orbs if o["occ"] <= 1e-6]
        lumo_ev = min(virt) if virt else None
        occ = [o["occ"] for o in orbs]
        idx, method, sel = _select(levels, dw, expect, homo_ev, lumo_ev, occ, targets.get(ch))

        def level_entry(k):
            lv = levels[k]
            ii = [i - 1 for i in lv["orbitals"]]
            irr = lv.get("irrep") or ""
            return {
                "label": lv.get("label") or "", "label_html": fragments.label_html(lv.get("label") or ""),
                "irrep": irr, "label_irrep": irr or (lv.get("label") or f"MO {lv['orbitals'][0]}"),
                "energy_ev": float(lv["energy_ev"]), "energy_ha": float(lv["energy_ha"]),
                "degeneracy": len(ii), "orbitals": list(lv["orbitals"]),
                "d_weight": float(np.mean(dw[ii])), "d_weight_lowdin": float(np.mean(dw_l[ii])),
                "electrons": float(sum(orbs[i]["occ"] for i in ii)),
                "composition": _composition(L, parts, ii),
                "eg_type": float(np.mean(dfrac[ii])) if dfrac is not None else None,
            }

        dlv = [level_entry(k) for k in idx]
        covalent = []
        if sel["matched"]:
            for k, p in _partners(levels, dw, idx, sel["by_weight"], occ):
                a, b = level_entry(k), level_entry(p)
                for x in (a, b):
                    x.pop("label_html", None)
                covalent.append({"irrep": a["label_irrep"], "chosen": a, "partner": b,
                                 "partner_below": b["energy_ev"] < a["energy_ev"]})
                dlv[idx.index(k)]["partner"] = {key: b[key] for key in (
                    "label", "irrep", "energy_ev", "energy_ha", "orbitals", "degeneracy",
                    "d_weight", "d_weight_lowdin", "electrons", "composition")}
        bary = sum(lv["energy_ev"] * lv["degeneracy"] for lv in dlv) / max(1, sum(lv["degeneracy"] for lv in dlv))
        for lv in dlv:
            lv["relative_ev"] = lv["energy_ev"] - bary
        classes, csrc = _classes(dlv, point_group, cn, method, dfrac, shape)
        names = _set_names(point_group, cn, shape, csrc, lowered) if classes else None
        for lv, c in zip(dlv, classes or [None] * len(dlv)):
            lv["set"] = c
            # lowered symmetry with an octahedral shell: which textbook set the level comes from
            lv["parent"] = (names[0] if c[0] == "t" else names[1]).split()[0].split("-")[0] if (lowered and csrc == "shape" and c and len(set(c)) == 1) else None
            if c and not lv["irrep"] and len(set(c)) == 1:
                # no irrep label (Th, symmetry-broken SCF): name the level by its set
                nm = names[0] if c[0] == "t" else names[1]
                lv["label_irrep"] = tr(f"{nm}（{lv['label_irrep']}）", f"{nm} ({lv['label_irrep']})")
        delta = _delta(dlv, point_group, cn, planar, classes, csrc, lowered) if sel["matched"] is not False else None
        if delta:
            occ_of = {o["index"]: o["occ"] for o in orbs}
            delta["lower_electrons"] = _num(sum(occ_of[i] for i in delta["lower_orbitals"]))
            delta["upper_electrons"] = _num(sum(occ_of[i] for i in delta["upper_orbitals"]))
        broken = None
        if classes is not None and point_group in CUBIC:
            t_name, e_name = _set_names(point_group, cn, shape, csrc, lowered)
            for cl, nm in (("t", t_name), ("e", e_name)):
                es = [lv["energy_ev"] for lv, c in zip(dlv, classes) for x in c if x == cl]
                ws = [lv["d_weight_lowdin"] for lv, c in zip(dlv, classes) for x in c if x == cl]
                # only for real d levels (an impossible oxidation state picks ligand levels)
                if len(es) > 1 and max(es) - min(es) > BROKEN_EV and min(ws) >= 0.4:
                    if broken is None or max(es) - min(es) > broken["spread_ev"]:
                        broken = {"set": nm, "spread_ev": max(es) - min(es), "count": len(es)}
        gaps = [dlv[k + 1]["energy_ev"] - dlv[k]["energy_ev"] for k in range(len(dlv) - 1)]
        elec = sum(lv["electrons"] for lv in dlv)
        channels.append({
            "channel": ch, "levels": dlv, "barycenter_ev": bary, "delta": delta, "gaps_ev": gaps,
            "spread_ev": (dlv[-1]["energy_ev"] - dlv[0]["energy_ev"]) if dlv else None,
            "electrons": _num(elec),
            "selection": method, "homo_ev": homo_ev, "lumo_ev": lumo_ev, "symmetry_broken": broken,
            "d_weights": [round(float(x), 6) for x in dw],
            "target_electrons": sel["target"], "count_matched": sel["matched"], "covalent": covalent,
        })
    group, period = fragments.D_BLOCK[symbols[m]]
    res = {
        "revision": scf.get("revision"), "settings": dict(settings),
        "method_label": scf.get("method_label"), "theory_label": scf.get("theory_label"),
        "metal": {"index": m, "symbol": symbols[m], "group": group, "period": period},
        "point_group": point_group, "coordination": cn, "donors": donors, "planar": planar,
        "geometry": geometry_class(point_group, cn, planar, oct_shell), "octahedral_shell": oct_shell,
        "expected": [{"irrep": k, "count": v} for k, v in (expect or {}).items()],
        "channels": channels, "source": source, "formal": formal,
        "unrestricted": len(channels) > 1, "symbols": list(symbols),
        "open_shell": len(channels) > 1 or int(settings.get("spin", 0)) != 0,
    }
    # α and β describe one d shell: when one channel has no consistent choice of d levels,
    # the other channel's Δ means as little, so neither is given (the reason is in the warnings)
    if len(channels) > 1 and any(c["count_matched"] is False for c in channels):
        for c in channels:
            if c["delta"] is not None:
                c["delta"] = None
                c["delta_withheld"] = True
    res["warnings"] = warnings(res, scf)
    res["cautions"] = cautions(res, scf, is_dft)
    res["notes"] = notes(res)
    return res


def _fmt_cm(x):
    return f"{x:,.0f}".replace("-", "−")


def _num(x):
    x = float(x)
    return int(round(x)) if abs(x - round(x)) < 1e-6 else round(x, 6)


def _pct(x):
    return f"{100 * x:.0f} %"


CH_NAME = {"alpha": "α", "beta": "β", "restricted": ""}


def _sp(name):
    """'t2g' -> 't2g ' and 'eg 型' -> 'eg 型' (a space only after Latin text); in English the name as it is."""
    return tr(name if (name.endswith("型") or name.endswith("由来")) else name + " ", name)


def _occ_text(name, n):
    if n < 1e-6:
        return tr(f"{_sp(name)}は空", f"{_sp(name)}: empty")
    return tr(f"{_sp(name)}に {n:g} 電子", f"{_sp(name)}: {n:g} {plural(n, 'electron', 'electrons')}")


SUP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


def _sup(n):
    return "" if n is None else str(n).translate(SUP)


def _el(n):
    return plural(n, "electron", "electrons")


def _mo_list(orbs):
    return tr("・", ", ").join(str(i) for i in orbs)


def _shell_full(res):
    f = res.get("formal")
    if f:
        return f.get("d_count") == 10
    return all(c["electrons"] == (10 if c["channel"] == "restricted" else 5) for c in res["channels"])


def warnings(res, scf):
    """Statements the student must not miss (shown above the diagram)."""
    out = []
    f = res.get("formal")
    if f and f.get("d_count") is None:
        out.append(tr(f"金属を {f['ion']} とすると d 電子の数が 0〜10 の範囲に入りません（{f['ion']} はありえない酸化数です）．"
                      "分子全体の電荷（左の「電荷」）と配位子の電荷を確かめてください．",
                      f"With {f['ion']} as the metal ion, the number of d electrons is outside the range 0 to 10 ({f['ion']} is "
                      'an impossible oxidation state). Check the charge of the molecule ("Charge" on the left) and the charges '
                      "of the ligands."))
    for c in res["channels"]:
        d = c["delta"]
        pre = tr(f"{CH_NAME[c['channel']]} スピン: ", f"{CH_NAME[c['channel']]} spin: ") if res["unrestricted"] else ""
        if d and d.get("inverted"):
            out.append(tr(f"{pre}準位の順序が結晶場理論の予想と逆です．{_sp(d['upper_name'])}が {_sp(d['lower_name'])}より "
                          f"{abs(d['ev']):.2f} eV 下にあるので，{d['label']} = {_fmt_ev(d['ev'])} eV と負の値で示します．",
                          f"{pre}The order of the levels is opposite to the prediction of crystal-field theory. {_sp(d['upper_name'])} "
                          f"lies {abs(d['ev']):.2f} eV below {_sp(d['lower_name'])}, so the value is given as negative: "
                          f"{d['label']} = {_fmt_ev(d['ev'])} eV."))
    for c in res["channels"]:
        b = c.get("symmetry_broken")
        if b:
            pre = tr(f"{CH_NAME[c['channel']]} スピンの ", f"{CH_NAME[c['channel']]} spin: ") if res["unrestricted"] else ""
            out.append(tr(f"{pre}SCF の解が分子の対称性を壊しています: 本来同じエネルギーの {b['set']}（{b['count']} 個）が "
                          f"{b['spread_ev']:.2f} eV の幅に分かれています．",
                          f"{pre}The SCF solution breaks the symmetry of the molecule: the {b['count']} {b['set']} orbitals, which "
                          f"should have the same energy, are spread over {b['spread_ev']:.2f} eV. ")
                       + (tr("α と β を比べて読むか，", "Compare α and β when you read the values, or run the calculation again ")
                          if res["unrestricted"] else tr("", "Run the calculation again "))
                       + tr("対称性を意識して下げた構造（たとえば少しひずませた構造）で計算し直してください．",
                            "with a structure whose symmetry is lowered on purpose (e.g. a slightly distorted one)."))
    for c in res["channels"]:
        pre = tr(f"{CH_NAME[c['channel']]} スピン: ", f"{CH_NAME[c['channel']]} spin: ") if res["unrestricted"] else ""
        if c.get("count_matched") is False:
            ion = (f or {}).get("ion", tr("金属", "the metal"))
            out.append(tr(f"{pre}d の割合が大きい準位をどう選んでも，その電子の数が {ion} の d 電子の数"
                          f"（{c['target_electrons']} 個）と合いません（d の割合がいちばん大きい 5 個の軌道には "
                          f"{c['electrons']:g} 個）．配位子が電子を出し入れしている（酸化数が決まらない配位子）か，"
                          "SCF が d 以外の軌道に電子が入った別の電子配置に収束したか，"
                          "分子全体の電荷やスピンの入力が違う可能性があります．そのため Δ は示しません",
                          f"{pre}No choice of levels with a large d share holds the number of d electrons of {ion} "
                          f"({c['target_electrons']}); the 5 orbitals with the largest d share hold {c['electrons']:g}. "
                          "Possible reasons: the ligands take or give electrons (ligands that leave the oxidation state undefined), "
                          "the SCF converged to another configuration with electrons in orbitals other than d, or the charge or "
                          "spin entered for the molecule is wrong. Therefore no Δ is given")
                       + (tr("（α と β は同じ d 殻を表すので，電子の数が合うほうのスピンの Δ も示しません）．",
                             " (α and β describe the same d shell, so the Δ of the spin whose electron count does match is not "
                             "given either).")
                          if any(x.get("delta_withheld") for x in res["channels"]) else tr("．", ".")))
        for cv in c.get("covalent") or []:
            a, b = cv["chosen"], cv["partner"]
            nm = cv["irrep"]
            ion = (f or {}).get("ion", tr("金属", "the metal"))
            n = (f or {}).get("d_count")
            if cv["partner_below"]:
                out.append(tr(
                    f"{pre}{_sp(nm)}では，d の割合がいちばん大きいのは電子の入った結合性の準位"
                    f"（MO {_mo_list(b['orbitals'])}，{_fmt_ev(b['energy_ev'])} eV，d {_pct(b['d_weight'])}，{b['electrons']:g} 電子）で，"
                    f"{ion} の d{_sup(n)} に合うように選んだ反結合性の準位（MO {_mo_list(a['orbitals'])}，"
                    f"{_fmt_ev(a['energy_ev'])} eV，d {_pct(a['d_weight'])}，{a['electrons']:g} 電子）のほうが d が少なくなっています．"
                    "d の性格が結合性の軌道に移っていて，いちばん外側（フロンティア）の反結合性の軌道は主に配位子でできています．"
                    "金属–配位子の結合が強く共有結合的で，単純な配位子場（結晶場）の描き方が成り立つ限界です"
                    "（高い酸化数の後周期の金属，たとえば Au(III) や Cu(III) で知られる「逆転した配位子場」）．"
                    f"Δ は d{_sup(n)} の電子の数に合う反結合性の準位で計算しています．",
                    f"{pre}In {_sp(nm)}, the level with the largest d share is the occupied bonding level (MO {_mo_list(b['orbitals'])}, "
                    f"{_fmt_ev(b['energy_ev'])} eV, d {_pct(b['d_weight'])}, {b['electrons']:g} {_el(b['electrons'])}). The antibonding "
                    f"level chosen to match d{_sup(n)} of {ion} (MO {_mo_list(a['orbitals'])}, {_fmt_ev(a['energy_ev'])} eV, "
                    f"d {_pct(a['d_weight'])}, {a['electrons']:g} {_el(a['electrons'])}) has less d. The d character has moved into the "
                    "bonding orbital, and the outermost (frontier) antibonding orbital is made mainly of the ligands. The "
                    "metal–ligand bond is strongly covalent, at the limit where the simple ligand-field (crystal-field) picture "
                    'holds (the "inverted ligand field" known for late transition metals in high oxidation states, e.g. Au(III) '
                    f"or Cu(III)). Δ is calculated with the antibonding level that matches the d{_sup(n)} electron count."))
            else:
                out.append(tr(
                    f"{pre}{_sp(nm)}では，d の割合がいちばん大きい準位（MO {_mo_list(b['orbitals'])}，{_fmt_ev(b['energy_ev'])} eV，"
                    f"d {_pct(b['d_weight'])}，{b['electrons']:g} 電子）ではなく，{ion} の d{_sup(n)} に合う準位"
                    f"（MO {_mo_list(a['orbitals'])}，{_fmt_ev(a['energy_ev'])} eV，d {_pct(a['d_weight'])}，{a['electrons']:g} 電子）"
                    "を d の準位としました．d の性格が 2 つの準位に分かれていて，単純な配位子場の描き方が成り立つ限界です．",
                    f"{pre}In {_sp(nm)}, the level that matches d{_sup(n)} of {ion} (MO {_mo_list(a['orbitals'])}, "
                    f"{_fmt_ev(a['energy_ev'])} eV, d {_pct(a['d_weight'])}, {a['electrons']:g} {_el(a['electrons'])}) was taken as the "
                    f"d level, not the level with the largest d share (MO {_mo_list(b['orbitals'])}, {_fmt_ev(b['energy_ev'])} eV, "
                    f"d {_pct(b['d_weight'])}, {b['electrons']:g} {_el(b['electrons'])}). The d character is divided between two "
                    "levels, at the limit where the simple ligand-field picture holds."))
    if _shell_full(res):
        hs = [c["homo_ev"] for c in res["channels"] if c["homo_ev"] is not None]
        tops = [c["levels"][-1]["energy_ev"] for c in res["channels"] if c["levels"]]
        deep = ""
        if hs and tops and max(tops) < max(hs) - 1.0:
            deep = tr(f"d の準位は HOMO より {max(hs) - max(tops):.1f} eV 以上深く，",
                      f"The d levels lie at least {max(hs) - max(tops):.1f} eV below the HOMO. ")
        out.append(tr(f"d 軌道が 10 個の電子ですべて満たされた（d¹⁰）錯体です．{deep}d–d 遷移は起こらないので，"
                      "この差はふつうの意味の配位子場分裂ではありません（満たされた d と配位子の軌道の混ざり方で決まる差です）．",
                      f"In this complex the d orbitals are completely filled with 10 electrons (d¹⁰). {deep}No d–d transition is "
                      "possible, so this difference is not a ligand-field splitting in the usual sense (it is determined by how "
                      "the filled d orbitals mix with the ligand orbitals)."))
    return out


def cautions(res, scf, is_dft):
    out = [_caution_delta(res, scf, is_dft), _caution_charge(res, scf), _caution_method(res, is_dft)]
    comp = _caution_composition(res)
    if comp:
        out.append(comp)
    return [x for x in out if x]


def _dd_band_hint(res):
    """How the first spin-allowed d–d band relates to Δ, only where ligand-field theory says so
    simply (octahedral dⁿ with one spin-allowed band); otherwise the general statement."""
    n = (res.get("formal") or {}).get("d_count")
    spin = int(res["settings"].get("spin", 0))
    octa = (res["point_group"] in OCT_GROUPS or res.get("octahedral_shell")) and res["coordination"] == 6
    if octa and (n in (1, 3, 8, 9) or (n in (4, 6) and spin == 4)):
        hs = tr("高スピンの ", "high-spin ") if n in (4, 6) else ""
        return tr(f"この錯体（八面体の{hs} d{_sup(n)}）では，配位子場理論で最初のスピン許容の吸収帯のエネルギーが"
                  "そのまま Δo になります．",
                  f"For this complex (octahedral {hs}d{_sup(n)}), ligand-field theory says that the energy of the first "
                  "spin-allowed absorption band is equal to Δo. ")
    if octa and n == 5 and spin == 5:
        return tr("高スピンの d⁵ にはスピン許容の d–d 吸収帯がありません（d–d 遷移はすべてスピン禁制で，吸収はとても弱くなります）．",
                  "High-spin d⁵ has no spin-allowed d–d absorption band (all d–d transitions are spin-forbidden and very weak). ")
    return tr("吸収帯のエネルギーと Δ の関係は，d 電子の数と電子配置によって違います（田辺–菅野ダイアグラムで読みます）．",
              "How the energies of the absorption bands relate to Δ depends on the number of d electrons and on their configuration "
              "(read it from a Tanabe–Sugano diagram). ")


def _caution_delta(res, scf, is_dft):
    kind = "Kohn–Sham" if is_dft else "Hartree–Fock"
    exc = tr("実験（吸収スペクトル）と比べる Δ は，d–d 励起のエネルギーとして ⑥ 励起状態 や ⑨ CASSCF で求めます．",
             "To compare Δ with experiment (absorption spectra), calculate it as a d–d excitation energy with ⑥ Excited states "
             "or ⑨ CASSCF.")
    if res["unrestricted"]:
        parts = []
        for c in res["channels"]:
            d = c["delta"]
            if d:
                parts.append(tr(f"{CH_NAME[c['channel']]} スピンは {d['label']} = {_fmt_ev(d['ev'])} eV"
                                f"（{_occ_text(d['lower_name'], d['lower_electrons'])}，{_occ_text(d['upper_name'], d['upper_electrons'])}）",
                                f"{CH_NAME[c['channel']]} spin {d['label']} = {_fmt_ev(d['ev'])} eV "
                                f"({_occ_text(d['lower_name'], d['lower_electrons'])}, {_occ_text(d['upper_name'], d['upper_electrons'])})"))
        name = "UKS" if is_dft else "UHF"
        head = (tr(f"非制限（{name}）の計算なので，1 つの Δ ではなく α と β の値を並べて示します: ",
                   f"This is an unrestricted ({name}) calculation, so the values of α and β are given side by side instead of a "
                   "single Δ: ") + tr("，", ", ").join(parts) + tr("．", ". ")
                if parts else tr(f"非制限（{name}）の計算です．Δ は示していません（上の注意を見てください）．",
                                 f"This is an unrestricted ({name}) calculation. No Δ is given (see the warning above). "))
        t = (head + tr("どちらの値も配位子場理論の Δ ではありません．占有された d 準位は，同じスピンの d 電子との交換相互作用で"
                       "大きく下がっています（交換分裂．α と β の値が大きく違う主な理由です）．空の準位は仮想軌道で，そのエネルギーは"
                       "電子を 1 個足したときの準位を表し，占有された d 電子からの反発も受けています．表と図はこれらを"
                       "軌道エネルギーの差としてそのまま示しています．"
                       "吸収スペクトルと比べる Δ は d–d 励起のエネルギーです．",
                       "Neither value is the Δ of ligand-field theory. The occupied d levels are lowered strongly by the exchange "
                       "interaction with the d electrons of the same spin (exchange splitting, the main reason why the values of α "
                       "and β differ so much). The empty levels are virtual orbitals: their energies represent the levels for one "
                       "added electron, which is also repelled by the d electrons already present. The table and the diagram show "
                       "these orbital energy differences as they are. The Δ to compare with absorption spectra is a d–d "
                       "excitation energy. ") + _dd_band_hint(res) +
             tr("⑥ 励起状態 や ⑨ CASSCF で求めます．", "Calculate it with ⑥ Excited states or ⑨ CASSCF."))
        return t
    d = res["channels"][0]["delta"]
    if d:
        t = tr(f"この {d['label']} = {_fmt_ev(d['ev'])} eV（{_fmt_cm(d['cm1'])} cm⁻¹）は {kind} 軌道のエネルギーの差です．"
               "吸収スペクトル（d–d 遷移）から求める分光学的な Δ と同じではありません（電子が移るときの電子間反発の変化などが入っていません）．",
               f"This {d['label']} = {_fmt_ev(d['ev'])} eV ({_fmt_cm(d['cm1'])} cm⁻¹) is a difference of {kind} orbital energies. It is "
               "not the same as the spectroscopic Δ from absorption spectra (d–d transitions): effects such as the change of the "
               "electron–electron repulsion when an electron moves are not included. ")
    else:
        t = tr(f"軌道のエネルギーの差（{kind}）は，吸収スペクトル（d–d 遷移）から求める分光学的な Δ と同じではありません．",
               f"A difference of orbital energies ({kind}) is not the same as the spectroscopic Δ from absorption spectra (d–d "
               "transitions). ")
    if res["open_shell"]:
        name = "ROKS" if is_dft else "ROHF"
        t += tr(f"この計算は制限開殻（{name}）です．PySCF の {name} の軌道エネルギーは，α と β のフォック行列の平均"
                "（Roothaan の有効フォック行列の対角ブロック）の固有値です．開殻のフォック演算子の決め方は一通りではなく，"
                "決め方を変えると，とくに一部だけ占有された準位のエネルギーが変わります．この Δ はその決め方による目安です．",
                f"This is a restricted open-shell ({name}) calculation. The {name} orbital energies of PySCF are the eigenvalues of "
                "the average of the α and β Fock matrices (the diagonal blocks of Roothaan's effective Fock matrix). The Fock "
                "operator of an open shell is not defined uniquely, and another definition changes the energies, above all those "
                "of the partly occupied levels. This Δ is a guide that depends on the definition. ")
    return t + exc


def _caution_charge(res, scf):
    st = res.get("settings") or {}
    q = int(st.get("charge", 0))
    qs = f"{q:+d}".replace("-", "−")
    solvent = st.get("solvent", "none") or "none"
    homo = (scf.get("homo") or {}).get("energy_ev")
    if solvent != "none":
        from . import environment
        lab = next((s[1] for s in environment.SOLVENTS if s[0] == solvent), solvent)
        t = tr(f"溶媒（{lab}，連続誘電体モデル PCM）の効果を入れて計算しています．",
               f"The calculation includes the effect of a solvent ({lab}, polarizable continuum model PCM). ")
        if q != 0:
            t += tr(f"電荷 {qs} の錯イオンでも，周りの溶媒が電荷を安定化するので，気相のような軌道エネルギー全体の大きなずれはありません",
                    f"The complex ion has the charge {qs}, but the surrounding solvent stabilizes it, so the orbital energies are not "
                    "shifted strongly as a whole, as they would be in the gas phase")
            t += tr(f"（HOMO {_fmt_ev(homo)} eV）．", f" (HOMO {_fmt_ev(homo)} eV). ") if homo is not None else tr("．", ". ")
        return t + tr("Δ のような差は，溶媒を入れても入れなくてもあまり変わらない量です．",
                      "A difference such as Δ changes little with or without the solvent.")
    if q < 0:
        t = tr(f"この錯イオンは電荷 {qs} の陰イオンで，気相（周りに何もない状態）で計算しています．気相の陰イオンでは軌道エネルギーが全体に上にずれ",
               f"This complex ion is an anion with the charge {qs}, calculated in the gas phase (nothing around it). In the gas phase "
               "all orbital energies of an anion are shifted up")
        if homo is not None and homo > 0:
            t += tr(f"，HOMO が {homo:+.2f} eV と正になっています（電子が束縛されていない）．",
                    f", and here the HOMO energy is positive, {homo:+.2f} eV (the electrons are not bound). ")
        else:
            t += tr("，正になることもあります．", " and can even become positive. ")
        return t + tr("結晶や溶液では周りの陽イオンや溶媒が安定化します（左の「溶媒」を設定すると入れられます）．"
                      "Δ のような差はこのずれの影響を受けにくい量です．",
                      "In a crystal or a solution the surrounding cations or the solvent stabilize it (to include a solvent, set "
                      '"Solvent" on the left). A difference such as Δ is affected little by this shift.')
    if q > 0:
        return tr(f"この錯イオンは電荷 {qs} の陽イオンで，気相で計算しているので，軌道エネルギーが全体に下にずれています．"
                  "Δ のような差はこのずれの影響を受けにくい量です．",
                  f"This complex ion is a cation with the charge {qs}, calculated in the gas phase, so all orbital energies are "
                  "shifted down. A difference such as Δ is affected little by this shift.")
    return tr("この分子は中性なので，気相でも軌道エネルギー全体の大きなずれはありません．",
              "This molecule is neutral, so its orbital energies are not shifted strongly as a whole even in the gas phase.")


def _caution_method(res, is_dft):
    st = res.get("settings") or {}
    if is_dft:
        xc = res.get("theory_label") or str(st.get("xc", "")).upper()
        t = tr(f"Kohn–Sham 軌道のエネルギーの差は汎関数（{xc}）によって変わります．"
               "別の汎関数でも計算して比べると，値の幅の目安がわかります．",
               f"Differences of Kohn–Sham orbital energies depend on the functional ({xc}). Calculate with another functional too "
               "and compare, to get an idea of the range of values.")
    else:
        t = tr("Hartree–Fock では空軌道のエネルギーが高めに出る（電子相関も入っていない）ので，"
               "空の準位を含む Δ は大きめになりがちです．",
               "Hartree-Fock gives virtual orbital energies that are too high (and has no electron correlation), so a Δ that "
               "involves empty levels tends to be too large.")
    if (st.get("dispersion") or "none") != "none":
        if is_dft and str(st.get("xc", "")).lower().startswith("wb97x"):
            t += tr("分散力補正 D3(BJ) を使うと ωB97X は D3(BJ) 用の汎関数に替わるので，軌道と Δ も少し変わります．",
                    " With the dispersion correction D3(BJ), ωB97X is replaced by the functional made for D3(BJ), so the orbitals "
                    "and Δ also change a little.")
        else:
            t += tr("分散力補正 D3(BJ) は SCF のエネルギーに後から足す項なので，軌道と Δ は補正なしと同じです．",
                    " The dispersion correction D3(BJ) is a term added to the SCF energy afterwards, so the orbitals and Δ are the "
                    "same as without it.")
    return t


def _caution_composition(res):
    """One sentence per d level from the Löwdin composition (metal d, metal s/p, ligand σ/π)."""
    chans = res["channels"]
    ch = chans[0]
    if res["unrestricted"]:
        ch = chans[-1]    # β (the composition of α is in the table)
    if not ch["levels"]:
        return ""
    per = res["metal"]["period"]
    pre = tr(f"{CH_NAME[ch['channel']]} スピンの ", f"{CH_NAME[ch['channel']]} spin: ") if res["unrestricted"] else ""
    lines = []
    for lv in reversed(ch["levels"]):
        c = lv["composition"]
        nm = lv["label_irrep"]
        t = tr(f"{nm}（{lv['degeneracy']} 個）は金属 d {_pct(c['metal_d'])}，金属 s・p {_pct(c['metal_sp'])}，"
               f"配位子 {_pct(c['ligand'])}（σ 型 {_pct(c['ligand_sigma'])}，π 型 {_pct(c['ligand_pi'])}）",
               f"{nm} ({lv['degeneracy']} {plural(lv['degeneracy'], 'orbital', 'orbitals')}): metal d {_pct(c['metal_d'])}, metal "
               f"s and p {_pct(c['metal_sp'])}, ligands {_pct(c['ligand'])} (σ type {_pct(c['ligand_sigma'])}, π type "
               f"{_pct(c['ligand_pi'])})")
        lig = c["ligand"]
        if lig >= 0.05:
            if c["ligand_pi"] >= 2 * c["ligand_sigma"]:
                t += tr(f"で，配位子の混ざりは主に π 型です（金属–配位子の π 結合{_pi_kind(res)}）",
                        f"; the ligand part is mainly of π type (metal–ligand π interaction{_pi_kind(res)})")
            elif c["ligand_sigma"] >= 2 * c["ligand_pi"]:
                t += tr("で，配位子の混ざりは主に σ 型です（金属–配位子の σ 結合）",
                        "; the ligand part is mainly of σ type (metal–ligand σ interaction)")
            else:
                t += tr("で，配位子の σ 型と π 型の両方が混ざっています", "; both σ and π types of the ligands are mixed in")
        if c["metal_sp"] >= 0.03:
            which = f"{per}s" if c["metal_s"] >= c["metal_p"] else f"{per}p"
            t += tr(f"．金属の s・p が混ざるのは，{nm} が金属の {which} と同じ既約表現だからです",
                    f". Metal s and p mix in because {nm} has the same irreducible representation as the metal {which}")
        lines.append(t + tr("．", ". "))
    return (tr(f"{pre}d の準位の中身（Löwdin の重み．σ 型 = 配位子の原子の s と金属の方を向いた p，"
               "π 型 = 金属の方向に垂直な p）: ",
               f"{pre}Composition of the d levels (Löwdin weights; σ type = s of the ligand atoms and p pointing toward the metal, "
               "π type = p perpendicular to the direction of the metal): ") + "".join(lines)).strip()


def _pi_kind(res):
    """Which π bonding the donor atoms suggest: donation from halide / O / N lone pairs,
    back-donation into the π* of CO / CN⁻ (carbon donors)."""
    el = {res["symbols"][j] for j in res["donors"]} if res.get("symbols") else set()
    if el and el <= {"C"}:
        return tr("．金属の d から配位子（CO，CN⁻ など）の π* への逆供与",
                  "; back-donation from the metal d into π* of the ligands such as CO, CN⁻")
    if el and not (el & {"C"}):
        return tr("．配位子の満たされた p から金属への π 供与", "; π donation from filled ligand p orbitals to the metal")
    return ""


def notes(res):
    out = []
    if res["source"] == "fragment":
        out.append(tr("d の割合は，相互作用図（フラグメント解析）の金属イオンの d 軌道の重みです．"
                      "これは Mulliken 型の割合（重なりの部分を半分ずつ分ける）なので，Löwdin の値（表に並べて示します）や"
                      "その軌道の金属全体の割合より大きくなることがあります．",
                      "The d share is the weight of the d orbitals of the metal ion in the interaction diagram (fragment analysis). "
                      "It is a Mulliken-type share (the overlap part is divided equally), so it can be larger than the Löwdin value "
                      "(shown next to it in the table) or than the share of the whole metal in that orbital."))
    else:
        out.append(tr("d の割合は，金属の d 基底関数への Löwdin の重み（状態密度と同じ方法）です．",
                      "The d share is the Löwdin weight on the d basis functions of the metal (the same method as in the density of "
                      "states)."))
    for ch in res["channels"]:
        if ch["selection"] != "irreps":
            out.append(tr("既約表現のラベルがそろっていないため，d の割合が大きい順に 5 個の軌道を選びました．",
                          "The irrep labels are incomplete, so the 5 orbitals with the largest d shares were chosen."))
            break
    if res["unrestricted"]:
        out.append(tr("非制限（UHF / UKS）の計算なので，α スピンと β スピンの軌道を別々に示します．",
                      "This is an unrestricted (UHF / UKS) calculation, so the α spin and β spin orbitals are shown separately."))
    return out


def csv_text(res, all_orbitals=None):
    lines = ["channel,level,irrep,set,energy_eV,energy_Ha,relative_eV,degeneracy,d_weight,d_weight_lowdin,"
             "metal_sp_lowdin,ligand_sigma_lowdin,ligand_pi_lowdin,electrons,orbitals"]
    for ch in res["channels"]:
        for lv in ch["levels"]:
            c = lv["composition"]
            st = "".join(sorted(set(lv.get("set") or [])))
            lines.append(f"{ch['channel']},{lv['label']},{lv['irrep']},{st},{lv['energy_ev']:.6f},{lv['energy_ha']:.8f},"
                         f"{lv['relative_ev']:.6f},{lv['degeneracy']},{lv['d_weight']:.5f},{lv['d_weight_lowdin']:.5f},"
                         f"{c['metal_sp']:.5f},{c['ligand_sigma']:.5f},{c['ligand_pi']:.5f},"
                         f"{lv['electrons']:g},{' '.join(str(i) for i in lv['orbitals'])}")
    for ch in res["channels"]:
        d = ch["delta"]
        if d:
            lines.append(f"# {ch['channel']}: {d['label']} = e({d['upper_name']}) - e({d['lower_name']}) = {d['ev']:.6f} eV"
                         f" = {d['cm1']:.1f} cm-1 ({d['kind']}{', inverted order' if d.get('inverted') else ''};"
                         f" electrons {d['lower_electrons']:g} / {d['upper_electrons']:g})")
        elif ch.get("count_matched") is False:
            lines.append(f"# {ch['channel']}: no choice of d levels holds the formal {ch['target_electrons']} d electrons;"
                         " no Delta")
        for cv in ch.get("covalent") or []:
            a, p = cv["chosen"], cv["partner"]
            lines.append(f"# {ch['channel']}: {cv['irrep']}: used MO {' '.join(map(str, a['orbitals']))}"
                         f" ({a['energy_ev']:.6f} eV, d {a['d_weight']:.5f}, {a['electrons']:g} e);"
                         f" more d in MO {' '.join(map(str, p['orbitals']))}"
                         f" ({p['energy_ev']:.6f} eV, d {p['d_weight']:.5f}, {p['electrons']:g} e)")
    if all_orbitals:
        lines.append("")
        lines.append("channel,index,label,energy_eV,occupation,d_weight")
        for ch in res["channels"]:
            orbs = all_orbitals[ch["channel"]]
            for o, w in zip(orbs, ch["d_weights"]):
                lines.append(f"{ch['channel']},{o['index']},{o['label']},{o['energy_ev']:.6f},{o['occ']:g},{w:.5f}")
    return "\n".join(lines) + "\n"
