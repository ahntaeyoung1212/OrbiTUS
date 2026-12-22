"""CrystOD's quantitative MO diagram (``crystod.mol.PyscfDiagram``) as an HTML string.

PyscfDiagram runs three restricted SCF calculations (molecule, left
fragment, right fragment) in the AO space of the whole molecule and writes a
standalone interactive HTML page. It raises ``SystemExit`` on bad input, so
every call is wrapped with ``except BaseException``.

Default fragments (the API lets the student give both formulas):

1. the heaviest element that occurs exactly once is the right fragment
   ("O" of H2O, "N" of NH3, "C" of CH4, "S" of SF6, "O" of H2CO), the rest
   is the left fragment;
2. otherwise, with two elements: one element per fragment ("H6" | "C6" for
   benzene, "H4" | "C2" for ethylene);
3. otherwise, a homonuclear molecule with an even number of atoms is cut in
   half ("N" | "N");
4. otherwise no guess: the student is asked to give the fragments.
"""

from __future__ import annotations

import os
import re
import tempfile

from ..i18n import Text, tr
from . import xyzio


class DiagramError(Exception):
    def __init__(self, code, message, detail=""):
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail


def _counts(symbols):
    c = {}
    for s in symbols:
        c[s] = c.get(s, 0) + 1
    return c


def _fmt(counts):
    # H first for ligand-like fragments ("H2", "H3"), otherwise alphabetical
    keys = sorted(counts, key=lambda k: (k != "C", k != "H", k))
    return "".join(f"{k}{counts[k] if counts[k] > 1 else ''}" for k in keys if counts[k] > 0)


def parse_formula(spec: str):
    spec = spec.strip()
    counts, pos = {}, 0
    for m in re.finditer(r"([A-Z][a-z]?)(\d*)", spec):
        if m.start() != pos:
            break
        counts[m.group(1)] = counts.get(m.group(1), 0) + int(m.group(2) or 1)
        pos = m.end()
    if pos != len(spec) or not counts:
        raise DiagramError("bad_fragment", tr(f"フラグメント「{spec}」を化学式として読めません（例: H2，CH3，O）．",
                                                 f"The fragment '{spec}' cannot be read as a chemical formula (e.g. H2, CH3, O)."))
    return counts


def default_fragments(symbols):
    """(left, right) formulas, or None when no sensible split can be guessed."""
    c = _counts(symbols)
    unique = [s for s in c if c[s] == 1]
    if len(symbols) >= 2 and unique:
        right = max(unique, key=lambda s: xyzio.Z_OF[s])
        rest = dict(c)
        rest[right] -= 1
        return _fmt(rest), right
    if len(c) == 2:
        a, b = sorted(c, key=lambda s: xyzio.Z_OF[s])
        return _fmt({a: c[a]}), _fmt({b: c[b]})
    if len(c) == 1:
        (el, n), = c.items()
        if n % 2 == 0:
            half = _fmt({el: n // 2})
            return half, half
    return None


def check_fragments(symbols, left, right):
    lc, rc = parse_formula(left), parse_formula(right)
    total = _counts(symbols)
    comb = {k: lc.get(k, 0) + rc.get(k, 0) for k in set(lc) | set(rc)}
    if comb != total:
        raise DiagramError("bad_fragment",
                           tr(f"フラグメント {left} と {right} を合わせても分子（{xyzio.display_formula(symbols)}）になりません．"
                              "左右の化学式の原子数の合計が分子と一致するようにしてください．",
                              f"The fragments {left} and {right} together do not give the molecule ({xyzio.display_formula(symbols)}). "
                              "The atoms of the left and right formulas must add up to the molecule."))


SYMMETRY_MESSAGE = Text("この構造では分子軌道ダイアグラムを描けません．図を描くライブラリ（CrystOD）が内部で点群を判定すると，"
                        "点群 {name} という名前と，見つかった対称操作の数（{n} 個，{name} なら {order} 個）が食い違うためです．"
                        "既約表現のラベルつきの軌道エネルギーは「① エネルギー準位を計算」の図で見られます．",
                        "The MO diagram cannot be drawn for this structure. When the library that draws it (CrystOD) determines "
                        "the point group, the name {name} does not agree with the number of symmetry operations it finds "
                        "({n}; {name} has {order}). The orbital energies with labels of the irreducible representations are "
                        "shown in the diagram of \"① Calculate energy levels\".")
BOTH_FRAGMENTS_MESSAGE = Text("左右のフラグメントは両方とも指定するか，両方とも空にしてください．",
                              "Give both the left and the right fragment, or leave both empty.")
NO_GUESS_MESSAGE = Text("フラグメントの分け方を自動では決められません．左右のフラグメントを化学式で指定してください（例: 左 CH3，右 OH）．",
                        "The molecule cannot be split into fragments automatically. Give the left and right fragments as "
                        "chemical formulas (e.g. left CH3, right OH).")


def _write_crystod_input(path, symbols, coords, tolerance):
    """The XYZ file PyscfDiagram reads (our working frame, see symmetry.orientation_for_crystod).

    Returns the tolerance for CrystOD's detection on that file: ``tolerance`` (at least 0.01 Å),
    or a smaller one when the operations found with it do not form a group.
    """
    from crystod import mol as cmol
    from . import symmetry
    tolerance = symmetry.usable_tolerance(symbols, coords, max(float(tolerance), 0.01))
    xin = symmetry.orientation_for_crystod(symbols, coords, tolerance)
    xyzio.write_xyz(path, symbols, xin, "OrbiTUS working geometry")
    try:
        return symmetry.crystod_symmetry(cmol.load_molecule(path), tolerance)[2]
    except BaseException as exc:    # PyscfDiagram meets the same error and reports it
        if isinstance(exc, KeyboardInterrupt):
            raise
        return tolerance


def _crystod_mismatch(path, tolerance):
    """(name, n_ops, order) when CrystOD's own detection on the file gives a group with a
    character table whose order differs from the number of operations (PyscfDiagram then
    stops with SystemExit), else None. Same condition as symmetry._repair_group."""
    from crystod import mol as cmol
    from . import symmetry
    try:
        sch, ops, _ = symmetry.crystod_symmetry(cmol.load_molecule(path), tolerance)
    except BaseException as exc:
        if isinstance(exc, KeyboardInterrupt):
            raise
        return None
    if "*" in sch or cmol.SCHOENFLIES_TO_HM.get(sch) is None:
        return None
    order = symmetry.group_order(sch)
    if order is not None and order != len(ops):
        return sch, len(ops), order
    return None


def check_symmetry(symbols, coords, tolerance=0.1):
    """Raise DiagramError("modiagram_symmetry") before any SCF when CrystOD cannot draw the diagram."""
    tmp = tempfile.mkdtemp(prefix="orbitus-modiagram-", dir=os.environ.get("PYSCF_TMPDIR") or None)
    try:
        path = os.path.join(tmp, "molecule.xyz")
        used = _write_crystod_input(path, symbols, coords, tolerance)
        bad = _crystod_mismatch(path, used)
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    if bad:
        name, n, order = bad
        raise DiagramError("modiagram_symmetry", str(SYMMETRY_MESSAGE).format(name=name, n=n, order=order),
                           f"crystod.mol.get_symmetry: {name} with {n} operations (order of {name}: {order})")


def run(symbols, coords, settings, tolerance=0.1, left="", right=""):
    """Returns ``{"html", "left", "right", "note", "homo", "lumo"}``."""
    if len(symbols) < 2:
        raise DiagramError("needs_molecule", tr("原子 1 個では分子軌道ダイアグラム（フラグメントの組み合わせ）は描けません．",
                                                 "An MO diagram (a combination of fragments) cannot be drawn for a single atom."))
    left = (left or "").strip()
    right = (right or "").strip()
    if bool(left) != bool(right):
        raise DiagramError("bad_fragment", str(BOTH_FRAGMENTS_MESSAGE))
    note = ""
    if not left:
        guess = default_fragments(symbols)
        if guess is None:
            raise DiagramError("bad_fragment", str(NO_GUESS_MESSAGE))
        left, right = guess
        note = tr(f"フラグメントは自動で {left}（左）と {right}（右）に分けました．",
                  f"The molecule was split automatically into the fragments {left} (left) and {right} (right).")
    check_fragments(symbols, left, right)
    from crystod import mol as cmol
    from . import symmetry
    theory = "dft" if settings["theory"] == "dft" else "scf"
    tmp = tempfile.mkdtemp(prefix="orbitus-modiagram-", dir=os.environ.get("PYSCF_TMPDIR") or None)
    xyz = os.path.join(tmp, "molecule.xyz")
    out = os.path.join(tmp, "diagram.html")
    try:
        used = _write_crystod_input(xyz, symbols, coords, tolerance)
        bad = _crystod_mismatch(xyz, used)
        if bad:
            name, n, order = bad
            raise DiagramError("modiagram_symmetry", str(SYMMETRY_MESSAGE).format(name=name, n=n, order=order),
                               f"crystod.mol.get_symmetry: {name} with {n} operations (order of {name}: {order})")
        try:
            with symmetry.closed_operations():
                d = cmol.PyscfDiagram(xyz, tolerance=used, left_spec=left, right_spec=right,
                                      basis=settings["basis"], theory=theory, xc=settings["xc"],
                                      charge=settings["charge"], spin=settings["spin"])
            d.write_html(out)
        except BaseException as exc:  # SystemExit from CrystOD
            if isinstance(exc, KeyboardInterrupt):
                raise
            msg = str(exc).replace("ERROR: ", "")
            raise DiagramError("modiagram_failed",
                               tr("CrystOD で分子軌道ダイアグラムを作れませんでした．フラグメントの分け方や基底を変えてみてください．",
                                  "CrystOD could not make the MO diagram. Try other fragments or another basis set."),
                               f"{type(exc).__name__}: {msg}")
        with open(out, encoding="utf-8") as f:
            html = f.read()
        homo = getattr(d, "homo", None)
        lumo = getattr(d, "lumo", None)
        conv = all(c.get("converged", True) for c in getattr(d, "calculations", {}).values())
        if not conv:
            note += tr(" 一部の SCF 計算が収束していません．図は参考程度にしてください．",
                       " Some of the SCF calculations did not converge. Use the diagram only as a rough guide.")
        if settings["spin"] != 0:
            note += tr(" 開殻なので，CrystOD は制限開殻 (ROHF / ROKS) で計算しています．",
                       " The molecule is open-shell, so CrystOD uses restricted open-shell calculations (ROHF / ROKS).")
        if settings["theory"] in ("mp2", "ccsd", "ccsd_t"):
            note += tr(" 分子軌道は Hartree–Fock の軌道です（MP2 / CCSD / CCSD(T) は全エネルギーを補正しますが，"
                       "軌道の図は参照の HF で描きます）．",
                       " The molecular orbitals are Hartree-Fock orbitals (MP2 / CCSD / CCSD(T) correct the total energy, "
                       "but the orbital diagram is drawn with the HF reference).")
        return {"html": html, "left": d.left_name, "right": d.right_name, "note": note.strip(),
                "schoenflies": getattr(d, "schoenflies", ""),
                "homo": ({"label": homo.label, "energy_ev": float(homo.energy)} if homo else None),
                "lumo": ({"label": lumo.label, "energy_ev": float(lumo.energy)} if lumo else None)}
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
