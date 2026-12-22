"""CASSCF / CASCI on the orbitals of the last SCF (stage SD of OrbiTUS 0.3).

The student chooses the active orbitals on the energy-level diagram. The job
uses exactly those orbitals: the stored MO coefficients, energies and
occupations of the last restricted Hartree-Fock (RHF / ROHF) result travel in
the payload; the worker rebuilds the mean-field object without a new SCF and
checks its energy against the stored one. Then ``mcscf.CASSCF`` (or
``CASCI``), ``sort_mo`` with the chosen indices, ``fix_spin_``, ``natorb =
True`` (only the active block is rotated to natural orbitals, so core and
virtual labels stay intact), CI analysis with ``large_ci``.

Pure helpers (active space from occupations, determinant count, cost model,
interpretation sentence, CSV) are importable without PySCF.
"""

from __future__ import annotations

import math
import time

import numpy as np

from ..i18n import Text, plural, tr

HARTREE_TO_EV = 27.211386245988

MAX_CASSCF = 12          # active orbitals (about 1e6 determinants, ~30 s for (10,12))
MAX_CASCI = 14           # (10,14): 4e6 determinants, ~11 s
MAX_ROOTS = 4
WEIGHT_MIN = 0.01        # leading configurations: weight (c^2) >= 1 %
ENERGY_CHECK_HA = 1e-8   # rebuilt HF energy vs the stored one


def _noop(*_a, **_k):
    pass


class CasError(Exception):
    def __init__(self, code, message, detail=""):
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail


# ------------------------------------------------------------ pure helpers

def n_determinants(ncas: int, na: int, nb: int) -> int:
    """Number of Slater determinants of a CAS: C(ncas, na) * C(ncas, nb)."""
    if not (0 <= na <= ncas and 0 <= nb <= ncas):
        return 0
    return math.comb(ncas, na) * math.comb(ncas, nb)


def degenerate_dim(label) -> int:
    """Dimension of the irrep named in an orbital label ('1e1g' -> 2, '2t2' -> 3, '1πu' -> 2, '3σg' -> 1).

    Blank or unknown labels -> 1."""
    import re
    m = re.match(r"^\d+([a-zσπδφ])", str(label or ""))
    if not m:
        return 1
    return {"e": 2, "t": 3, "g": 4, "h": 5, "π": 2, "δ": 2, "φ": 2}.get(m.group(1), 1)


def split_sets(labels, active):
    """Degenerate sets (same label, irrep of dimension > 1) cut by the selection.

    ``labels``: {1-based MO index: label} of all orbitals. Returns [(label, [missing indices])].
    An ROHF of a Π radical gives the two π components different energies but the same label."""
    if not labels:
        return []
    act = {int(i) for i in active}
    groups = {}
    for i, lab in labels.items():
        if lab and degenerate_dim(lab) > 1:
            groups.setdefault(lab, []).append(int(i))
    out = []
    for lab, idx in groups.items():
        inside = [i for i in idx if i in act]
        if inside and len(inside) < len(idx):
            out.append((lab, sorted(i for i in idx if i not in act)))
    return sorted(out, key=lambda x: x[1][0])


def active_space(mo_occ, active, spin, casci=False, labels=None):
    """Check a selection and return ``{ncas, nelecas, na, nb, ncore, n_det}``.

    ``mo_occ``: occupations of the restricted SCF (0, 1 or 2); ``active``:
    1-based MO indices; ``spin``: 2S of the CAS wavefunction; ``labels``
    (optional): {MO index: label} of all orbitals, to refuse a cut degenerate set.
    Raises CasError with a message in the current language for every refusal.
    """
    occ = np.asarray(mo_occ, float)
    nmo = len(occ)
    try:
        idx = sorted({int(i) for i in active})
    except (TypeError, ValueError, OverflowError):
        raise CasError("bad_options", tr("活性空間の軌道番号は整数で指定してください．",
                                      "The orbital numbers of the active space must be integers."))
    if not idx:
        raise CasError("cas_empty", tr("活性空間の軌道を 1 つ以上選んでください．", "Choose at least one orbital for the active space."))
    if idx[0] < 1 or idx[-1] > nmo:
        raise CasError("bad_options", tr(f"軌道番号は 1 から {nmo} の間で指定してください．",
                                      f"Give orbital numbers between 1 and {nmo}."))
    ncas = len(idx)
    limit = MAX_CASCI if casci else MAX_CASSCF
    if ncas > limit:
        what = "CASCI" if casci else "CASSCF"
        raise CasError("cas_too_large",
                       tr(f"活性空間の軌道が {ncas} 個あります．{what} で扱えるのは {limit} 個までです"
                          "（行列式の数が急に増えて計算が終わらなくなるため）．軌道を減らしてください．",
                          f"The active space has {ncas} orbitals. {what} can handle at most {limit} (the number of "
                          "determinants grows so fast that the calculation would not finish). Remove some orbitals."))
    sel = np.zeros(nmo, bool)
    sel[np.asarray(idx) - 1] = True
    outside = occ[~sel]
    if np.any(np.abs(outside - 1.0) < 0.5):
        k = [i + 1 for i in np.where(~sel & (np.abs(occ - 1.0) < 0.5))[0]]
        raise CasError("cas_open_shell",
                       tr(f"不対電子の入った軌道（MO {', '.join(map(str, k))}）は活性空間に入れてください．"
                          "活性空間の外の軌道は電子 2 個か 0 個でなければなりません．",
                          f"Orbitals with an unpaired electron (MO {', '.join(map(str, k))}) must be in the active space. "
                          "Orbitals outside the active space must hold 2 or 0 electrons."))
    cut = split_sets(labels, idx)
    if cut:
        lab, miss = cut[0]
        raise CasError("cas_split_set",
                       tr(f"{lab} は縮退した組の軌道です．組の残り（MO {', '.join(map(str, miss))}）も選んでください"
                          "（縮退した組は必ずまとめて活性空間に入れます）．",
                          f"{lab} belongs to a degenerate set. Choose the rest of the set (MO {', '.join(map(str, miss))}) "
                          "too (a degenerate set always goes into the active space as a whole)."))
    nel_f = float(occ[sel].sum())
    nel = int(round(nel_f))
    if abs(nel - nel_f) > 1e-6:
        raise CasError("bad_occupation", tr("軌道の占有数が整数ではないため，活性空間の電子数を決められません．",
                                         "The number of active electrons cannot be determined, because the "
                                         "occupation numbers of the orbitals are not integers."))
    if nel < 1:
        raise CasError("cas_no_electrons", tr("活性空間に電子がありません．電子の入った軌道（HOMO 側）も選んでください．",
                                           "There are no electrons in the active space. Choose occupied orbitals "
                                           "(on the HOMO side) too."))
    if nel >= 2 * ncas:
        raise CasError("cas_no_holes", tr("活性空間に空きがありません．空の軌道（LUMO 側）も選んでください．",
                                       "The active space is completely filled. Choose virtual (empty) orbitals "
                                       "(on the LUMO side) too."))
    try:
        spin = int(spin)
    except (TypeError, ValueError, OverflowError):
        raise CasError("bad_options", tr("スピン 2S は整数で指定してください．", "Give spin 2S as an integer."))
    if spin < 0:
        raise CasError("bad_spin", tr("スピン 2S は 0 以上にしてください．", "Spin 2S must be 0 or larger."))
    if (nel - spin) % 2:
        raise CasError("bad_spin",
                       tr(f"活性空間の電子 {nel} 個とスピン 2S = {spin} とは偶奇が合いません．"
                          f"2S を{'奇数' if nel % 2 else '偶数'}にしてください．",
                          f"The number of active electrons ({nel}) and spin 2S = {spin} must both be even or both be odd. "
                          f"Choose an {'odd' if nel % 2 else 'even'} 2S."))
    na, nb = (nel + spin) // 2, (nel - spin) // 2
    if na > ncas:
        raise CasError("bad_spin",
                       tr(f"スピン 2S = {spin} では α 電子 {na} 個が活性空間の軌道 {ncas} 個に入りきりません．"
                          "2S を小さくするか，軌道を増やしてください．",
                          f"With spin 2S = {spin}, {na} α electrons do not fit into {ncas} active "
                          f"{plural(ncas, 'orbital', 'orbitals')}. Choose a smaller 2S or add orbitals."))
    ncore = int(round(float(occ[~sel].sum()))) // 2
    return {"ncas": ncas, "nelecas": [na, nb], "na": na, "nb": nb, "ncore": ncore,
            "n_det": n_determinants(ncas, na, nb), "active": idx, "spin": spin}


# Cost model (calibration machine: Mac Studio M3 Ultra, PySCF 2.15.0, one SCF thread; measured with
# this module, numbers in the SD report). One CASCI = CI on the determinants + the integral
# transformation into the active space (~nao^4 ncas^2); CASSCF repeats that on every macro
# iteration plus the orbital step: 40 CASCI equivalents covers 10-30 macro iterations (N2 (10,12):
# 43 s measured, 78 s here); slowly converging spaces of mixed sigma/pi orbitals (benzene
# def2-SVP HOMO-2..LUMO+2: 230 s under load) are underestimated, hence the safety factor.
_C_DET_CI = 3.0e-6        # s per determinant (one Davidson solution incl. setup)
_C_TRANS = 2.5e-10        # s per nao^4 ncas^2
_N_CASSCF = 40            # CASCI equivalents of one CASSCF


def cas_seconds(n_det: int, nao: int, ncas: int, casci: bool, nroots: int = 1) -> float:
    """Expected run time in seconds on the calibration machine (no safety factor)."""
    roots = max(1, int(nroots))
    one = 0.01 + _C_DET_CI * n_det * (1 + 0.6 * (roots - 1)) + _C_TRANS * nao ** 4 * ncas ** 2
    return 0.3 + one if casci else 0.5 + _N_CASSCF * one


def occupation_pattern(stra: int, strb: int, ncas: int) -> str:
    """'2 2 ↑ ↓ 0 0' from alpha / beta occupation bit strings (bit k = active orbital k)."""
    out = []
    for k in range(ncas):
        a = (stra >> k) & 1
        b = (strb >> k) & 1
        out.append("2" if a and b else "↑" if a else "↓" if b else "0")
    return " ".join(out)


def reference_occupations(ncas: int, na: int, nb: int):
    """Occupations of the single-determinant reference: 2 … 2, 1 … 1, 0 … 0."""
    return [2.0] * nb + [1.0] * (na - nb) + [0.0] * (ncas - na)


def interpretation(natural, ncas, na, nb, averaged=0):
    """One or two sentences that read the natural occupations of this result.

    ``averaged`` = number of states of a state-averaged CASSCF (0: one state)."""
    occ = [n["occupation"] for n in natural]
    ref = reference_occupations(ncas, na, nb)
    dev = [abs(o - r) for o, r in zip(occ, ref)]
    if not occ:
        return ""
    if averaged:
        k = max(range(len(occ)), key=lambda i: dev[i])
        return tr(f"これは {averaged} 状態の平均の密度の占有数です（いちばん 2，1，0 から離れたもので "
                  f"{natural[k]['label'] or 'NO'} の {occ[k]:.2f}）．励起状態も含むので，1 つの状態の多配置性を表す"
                  "値ではありません．各状態の電子配置は下の表を見てください．",
                  f"These are the occupation numbers of the density averaged over {averaged} states (the farthest from "
                  f"2, 1 or 0 is {occ[k]:.2f} for {natural[k]['label'] or 'NO'}). The average includes excited states, so "
                  "the numbers do not show the multiconfigurational character of a single state. See the table below for "
                  "the configurations of each state.")
    worst = max(range(len(occ)), key=lambda k: dev[k])

    def lab(k):
        return natural[k]["label"] or f"NO {k + 1}"

    def listed(ks):
        """'1b2u の 1.87，1e2u（2 つ）の 0.13' / '1.87 for 1b2u, 0.13 for 1e2u (2 orbitals)': a degenerate set (same label, same value) once."""
        seen, parts = [], []
        for k in sorted(ks):
            key = (natural[k]["label"], round(occ[k], 2))
            if natural[k]["label"] and key in seen:
                continue
            seen.append(key)
            n = sum(1 for j in range(len(occ)) if natural[j]["label"] and natural[j]["label"] == natural[k]["label"]
                    and abs(occ[j] - occ[k]) < 0.005)
            parts.append(tr(f"{lab(k)}{f'（{n} つ）' if n > 1 else ''} の {occ[k]:.2f}",
                            f"{occ[k]:.2f} for {lab(k)}{f' ({n} orbitals)' if n > 1 else ''}"))
        return tr("，", ", ").join(parts)

    if dev[worst] < 0.1:
        return tr(f"占有数はどれも 2，1，0 のどれかに近く（いちばん離れたものでも {lab(worst)} の {occ[worst]:.2f}），"
                  "HF の 1 つの電子配置でほぼ表せる状態です（静的相関は小さい）．",
                  f"Every occupation number is close to 2, 1 or 0 (the farthest is {occ[worst]:.2f} for {lab(worst)}), so "
                  "the single HF configuration describes this state well (little static correlation).")
    if na == nb:
        near1 = [k for k, o in enumerate(occ) if abs(o - 1.0) < 0.3]
        if len(near1) >= 2:
            a, b = near1[0], near1[-1]
            if natural[a]["label"] and natural[a]["label"] == natural[b]["label"]:
                return tr(f"縮退した {lab(a)} の 2 つの軌道に電子が 1 個ずつ入っています（占有数 {occ[a]:.2f}，{occ[b]:.2f}）．"
                          "ビラジカル的な状態で，1 つの電子配置では表せません（縮退した軌道なので，占有数の分かれ方は"
                          "計算した状態が縮退した状態のどの成分かによっても変わります）．",
                          f"The two orbitals of the degenerate {lab(a)} set hold one electron each (occupation numbers "
                          f"{occ[a]:.2f} and {occ[b]:.2f}). The state is like a diradical, and a single configuration "
                          "cannot describe it (because the orbitals are degenerate, the occupation numbers also depend on "
                          "which component of a degenerate state was calculated).")
            return tr(f"占有数 {occ[a]:.2f}（{lab(a)}）と {occ[b]:.2f}（{lab(b)}）：2 つの軌道に電子が 1 個ずつ入った"
                      "ビラジカルの状態です．1 つの電子配置では表せません（強い多配置性）．",
                      f"Occupation numbers {occ[a]:.2f} ({lab(a)}) and {occ[b]:.2f} ({lab(b)}): a diradical with one "
                      "electron in each of two orbitals. A single configuration cannot describe this state (strong "
                      "multiconfigurational character).")
    order = sorted(range(len(occ)), key=lambda k: -dev[k])[:2]
    pairs = listed(order)
    if dev[worst] < 0.5:
        return tr(f"占有数が 2 や 0 から離れた軌道があります（{pairs}）．いくつかの電子配置が混ざった状態です"
                  "（2 や 0 から離れるほど多配置性が強い）．",
                  f"Some occupation numbers differ from 2 and 0 ({pairs}). Several configurations are mixed in this state "
                  "(the farther from 2 and 0, the stronger the multiconfigurational character).")
    return tr(f"占有数が 2 や 0 から大きく離れています（{pairs}）．1 つの電子配置では表せない，"
              "強い多配置性をもつ状態です．",
              f"Some occupation numbers are far from 2 and 0 ({pairs}). A single configuration cannot describe this state; "
              "it has strong multiconfigurational character.")


def diff_explanation(casci, nroots, spin, ref_kind, ref_spin, e_diff_ha, dispersion=False):
    """Sentence(s) that say what ΔE = E(CAS) − E(HF) compares, true for this run."""
    ref = "ROHF" if ref_kind == "rohf" else "RHF"
    mult = {0: Text("一重項", "singlet"), 1: Text("二重項", "doublet"), 2: Text("三重項", "triplet"),
            3: Text("四重項", "quartet"), 4: Text("五重項", "quintet")}
    if spin != ref_spin:
        txt = tr(f"参照の {ref} は 2S = {ref_spin}（{mult.get(ref_spin, f'2S={ref_spin}')}）の状態，CAS は 2S = {spin}"
                 f"（{mult.get(spin, f'2S={spin}')}）の状態です．この差はスピン状態の違うもののエネルギー差で，"
                 "静的相関による安定化だけを表す値ではありません．",
                 f"The reference {ref} is a 2S = {ref_spin} ({mult.get(ref_spin, f'2S={ref_spin}')}) state and the CAS is a "
                 f"2S = {spin} ({mult.get(spin, f'2S={spin}')}) state. The difference is an energy difference between "
                 "different spin states, not only the stabilization by static correlation.")
    elif e_diff_ha > 1e-8:
        txt = tr("CAS のエネルギーが HF より高くなっています．活性空間や状態の選び方を確かめてください．",
                 "The CAS energy is higher than the HF energy. Check the choice of the active space and of the states.")
    elif nroots > 1 and not casci:
        txt = tr(f"{nroots} 状態の平均で最適化した軌道を使った基底状態と，{ref} とのエネルギー差です．"
                 "軌道を基底状態だけで最適化した CASSCF より少し高くなります．活性空間の中だけでは表せない電子相関（動的相関）は含みません．",
                 f"it is the energy of the ground state, with orbitals optimized for the average of {nroots} states, minus the "
                 f"{ref} energy. The ground state lies slightly higher than in a CASSCF whose orbitals are optimized for the "
                 "ground state alone. Correlation beyond the active space (dynamic correlation) is not included.")
    elif casci:
        txt = tr(f"① の {ref} の軌道のまま（軌道を最適化せずに），活性空間の中で電子配置を混ぜたことによる安定化です"
                 "（静的相関の一部）．活性空間の中だけでは表せない電子相関（動的相関）は含みません．",
                 f"it is the stabilization from mixing configurations inside the active space with the {ref} orbitals of ① as "
                 "they are, without optimizing them (a part of the static correlation). Correlation beyond the active space "
                 "(dynamic correlation) is not included.")
    else:
        txt = tr("選んだ活性空間の中でいくつかの電子配置が混ざること（静的相関）による安定化です．活性空間の中だけでは表せない電子相関"
                 "（動的相関）は含まないので，電子相関エネルギー全体ではありません．",
                 "it is the stabilization from mixing several configurations inside the chosen active space (static "
                 "correlation). Correlation beyond the active space (dynamic correlation) is not included, so it is not the "
                 "whole electron correlation energy.")
    if dispersion:
        txt += tr("どちらのエネルギーにも分散力補正は含めていません．", " Neither energy includes the dispersion correction.")
    return tr("この差について：", "About this difference: ") + txt


def active_overlap(S, C_sel, C_act):
    """Singular values (ascending) of C_selᵀ S C_act: all 1 when the final active space spans
    exactly the selected orbitals."""
    M = np.asarray(C_sel).T @ np.asarray(S) @ np.asarray(C_act)
    return np.sort(np.linalg.svd(M, compute_uv=False))


def swapped_orbitals(S, C_scf, selected, C_act, thresh=0.5):
    """(left, entered): 1-based SCF indices that left the active space (projection onto the final
    active space < thresh) and outside SCF orbitals that came in (projection > thresh)."""
    C = np.asarray(C_scf)
    Q = C.T @ np.asarray(S) @ np.asarray(C_act)          # nmo x ncas
    w = np.einsum("ik,ik->i", Q, Q)
    sel = {int(i) for i in selected}
    left = [i for i in sorted(sel) if w[i - 1] < thresh]
    entered = [int(i) + 1 for i in np.argsort(-w) if (int(i) + 1) not in sel and w[i] > thresh]
    return left, sorted(entered)


def irrep_part(label) -> str:
    """'3σu' -> 'σu', '1e1g' -> 'e1g' (the label without its number); '' for a blank label."""
    import re
    m = re.match(r"^\d+(.+)$", str(label or ""))
    return m.group(1) if m else ""


def symmetry_problems(natural, tol=0.005):
    """Signs of a symmetry-broken active space: blank labels, degenerate sets that are not complete,
    or whose members have different occupations. Returns a list of short phrases."""
    out = []
    blank = [n["index"] for n in natural if not n.get("label")]
    if blank:
        out.append(tr(f"ラベルを決められない自然軌道（MO {', '.join(map(str, blank))}）があります",
                      f"natural orbitals without a symmetry label: MO {', '.join(map(str, blank))}"))
    sets = {}
    for n in natural:
        if n.get("label") and degenerate_dim(n["label"]) > 1:
            sets.setdefault(n["label"], []).append(n["occupation"])
    for lab, occs in sets.items():
        d = degenerate_dim(lab)
        if len(occs) % d:
            out.append(tr(f"縮退した {lab} の組が欠けています（{len(occs)} 個）",
                          f"the degenerate {lab} set is incomplete ({len(occs)} {plural(len(occs), 'orbital', 'orbitals')})"))
        elif max(occs) - min(occs) > tol:
            out.append(tr(f"縮退した {lab} の占有数がそろっていません（{', '.join(f'{o:.3f}' for o in occs)}）",
                          f"unequal occupation numbers in the degenerate {lab} set ({', '.join(f'{o:.3f}' for o in occs)})"))
    return out


def degenerate_cut(e_roots, nroots, tol=1e-5):
    """With energies of more roots than requested: (multiplicity, suggested nroots) when the last
    requested root belongs to a degenerate level that continues above it, else None."""
    e = [float(x) for x in e_roots]
    if nroots < 1 or len(e) <= nroots:
        return None
    if abs(e[nroots] - e[nroots - 1]) >= tol:
        return None
    lo = nroots - 1
    while lo > 0 and abs(e[lo] - e[lo - 1]) < tol:
        lo -= 1
    hi = nroots
    while hi + 1 < len(e) and abs(e[hi + 1] - e[hi]) < tol:
        hi += 1
    return hi - lo + 1, hi + 1


def csv_text(res) -> str:
    """CSV of a casscf result (energies, natural orbitals, configurations, states)."""
    def q(s):
        s = str(s)
        return '"' + s.replace('"', '""') + '"' if any(c in s for c in ',"\n') else s

    method = "CASCI" if res.get("casci") else "CASSCF"
    na, nb = res["nelecas"]
    L = [f"# {method}({na + nb},{res['ncas']}) 2S={res['spin']} n_det={res['n_det']} converged={str(res['converged']).lower()}",
         "section,quantity,E_Ha,E_eV",
         f"energy,HF,{res['e_hf_ha']:.10f},{res['e_hf_ev']:.6f}",
         f"energy,{method},{res['e_cas_ha']:.10f},{res['e_cas_ev']:.6f}",
         f"energy,difference,{res['e_cas_ha'] - res['e_hf_ha']:.10f},{res['e_diff_ev']:.6f}",
         "",
         "section,mo_index,label,occupation"]
    for n in res["natural"]:
        L.append(f"natural,{n['index']},{q(n['label'])},{n['occupation']:.6f}")
    L += ["", "section,state,rank,pattern,weight_percent,coefficient"]
    for s in res.get("states") or [{"state": 0, "configurations": res["configurations"]}]:
        for k, c in enumerate(s["configurations"]):
            L.append(f"configuration,{s['state']},{k + 1},{q(c['pattern'])},{100 * c['weight']:.3f},{c['coefficient']:.6f}")
    if len(res.get("states") or []) > 1:
        L += ["", "section,state,E_Ha,E_eV,excitation_eV,S2"]
        for s in res["states"]:
            L.append(f"state,{s['state']},{s['e_ha']:.10f},{s['e_ev']:.6f},{s['excitation_ev']:.6f},{s['s2']:.6f}")
    return "\n".join(L) + "\n"


# ------------------------------------------------- π orbitals (server side)

def molecular_plane(coords, tol=0.01):
    """Unit normal of the plane holding every atom (max distance < tol Å), or None.

    None also for fewer than 3 atoms and for linear molecules."""
    X = np.asarray(coords, float)
    if len(X) < 3:
        return None
    Xc = X - X.mean(axis=0)
    _, s, vt = np.linalg.svd(Xc)
    if s[1] < 0.1:            # linear: no unique plane
        return None
    n = vt[2]
    if np.max(np.abs(Xc @ n)) > tol:
        return None
    return n / np.linalg.norm(n)


def pi_selection(mol, sym, symbols, coords, mo_coeff, mo_occ, mo_energy_ev, homo_ev):
    """1-based indices of the valence π orbitals (antisymmetric under the molecular plane)
    for the preset 「π 軌道」, or (None, reason).

    Offered only for a planar non-linear molecule of the elements H–Ar whose point group
    contains the reflection through the molecular plane. Valence π: one per non-H atom
    (its p orbital perpendicular to the plane): every occupied π orbital above
    HOMO − 60 eV, filled up with the lowest empty π orbitals.
    """
    from . import symmetry
    from pyscf.data.elements import charge as z_of
    if any(z_of(s) > 18 for s in symbols):
        return None, tr("第 4 周期以降の元素を含むので，π 軌道を自動では選びません．",
                        "The π orbitals are not chosen automatically for molecules with elements of period 4 or higher.")
    n = molecular_plane(coords)
    if n is None:
        return None, tr("平面分子ではないので，π 軌道を自動では選べません．",
                        "The π orbitals cannot be chosen automatically, because the molecule is not planar.")
    if sym.get("kind") != "table":
        return None, tr("点群が分子面の鏡映を含まないので，π 軌道を自動では選べません．",
                        "The π orbitals cannot be chosen automatically, because the point group does not contain the "
                        "reflection in the molecular plane.")
    R = np.eye(3) - 2.0 * np.outer(n, n)
    ops = [np.asarray(o, float) for o in sym["ops"]]
    k = next((i for i, o in enumerate(ops) if np.allclose(o, R, atol=1e-6)), None)
    if k is None:
        return None, tr("点群が分子面の鏡映を含まないので，π 軌道を自動では選べません．",
                        "The π orbitals cannot be chosen automatically, because the point group does not contain the "
                        "reflection in the molecular plane.")
    S, G = symmetry.ao_representations(mol, sym)
    C = np.asarray(mo_coeff)
    parity = np.einsum("pi,pq,qi->i", C, S @ G[k], C)
    occ = np.asarray(mo_occ, float)
    e = np.asarray(mo_energy_ev, float)
    n_pi = sum(1 for s in symbols if z_of(s) > 2)
    is_pi = parity < -0.9
    occ_pi = [i for i in range(len(occ)) if is_pi[i] and occ[i] > 0.5 and e[i] >= homo_ev - 60.0]
    virt_pi = [i for i in range(len(occ)) if is_pi[i] and occ[i] <= 0.5]
    if not occ_pi:
        return None, tr("電子の入った π 軌道がありません．", "There is no occupied π orbital.")
    if len(occ_pi) >= n_pi:
        return None, tr("π 軌道の数を決められません．", "The number of π orbitals cannot be determined.")
    chosen = occ_pi + sorted(virt_pi, key=lambda i: e[i])[:n_pi - len(occ_pi)]
    return sorted(i + 1 for i in chosen), ""


# ----------------------------------------------------------------- worker

def rebuild_mf(mol, kind, mo_coeff, mo_energy, mo_occ):
    """RHF / ROHF object with the stored orbitals (no new SCF); e_tot from their density."""
    from pyscf import scf
    mf = (scf.ROHF if kind == "rohf" else scf.RHF)(mol)
    mf.verbose = 0
    mf.mo_coeff = np.asarray(mo_coeff, float)
    mf.mo_energy = np.asarray(mo_energy, float)
    mf.mo_occ = np.asarray(mo_occ, float)
    dm = mf.make_rdm1()
    mf.e_tot = float(mf.energy_tot(dm))
    mf.converged = True
    return mf


def natural_labels(mol, sym, mo_coeff, mo_energy, mo_occ, ncore, ncas):
    """Irrep labels of the CASSCF orbitals; in the active block the energies are replaced
    by −occupation so that degenerate natural orbitals form one set (scout trick)."""
    from . import symmetry
    e = np.asarray(mo_energy, float).copy()
    a0, a1 = ncore, ncore + ncas
    # keep the order core < active < virtual for the numbering ('3σg' …)
    e[:a0] = e[:a0] - 1000.0
    e[a0:a1] = -np.asarray(mo_occ, float)[a0:a1]
    e[a1:] = e[a1:] + 1000.0
    return symmetry.mo_labels(mol, sym, mo_coeff, e)


def _configurations(fcisolver, ci, ncas, nelecas, tol=WEIGHT_MIN):
    from pyscf import fci
    out = []
    for c, sa, sb in fci.addons.large_ci(ci, ncas, nelecas, tol=math.sqrt(tol) * 0.999, return_strs=True):
        w = float(c) ** 2
        if w >= tol:
            out.append({"pattern": occupation_pattern(int(sa, 2), int(sb, 2), ncas), "weight": w,
                        "coefficient": float(c)})
    out.sort(key=lambda x: -x["weight"])
    return out


def run(payload, emit=_noop):
    """Worker: returns (result dict for the API, arrays dict for session.store)."""
    from pyscf import fci, mcscf
    from . import calc, options

    t0 = time.perf_counter()
    symbols, coords, settings = payload["symbols"], payload["coords"], payload["settings"]
    sym = payload.get("sym") or {}
    kind = options.resolve_method(settings)
    casci = bool(payload["casci"])
    nroots = int(payload["nroots"])
    space = payload["space"]
    ncas, (na, nb) = space["ncas"], space["nelecas"]
    method = "CASCI" if casci else "CASSCF"
    mol = calc.build_mol(symbols, coords, settings)
    emit("stage", text=tr("① の軌道から HF の状態を組み立てています…", "Building the HF state from the orbitals of ①…"))
    mf = rebuild_mf(mol, kind, payload["mo_coeff"], payload["mo_energy"], payload["mo_occ"])
    e_ref = payload.get("e_hf_ha")
    notes = []
    if e_ref is not None:
        d = abs(mf.e_tot - e_ref)
        emit("log", text=f"rebuilt {kind} energy {mf.e_tot:.10f} Ha, stored {e_ref:.10f} Ha, |diff| = {d:.2e}")
        if d > ENERGY_CHECK_HA and not payload.get("energy_offset_expected"):
            raise CasError("orbital_mismatch",
                           tr("保存されている ① の軌道からエネルギーを再現できませんでした．もう一度 ① を計算してください．",
                              "The energy could not be reproduced from the stored orbitals of ①. Run ① again."),
                           f"|E(rebuilt) - E(stored)| = {d:.3e} Ha")
    cls = mcscf.CASCI if casci else mcscf.CASSCF
    mc = cls(mf, ncas, (na, nb))
    mc.verbose = 0
    mc.natorb = True
    S = (na - nb) / 2.0
    # spin penalty: with several roots it must lift other spin states above the
    # highest wanted root (excitations of 10-15 eV occur in small active spaces)
    mc.fix_spin_(shift=0.2 if nroots == 1 else 1.0, ss=S * (S + 1))
    if nroots > 1:
        if casci:
            mc.fcisolver.nroots = nroots
        else:
            mc = mc.state_average_([1.0 / nroots] * nroots)
            mc.natorb = True
    mo = mc.sort_mo(space["active"], base=1)
    n_det = n_determinants(ncas, na, nb)
    label = f"{method}({na + nb},{ncas})"
    warnings = []
    cut = None
    if nroots > 1 and n_det > nroots:
        # does the last requested state belong to a degenerate level that the run would cut?
        # (CASCI with a few more roots on the SCF orbitals; cheap next to the CASSCF)
        emit("stage", text=tr("縮退した状態を確かめています…", "Checking for degenerate states…"))
        pre = mcscf.CASCI(mf, ncas, (na, nb))
        pre.verbose = 0
        pre.fix_spin_(shift=1.0, ss=S * (S + 1))
        pre.fcisolver.nroots = min(nroots + 3, n_det)
        pre.kernel(mo)
        cut = degenerate_cut(np.atleast_1d(pre.e_tot), nroots)
        if cut:
            m, n_ok = cut
            what = tr("状態平均では縮退した組の一部だけを平均するので，自然軌道の占有数やラベルの対称性が崩れます．",
                      "The average then covers only a part of the degenerate set, which breaks the symmetry of the occupation "
                      "numbers and labels of the natural orbitals. ") if not casci \
                else tr("表にはその準位の一部の成分だけが入っています．", "The table shows only some components of that level. ")
            hint = tr(f"状態の数を {n_ok} にしてください．", f"Set the number of states to {n_ok}.") if n_ok <= MAX_ROOTS else \
                tr(f"状態の数を {max(1, n_ok - m)} にして，縮退した準位を含めないようにしてください．",
                   f"Set the number of states to {max(1, n_ok - m)} to leave the degenerate level out.")
            warnings.append(tr(f"{nroots} 番目の状態は，{m} 重に縮退した準位の一部です．{what}{hint}",
                               f"State {nroots} is part of a {m}-fold degenerate level. {what}{hint}"))
    emit("stage", text=tr(
        f"{label} を計算中…（行列式 {n_det:,} 個{'，' + str(nroots) + ' 状態の平均' if nroots > 1 and not casci else ''}）",
        f"Calculating {label}… ({n_det:,} {plural(n_det, 'determinant', 'determinants')}"
        f"{', average of ' + str(nroots) + ' states' if nroots > 1 and not casci else ''})"))
    macro = {"n": 0, "emitted": 0, "last": None}

    def cb(envs):
        # PySCF calls back after every micro and every macro iteration: report the energy each
        # time it changes (start, then the end of each macro iteration)
        im = envs.get("imacro")
        if isinstance(im, int):
            macro["n"] = max(macro["n"], im + 1)
        e = envs.get("e_tot")
        if e is None:
            return
        e = float(np.mean(e))
        if macro["last"] is not None and abs(e - macro["last"]) < 1e-12:
            return
        macro["last"] = e
        macro["emitted"] += 1
        emit("cas_iter", cycle=macro["emitted"], e_tot_ha=e)
        emit("progress", fraction=min(0.95, macro["n"] / 30.0), text=tr(f"マクロ反復 {macro['n']} 回目", f"Macro iteration {macro['n']}"))

    if not casci:
        mc.callback = cb
    mc.kernel(mo)
    converged = bool(getattr(mc, "converged", True)) if not casci else True
    emit("log", text=f"{label}: E = {np.atleast_1d(mc.e_tot)[0]:.10f} Ha, macro iterations {macro['n']}, "
                     f"converged = {converged}")
    emit("stage", text=tr("自然軌道と電子配置を調べています…", "Analyzing the natural orbitals and configurations…"))
    ci_list = mc.ci if isinstance(mc.ci, (list, tuple)) else [mc.ci]
    if casci and nroots > 1:
        e_states = [float(x) for x in np.atleast_1d(mc.e_tot)]
    elif nroots > 1:
        e_states = [float(x) for x in mc.e_states]
    else:
        e_states = [float(np.atleast_1d(mc.e_tot)[0])]
    ncore = mc.ncore
    occ_all = np.asarray(mc.mo_occ, float)
    occ_act = occ_all[ncore:ncore + ncas]
    irr, lab, note = natural_labels(mol, sym, mc.mo_coeff, mc.mo_energy, occ_all, ncore, ncas)
    if note:
        notes.append(note)
    natural = []
    for k in range(ncas):
        i = ncore + k
        natural.append({"index": i + 1, "occupation": float(occ_act[k]), "label": lab[i], "irrep": irr[i],
                        "label_html": _label_html(lab[i])})
    # did the orbital optimisation keep the selected orbitals?
    all_labels = {int(k): v for k, v in (payload.get("labels") or {}).items()}
    swap = None
    if not casci:
        Sao = mol.intor_symmetric("int1e_ovlp")
        sel0 = np.asarray(space["active"]) - 1
        sv = active_overlap(Sao, mf.mo_coeff[:, sel0], mc.mo_coeff[:, ncore:ncore + ncas])
        if sv[0] < 0.9:
            left, entered = swapped_orbitals(Sao, mf.mo_coeff, space["active"], mc.mo_coeff[:, ncore:ncore + ncas])
            swap = {"min_overlap": float(sv[0]), "left": left, "entered": entered}

            def names(ix):
                return tr("，", ", ").join(tr(f"{all_labels.get(i) or 'MO'}（MO {i}）", f"{all_labels.get(i) or 'MO'} (MO {i})")
                                           for i in ix)
            irr_l = sorted(irrep_part(all_labels.get(i)) for i in left)
            irr_e = sorted(irrep_part(all_labels.get(i)) for i in entered)
            same_sym = irr_l == irr_e and all(irr_l)
            swap["same_symmetry"] = bool(same_sym or not (left or entered))
            if same_sym or not (left or entered):
                # the usual relaxation: an empty canonical orbital is replaced by a more compact one of the
                # same symmetry (the occupations still read as before): information, not a warning
                if left:
                    empty = all(float(mf.mo_occ[i - 1]) < 0.5 for i in left)
                    notes.append(tr(f"軌道の最適化で活性空間の軌道の形が変わりました（{names(left)}は，同じ対称性の "
                                    f"{names(entered)}に近い形の軌道に変わりました）．",
                                    f"The orbital optimization changed the shape of the active orbitals ({names(left)} changed "
                                    f"into a shape close to {names(entered)}, of the same symmetry). ")
                                 + (tr("空の軌道ではよくあることです．", "This is common for virtual orbitals. ") if empty else "")
                                 + tr("自然軌道のラベルは最適化後の軌道のものです．",
                                      "The labels of the natural orbitals are those of the optimized orbitals."))
                else:
                    notes.append(tr(f"軌道の最適化で活性空間の軌道の形がかなり変わりました（選んだ軌道との重なりの最小値 "
                                    f"{sv[0]:.2f}）．自然軌道のラベルは最適化後の軌道のものです．",
                                    "The orbital optimization changed the shape of the active orbitals considerably (smallest "
                                    f"overlap with the chosen orbitals: {sv[0]:.2f}). The labels of the natural orbitals are "
                                    "those of the optimized orbitals."))
            elif left or entered:
                what = (tr(f"{names(left)}が抜け，{names(entered)}が入りました", f"out: {names(left)}; in: {names(entered)}")
                        if left and entered else
                        tr(f"{names(left)}が抜けました", f"out: {names(left)}") if left else
                        tr(f"{names(entered)}が入りました", f"in: {names(entered)}"))
                warnings.append(tr(
                    f"軌道の最適化の途中で活性空間の軌道が入れ替わりました（{what}）．下の自然軌道は，選んだ軌道とは同じではありません．縮退した組（殻）を丸ごと選ぶ，"
                    "HOMO 側と LUMO 側の軌道の数をそろえる，平面分子なら「π 軌道」で選ぶ，"
                    "または「軌道は最適化しない（CASCI）」で計算する，を試してください．",
                    f"Orbitals of the active space were exchanged during the orbital optimization ({what}). The natural orbitals "
                    "below are not the same as the orbitals you chose. Try one of these: choose complete degenerate sets "
                    "(shells); choose equal numbers of orbitals on the HOMO side and the LUMO side; for a planar molecule, use "
                    '"π orbitals"; or calculate with "Do not optimize the orbitals (CASCI)".'))
    sym_prob = symmetry_problems(natural) if (sym.get("kind") not in (None, "", "c1")) else []
    if sym_prob and not cut:
        warnings.append(tr("自然軌道の対称性がそろっていません（", "The natural orbitals do not have the full symmetry of the molecule (")
                        + tr("；", "; ").join(sym_prob)
                        + tr("）．計算が対称性の崩れた解に"
                             "収束したか，計算した状態そのものが縮退していて（Π 状態など）その 1 つの成分を表しています．",
                             "). Either the calculation converged to a solution with broken symmetry, or the calculated state is "
                             "itself degenerate (such as a Π state) and this is one of its components.")
                        + ("" if casci else tr("縮退した組を丸ごと選んだ釣り合いのとれた活性空間か，CASCI を試してください．",
                                               " Try a balanced active space made of complete degenerate sets, or CASCI.")))
    states = []
    for s, (e, civec) in enumerate(zip(e_states, ci_list)):
        ss, _ = fci.spin_op.spin_square0(civec, ncas, (na, nb))
        states.append({"state": s, "e_ha": e, "e_ev": e * HARTREE_TO_EV,
                       "excitation_ev": (e - e_states[0]) * HARTREE_TO_EV, "s2": float(ss),
                       "configurations": _configurations(mc.fcisolver, civec, ncas, (na, nb))})
    e_hf = float(mf.e_tot)
    e_cas = e_states[0]
    ss0 = states[0]["s2"]
    if not converged:
        notes.append(tr(f"{method} の反復が収束しませんでした．結果は参考値です．",
                        f"The {method} iterations did not converge. Use the results only as a rough guide."))
    if nroots > 1 and not casci:
        notes.append(tr(f"{nroots} 状態の平均で軌道を最適化しました（state-averaged CASSCF）．自然軌道は平均の密度のものです．",
                        f"The orbitals were optimized for the average of {nroots} states (state-averaged CASSCF). The natural "
                        "orbitals are those of the averaged density."))
    if abs(ss0 - S * (S + 1)) > 0.01:
        notes.append(tr(f"⟨S²⟩ = {ss0:.3f} が目標の {S * (S + 1):.2f} からずれています．",
                        f"⟨S²⟩ = {ss0:.3f} deviates from the expected {S * (S + 1):.2f}."))
    active_scf = [{"mo_index": i, "label": all_labels.get(int(i), "")} for i in space["active"]]
    ref_spin = int(settings.get("spin", 0) or 0)
    interp = interpretation(natural, ncas, na, nb, averaged=nroots if (nroots > 1 and not casci) else 0)
    if swap and not swap["same_symmetry"]:
        interp += tr("（ただし活性空間の軌道が入れ替わっているので，選んだ軌道についての読み方ではありません．）",
                     " (However, orbitals of the active space were exchanged, so this does not describe the orbitals you chose.)")
    res = {
        "casci": casci, "method": method, "ncas": ncas, "nelecas": [na, nb], "spin": int(na - nb),
        "nroots": nroots, "n_det": n_det, "converged": converged, "macro_iterations": macro["n"],
        "e_hf_ha": e_hf, "e_hf_ev": e_hf * HARTREE_TO_EV,
        "e_cas_ha": e_cas, "e_cas_ev": e_cas * HARTREE_TO_EV,
        "e_diff_ev": (e_cas - e_hf) * HARTREE_TO_EV, "e_diff_ha": e_cas - e_hf,
        "e_average_ha": float(np.mean(e_states)) if nroots > 1 else None,
        "s2": ss0, "active": active_scf, "ncore": ncore, "natural": natural,
        "configurations": states[0]["configurations"], "states": states,
        "interpretation": interp,
        "reference": "ROHF" if kind == "rohf" else "RHF", "reference_spin": ref_spin,
        "diff_note": diff_explanation(casci, nroots, int(na - nb), kind, ref_spin, e_cas - e_hf,
                                      dispersion=bool(payload.get("dispersion"))),
        "warning": "\n".join(warnings), "swap": swap, "symmetry_problems": sym_prob,
        "degenerate_cut": {"multiplicity": cut[0], "suggested_nroots": cut[1]} if cut else None,
        "note": " ".join(notes), "settings": dict(settings),
        "timing_s": round(time.perf_counter() - t0, 3),
    }
    arrays = {"no_coeff": np.asarray(mc.mo_coeff[:, ncore:ncore + ncas], float).copy(),
              "mo_coeff": np.asarray(mc.mo_coeff, float).copy()}      # all CASSCF orbitals (tests)
    return res, arrays


def _label_html(label):
    """'3σg' -> '3σ<sub>g</sub>', '1b2g' -> '1b<sub>2g</sub>' (lower-case orbital labels)."""
    import re
    if not label:
        return ""
    m = re.match(r"^(\d+)([a-zσπδφ])(.*)$", label)
    if not m:
        return label
    num, head, rest = m.groups()
    sub = re.match(r"^([0-9]*[gu]?)('*|\"?)([+-]?)$", rest)
    if not sub:
        return label
    s, prime, sign = sub.groups()
    out = f"{num}{head}"
    if s:
        out += f"<sub>{s}</sub>"
    if prime:
        out += prime.replace("''", "″").replace('"', "″").replace("'", "′")
    if sign:
        out += f"<sup>{sign}</sup>"
    return out
