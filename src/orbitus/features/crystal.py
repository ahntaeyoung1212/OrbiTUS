"""Feature module `crystal` (OrbiTUS 0.3, stage SF): crystals as a second structure kind.

- Structure loader: CIF, POSCAR / CONTCAR / ``*.vasp`` (file, paste ``{kind: "crystal",
  text, format}``) and the bundled crystal samples (``example: "crystal-…"``); the
  calculation cell is CrystOD's / spglib's primitive cell.
- Settings of the crystal kind: ``crystal_xc`` (lda | pbe), ``crystal_basis``
  (gth-szv | gth-dzvp), ``kmesh`` (2 | 3 | 4 | 6 | 8),``ke_cutoff`` ("auto" | Ha),
  ``smearing`` ("auto" | "none" | σ in eV).
- Job kinds ``crystal_scf`` (result ``cscf``), ``crystal_bands`` (``cbands``) and
  ``crystal_dos`` (``cdos``) and ``crystal_bridge`` (``cbridge``, E4: rings of N cells as
  molecules on top of the band of a straight chain with an all-s basis).
- Routes ``GET /api/crystal/samples``, ``/api/crystal/dos``, ``/api/crystal/orbital``.
- Exports ``crystal_cif``, ``crystal_poscar``, ``cbands_csv``, ``cdos_csv``,
  ``crystal_orbital_cube``.

Registrations happen at import (server and every worker). Heavy imports stay inside
the functions.
"""

from __future__ import annotations

import os

from ..engine import options
from ..errors import ApiError
from ..jobkinds import JobKind, register
from ..registry import (register_estimator, register_export, register_route, register_settings_check,
                        register_structure_loader)

KIND = ("crystal",)
XC_CHOICES = ("lda", "pbe")
BASIS_CHOICES = ("gth-szv", "gth-dzvp")
KMESH_CHOICES = (2, 3, 4, 6, 8)


# ================================================================ settings

def _norm_xc(v, s):
    v = str(v).strip().lower()
    if v in ("lda,vwn", "svwn"):
        v = "lda"
    if v not in XC_CHOICES:
        raise options.SettingsError("bad_settings", "結晶の汎関数は LDA か PBE を選んでください．")
    return v


def _norm_basis(v, s):
    v = str(v).strip().lower()
    if v not in BASIS_CHOICES:
        raise options.SettingsError("bad_settings", "結晶の基底は gth-szv（最小基底）か gth-dzvp を選んでください．")
    return v


def _norm_kmesh(v, s):
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise options.SettingsError("bad_settings", "k 点の数は 2，3，4，6，8 から選んでください．")
    if n not in KMESH_CHOICES:
        raise options.SettingsError("bad_settings", "k 点の数は 2，3，4，6，8 から選んでください．")
    return n


def _norm_ke(v, s):
    if v in (None, "", "auto"):
        return "auto"
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise options.SettingsError("bad_settings", "平面波カットオフは「自動」か 40～300 Ha の数値にしてください．")
    if not 40.0 <= x <= 300.0:
        raise options.SettingsError("bad_settings", "平面波カットオフは 40～300 Ha の間にしてください．")
    return x


def _norm_smearing(v, s):
    if v in (None, "", "auto"):
        return "auto"
    if str(v).lower() == "none":
        return "none"
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise options.SettingsError("bad_settings", "スメアリングは「自動」「なし」か 0.01～1 eV の数値にしてください．")
    if not 0.01 <= x <= 1.0:
        raise options.SettingsError("bad_settings", "スメアリングの幅は 0.01～1 eV の間にしてください．")
    return x


options.register_setting("crystal_xc", "lda", _norm_xc, structure_kinds=KIND)
options.register_setting("crystal_basis", "gth-szv", _norm_basis, structure_kinds=KIND)
options.register_setting("kmesh", 4, _norm_kmesh, structure_kinds=KIND)
options.register_setting("ke_cutoff", "auto", _norm_ke, structure_kinds=KIND)
options.register_setting("smearing", "auto", _norm_smearing, structure_kinds=KIND)

SETTING_KEYS = ("crystal_xc", "crystal_basis", "kmesh", "ke_cutoff", "smearing")


def check_crystal_settings(app, structure, st):
    from ..engine import crystal_struct as cs
    syms = app.session.symbols
    plan = cs.basis_plan(syms, st["crystal_basis"], st["crystal_xc"])
    if plan is None:
        raise ApiError(400, "bad_basis", f"基底「{st['crystal_basis']}」には，この結晶の元素のデータがありません．gth-szv を選んでください．")
    nel = cs.n_valence(syms, plan["pseudo"], plan.get("pseudo_map"))
    if st["smearing"] == "none" and nel is not None and nel % 2:
        raise ApiError(400, "odd_electrons", f"単位胞の価電子が {nel} 個（奇数）なので，スメアリング「なし」では計算できません"
                                             "（金属です）．スメアリングを「自動」にしてください．")


register_settings_check("crystal", check_crystal_settings)


# ============================================================= estimate

def _nao_of(symbols, basis):
    from pyscf.pbc.gto import basis as pbasis
    n = 0
    for el in symbols:
        for shell in pbasis.load(basis, el):
            l = shell[0]
            nctr = len(shell[1]) - 1 if not isinstance(shell[1], (int, float)) else len(shell[2]) - 1
            n += (2 * l + 1) * nctr
    return n


# Fixes 1 (F6): refit (least squares in log t) to 89 measured SCF runs: 17 app runs of the verifier
# and the implementer (k 4, default cutoff) + 72 cutoff-scan runs (k 2, 60-300 Ha); OpenBLAS 2
# threads, load average 10-30 from other work (report SF.md, Fixes 1).  measured / fit: median
# 1.04, 10-90 % 0.44-1.75, extremes 0.11-5.5 (LiF is slow, MgO at low cutoff fast).  The shown
# value is fit x CRYSTAL_SAFETY.
CRYSTAL_SAFETY = 1.2


def scf_seconds(nk, ng, nao, metal=False):
    """Seconds of the KRKS SCF; a metal (smearing) needs about 2.5x more cycles."""
    t = 2.0e-5 * ng * nao + 6.4e-7 * nk * ng * nao
    return 3.6 + t * (2.5 if metal else 1.0)


# ------------------------------------------------------- memory guard (Fixes 3)

MEMORY_FRACTION = 0.6            # refuse a job whose estimated peak is above 60 % of the RAM


def physical_memory_gb():
    from ..engine import crystal_calc as cc
    return cc.physical_memory_gb()


# Peak memory of one job (one worker process), fitted in report SF.md (Fixes 4) to 45 measured
# peaks of two workers (SF: RSS / ru_maxrss at PySCF max_memory 4000, 1638 and 1600 MB; verifier
# SV_SF "Re-verification 3": fresh processes at 1638 MB):
#   GB = 0.15 + min(c1 X + c2 nk X, cap + capm x max_memory[GB]) + c3 nk' ng + c4 nk X
#        + 64 B x nk x nao^2   (Fock, overlap and coefficients)
# X = FFT points x nao.  nk: ① the SCF k points; ② the larger of the 90 path points and the
# irreducible Fermi points (two separate calls); ③ the DOS k points.  nk' = nk, or min(nk, K_BATCH)
# when the job runs batched.  The constants are the tightest upper envelope (no measured point
# under the formula before MEM_MARGIN).  ① and ② do not shrink with max_memory (the verifier's
# 1638 MB points), so their cap is absolute (capm = 0).
MEM_FIT = {"scf": dict(c1=1.63e-6, c2=6.03e-8, cap=1.42, capm=0.0, c3=8.73e-8, c4=1.0e-8),
           "bands": dict(c1=2.29e-6, c2=6.8e-8, cap=2.00, capm=0.0, c3=0.0, c4=1.92e-8),
           "dos": dict(c1=1.0e-5, c2=7.08e-9, cap=1.85, capm=0.588, c3=3.65e-8, c4=3.53e-11)}
MEM_BASE_GB = 0.15
MEM_MARGIN = 1.1
BAND_POINTS = 90
BATCH_ROOM = 0.8     # ②③ run unbatched when that estimate is below 80 % of the 60 % limit


def _mem_job(job, ng, nao, nk_job, max_memory_gb, batch=0):
    f = MEM_FIT[job]
    x = float(ng) * nao
    nk_v = min(nk_job, batch) if (batch and job != "scf") else nk_job
    if job == "bands" and batch:
        nk_job = nk_v
    gb = (MEM_BASE_GB + min(f["c1"] * x + f["c2"] * nk_job * x, f["cap"] + f["capm"] * max_memory_gb)
          + f["c3"] * nk_v * ng + f["c4"] * nk_job * x + 64.0 * nk_job * nao ** 2 / 1024 ** 3)
    return gb * MEM_MARGIN


JOB_NAMES = {"crystal_scf": "① 結晶の SCF 計算", "crystal_bands": "② バンド構造", "crystal_dos": "③ 状態密度",
             "crystal_bridge": "分子から結晶へ"}


def _sizes(rc):
    """(nao, ng, nk) of a recipe, without building the cell's integrals."""
    import numpy as np
    from pyscf.pbc.tools import cutoff_to_mesh
    from ..engine import crystal_calc as cc
    bmap = rc.get("basis_map") or {}
    nao = sum(_nao_of([el], bmap.get(el, rc["basis"])) for el in rc["symbols"])
    L = np.asarray(rc["lattice"], float) / cc.BOHR
    mesh = cutoff_to_mesh(L, rc["ke_cutoff"])
    return nao, int(np.prod(mesh)), int(np.prod(rc["kmesh"])), mesh


def _expect_metal(rc, nel):
    from ..engine import crystal_struct as cs
    return bool((nel or 0) % 2 or all(cs.is_metal_element(e) for e in rc["symbols"]))


def dos_k_count(rc, metal, mesh_n=0):
    """Number of k points of ③ (all of them; the DOS does not use symmetry)."""
    import numpy as np
    from ..engine import crystal_calc as cc
    from ..engine import crystal_dos as cd
    nper = sum(1 for p in rc["periodic"] if p)
    if mesh_n:
        return int(mesh_n) ** nper
    if metal:
        return int(np.prod(cc.fermi_mesh(rc["lattice"], rc["periodic"])))
    return cd.dos_mesh_size(len(rc["symbols"]), nper) ** nper


def crystal_memory_plan(rc, metal, dos_mesh=0):
    """(memory GB per job kind, k batch per job kind) for the plan each job will really use:
    ②③ (and the bridge) run with all k points in one call when that fits with room, else in
    batches of K_BATCH (Fixes 4)."""
    from ..engine import crystal_calc as cc
    nao, ng, nk, _ = _sizes(rc)
    nir = len(cc.irreducible_kpts(rc["lattice"], rc["frac"], rc["symbols"],
                                  cc.fermi_mesh(rc["lattice"], rc["periodic"]))[0]) if metal else 0
    nkd = dos_k_count(rc, metal, dos_mesh)
    # the rule for this machine, not the worker's limit: a worker (safe mode, little free memory) may
    # use less (cc.cell_max_memory_mb), never more, and the k plan is decided here and sent along
    mm = cc.max_memory_mb() / 1024
    phys = physical_memory_gb()
    room = BATCH_ROOM * MEMORY_FRACTION * phys if phys else None
    mem, plan = {"crystal_scf": _mem_job("scf", ng, nao, nk, mm)}, {"crystal_scf": 0}
    for kind, job, nkj in (("crystal_bands", "bands", max(BAND_POINTS, nir)), ("crystal_dos", "dos", nkd)):
        whole = _mem_job(job, ng, nao, nkj, mm)
        if room is None or whole <= room or nkj <= max(cc.K_BATCH, BAND_POINTS if job == "bands" else 0):
            mem[kind], plan[kind] = whole, 0
        else:
            mem[kind], plan[kind] = _mem_job(job, ng, nao, nkj, mm, cc.K_BATCH), cc.K_BATCH
    mem["crystal_bridge"], plan["crystal_bridge"] = mem["crystal_bands"], plan["crystal_bands"]
    return mem, plan


def crystal_memory_gb(rc, metal, nel=None, dos_mesh=0):
    """Estimated peak memory (GB) of each crystal job for the plan it will use."""
    return crystal_memory_plan(rc, metal, dos_mesh)[0]


def memory_advice(kind, rc, settings=None):
    """The remedies that can help this job (Japanese, joined with 「，」)."""
    st = settings or {}
    fam = st.get("crystal_basis") or rc.get("family") or ""
    auto = sorted(set((rc.get("upgraded") or {})) | set((rc.get("large_core") or {})))
    out = []
    if fam != "gth-szv" and str(rc.get("basis", "")).startswith("gth-dzvp"):
        out.append("基底を gth-szv にする")
    out.append("平面波カットオフを下げる")
    if kind == "crystal_dos":
        out.append("状態密度の k 点の数を減らす（③ の「k 点の数」）")
    else:
        out.append("k 点を減らす")
    return out, auto


def check_memory(kind, gb, rc=None, settings=None):
    """ApiError (refusal) when the estimate is above MEMORY_FRACTION of the physical memory."""
    phys = physical_memory_gb()
    if not phys or gb <= MEMORY_FRACTION * phys:
        return
    advice, auto = memory_advice(kind, rc or {}, settings)
    note = (f"（{'，'.join(auto)} には大きな基底を自動で使っているので，基底を変えても小さくなりません）" if auto else "")
    raise ApiError(400, "too_much_memory",
                   f"{JOB_NAMES.get(kind, 'この計算')}はメモリーを約 {gb:.0f} GB 使う見込みです．"
                   f"このコンピューターのメモリー {phys:.0f} GB の 60 % を超えるので，実行しません"
                   f"（メモリーが足りないとコンピューター全体が止まったようになります）．"
                   f"{'，'.join(advice)}のどれかをしてから，もう一度実行してください．{note}")


def estimate_crystal(app, body):
    from ..engine import crystal_calc as cc
    from ..engine import crystal_dos as cd
    from ..engine import crystal_struct as cs
    s = app.require_structure()
    try:
        st = app.settings_for(body.get("settings"))
    except ApiError as e:
        return {"nao": None, "n_electrons": None, "ok": False, "message": e.message, "code": e.code, "cost": None,
                "hint": ""}
    kd = s.kind_data
    try:
        rc = cc.recipe(kd["prim"], kd["periodic"], st)
        bmap = rc.get("basis_map") or {}
        nao = sum(_nao_of([el], bmap.get(el, rc["basis"])) for el in rc["symbols"])
        from pyscf.pbc.tools import cutoff_to_mesh
        import numpy as np
        L = np.asarray(rc["lattice"], float) / cc.BOHR
        mesh = cutoff_to_mesh(L, rc["ke_cutoff"])
    except Exception as exc:  # noqa: BLE001
        return {"nao": None, "n_electrons": None, "ok": False, "message": "計算の準備ができませんでした．",
                "code": "bad_settings", "detail": str(exc), "cost": None, "hint": ""}
    import numpy as np
    ng = int(np.prod(mesh))
    nk = int(np.prod(rc["kmesh"]))
    nel = cs.n_valence(rc["symbols"], rc["pseudo"], rc.get("pseudo_map"))
    scf_res = s.results.get("cscf") or {}
    known = bool(scf_res) and scf_res.get("revision") == s.revision
    # before ①: odd electron count, or only metallic elements -> expect a metal
    metal = bool(scf_res.get("metal")) if known else bool((nel or 0) % 2 or all(cs.is_metal_element(e) for e in rc["symbols"]))
    t_scf = scf_seconds(nk, ng, nao, metal)
    nper = sum(1 for p in kd["periodic"] if p)
    fmesh = cc.fermi_mesh(rc["lattice"], rc["periodic"])
    nir = len(cc.irreducible_kpts(rc["lattice"], rc["frac"], rc["symbols"], fmesh)[0]) if metal else 0
    t_bands = 2.0 + 9.3e-6 * ng * nao + (1.0 + 1.0e-7 * nir * ng * nao if metal else 0.0)
    if metal:
        nk_dos = int(np.prod(fmesh))
    else:
        nk_dos = cd.dos_mesh_size(len(rc["symbols"]), nper) ** nper
    mem, plan = crystal_memory_plan(rc, metal)
    # Fixes 4: ③ refitted as an upper envelope of runs alone (Mg hcp 58 s, Al 30 s, Si 14 s
    # unbatched) and the verifier's batched runs; a batch re-evaluates the density once.
    t_dos = 1.0 + 4.0e-3 * nk_dos + 1.0e-7 * nk_dos * ng * nao + 2e-6 * nk_dos * nao ** 2
    if plan["crystal_dos"]:
        t_dos += -(-nk_dos // plan["crystal_dos"]) * (1.5 + 1.2e-7 * nk * ng * nao)
    if plan["crystal_bands"] and metal:
        t_bands += -(-nir // plan["crystal_bands"]) * (1.5 + 1.2e-7 * nk * ng * nao)
    t = {"crystal_scf": t_scf, "crystal_bands": t_bands, "crystal_dos": t_dos}
    if kd.get("chain"):
        nat = len(kd["chain"]["spacings"])
        t["crystal_bridge"] = 2.0 + 0.3 * t_bands + sum(0.1 + 5e-5 * (n * nat) ** 3 for n in (6, 10, 14))
    t = {k: v * CRYSTAL_SAFETY for k, v in t.items()}
    cost = {k: options._class(v) for k, v in t.items()}
    if not kd.get("chain"):
        mem.pop("crystal_bridge", None)
    mem_gb = max(mem.values())
    phys = physical_memory_gb()
    limit = MEMORY_FRACTION * phys if phys else None
    too_big = [k for k, v in mem.items() if limit and v > limit]
    hint = f"基底関数 {nao} 個，k 点 {nk} 個，FFT 格子 {'×'.join(str(int(x)) for x in mesh)}．"
    hint += f"メモリー: ① 約 {_gb(mem['crystal_scf'])}，② 約 {_gb(mem['crystal_bands'])}，③ 約 {_gb(mem['crystal_dos'])}"
    hint += f"（このコンピューターは {phys:.0f} GB，上限はその 60 %）．" if phys else "．"
    if too_big:
        advice = []
        for k in too_big:
            for a in memory_advice(k, rc, st)[0]:
                if a not in advice:
                    advice.append(a)
        hint += ("メモリーが足りないので，" + "，".join(JOB_NAMES[k] for k in too_big)
                 + " は実行できません．" + "，".join(advice) + "のどれかをしてください．")
    return {"nao": nao, "n_electrons": nel, "ok": True, "message": "", "cost": cost, "hint": hint,
            "seconds": {k: round(v, 1) for k, v in t.items()}, "method_label": f"KRKS {st['crystal_xc'].upper()}",
            "theory_label": st["crystal_xc"].upper(), "memory_gb": round(mem_gb, 1),
            "memory": {k: round(v, 2) for k, v in mem.items()},
            "memory_limit_gb": round(limit, 1) if limit else None, "memory_refused": too_big,
            "k_plan": {k: v for k, v in plan.items() if k in mem}}


def _gb(v):
    return f"{v:.1f} GB" if v < 10 else f"{v:.0f} GB"


register_estimator("crystal", estimate_crystal)


# ===================================================== structure loader

def _load_text(body):
    from ..engine import crystal_struct as cs
    ex = body.get("example")
    if ex:
        path = cs.sample_path(str(ex))
        if path is None or not os.path.exists(path):
            raise ApiError(404, "no_example", f"例題「{ex}」はありません．")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        e = cs.sample_label(str(ex))
        return text, os.path.basename(path), e["id"].replace("crystal-", ""), str(ex), None
    text = body.get("text")
    if not isinstance(text, str):
        raise ApiError(400, "bad_file", "ファイルの内容（text）がありません．")
    filename = str(body.get("filename") or "crystal.cif")
    name = os.path.splitext(os.path.basename(filename))[0] or "crystal"
    fmt = body.get("format")
    if fmt not in (None, "cif", "poscar"):
        raise ApiError(400, "bad_file", "format は cif か poscar です．")
    return text, filename, name, None, fmt


def claims(body):
    from ..engine import crystal_struct as cs
    if body.get("kind") == "crystal":
        return True
    ex = body.get("example")
    if ex:
        return cs.sample_path(str(ex)) is not None
    fn = body.get("filename")
    return isinstance(fn, str) and cs.looks_like_crystal_file(fn)


def load_crystal(app, body):
    """POST /api/structure for crystals (None = not a crystal request)."""
    if not claims(body):
        return None
    from ..engine import crystal_struct as cs
    from ..engine import xyzio
    from ..session import safe_name
    text, filename, name, example, fmt = _load_text(body)
    try:
        lat, syms, frac = cs.parse(text, filename, fmt)
        if len(syms) > 400:
            raise cs.CrystalError("too_large", f"単位胞に原子が {len(syms)} 個あります．大きすぎます．")
        prim, info = cs.analyze(lat, frac, syms)
        warnings = cs.check_cell(prim["symbols"], info)
    except cs.CrystalError as e:
        raise ApiError(400, e.code, e.message, e.detail)
    plan = cs.basis_plan(prim["symbols"], "gth-szv", "lda")
    nel = cs.n_valence(prim["symbols"], plan["pseudo"], plan.get("pseudo_map")) if plan else None
    formula = cs.formula_of(prim["symbols"])
    label = None
    if example:
        label = cs.sample_label(example)["label"]
    structure = dict(info)
    structure.update({
        "name": safe_name(name or formula), "formula": formula, "formula_html": xyzio.formula_html(formula),
        "n_electrons": nel, "suggested_spin": 0, "example": example, "label": label,
        "bonds": [], "warnings": warnings, "source_format": "cif" if (fmt == "cif" or filename.lower().endswith(".cif")) else "poscar",
        "n_input_atoms": len(syms),
    })
    from ..engine import crystal_bridge as cb
    chain = cb.chain_info(prim["lattice"], prim["frac"], prim["symbols"], info["periodic"])
    structure["chain"] = None if chain is None else {k: chain[k] for k in ("a", "spacings", "symbols")}
    kind_data = {"chain": chain, "prim": prim, "periodic": info["periodic"],
                 "source": {"lattice": lat, "frac": frac, "symbols": syms}, "info": info}
    return app.session.load_kind(structure, prim["symbols"], info["coords"], kind_data)


register_structure_loader(load_crystal)


# =============================================================== jobs

def _same_settings(a, b):
    return all(str(a.get(k)) == str(b.get(k)) for k in SETTING_KEYS)


def _scf_store(app, st, what):
    s = app.session
    res = s.results.get("cscf")
    store = s.store.get("cscf")
    if not res or store is None or res.get("revision") != s.revision:
        raise ApiError(400, "needs_scf", f"先に ① 結晶の SCF 計算を実行してください（{what}はその結果から計算します）．")
    if not _same_settings(res.get("settings") or {}, st):
        raise ApiError(400, "stale_scf", "計算設定が ① のときと違います．先に ① 結晶の SCF 計算をもう一度実行してください．")
    return store


def validate_scf(app, structure, st, opts):
    from ..engine import crystal_calc as cc
    kd = app.session.kind_data
    try:
        rc = cc.recipe(kd["prim"], kd["periodic"], st, source=kd["source"])
    except cc.CrystalCalcError as e:
        raise ApiError(400, e.code, e.message)
    from ..engine import crystal_struct as cs
    nel = cs.n_valence(rc["symbols"], rc["pseudo"], rc.get("pseudo_map"))
    check_memory("crystal_scf", crystal_memory_gb(rc, _expect_metal(rc, nel))["crystal_scf"], rc, st)
    return {"recipe": rc}


def _metal_of_scf(app):
    return bool((app.session.results.get("cscf") or {}).get("metal"))


def validate_bands(app, structure, st, opts):
    store = _scf_store(app, st, "バンド構造")
    mem, plan = crystal_memory_plan(store["recipe"], _metal_of_scf(app))
    check_memory("crystal_bands", mem["crystal_bands"], store["recipe"], st)
    return {"recipe": store["recipe"], "arrays": store["arrays"], "k_batch": plan["crystal_bands"]}


def validate_dos(app, structure, st, opts):
    store = _scf_store(app, st, "状態密度")
    try:
        n = int(opts.get("mesh") or 0)
    except (TypeError, ValueError):
        raise ApiError(400, "bad_options", "k 点の数は整数で指定してください．")
    if n and not 2 <= n <= 32:
        raise ApiError(400, "bad_options", "状態密度の k 点は 1 方向あたり 2～32 にしてください．")
    mem, plan = crystal_memory_plan(store["recipe"], _metal_of_scf(app), dos_mesh=n)
    check_memory("crystal_dos", mem["crystal_dos"], store["recipe"], st)
    return {"recipe": store["recipe"], "arrays": store["arrays"], "dos_mesh": n, "k_batch": plan["crystal_dos"]}


def validate_bridge(app, structure, st, opts):
    from ..engine import crystal_bridge as cb
    chain = app.session.kind_data.get("chain")
    if not chain:
        raise ApiError(400, "not_chain", "「分子から結晶へ」は，原子が一直線に並んだ鎖（例題「水素原子の鎖」）でだけ使えます．")
    from ..engine import crystal_calc as cc
    try:
        plan_rc = cc.recipe(app.session.kind_data["prim"], app.session.kind_data["periodic"], st)
    except cc.CrystalCalcError as e:
        raise ApiError(400, e.code, e.message)
    if not cb.basis_all_s(plan_rc["basis"], plan_rc["symbols"]):
        raise ApiError(400, "not_s_basis", "「分子から結晶へ」は s 型の基底関数だけの計算で使えます．"
                                           "基底（結晶）を gth-szv にして，① 結晶の SCF 計算からやり直してください．")
    store = _scf_store(app, st, "分子から結晶へ")
    rc = store["recipe"]
    sizes = opts.get("sizes") or list(cb.DEFAULT_SIZES)
    try:
        sizes = sorted({int(n) for n in sizes})
    except (TypeError, ValueError):
        raise ApiError(400, "bad_options", "環の大きさ N は整数で指定してください．")
    nat = len(chain["spacings"])
    if not sizes or len(sizes) > 4 or any(n not in cb.SIZES for n in sizes) \
            or max(sizes) * nat > cb.MAX_RING_ATOMS:
        raise ApiError(400, "bad_options", f"環の大きさ N は {', '.join(map(str, cb.SIZES))} から 4 個まで，"
                                           f"原子 {cb.MAX_RING_ATOMS} 個以下で選んでください．")
    mem, plan = crystal_memory_plan(rc, _metal_of_scf(app))
    check_memory("crystal_bridge", mem["crystal_bridge"], rc, st)
    return {"recipe": rc, "arrays": store["arrays"], "chain": chain, "sizes": sizes, "k_batch": plan["crystal_bridge"]}


def run_bridge(payload, emit):
    from ..engine import crystal_bridge as cb
    try:
        return cb.run_bridge(payload, emit)
    except cb.BridgeError as e:
        raise _JobError(e.code, e.message, e.detail)


def run_scf(payload, emit):
    from ..engine import crystal_calc as cc
    try:
        return cc.run_scf(payload, emit)
    except cc.CrystalCalcError as e:
        raise _JobError(e.code, e.message, e.detail)


def run_bands(payload, emit):
    from ..engine import crystal_calc as cc
    return cc.run_bands(payload, emit)


def run_dos(payload, emit):
    from ..engine import crystal_dos as cd
    return cd.run_dos(payload, emit)


class _JobError(Exception):
    def __init__(self, code, message, detail=""):
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail


def apply_scf(session, out, revision):
    res = out["cscf"]
    res["revision"] = session.revision
    res["settings"] = dict(out.get("settings") or {})
    session.results["cscf"] = res
    session.store["cscf"] = {"recipe": out["recipe"], "arrays": out["arrays"]}
    for key in ("cbands", "cdos", "cbridge"):
        session.drop_result(key)
    session.cubes.clear()
    return res


def _apply_simple(key):
    def apply(session, out, revision):
        res = out[key]
        res["revision"] = session.revision
        res["settings"] = dict((session.results.get("cscf") or {}).get("settings") or {})
        session.results[key] = res
        session.store[key] = out["arrays"]
        if key == "cbands":
            session.cubes.clear()
        return res
    return apply


_M = "orbitus.features.crystal"
register(JobKind("crystal_scf", f"{_M}:run_scf_job", validate=validate_scf, apply=apply_scf, result_key="cscf",
                 structure_kinds=KIND, estimate_key="crystal_scf"))
register(JobKind("crystal_bands", f"{_M}:run_bands", validate=validate_bands, apply=_apply_simple("cbands"),
                 result_key="cbands", structure_kinds=KIND, estimate_key="crystal_bands"))
register(JobKind("crystal_dos", f"{_M}:run_dos", validate=validate_dos, apply=_apply_simple("cdos"),
                 result_key="cdos", structure_kinds=KIND, estimate_key="crystal_dos"))
register(JobKind("crystal_bridge", f"{_M}:run_bridge", validate=validate_bridge, apply=_apply_simple("cbridge"),
                 result_key="cbridge", structure_kinds=KIND, estimate_key="crystal_bridge"))


def run_scf_job(payload, emit):
    """Worker entry of crystal_scf: the settings travel with the result (for staleness)."""
    out = run_scf(payload, emit)
    out["settings"] = dict(payload["settings"])
    out["cscf"]["settings"] = dict(payload["settings"])
    return out


# ================================================================ routes

def route_samples(app, query):
    from ..engine import crystal_struct as cs
    return 200, {"samples": cs.sample_list(), "group": {"id": "crystal", "label": "結晶"}}


def _require_crystal(app):
    s = app.require_structure()
    if s.structure_kind != "crystal":
        raise ApiError(400, "wrong_structure_kind", "この機能は結晶でだけ使えます．")
    return s


def route_dos(app, query):
    from ..engine import crystal_dos as cd
    s = _require_crystal(app)
    with s.lock:
        res = s.results.get("cdos")
        arr = s.store.get("cdos")
        if not res or arr is None or res.get("revision") != s.revision:
            raise ApiError(404, "no_result", "状態密度の結果がありません．先に ③ 状態密度を実行してください．")
    try:
        grid, cols, info = cd.curves(res, arr, query.get("sigma_ev"), query.get("points"), query.get("e_min"),
                                     query.get("e_max"), query.get("bond"), query.get("atoms") in ("1", "true"))
    except cd.CrystalDosError as e:
        raise ApiError(400, e.code, e.message)
    sigma = float(query.get("sigma_ev") or cd.DEFAULTS["sigma_ev"])
    upto = 0.0                     # metal: the Fermi level of the DOS mesh (= 0 of the plot)
    if not res["metal"] and res.get("cbm_mesh_ev") is not None:
        upto = 0.5 * (res["vbm_mesh_ev"] + res["cbm_mesh_ev"])     # middle of the gap on the DOS mesh
    elif res.get("no_empty_band"):
        upto = res["vbm_mesh_ev"] + 10.0 * sigma                   # every band is occupied
    info["electrons_broadened"] = cd.broadened_count(res, arr, sigma, upto)
    info["integrated_to_ev"] = upto
    info["count_tolerance"] = cd.COUNT_TOL
    if res["metal"]:
        info["fermi_broadened_ev"] = cd.broadened_fermi(res, arr, sigma)
    return 200, {"grid": grid.tolist(), "columns": [{"name": n, "values": v.tolist()} for n, v in cols],
                 "info": info, "sigma_ev": sigma}


def _orbital_args(app, query):
    s = _require_crystal(app)
    res = s.results.get("cbands")
    arr = s.store.get("cbands")
    scf = s.store.get("cscf")
    if not res or arr is None or scf is None or res.get("revision") != s.revision:
        raise ApiError(404, "no_result", "バンド構造の結果がありません．先に ② バンド構造を実行してください．")
    try:
        k = int(query.get("k"))
        band = int(query.get("band"))
        cells = int(query.get("cells") or 1)
        points = int(query.get("points") or 48)
    except (TypeError, ValueError):
        raise ApiError(400, "bad_options", "k，band，cells，points は整数で指定してください．")
    if not 0 <= k < len(arr["kfrac"]):
        raise ApiError(400, "bad_options", "k 点の番号が範囲外です．")
    if not 1 <= band <= arr["C"].shape[2]:
        raise ApiError(400, "bad_options", "バンドの番号が範囲外です．")
    if cells not in (1, 2):
        raise ApiError(400, "bad_options", "表示する範囲（cells）は 1 か 2 です．")
    if not 24 <= points <= 90:
        raise ApiError(400, "bad_options", "格子点の数（points）は 24 から 90 の間にしてください．")
    return s, res, arr, scf, k, band, cells, points


def crystal_cube(app, query):
    from ..engine import crystal_orbital as co
    s, res, arr, scf, k, band, cells, points = _orbital_args(app, query)
    key = ("crystal", res.get("revision"), id(arr), k, band, cells, points)
    with s.lock:
        if key in s.cubes:
            s.cubes.move_to_end(key)
            return s.cubes[key]
    kf = arr["kfrac"][k]
    e = float(arr["e_sym_ev"][k][band - 1]) - float(res["e_ref_ev"])
    comment = (f"{s.structure['formula']} crystal orbital band {band} at k = ({kf[0]:.4f}, {kf[1]:.4f}, {kf[2]:.4f}) "
               f"E - E_ref = {e:.4f} eV")
    text, info = co.cube_text(scf["recipe"], kf, arr["C"][k][:, band - 1], cells, points, comment)
    info["energy_ev"] = e
    with s.lock:
        s.cubes[key] = (text, info)
        while len(s.cubes) > s.CUBE_CACHE:
            s.cubes.popitem(last=False)
    return text, info


def route_orbital(app, query):
    text, info = crystal_cube(app, query)
    return 200, (text.encode("utf-8"), "text/plain; charset=utf-8")


def route_orbital_info(app, query):
    _, info = crystal_cube(app, query)
    return 200, info


register_route("GET", "/api/crystal/samples", route_samples)
register_route("GET", "/api/crystal/dos", route_dos)
register_route("GET", "/api/crystal/orbital", route_orbital)
register_route("GET", "/api/crystal/orbital_info", route_orbital_info)


# =============================================================== exports

def export_cif(app, body):
    from ..engine import crystal_struct as cs
    s = _require_crystal(app)
    p = s.kind_data["prim"]
    path = os.path.join(s.workspace_dir(), f"{s.structure['name']}-primitive.cif")
    cs.write_cif(path, p["lattice"], p["symbols"], p["frac"])
    return path


def export_poscar(app, body):
    from ..engine import crystal_struct as cs
    s = _require_crystal(app)
    p = s.kind_data["prim"]
    path = os.path.join(s.workspace_dir(), f"{s.structure['name']}-primitive.vasp")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(cs.poscar_text(p["lattice"], p["symbols"], p["frac"], f"{s.structure['formula']} primitive cell (OrbiTUS)"))
    return path


def export_bands_csv(app, body):
    s = _require_crystal(app)
    res = s.results.get("cbands")
    if not res or res.get("revision") != s.revision:
        raise ApiError(404, "no_result", "バンド構造の結果がありません．先に ② バンド構造を実行してください．")
    nb = res["n_bands"]
    lines = ["# energies in eV relative to " + ("the Fermi level" if res["metal"] else "the valence band maximum")
             + f" (E_ref = {res['e_ref_ev']:.6f} eV on the raw scale)",
             "x_1/A,k1,k2,k3,label," + ",".join(f"band{i + 1}" for i in range(nb))]
    labels = {t["i"]: t["label"] for t in res["ticks"]}
    for i, (x, k, e) in enumerate(zip(res["x"], res["kfrac"], res["energies_ev"])):
        lines.append(f"{x:.6f},{k[0]:.6f},{k[1]:.6f},{k[2]:.6f},{labels.get(i, '')}," + ",".join(f"{v:.5f}" for v in e))
    path = os.path.join(s.workspace_dir(), f"BANDS_{s.structure['name']}.csv")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return path


def export_dos_csv(app, body):
    from ..engine import crystal_dos as cd
    s = _require_crystal(app)
    q = {k: body.get(k) for k in ("sigma_ev", "points", "e_min", "e_max", "bond")}
    q = {k: ("" if v is None else str(v)) for k, v in q.items()}
    _, obj = route_dos(app, q)
    import numpy as np
    grid = np.asarray(obj["grid"])
    cols = [(c["name"], np.asarray(c["values"])) for c in obj["columns"]]
    path = os.path.join(s.workspace_dir(), f"DOS_{s.structure['name']}.csv")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(cd.csv_text(grid, cols))
    return path


def export_orbital_cube(app, body):
    s = _require_crystal(app)
    q = {k: body.get(k) for k in ("k", "band", "cells", "points")}
    text, info = crystal_cube(app, q)
    path = os.path.join(s.workspace_dir(), f"CO_k{int(q['k']):03d}_band{int(q['band']):02d}.cube")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return path


register_export("crystal_cif", export_cif)
register_export("crystal_poscar", export_poscar)
register_export("cbands_csv", export_bands_csv)
register_export("cdos_csv", export_dos_csv)
register_export("crystal_orbital_cube", export_orbital_cube)
