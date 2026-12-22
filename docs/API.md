# OrbiTUS: internal HTTP API (v1)

OrbiTUS is a single-user desktop application. The Python backend
(`orbitus.server`) listens on `127.0.0.1` only. It serves the web UI
(static files of `src/orbitus/web/` under `/`) and a JSON API under
`/api/`. The window is a pywebview window that shows `http://127.0.0.1:<port>/`;
the same page works in an ordinary browser, which is how the UI is tested.

This file is the contract between the backend and the web UI. Change it in the
same commit as the code.

## 1. Conventions

- JSON, UTF-8, both ways. Lengths are in Å. Energies come in Hartree (`*_ha`)
  and eV (`*_ev`, 1 Ha = 27.211386245988 eV). Frequencies are in cm⁻¹.
- eV is the unit shown first to students (as in the lecture scripts).
- Orbital indices are **1-based** (as in the lecture scripts). Atom indices and
  vibrational mode indices in arrays are 0-based; the label of a mode is ν1, ν2, …
  in order of increasing frequency.
- `spin` is **2S = Nα − Nβ** (as in the lecture scripts), not the multiplicity.
- Every `/api/` request carries the header `X-ORBITUS-Token: <token>`. The token is
  generated at start-up and is written into the served `index.html` as
  `<meta name="orbitus-token" content="…">` (the server replaces the placeholder
  `__ORBITUS_TOKEN__`). Without it the answer is 403. The server also rejects a
  `Host` header that is not `127.0.0.1:<port>` or `localhost:<port>`.
- Errors: HTTP 4xx/5xx with
  `{"error": {"code": "bad_spin", "message": "<Japanese, shown to the student as is>", "detail": "<optional, English or traceback>"}}`.
  Messages for students are Japanese and use 「，」「．」 as punctuation.
- All text shown to students that the backend produces (`message`, `note`,
  `warnings`, log lines of type `stage`) is Japanese.

## 2. Objects

### Settings

```json
{"theory": "hf", "xc": "b3lyp", "basis": "sto-3g", "charge": 0, "spin": 0, "method": "auto"}
```

- `theory`: `"hf"` or `"dft"`. `xc` is used only for `"dft"`.
- `method`: `"auto"` (restricted if spin = 0, unrestricted otherwise),
  `"restricted"`, `"unrestricted"`, `"rohf"` (restricted open-shell).
- The backend checks that the number of electrons and `spin` have the same parity.

### Structure

```json
{
  "revision": 3,
  "name": "XYZ_H2O",
  "formula": "H2O",
  "formula_html": "H<sub>2</sub>O",
  "natoms": 3,
  "n_electrons": 10,
  "atoms": [{"el": "O", "x": 0.0, "y": 0.0, "z": 0.0712}],
  "input_atoms": [{"el": "O", "x": 6.30121, "y": 0.0, "z": -0.38499}],
  "point_group": {
    "schoenflies": "C2v",
    "label_html": "C<sub>2v</sub>",
    "order": 4,
    "kind": "table",
    "irreps": ["A1", "A2", "B1", "B2"],
    "tolerance": 0.1,
    "symmetrized": true,
    "max_shift": 1.0e-15,
    "note": ""
  },
  "bonds": [{"i": 0, "j": 1, "length": 0.9584}],
  "angles": [{"i": 1, "j": 0, "k": 2, "angle": 104.45}],
  "suggested_spin": 0,
  "example": null,
  "warnings": []
}
```

- `atoms` is the **working geometry**: centred, rotated into the standard
  orientation of the point group (z = principal axis) and, if `symmetrized`,
  made exactly symmetric. Every calculation and every result (orbital cubes,
  normal modes, trajectories) refers to this frame. `input_atoms` is the file as
  read.
- `point_group.kind`: `"table"` (CrystOD has a character table, irreducible
  representation labels are available), `"linear"` (C∞v / D∞h, labels σ, π, δ
  with g/u), `"atom"` (a single atom, labels s, p, d, f), `"no_table"` (the
  group is recognised but there is no table; no labels), `"c1"`.
  `schoenflies` is `"Cinfv"` / `"Dinfh"` for linear molecules and `"Kh"` for an
  atom; `label_html` is `C<sub>∞v</sub>`, `D<sub>∞h</sub>`, `K<sub>h</sub>`.
- `point_group.tolerance` is the tolerance (Å) really used. It is smaller than the one requested when the symmetry
  operations found with that do not form a group, or their number does not fit the group (0.3.0): it is then halved, not below 0.001 Å, until the detection
  gives a group (C1 when none does), and `point_group.note` says so. A symmetrized structure is averaged over that group only.
- `angles` lists the angles j–i–k… precisely: `i` and `k` are bonded to the
  centre `j`. (In the example above the centre is atom 0, so the entry is
  `{"i": 1, "j": 0, "k": 2}`.)
- `revision` increases every time the working geometry changes.
- `example` (since 0.2.3): the id of the bundled example the structure was
  loaded from, `null` for a file. See section 8.

### Level (one line of an energy level diagram)

```json
{"label": "1t2", "irrep": "t2", "energy_ev": -14.163, "energy_ha": -0.52049,
 "degeneracy": 3, "electrons": 6, "orbitals": [3, 4, 5],
 "is_homo": true, "is_lumo": false}
```

`irrep` is lower case (orbital convention); `""` when there is no label, and
then `label` is `"MO 3–5"` or `"MO 7"`. `orbitals` are 1-based indices within
the spin channel. Orbitals are grouped into one level when their energies agree
within 2×10⁻³ eV and they carry the same label.

### ScfResult

```json
{
  "revision": 3,
  "settings": {"theory": "hf", "xc": "b3lyp", "basis": "sto-3g", "charge": 0, "spin": 0, "method": "auto"},
  "method_label": "RHF",
  "converged": true,
  "e_tot_ha": -74.96306313, "e_tot_ev": -2039.8489,
  "s2": 0.0, "multiplicity": 1.0,
  "nao": 7, "nelec": [5, 5],
  "channels": ["restricted"],
  "orbitals": {"restricted": [{"index": 1, "energy_ha": -20.2516, "energy_ev": -551.074, "occ": 2.0, "irrep": "a1", "label": "1a1"}]},
  "levels": {"restricted": []},
  "homo": {"channel": "restricted", "index": 5, "energy_ev": -10.684, "label": "1b1"},
  "lumo": {"channel": "restricted", "index": 6, "energy_ev": 15.831, "label": "4a1"},
  "gap_ev": 26.515,
  "dipole_debye": [0.0, 0.0, 1.709, 1.709],
  "symmetry_note": "",
  "timing_s": 0.4
}
```

- `channels` is `["restricted"]` for RHF/RKS/ROHF/ROKS (ROHF has `occ` 2, 1, 0)
  and `["alpha", "beta"]` for UHF/UKS; `orbitals` and `levels` have one entry
  per channel.
- `homo` is the highest occupied and `lumo` the lowest empty orbital over
  **all** channels (UHF: α and β together, `channel` says which). `lumo` is
  `null` only when no channel has an empty orbital; `gap_ev` is then `null`.
  Otherwise `gap_ev` = E(LUMO) − E(HOMO), also when it is small or negative
  (UHF: the two orbitals may belong to different channels).
  (H with a minimal basis has no empty α orbital, so its `lumo` is the empty
  β 1s.)
- `symmetry_note` explains in Japanese why labels are missing, if they are.

### VibrationResult

```json
{
  "revision": 3,
  "settings": {},
  "method_label": "RHF",
  "e_tot_ha": -74.9659, "e_tot_ev": -2039.93,
  "linear": false,
  "n_modes": 3,
  "gamma_vib": "2A1 + B2",
  "gamma_vib_html": "2A<sub>1</sub> + B<sub>2</sub>",
  "modes": [
    {"index": 0, "label": "ν1", "freq_cm": 2170.0, "imaginary": false,
     "irrep": "a1", "ir_active": true, "raman_active": true,
     "energy_ev": 0.26905, "reduced_mass_amu": 1.09, "force_const_mdyne_A": 3.02,
     "level": 0,
     "displacements": [[0.0, 0.0, -0.07], [0.0, 0.42, 0.56], [0.0, -0.42, 0.56]]}
  ],
  "levels": [
    {"label": "ν1", "irrep": "a1", "freq_cm": 2170.0, "energy_ev": 0.26905,
     "degeneracy": 1, "modes": [0], "imaginary": false,
     "ir_active": true, "raman_active": true}
  ],
  "zpe_ev": 0.6633, "zpe_kjmol": 64.0,
  "has_imaginary": false,
  "note": "",
  "timing_s": 0.3
}
```

- An imaginary frequency has `imaginary: true` and `freq_cm` **negative**
  (−|ν|). It is left out of `zpe_ev`. `note` then tells the student to relax the
  structure first.
- `energy_ev` is hν̃ (the spacing of the levels Eₙ = (n + ½) hν̃).
- `displacements` is the Cartesian displacement of every atom in the working
  frame (not mass-weighted), normalised so that the largest atomic displacement
  of the mode has length 1.
- `ir_active` / `raman_active` are `null` when the selection rules are not
  available (`point_group.kind` is `no_table`). For `c1` every mode is active.
- `levels` groups degenerate modes; `modes` are 0-based indices into `modes`.
  The label of a level with several modes is e.g. `"ν2, ν3"`.

### OptimizeResult

```json
{
  "converged": true,
  "n_steps": 6,
  "trajectory": [{"step": 0, "energy_ha": -74.9, "energy_ev": -2038.1,
                  "grad_rms": 0.05, "grad_max": 0.08,
                  "coords": [[0.0, 0.0, 0.07], [0.0, 0.76, -0.56], [0.0, -0.76, -0.56]]}],
  "energy_change_ev": -0.349,
  "structure": {},
  "scf": {},
  "saved_xyz": "/Users/…/OrbiTUS/XYZ_H2O/XYZ_H2O-finish.xyz",
  "note": "",
  "timing_s": 2.1
}
```

`structure` is the new Structure (new `revision`) and `scf` the ScfResult at the
final geometry. `grad_rms` / `grad_max` are in Ha/Bohr. `coords` are in Å, in
the frame of the starting structure.

## 3. Endpoints

### `GET /api/meta`

```json
{
  "app": {"name": "OrbiTUS", "version": "0.3.0"},
  "versions": {"python": "3.12.13", "pyscf": "2.15.0", "crystod": "0.5.0", "geometric": "1.1.1", "scipy": "…", "webview": "…"},
  "basis_sets": [{"id": "sto-3g", "label": "STO-3G", "group": "最小基底", "note": "最も小さい基底．計算は速いが精度は低い．"}],
  "functionals": [{"id": "b3lyp", "label": "B3LYP", "note": ""}],
  "methods": [{"id": "auto", "label": "自動 (閉殻は制限，開殻は非制限)"}],
  "theories": [{"id": "hf", "label": "…"}],
  "defaults": {"settings": {"theory": "hf", "xc": "b3lyp", "basis": "sto-3g", "charge": 0, "spin": 0, "method": "auto",
                            "solvent": "none", "dispersion": "none"},
               "symmetrize": true, "tolerance": 0.1},
  "setting_keys": ["theory", "xc", "basis", "charge", "spin", "method", "solvent", "dispersion"],
  "setting_keys_by_kind": {"molecule": ["theory", "xc", "basis", "charge", "spin", "method", "solvent", "dispersion"],
                           "crystal": ["crystal_xc", "crystal_basis", "kmesh", "ke_cutoff", "smearing"]},
  "defaults_by_kind": {"molecule": {"…": "…"}, "crystal": {"…": "…"}},
  "estimate_keys": {"scf": "scf", "optimize": "optimize", "vibration": "vibration", "scan": "scan", "raman": "raman", "…": "…"},
  "examples": [{"id": "H2O", "label": "水", "group": "triatomic", "name_en": "Water", "featured": true,
                "formula": "H2O", "formula_html": "H<sub>2</sub>O", "natoms": 3}],
  "example_groups": [{"id": "diatomic", "label": "二原子分子"}],
  "workspace": "/Users/…/OrbiTUS"
}
```

### `POST /api/structure`

Request, one of

```json
{"text": "<file content>", "filename": "XYZ_H2O.xyz", "symmetrize": true, "tolerance": 0.1}
{"example": "H2O", "symmetrize": true, "tolerance": 0.1}
```

The format is detected from the content and the file name: XYZ (Å; extra
columns are ignored) or SDF / MOL V2000; since 0.3.0 also CIF and POSCAR, and
`{"example": "crystal-C"}` for a bundled crystal, which give a Structure with
`kind: "crystal"` (section 10.11). Answer: `Structure`. Loading a
structure discards all results. 400 with a Japanese message when the file cannot
be read. 409 (`code: "busy"`) while a job is running (cancel it first).

### `GET /api/state`

```json
{"structure": null, "load_options": {"symmetrize": true, "tolerance": 0.1},
                    "results": {"scf": null, "optimize": null, "vibration": null, "modiagram": null, "scans": [],
                                "raman": null, "excited": null, "ts": null, "irc": null, "casscf": null,
                                "orbpath": null, "fragdiagram": null, "cscf": null, "cbands": null, "cdos": null,
                                "cbridge": null},
 "job": null}
```

Since 0.3 `results` has one entry per registered result key (section 10.0), in
registration order; the 0.3.0 keys are listed in section 10.0a.

`job` is `{"id": "j3", "kind": "optimize", "status": "running"}` when a job
exists that is running or was the last one. Used to restore the page after a
reload. `load_options` holds what was asked for with the last load, not the tolerance really used
(`structure.point_group.tolerance`); the page sets the "Symmetrize" box and the tolerance of the next load from it
(for a crystal it is not the user's choice, and the box stays on).

### `POST /api/estimate`

Request `{"settings": Settings}`. Answer

```json
{"nao": 96, "n_electrons": 42, "ok": true, "message": "",
 "cost": {"scf": "light", "optimize": "medium", "vibration": "heavy"},
 "hint": "基底関数 96 個．振動解析には数分かかる見込みです．"}
```

`ok` is false with a Japanese `message` when the settings cannot be run for
the current structure (parity of electrons and spin, unknown basis for an
element, …). `cost` values: `light`, `medium`, `heavy`.

### `POST /api/jobs`

Request `{"kind": "scf" | "optimize" | "vibration" | "modiagram" | "scan", "settings": Settings, "options": {}}`
(since 0.3 the kinds come from the job-kind registry, section 10.0; `scan` is described in 6.3
and 10.7; the kinds added in 0.3.0 are listed in section 10.0a).
Answer 202 `{"job_id": "j3"}`. 409 (`code: "busy"`) when another job is running,
400 when the request cannot be run (`code` e.g. `bad_kind`, `bad_spin`, `needs_molecule`,
`rohf_hessian`, `needs_diatomic`, `wrong_structure_kind`; the codes added in 0.3.0 are in
section 10.0a).

- `scf`: single point at the working geometry → `ScfResult`.
- `optimize`: geometry optimisation with geomeTRIC → `OptimizeResult`.
  Not available for a single atom. Options: `{"max_steps": 100}`.
- `vibration`: SCF, analytic Hessian, harmonic analysis →
  `{"scf": ScfResult, "vibration": VibrationResult}`. Not for a single atom and
  not for `rohf`.
- `modiagram`: the CrystOD molecular orbital diagram (fragment orbitals →
  molecular orbitals) → `{"html": "<a complete HTML document>", "left": "H2", "right": "O", "note": ""}`.
  Options: `{"left": "H2", "right": "O"}` (chemical formulas of the two
  fragments; both empty = let CrystOD choose central atom | ligands).
  Restricted calculations only.

### `GET /api/jobs/{id}?since=N`

```json
{"id": "j3", "kind": "optimize", "status": "running",
 "events": [], "next": 12, "elapsed_s": 3.2, "result": null, "error": null}
```

- `status`: `running`, `done`, `error`, `cancelled`.
- `events`: the events with `seq >= N`; `next` is the value to pass as `since`
  next time. The UI polls every 300–500 ms.
- `result` is set when `status` is `done`; `error` (`{"code", "message", "detail"}`)
  when it is `error`.

Events (`{"seq": 4, "t": 1.23, "type": …}`):

| type | fields | meaning |
|---|---|---|
| `stage` | `text` | a new phase, Japanese, e.g. `"SCF 計算中…"` |
| `log` | `text` | a line for the log tab |
| `scf_iter` | `cycle`, `e_tot_ha` | one SCF cycle |
| `geom_step` | the fields of one `trajectory` entry | one optimisation step |
| `progress` | `fraction` (0–1), `text` | coarse progress of a long phase |

### `POST /api/jobs/{id}/cancel`

Stops the job (the worker process is terminated). Answer `{"status": "cancelled"}`.
Results obtained before are kept.

### `GET /api/orbital?channel=restricted&index=5&points=60`

The orbital of the current ScfResult on a grid, as a Gaussian cube file
(`text/plain`), at most `points` points along the longest edge (cubic voxels;
default 60, allowed 30–120). The box depends on the orbital: at least the atoms
± 3.0 Bohr, widened until |ψ| on every wall is below 0.005 (the smallest
isovalue of the viewer), at most the atoms ± 20 Bohr; a very diffuse orbital
can still be cut at the 20 Bohr limit at low isovalues. A larger box means
larger voxels for the same `points`. 404 when
there is no ScfResult for the current structure revision.

### `POST /api/export`

Writes a file into the workspace folder of the molecule and answers
`{"path": "/Users/…/OrbiTUS/XYZ_H2O/MO_005_HOMO.cube"}`.

```json
{"what": "structure_xyz"}
{"what": "orbital_cube", "channel": "restricted", "index": 5, "points": 80}
{"what": "vibration_xyz", "mode": 0, "frames": 32, "amplitude": 0.25}
{"what": "modiagram_html"}
{"what": "results_json"}
```

Since 0.3 the `what` values come from the export registry (section 10.0); the
0.3.0 list is in section 10.0a. Every answer is `{"path": …}`.

### `POST /api/workspace/open`

Opens the workspace folder of the current molecule (or the workspace root) in
Finder / Explorer. Answer `{"path": "…"}`; 500 `open_failed` when the folder cannot be opened.

### `GET /api/examples/{id}`

The XYZ text of a bundled example (`text/plain`).

## 4. Backend notes (added with the first backend, 2026-12-06)

Additional fields (the UI may ignore them):

- `meta.platform` (`"darwin"`, `"win32"`, …); `meta.examples[]` also has `formula`, `natoms`;
  `meta.functionals[]` has `available` (false for ωB97X-D, which the PySCF 2.15 wheel cannot run;
  a job with it gets 400 `bad_xc`).
- `estimate`: `code` (when `ok` is false), `seconds` (`{"scf", "optimize", "vibration"}`,
  rough wall times on a student laptop), `method_label`.
- `ScfResult`: `homo` / `lumo` also carry `energy_ha`; `note` (Japanese) exists
  only when the SCF did not converge.
- `VibrationResult`: `gamma_vib_counts` (`[["A1", 2], ["B2", 1]]`), `hessian_timing_s`, `revision`.
  Linear molecules use the mode irreps `σg+`, `σu+`, `πg`, `πu` (D∞h) and `σ+`, `π` (C∞v);
  `gamma_vib` is then e.g. `"Σg+ + Σu+ + Πu"`.
- `OptimizeResult`: `revision`; every trajectory entry (and `geom_step` event) also has `grad_norm`.
- `modiagram` result: `schoenflies`, `homo`, `lumo` (`{"label", "energy_ev"}` from CrystOD), `revision`.
- `GET /api/orbital` sends the header `X-Cube-Shape: nx,ny,nz`.

Error codes besides those named above: `no_structure`, `bad_file`, `bad_json`,
`bad_settings`, `bad_charge`, `bad_basis`, `bad_xc`, `bad_tolerance`, `bad_options`,
`bad_kind`, `bad_fragment`, `needs_restricted` (modiagram with method
`unrestricted`), `no_result` (export of a result that does not exist), `no_job`,
`no_example`, `too_large`, `internal`; job errors: `calc_failed`, `opt_failed`,
`modiagram_failed`, `worker_died`, `apply_failed`. The codes added in 0.3.0 are
listed in section 10.0a.

Files written by `/api/export` (in `<workspace>/<name>/`): `<name>-structure.xyz`,
`MO_005_HOMO.cube` / `MO_006_LUMO.cube` / `MO_003_1b2.cube` (UHF: `MO_alpha_005_HOMO.cube`),
`VIB_01_2170cm-1.xyz` (multi-frame XYZ, imaginary: `VIB_01_512icm-1.xyz`),
`<name>-MO_diagram.html`, `<name>-results.json` (without the diagram HTML).
An optimisation saves `<name>-finish.xyz` there by itself.

Default fragments of the MO diagram (both `left` and `right` empty): the
heaviest element that occurs once is the right fragment and the rest the left
one (H2O → H2 | O, NH3 → H3 | N, CO2 → O2 | C); otherwise, with two elements,
one element each (C6H6 → H6 | C6); otherwise a homonuclear molecule is cut in
half (N2 → N | N); otherwise 400 `bad_fragment` asks for the fragments.

Revisions: a new structure revision (loading a structure, or an optimisation)
discards the `scf`, `vibration` and `modiagram` results that belong to an older
revision; after `optimize`, `results.scf` is the SCF at the optimised geometry
and `results.optimize` the optimisation itself.

Label alphabet (input for the UI's typography; all lower case for orbitals and
modes, `irrep` without the leading number, `label` with it):

- `kind: "table"`: CrystOD's irreps in lower case: `a1`, `b2`, `e`, `t2`, `a1g`, `e1u`,
  `b3u`, `a1'`, `e''`, `ag`, `a`, … (digits and `g`/`u` after the letter belong in a
  subscript; `'` and `''` are primes). Mode `irrep` uses the same names. `gamma_vib`
  uses the upper-case names (`2A1 + B2`).
- `kind: "linear"`: orbitals `σ`, `π`, `δ`, `φ`, followed by `g` or `u` for D∞h
  (`3σg`, `1πu`); modes `σg+`, `σu+`, `πg`, `πu` (D∞h) and `σ+`, `π` (C∞v), the `+`
  being a superscript; `gamma_vib` e.g. `Σg+ + Σu+ + Πu`.
- `kind: "atom"`: orbitals `s`, `p`, `d`, `f` (`irrep`) with the principal quantum
  number counted from l + 1 (`label`: `1s`, `2s`, `2p`, `3d`, `4f`).
- `kind: "c1"`: `a` (`1a`, `2a`, …). `kind: "no_table"`: empty.
- An orbital or mode whose irrep cannot be decided clearly has `irrep: ""`.

Text files: XYZ and cube files are written as UTF-8 with pure ASCII comment
lines (`σg` → `sigmag`, `ν1` → `nu1`); the orbital endpoint answers
`text/plain; charset=utf-8`. Workspace folder names keep non-ASCII file names
(`水.xyz` → `<workspace>/水/`).

Shutdown: closing the window or stopping the server terminates a running
worker process; the server can be restarted on the same port at once (macOS,
Linux).

## 5. Self-test

`python -m orbitus --self-test DIR [--self-test-timeout 480] [--no-window]`
runs a scripted scenario of the page in the real window (WKWebView / WebView2)
without a human.

- The workspace is `DIR/workspace` (never `~/OrbiTUS`); DIR is created if
  needed. Since 0.2.2 this comes from the settings file `DIR/settings.json`
  (written at start, pointing at `DIR/workspace`) instead of an override:
  `--workspace`, `--settings` and `$ORBITUS_WORKSPACE` are ignored, and the
  user's settings file is never read or written (section 7). The page is opened at `/?selftest=1`. With `--no-window` the URL with
  `?selftest=1` is printed and the process waits for the report, so the scenario
  can also run in an ordinary browser.
- `POST /api/selftest/report` (token required; 404 `not_found` when the app was
  not started with `--self-test`). Body:
  `{"ok": true, "user_agent": "…", "steps": [{"name": "load_h2o", "ok": true, "detail": "…", "seconds": 0.4}], "errors": ["…"], "images": {"orbital_homo": "data:image/png;base64,…"}}`.
  `ok` must be a boolean. Image names must match `[A-Za-z0-9_-]{1,40}`; values are
  base64 PNG, with or without the `data:image/png;base64,` prefix; the body is
  capped at 20 MB. Anything else: 400 `bad_report`, nothing written. Only the
  first valid report is accepted. Answer `{"written": [paths]}`.
- Written: `DIR/report.json` (the body without `images`, plus `received_at`, `app`,
  `versions` as in `/api/meta`, `platform` = `sys.platform`, `frozen`, and
  `images` = the list of image names) and `DIR/<name>.png` per image.
  `DIR/server.log` (UTF-8) collects the job stage lines, job errors and the
  tracebacks of 500 answers.
- After the report the app stops any job, closes the window, stops the server and
  exits with 0 (`ok` true) or 1 (`ok` false). Without a report within the timeout
  it writes `{"ok": false, "errors": ["timeout"], …}` and exits with 2; the same
  code (with another error text) when the window cannot be opened or is closed by
  hand before the report.

## 6. Version 0.2: correlation methods, density of states, bond-length scan

These features existed in pyscf-cli and the lecture scripts (`--theory mp2/ccsd/ccsd_t`,
`calc_pyscf_dos.py`, `--pes`). Everything in sections 1–5 stays valid.

### 6.1 Correlation methods (MP2, CCSD, CCSD(T))

- `Settings.theory` is now one of `"hf"`, `"dft"`, `"mp2"`, `"ccsd"`, `"ccsd_t"`.
  For the last three the reference is Hartree–Fock with `method` as before
  (`auto`: RHF if spin = 0, else UHF). All electrons are correlated (no frozen
  core), as in the lecture scripts.
- `GET /api/meta` has `theories`:
  `[{"id": "hf", "label": "HF", "group": "平均場", "note": "…"}, {"id": "ccsd_t", "label": "CCSD(T)", "group": "電子相関", "note": "…"}]`.
- `ScfResult` gains two fields (for every theory):
  - `theory_label`: `"HF"`, the functional label (`"B3LYP"`), `"MP2"`, `"CCSD"`, `"CCSD(T)"`.
  - `correlation`: `null` for `hf` / `dft`, otherwise

    ```json
    {"method": "ccsd_t", "label": "CCSD(T)",
     "e_ref_ha": -74.9630, "e_ref_ev": -2039.8478,
     "e_corr_ha": -0.0495, "e_corr_ev": -1.3470,
     "e_t_ha": -0.0001, "e_t_ev": -0.0027,
     "converged": true, "timing_s": 0.4}
    ```

    `e_corr_*` is the whole correlation energy (for `ccsd_t` including the
    triples; `e_t_*` is the (T) part alone and is `null` for `mp2` / `ccsd`).
    `converged` refers to the coupled-cluster iterations (always true for MP2).
- With a correlation method, `e_tot_ha` / `e_tot_ev` of the `ScfResult` are the
  **total energy of the chosen theory** (`e_ref` + `e_corr`). `method_label`
  stays the label of the reference (`"RHF"`, `"UHF"`). `orbitals`, `levels`,
  `homo`, `lumo`, the orbital cubes and the density of states are those of the
  Hartree–Fock reference. `converged` is true only if the reference SCF and the
  correlation calculation both converged.
- Job events: `stage` lines for the correlation step; optionally
  `cc_iter` `{"cycle": 3, "e_corr_ha": -0.0491}` per coupled-cluster iteration.
- Jobs with a correlation method:
  - `scf`: reference SCF, then the correlation energy.
  - `optimize`: the geometry is optimised on the **reference (HF) surface**, as
    in the lecture script `calc_pyscf_relax.py`; the trajectory energies are HF
    energies; the final `scf` result carries the correlation energy at the final
    geometry; `OptimizeResult.note` says so in Japanese.
  - `vibration`: 400 `posthf_hessian` (vibrations are available for HF and DFT).
  - `modiagram`: allowed; CrystOD draws the Hartree–Fock orbitals; `note` says so.
  - `scan`: allowed; every point is a reference SCF plus the correlation energy.
- `POST /api/estimate`: `cost` and `seconds` take the correlation step into
  account and gain the key `scan` (cost of one scan with the given number of
  points). The request may carry `"scan": {"n_points": 21}` (default 21).

### 6.2 Density of states

`GET /api/dos?projection=lowdin` (or `mulliken`): the data from which the page
draws the density of states (DOS) of the current `ScfResult`. 404 `no_result`
when there is none for the current structure revision.

```json
{
  "revision": 3,
  "projection": "lowdin",
  "channels": ["restricted"],
  "states_per_orbital": 2,
  "orbitals": {"restricted": {"energy_ev": [-551.07, -34.22], "occ": [2.0, 2.0]}},
  "groups": [{"key": "O:s", "element": "O", "l": "s", "color": "#fe0300"},
             {"key": "O:p", "element": "O", "l": "p", "color": "#fe0300"},
             {"key": "H:s", "element": "H", "l": "s", "color": "#ffcccc"}],
  "weights": {"restricted": [[0.99, 0.80], [0.00, 0.05], [0.01, 0.15]]},
  "pairs": [{"key": "O-H", "a": "O", "b": "H"}, {"key": "H-H", "a": "H", "b": "H"}],
  "coop": {"restricted": {"O-H": [0.00, 0.21], "H-H": [0.00, 0.02]}},
  "cohp": {"restricted": {"O-H": [0.00, -5.10], "H-H": [0.00, -0.30]}},
  "icoop": {"restricted": {"O-H": 0.52, "H-H": -0.01}},
  "icohp": {"restricted": {"O-H": -20.1, "H-H": 0.2}},
  "homo_ev": -10.684, "lumo_ev": 15.831,
  "defaults": {"sigma_ev": 0.3, "points": 2000, "align": "absolute"}
}
```

- `weights[channel][g][i]` is the weight of group `g` (element × angular
  momentum) in orbital `i` (0-based position = orbital index − 1). For every
  orbital the weights add up to 1. `color` is the VESTA colour of the element.
- The page computes, with the normalised Gaussian
  g(E) = exp(−E² / 2σ²) / (σ √(2π)) and n = `states_per_orbital` (2 for one set
  of orbitals, 1 per channel for UHF/UKS):
  - DOS(E) = n Σᵢ g(E − εᵢ) in states/eV; partial DOS of a group: n Σᵢ wᵢ g(E − εᵢ);
  - COOP(E) = n Σᵢ `coop[pair][i]` g(E − εᵢ) and COHP(E) likewise with `cohp`
    (eV); the page plots −COHP, so that bonding is positive in both.
  UHF/UKS: the β channel is drawn downwards (negative).
- `coop[pair][i]` is the Mulliken overlap population of orbital `i` between the
  atoms of element `a` and the atoms of element `b`, per state:
  COOP_i = Σ_{μ,ν} C_μi S_μν C_νi over μ on an atom of `a` and ν on a
  *different* atom of `b` **and** μ on `b`, ν on `a` (both orders; for `a` = `b`:
  all ordered pairs of different atoms of that element). `cohp[pair][i]` is the
  same sum with the Fock matrix F of the converged SCF instead of S, in eV.
  Bonding: COOP > 0, COHP < 0. Sum rules, per orbital: on-site + all pair COOP
  = 1; on-site + all pair COHP = εᵢ. Relation to the lecture script
  `calc_pyscf_dos.py` (and pyscf-cli `dos.py`): their pair population sums one
  order only and uses the core Hamiltonian, so our COOP is exactly **twice**
  theirs, and our COHP uses **F instead of h_core** (as LOBSTER-type COHP).
  The Löwdin / Mulliken group weights are identical to the lecture script.
  `icoop` / `icohp` are the sums over the occupied orbitals weighted with the
  occupations. A pair appears only when the molecule has two different atoms
  for it.
- `energy_ev` are absolute orbital energies; "align to the HOMO" is done by the
  page (E − `homo_ev`).

Exports (`POST /api/export`):

```json
{"what": "dos_csv", "projection": "lowdin", "sigma_ev": 0.3, "points": 2000,
 "align": "absolute", "e_min": null, "e_max": null, "pair": "O-H"}
{"what": "figure_png", "name": "DOS", "data": "data:image/png;base64,…"}
```

- `dos_csv` writes `DOS_<name>.csv`: `energy_eV`, `total` (UHF: `total_alpha`,
  `total_beta`), one column per group key (UHF: `<key>_alpha`, `<key>_beta`; β
  negative, as drawn), and `COOP_<pair>` / `COHP_<pair>` when `pair` is given.
  For UHF/UKS the pair columns are `COOP_<pair>_alpha`, `COOP_<pair>_beta`
  (physical sign, bonding positive, **not** flipped) and their sum
  `COOP_<pair>`, which is the curve the page draws; likewise `COHP_<pair>_alpha`,
  `COHP_<pair>_beta`, `COHP_<pair>` (COHP itself; the page plots −COHP). `e_min` / `e_max` `null` = lowest orbital − pad to highest
  orbital + pad with pad = max(3 eV, 6σ), as in the lecture script. The numbers
  must equal what the page draws.
- `figure_png` saves any figure the page rendered: `<name>-<figure name>.png`.
  The figure name must match `[A-Za-z0-9_-]{1,40}`; the body is capped at 20 MB.

### 6.3 Bond-length scan

For a molecule with exactly two atoms (otherwise 400 `needs_diatomic`).

`POST /api/jobs` with `{"kind": "scan", "settings": Settings, "options": {"r_min": 0.5, "r_max": 2.5, "n_points": 21}}`:
`n_points` single-point calculations at equally spaced bond lengths (Å,
`0.2 ≤ r_min < r_max ≤ 10`, `3 ≤ n_points ≤ 101`; otherwise 400 `bad_options`),
from the shortest to the longest. The structure is not changed.

Event per finished point: `scan_point`
`{"index": 3, "r": 0.8, "e_tot_ha": -1.1108, "e_tot_ev": -30.2264, "converged": true}`.

Result (`ScanResult`):

```json
{
  "id": "s1",
  "label": "HF / STO-3G，2S = 0",
  "settings": {}, "method_label": "RHF", "theory_label": "HF",
  "atoms": ["H", "H"],
  "points": [{"index": 0, "r": 0.5, "e_tot_ha": -1.0429, "e_tot_ev": -28.378, "converged": true}],
  "minimum": {"index": 2, "r": 0.7, "e_tot_ha": -1.1173, "e_tot_ev": -30.403},
  "fit": {"ok": true, "r_e": 0.7122, "e_min_ha": -1.1175, "e_min_ev": -30.409,
          "k_ev_per_A2": 57.9, "freq_cm": 5480.0, "points_used": 5, "note": ""},
  "r_current": 0.74,
  "timing_s": 3.2
}
```

- `e_tot_*` is the total energy of the chosen theory at that bond length.
  A point whose calculation did not converge has `converged: false` (it is kept
  and drawn hollow) and is not used for `minimum` and `fit`.
- `fit`: a polynomial through the points around the lowest point gives the
  equilibrium bond length `r_e`, the energy there, the force constant
  k = d²E/dR² and from it the harmonic wavenumber ν̃ = √(k/μ) / 2πc (μ: reduced
  mass with the same atomic masses as the vibrational analysis). `ok` is false
  with a Japanese `note` when the lowest point is at an end of the range or
  there are too few converged points around it. `note` also reminds the student
  that this is an estimate and that ③ gives the proper value.
- `r_current` is the bond length of the working geometry.
- `GET /api/state`: `results.scans` is the list of ScanResults of the current
  molecule, oldest first, at most 8 (a ninth drops the oldest). Loading a
  structure (`POST /api/structure`) clears it; an optimisation does not.
- `POST /api/scans/clear` with `{}` removes all scans, with `{"id": "s1"}` one.
  Answer `{"scans": [remaining ScanResults]}`.
- Export `{"what": "scan_csv"}` writes `<name>-scan.csv` with one line per
  point: `series`, `label`, `r_A`, `E_Ha`, `E_eV`, `converged`.

### 6.4 Self-test

The scenario of section 5 gains the steps `mp2_h2o`, `dos_h2o` and `scan_h2`
(and the images `dos_h2o`, `scan_h2`).

### 6.5 Backend notes for version 0.2 (added with the backend, 2026-12-07)

Clarifications of 6.1–6.3 (the contract text above was not changed):

- COOP / COHP: definition, sum rules and relation to the lecture script are in 6.2.
- `pairs` lists the hetero pairs first (in order of first appearance of the
  elements), then the homo pairs: H2O → `O-H`, `H-H`.
- `dos_csv` column order: totals, groups (same order as `groups`, α before β),
  then COOP (UHF: `_alpha`, `_beta`, sum), then COHP likewise. With
  `align: "homo"`, `e_min` / `e_max` and `energy_eV` are relative to the HOMO.
  Accepted: 0.005 ≤ `sigma_ev` ≤ 10, 50 ≤ `points` ≤ 20000, `align` ∈
  {`absolute`, `homo`}; otherwise 400 `bad_options` (also for an unknown `pair`).
- `figure_png`: `data` is a `data:image/png;base64,` URL or bare base64; a
  bad name, bad base64 or a non-PNG body gives 400 `bad_options`.
- `correlation` also has `reference` (`"RHF"`, `"UHF"`, `"ROHF"`). ROHF
  reference: MP2 is PySCF's semi-canonical ROMP2; CCSD / CCSD(T) run as UCCSD
  (and its (T)) on the semi-canonical ROHF orbitals. `cc_iter.e_corr_ha` is the
  energy of the new amplitudes of that iteration (before the DIIS step).
- Scan: every point starts from PySCF's default initial guess, as pyscf-cli
  `energy --pes` (each point equals a single point at that bond length; a
  point on another SCF solution cannot drag its neighbours along). The atoms
  move along the bond axis of the working geometry around its midpoint.
  `scf_iter` events are not sent during a scan (only `stage`, `log`,
  `progress`, `scan_point`). `ScanResult` also has `reduced_mass_amu` and
  `revision`; `label` gains `，電荷 +1` for charged molecules and the method
  (`，ROHF`) when it is not `auto`. Fit: the (up to) five converged points
  nearest to the lowest one (two on each side when possible) are interpolated
  with a polynomial of degree n − 1 (quartic for five points); r_e is the root
  of dE/dr between the neighbours of the lowest point. Masses: PySCF's
  isotope-averaged masses, as `harmonic_analysis`.
- `POST /api/scans/clear` with an unknown `id`: 404 `no_result`. `scan_csv`
  with no scans: 404 `no_result`. The `series` column is the scan `id`.
- `estimate`: also `theory_label`; for a correlation method `seconds.vibration`
  is still the HF estimate (the job itself is refused with `posthf_hessian`).
  `hint` is one short sentence: the number of basis functions and a
  qualitative word for the heaviest relevant step (atom: エネルギー準位の計算;
  correlation method: 構造緩和; otherwise 振動解析), e.g.
  `基底関数 7 個．振動解析はすぐに終わります．`; the times are only in `seconds`.
- Student-facing texts use the lecture terms: 構造緩和, 結合長の走査, 振動解析,
  エネルギー準位, 状態密度; the fit note points to ② 構造緩和 and ③ 振動解析.
- `OptimizeResult` with a correlation method: `energy_change_ev` compares
  reference energies (first trajectory point with `correlation.e_ref_ev`), since
  the trajectory is on the HF surface.
- New error codes: `needs_diatomic`, `posthf_hessian`.

## 7. Version 0.2.2: results folder chosen in the app

The student can choose the folder that receives the results in the 「設定」
dialog of the header. The choice is saved and used again after a restart.

### 7.1 Which folder is used

1. `--workspace PATH` or `$ORBITUS_WORKSPACE`: an override for this run. The
   setting is then **locked** (cannot be changed from the page).
2. The folder saved in the settings file. If it cannot be used at start
   (cannot be created or is not writable: a removed USB stick, a deleted network
   share), the default is used for this run, the settings file stays as it is,
   and `warning` (below) says so; the page shows it once as a toast and a log line.
3. The default `~/OrbiTUS` (`%USERPROFILE%\OrbiTUS` on Windows).

The chosen folder itself is the root: molecule folders are created directly
inside it (`<folder>/<name>/`). `meta.workspace` is always the folder in use.

### 7.2 Settings file

UTF-8 JSON, `{"version": 1, "workspace": "/Users/…/結果"}` (`ensure_ascii=False`),
written atomically (temporary file `.settings-*.tmp` in the same folder, then
`os.replace`). A missing or unreadable file means "no settings". 0.3.0 adds the
key `language` (10.14).

| | location |
|---|---|
| `--settings FILE` or `$ORBITUS_SETTINGS` | that file (tests, self-test) |
| macOS | `~/Library/Application Support/OrbiTUS/settings.json` |
| Windows | `%LOCALAPPDATA%\OrbiTUS\settings.json` (the uninstaller removes it; an upgrade install keeps it) |
| others | `$XDG_CONFIG_HOME/orbitus/settings.json` (default `~/.config`) |

`python -m orbitus --settings FILE` sets `$ORBITUS_SETTINGS` for the run (like
`--workspace` sets `$ORBITUS_WORKSPACE`).

### 7.3 `GET /api/settings`

```json
{
  "workspace": "/Users/…/OrbiTUS",
  "default": "/Users/…/OrbiTUS",
  "is_default": true,
  "locked": false,
  "source": "default",
  "settings_file": "/Users/…/Library/Application Support/OrbiTUS/settings.json",
  "can_pick": true,
  "warning": null
}
```

- `source`: `"override"` (7.1 step 1), `"settings"` or `"default"`.
- `can_pick`: a native folder dialog is available (the page runs in the
  pywebview window); false with `--no-window` and `--browser`.
- `warning`: the Japanese start-up message when the saved folder could not be
  used (in the current language, 10.14), e.g. `保存先 /Volumes/USB/結果 が使えないため，既定の /Users/…/OrbiTUS に保存します．フォルダ /Volumes/USB/結果 を作れません（…）．`;
  null otherwise (and after a successful change).

### 7.4 `POST /api/settings/workspace`

```json
{"path": "/Users/…/Documents/計算 結果"}
{"reset": true}
```

Validates the folder, switches to it at once for everything written afterwards,
saves it in the settings file and answers like `GET /api/settings`. `reset`
switches to the default folder and removes `workspace` from the file. Files
already written stay where they are; nothing is moved or deleted.

Validation: surrounding whitespace and double quotes are removed, `~` is
expanded, the path must be absolute (on Windows with a drive or a UNC share),
an existing non-folder is refused, the folder is created (`makedirs`) and a
temporary file is created and removed in it. On any failure nothing changes.

| status | `code` | when |
|---|---|---|
| 400 | `bad_path` | no `path` string, empty, relative |
| 400 | `not_a_folder` | the path is an existing file |
| 400 | `cannot_create` | the folder cannot be created |
| 400 | `not_writable` | a file cannot be created in it |
| 409 | `busy` | a job is running |
| 409 | `locked` | an override is in force (7.1 step 1) |
| 500 | `settings_not_saved` | the settings file cannot be written (the folder in use does not change) |

### 7.5 `POST /api/settings/workspace/pick`

Body `{}`. Opens the native folder dialog of the window (pywebview
`create_file_dialog(FileDialog.FOLDER)`), starting in the current folder, waits
until it is closed and answers `{"path": "<chosen folder>"}` or `{"path": null}`
(cancelled). It only picks: the page puts the path into the text field and the
student applies it with 7.4. The server keeps answering other requests while the
dialog is open.

| status | `code` | when |
|---|---|---|
| 409 | `no_dialog` | no window (`--no-window`, `--browser`) |
| 409 | `dialog_open` | a dialog of this route is already open |
| 500 | `dialog_failed` | the dialog raised an exception (`detail` has it) |

### 7.6 Self-test

The scenario of section 5 gains the step `settings_workspace` (15 steps in all):
it reads `GET /api/settings`, changes the folder in the 「設定」 dialog to
`DIR/結果 フォルダ（テスト）` (a space and Japanese characters), checks
`GET /api/settings`, `meta.workspace` and that `structure_xyz` is saved inside
it, and changes back to `DIR/workspace` through 7.4.

## 8. Version 0.2.3: 137 sample molecules and the sample picker

### 8.1 Data

`src/orbitus/data/examples/<id>.xyz`, 137 files (125 molecules, 12 atoms),
listed in `engine/options.py` (`EXAMPLES`, `EXAMPLE_GROUPS`). The 31 examples
of 0.2.2 keep their ids, files and geometries. Line 2 of every new file says
where the structure comes from: a PubChem 3D conformer with its CID
(symmetrised to its point group, some re-optimised at HF/def2-SVP), an
idealised geometry, an experimental equilibrium bond length (the new
diatomics) or a hand-built geometry (BeH2, XeF2, BH3, B2H6). Ids are unique
also case-insensitively (Windows file names). PySCF 2.15's STO-3G has no Xe:
XeF2 and XeF4 need another basis (`bad_basis` with STO-3G).

### 8.2 `meta`

- `meta.examples[]` (display order: group by group): `id`, `label`
  (Japanese), `group`, `name_en`, `featured` (shown on the start screen),
  `formula`, `formula_html`, `natoms`.
- `meta.example_groups[]`: `{id, label}` in display order: `diatomic`
  二原子分子, `triatomic` 三原子分子, `hydride` 水素化物, `halide`
  ハロゲン化物と超原子価分子, `oxide` 酸化物・オキソ酸・単体, `hydrocarbon`
  炭化水素, `aromatic` 芳香族と複素環, `functional` 官能基をもつ有機分子,
  `bio` 生体に関わる分子, `atom` 原子. Since 0.3.0 `complex`, `dimer`,
  `reaction` and `shape` come between `bio` and `atom` (section 10).

### 8.3 Loading an example

`POST /api/structure {"example": id}` as before. Two values may come from the
table instead of the generic rules:

- `formula` / `formula_html`: an explicit conventional formula where Hill
  order would look odd (`H2SO4` instead of `H2O4S`, `SO2`, `NaCl`, `XeF4`, …).
- `suggested_spin`: an explicit 2S for triplet ground states (O2, B2, S2: 2).
  Otherwise the old rule (atoms by Hund's rules, O2 → 2, else the parity of
  the electron count); radicals such as NO, NO2 and OH come out as 1.

Both stay with the structure after an optimisation. `Structure.example` is the
id; the page reloads such a structure by its id when the symmetry options
change, so the formula and spin are kept.

### 8.4 Page

「サンプル分子 ▾」 opens a panel (`#samples-menu`) with a search field
(`#sample-search`) and the groups as headed sections with counts; every entry
is a `button.sp-item[data-id]`. The search matches the Japanese label, the
formula, `name_en` and the id (case-insensitive, NFKC, hiragana = katakana; all
words must match). Enter loads the first hit, Escape or a click outside closes
the panel, and 「該当する分子がありません．」 appears when nothing matches. The
button stays disabled while a job runs. The start screen shows the `featured`
examples and 「すべてのサンプル分子 (137 種類) を見る」, which opens the same
panel.

### 8.5 Self-test

Still 15 steps. `load_h2o` now opens the picker and clicks the entries like a
student; benzene is found by typing 「ベンゼン」 and pressing Enter.

### 8.6 Point-group detection

`engine/symmetry.EIGEN_TOLERANCES` gains a last value 1e-4 (now 0.01, 0.03,
0.1, 1e-4). Molecules whose two moments of inertia are nearly equal by accident
(cyclopentadiene) were treated as symmetric tops and came out as Cs; they now
get their full group (C2v). The new value comes last and only wins when it finds
more operations, so all other bundled samples keep their groups (pinned for all
137 in `tests/test_examples.py`).

## 9. Version 0.2.4: a worker that dies, safe mode, threads and memory

Background: PySCF 2.15.0's direct J/K code (`pyscf/lib/vhf/nr_direct.c`,
`CVHFnr_direct_drv`, used by the RHF gradient of a structure relaxation) mallocs
about 3.2 GB per OpenMP thread whatever the molecule size, and calls `exit(1)`
after `malloc(...) failed in CVHFallocate_JKArray` when that fails. Windows commits
such a malloc at once against the commit limit (RAM + page file), so a 16-thread
laptop with `OMP_NUM_THREADS` unset lost its worker with exit code 1 in 0.2.3.

### 9.1 `GET /api/jobs/{id}`

Two new fields:

```json
{"id": "j3", "kind": "optimize", "status": "running", "events": [], "next": 12,
 "elapsed_s": 3.2, "attempt": 2, "safe_mode": true, "result": null, "error": null}
```

- `attempt`: 1, or 2 while / after the automatic retry.
- `safe_mode`: the current attempt runs in safe mode.

The job id, polling (`since`) and `POST /api/jobs/{id}/cancel` work across the
retry: the events of the second attempt continue the same list, a cancel during
the retry stops it, and there is no retry after a cancel (also not when the cancel
arrives between the death and the start of the retry). The `t` of the events sent
by a worker counts from that worker's start (as before), so it starts again near 0
after a retry.

Only the job's watcher thread touches its worker processes. When the job ends
(answered, died, cancelled, or an unexpected error in the watcher itself), the
watcher stops every worker of the job (a retry worker that was started but not
taken over because a cancel came first included), removes the scratch folder,
clears the current job and, as its very last action, sets the job's done flag.
`POST /api/jobs/{id}/cancel` marks the job cancelled (once, however many cancels
arrive) and every caller waits up to 10 s for that flag, also when the job had
already ended. A new job waits up to 10 s for the previous job's flag (so two
workers never overlap); it never stops the previous worker itself. If the flag is
still not set, `POST /api/jobs` answers 409 with its own code (nothing is shown as
running then, so the page must not say "busy"):

```json
{"error": {"code": "previous_job_ending",
           "message": "前の計算プロセスがまだ終了していません．少し待ってから実行してください．"}}
```

The page shows it like any other error (toast and log).

New job error codes: `start_failed` (the worker process could not be started) and
`watch_failed` (an unexpected error in the app while it watched the job; `detail`
holds the traceback; the worker was stopped and the scratch folder removed, so the
next job can start).

### 9.2 Worker start-up and the first events

Inside the worker, in this order, before numpy or PySCF is imported (the payload
reaches the worker as pickled bytes and is unpickled only afterwards, so a numpy
array in it cannot load OpenBLAS early):

1. fd 1 / fd 2 go to `worker-output-N.txt` in the job's scratch folder, with
   `faulthandler` (all threads). On Windows also `SetStdHandle`, and the C runtime
   instances loaded in the worker are found with `K32EnumProcessModules` and used
   only through their module handle (no C runtime is ever loaded by name: that can
   load the bundle's own `_internal\ucrtbase.dll` as a second instance). For each UCRT
   instance (`ucrtbase.dll`, `ucrtbased.dll`) a `stdout` / `stderr` stream is reopened
   onto the file (`_wfreopen`, then `setvbuf` unbuffered) **only when it has no
   descriptor** (`_fileno` < 0, the windowed app). A stream that has a descriptor is
   never reopened, because `_wfreopen` would close that descriptor's OS handle, whose
   value may by now belong to something else: it is noted as `already the capture
   file` (its OS handle is Python's fd 1 / 2 handle) or `kept (open on another
   handle)`. Every call into an instance runs under its per-thread no-op
   invalid-parameter handler (restored afterwards); without that setter
   `_get_osfhandle` is not called. `msvcrt.dll` is listed (`present, not
   re-pointed`) and not touched: no library of OrbiTUS writes through it (PySCF's DLLs
   and `python312.dll` import the `api-ms-win-crt-*` set, i.e. the UCRT). This is done
   when the capture starts and again after `pyscf.scf` is imported (its DLLs load
   then; an import error there is only noted, the job reports it in the normal way);
   no instance is handled twice. The capture file's first lines say, per instance, its
   full path and what happened (`[OrbiTUS worker pid …; C runtimes at start: <path>:
   stream 1: fd -2 -> reopened (fd 3), …]`, `[OrbiTUS worker: C runtimes after
   loading PySCF: …]`), so that `fprintf(stderr, …)` of PySCF's DLLs
   is kept in the windowed app and the report shows which runtimes exist. **A safe-mode worker
   never re-points C runtimes** (header: `C runtimes: not re-pointed in safe mode`;
   fd 1 / 2, `SetStdHandle` and `faulthandler` stay), so that the automatic retry
   never runs this native code again. Not
   captured: anything a process writes before this point (a failure while
   multiprocessing starts the worker). The tail shown in reports is read as UTF-8
   with CRLF / CR turned into LF.
2. Threads (9.4) and PySCF's memory limit are set in the environment.
3. The first event is a `log` with a `worker` field. On Windows and Linux, and in
   safe mode everywhere, it is the Japanese thread line, e.g.
   `{"type": "log", "text": "この計算は 2 スレッドで実行します（仮想メモリの空き 9.8 GB，CPU 16 個）．", "worker": {…}}`.
   On macOS outside safe mode there is no Japanese thread line (PySCF's macOS
   build has no OpenMP; `lib.num_threads()` is always 1, so "N スレッド" would be
   untrue): the technical line below is the first event and carries `worker`.
   `worker`: `omp_threads`, `thread_source` (`safe`, `commit`, `commit_unknown`,
   `user`, `app`, `library`), `commit_available_mb`, `available_mb`, `cpus`,
   `low_commit`, `safe_mode`, `max_memory_mb`, `threads` (the five variables),
   `numpy_preloaded`, `pyscf_preloaded`. On Windows with less than 5.3 GiB of
   available commit a second `log` (`"warning": true`) says that virtual memory is
   short and that closing other apps or freeing space on the system drive helps.
   Then a technical `log` line (`worker: attempt …, threads …, PySCF max_memory … MB,
   available commit … MiB, …`) and the stage 「計算の準備中…」. In self-test mode
   the app also writes `[<job> <kind>] worker plan: attempt=… commit_available_mb=…
   available_mb=… omp_threads=… thread_source=… max_memory_mb=… safe_mode=… cpus=…`
   to the self-test's `server.log` (printed by the Windows CI for information).

### 9.3 A worker that dies without an answer

Messages come through a one-way pipe; the parent holds no copy of the writing end,
so a worker that ends (even in the middle of a message) gives EOF instead of a
hang. EOF, a broken pipe, a message that cannot be unpickled, and a message that
is not a pair `("event" | "result" | "error", dict)` count as a death when no
answer came. A worker whose message cannot be read is stopped by the app (after
waiting up to 2 s for it to end by itself when the bytes did not unpickle; at once
for a malformed message); its report then says `stopped by OrbiTUS: unreadable
message` (class `app_stopped`) with the reason (`last message unreadable: …`)
instead of decoding the exit code of the termination, and the error message reads
「計算プロセスから届いたデータを読めなかったため，アプリが計算プロセスを停止しました．…」.
A worker that dies right after sending its result is `done`.

When the job was not cancelled:

1. The parent decodes the exit code (`sysinfo.decode_exit_code`: Windows NTSTATUS
   values as unsigned or negative ints, POSIX signals, 1 / 3), reads the last 4000
   characters of the capture file, takes a memory snapshot, decides about the retry
   and appends the report with that decision to the app log (9.5).
2. First attempt in normal mode, and not stopped by the app for an unreadable
   message (class `app_stopped`: a protocol error of the app, which safe mode would
   not change; the job ends as in 4 with the note `no retry: the app stopped the
   worker because its message was unreadable`): the job starts again in **safe mode** and gets,
   atomically and only if no cancel came first, the events
   `{"type": "stage", "text": "計算プロセスが異常終了したため，安全モード（1 スレッド）でやり直します．", "attempt": 2}`
   and `{"type": "diagnostics", "text": "<report of attempt 1>\nretrying in safe mode (attempt 2)", "attempt": 1}`.
3. When the safe-mode attempt answers — with a result **or with a normal job
   error** (the process survived either way) — the event
   `{"type": "safe_mode", "text": "安全モード（1 スレッド）では計算プロセスが異常終了しませんでした．…", "reason": "<exit code summary>"}`
   follows once, and every later job of this app session starts directly in safe
   mode (its first event is a `log` saying so). The flag is not saved.
4. Otherwise (the retry died too, the death was already in safe mode, or the retry
   could not start) the job ends with status `error`:

```json
{"code": "worker_died",
 "message": "計算プロセスが異常終了しました（<summary>）．<explanation>．安全モード（1 スレッド）でのやり直しも異常終了しました．<memory sentence>詳しい情報は「ログ」タブにあります．",
 "detail": "<report of each attempt, each ending with the retry decision>\n\nThis report is also in the app log: <path>"}
```

`<summary>` is the decoded name and the exit code without parentheses, e.g.
`SIGKILL, exit code -9`, `STATUS_ACCESS_VIOLATION, exit code 3221225477, 0xC0000005`,
or only `exit code 9, 0x00000009` when the code has no name (no
"exit code 9 (exit code 9 …)"). The same summary is the `reason` of the
`safe_mode` event.

The memory sentence appears only when the captured output contains
`CVHFallocate_JKArray` (「PySCF が作業用のメモリ（1 スレッドあたり約 3.2 GB の仮想メモリ）を確保できませんでした．」)
or another allocation failure (`malloc(…) failed`, `Memory allocation still failed`,
`too many memory regions`, `MemoryError`, `bad_alloc`, `Cannot allocate memory`,
`not enough memory`, `paging file`), or the exit code is `STATUS_NO_MEMORY` /
`STATUS_COMMITMENT_LIMIT`; it is followed by the remedy (Windows: close other apps
or free space on the system drive; elsewhere: close other apps or use a smaller
basis / molecule). On Windows exit code 1 is explained as "a library ended the
process, or it was ended from outside" (exit(1), Task Manager and a failed start
all give 1); on macOS SIGKILL as 「OS によってプロセスが終了されました．メモリ不足はその原因の一つとして考えられます」
(no parentheses inside the message's own). Each report gives the exit code (decimal, and hex except for POSIX
signals), the decoded name and class (`memory`, `crash`, `killed`, `unknown`), any
allocation failure found, the attempt and mode, the thread variables the worker
reported, the logical CPU count, PySCF's `max_memory`, the memory at the start of
the attempt and at the death (Windows: also the commit limit and the available
commit), the platform and the tail of the captured output.

### 9.4 Threads and memory limit

- Parent process, at import (`orbitus/__init__.py`; `packaging/launcher.py` for the
  frozen app, kept equal by a test): macOS `OPENBLAS_NUM_THREADS=4` (unchanged);
  Windows `OPENBLAS_NUM_THREADS=4` and `OMP_NUM_THREADS=2`, each set only when the
  variable is unset, empty or not a positive count (`""`, `"abc"`, `"0"` are treated
  as unset; libgomp's nested form `"4,2"` counts as 4 and is the user's). The values
  the app set are recorded as `NAME=value` pairs, separated by `;`, in
  `ORBITUS_THREAD_DEFAULTS` (inherited by the workers). A variable counts as the
  app's default only while its current value still equals the recorded one, so a
  value the user set is never changed, even when an `ORBITUS_THREAD_DEFAULTS` was
  inherited from another OrbiTUS process (a user value that happens to equal the
  recorded one cannot be told apart and is treated as the app's).
  `OMP_STACKSIZE` is never set.
- Worker, Windows, when `OMP_NUM_THREADS` is the app's default or unset / empty /
  not a positive count (never left to the library default, which starts one thread
  per logical CPU):
  `clamp(floor((avail_commit - 2.0 GiB) / 3.3 GiB), 1, min(4, max(1, cpus // 2)))`
  with `avail_commit` = `ullAvailPageFile` (the system's figure: a Job Object's
  per-process memory limit is not reflected; on the CI runner a worker inside a
  6000 MiB job reported about 15 600 MiB, measured 2026-12-16); 2 (at most the cap)
  when it cannot be read (`sysinfo.commit_threads`).
  On the CI runner (4 logical CPUs) the plan gives 2 threads; PySCF's gradient has
  run there with 1, 2, 4 and 16 threads (the memory probe), about 3.24 GiB of commit
  per thread.
- Safe mode: `OPENBLAS_NUM_THREADS`, `OMP_NUM_THREADS`, `MKL_NUM_THREADS`,
  `NUMEXPR_NUM_THREADS`, `VECLIB_MAXIMUM_THREADS` = 1 in the worker (the mode is an
  argument of the worker entry point; the app's own environment is not changed).
- PySCF `max_memory` (was 4000 MB always): normal clamp(50 % of the usable memory,
  500, 4000) MB, safe clamp(25 %, 300, 2000) MB; 4000 / 2000 when unknown. Usable =
  available physical memory; on Windows the smaller of that and the available
  commit, minus the direct-J/K buffers of the worker's OpenMP threads
  (`usable − threads × 3.3 GiB`, 1 thread in safe mode), so that `max_memory` and
  the J/K buffers together stay within the commit available at the start (except
  where the lower clamp, 500 / 300 MB, applies). macOS / Linux: no subtraction
  (they only reserve the J/K buffers; 4000 MB with plenty of memory).
  `sysinfo.worker_memory_limit_mb`. Fixed when the worker starts and also put in `PYSCF_MAX_MEMORY` (read by
  PySCF at import), so Moles built by CrystOD follow; MP2 / CCSD / the Hessian take
  it from the Mole. It does not limit the 3.2 GB J/K buffer.

### 9.5 App log

`orbitus.log` in `%LOCALAPPDATA%\OrbiTUS\logs` (Windows), `~/Library/Logs/OrbiTUS`
(macOS) or `~/.cache/OrbiTUS` (others); `$ORBITUS_LOG_DIR` overrides the folder
(the tests and the self-test use it). Every app start writes one line
(`<time> app start: OrbiTUS <version>, pid <pid>, …`); every dead worker its report
with the retry decision; a safe-mode retry that answered one line; an internal
error of a job watcher its traceback. On Windows the frozen app also writes its
stderr there.

Rotation (above 2 MB the file is renamed to `orbitus.log.old`, replacing an older
one; best effort, never an error): the frozen app's launcher does it at start,
before it opens the file as its stderr (only the windowed Windows app opens it;
on macOS the streams exist and the launcher opens nothing); after that the open file cannot be renamed on Windows, so within one run
of the frozen Windows app the log is not rotated. In every other case (macOS, the
app from source, the self-test's own folder) `sysinfo.append_log` also rotates
before it writes a report. The launcher ignores `$ORBITUS_LOG_DIR`.

### 9.6 Page

The ログ tab has a 「ログをコピー」 button: the whole log (with the versions line)
as text on the clipboard. The reports of dead workers are in the log as `detail`
lines; when the job finally fails, the error detail does not repeat a report the
log already shows. When a retry starts, the live structure of a relaxation goes
back to the starting geometry (a scan back to the working bond length). The toast
shows only `message`; the `safe_mode` event adds a log line and an info toast.

## 10. Version 0.3

Version notes for 0.3.0 (`meta.app.version` = `"0.3.0"`):

- Everything in sections 1–9 stays valid. New fields of the 0.2.3 objects are
  additions; no field was removed or renamed.
- The backend and the page became registries (10.0, 10.2); every 0.3.0 feature is
  one backend module in `src/orbitus/features/` and one page module in
  `src/orbitus/web/js/features/`.
- New for molecules: IR intensities, Raman activities, thermochemistry and
  selection rules (10.3); excited states and UV-vis (10.4); solvent (10.5);
  D3(BJ) dispersion (10.6); scans of any bond, angle or dihedral, transition
  states and IRC (10.7); CASSCF / CASCI (10.8); Walsh and correlation diagrams
  (10.9); fragment interaction diagrams and ligand-field splitting (10.10).
- New: crystals (structure kind `crystal`, 10.11).
- Settings: molecules gain `solvent` and `dispersion`; crystals have their own
  keys. `meta.setting_keys` lists the molecule keys, `meta.setting_keys_by_kind`
  both kinds.
- Samples: 157 molecules and atoms (20 new, all hand-built and not optimised) in four new
  groups after `bio`: `complex` 遷移金属錯体, `dimer` 分子間相互作用 (二量体), `reaction`
  反応と遷移状態, `shape` 形を変えた構造 (相関図の相手); `atom` stays last. `meta.examples[]`
  gains `charge`, and a Structure gains `suggested_charge` (the charge of a bundled ion, else 0;
  the page sets the charge from it on loading, together with `suggested_spin`). Crystal samples
  have their own list (10.11).
- Result fields: `vibration.theory_label`, thermochemistry `theory_label`, and in the optimisation
  result `max_shift_a` (largest displacement of an atom between the start and the final geometry
  after aligning them, Å). A converged optimisation that moved the atoms by less than 0.02 Å and
  carries the 「結合でつながっていない」 warning adds a note to check the structure with ⑤ 走査.
- Advanced actions are numbered ⑥ 励起状態, ⑦ 遷移状態の探索, ⑧ IRC, ⑨ CASSCF,
  ⑩ ウォルシュ図・相関図, ⑪ 配位子場. Every message that asks for ① reads
  「先に ① エネルギー準位を計算してください．」. Messages that name another step carry its number
  (「先に ⑦ 遷移状態の探索を実行してください．」, 「先に ⑥ 励起状態を実行してください」,
  「先に ⑤ 走査を実行してください」, 「⑧ 反応経路（IRC）」); ⟨S²⟩ is written with U+27E8/27E9.
- Point groups: see 10.1 (repair of a name/order mismatch, `modiagram_symmetry`).
- The window self-test has 32 steps (10.12); the default `--self-test-timeout` is 480 s (was 240).

### 10.0 Registries (backend)

Since 0.3 the backend has no per-kind if-chains: a feature is a module plus one
line in `src/orbitus/features/__init__.py` (`FEATURES`). `features.load_all()`
imports the list once, in the server (at start) and in every worker (spawn).
`features/core.py` registers what 0.2.3 had. Registrations happen at import;
the module that holds a job's `runner` is also imported in the worker, so
settings and hooks registered there apply in the worker too. Feature code
raises `orbitus.errors.ApiError(status, code, message, detail="")` for refusals.

- **Job kind** (`orbitus.jobkinds`): `register(JobKind(kind, runner, validate=None,
  apply=None, result_key=None, list_max=0, cleared_by_new_geometry=True,
  structure_kinds=("molecule",), estimate_key=None, json_view=None))`.
  `runner` = `"package.module:function"`, `fn(payload, emit) -> out`, run in the
  worker; `payload` = `{symbols, coords, settings, sym, tolerance, symmetrize}` +
  what `validate(app, structure, settings, options) -> dict` returns (server,
  before the job starts; may read `app.session`, e.g. `app.session.arrays`).
  `apply(session, out, revision) -> result` (server, session lock held; revision
  already checked) stores the result; without it `results[result_key] =
  out[result_key]` (with `revision`; a list result (`list_max > 0`) gets
  `id` = key + number and keeps the last `list_max` entries). Kinds whose name
  starts with `_` (`_sleep`, `_crash`) cannot be started over HTTP.
  `POST /api/jobs` refuses a kind whose `structure_kinds` lacks the current
  `structure["kind"]` (absent = `"molecule"`) with `wrong_structure_kind`
  (「この計算は分子でだけ使えます．」).
- **Results and arrays**: `/api/state.results` has one entry per registered
  `result_key` (`null`, or `[]` for list results), in registration order.
  numpy arrays may travel in the payload and in `out` (pickled); `apply` puts
  them into `session.store[result_key]`, which is dropped with that result (new
  structure, `replace_geometry` unless `cleared_by_new_geometry=False`,
  `session.drop_result(key)`). Arrays are removed from everything sent as JSON
  (job result, `/api/state`, `results_json`). `json_view(result)` trims a result
  for `results_json` (modiagram drops `html`).
- **Export** (`orbitus.registry`): `register_export(what, fn(app, body))`; `fn`
  returns the path written (answer `{"path": …}`) or a dict. The structure check
  and the results folder come first, unknown `what` = `bad_export`.
- **Route**: `register_route("GET", "/api/x", fn(app, query: dict[str, str]))` or
  `register_route("POST", "/api/x", fn(app, body: dict))` → `(status, obj)` or
  `(status, (bytes, content_type))`. Exact path; built-in routes win; token and
  Host are checked before. An `ApiError` becomes the usual `{error: {code, message, detail}}`.
- **Setting** (`engine.options`): `register_setting(key, default, normalize=fn(value,
  settings) -> value, structure_kinds=("molecule",))`; raise `SettingsError(code,
  message)` to refuse. `normalize_settings(settings, structure_kind="molecule")`
  fills defaults, drops unknown keys, calls the normalizers in registration
  order (the six 0.2.3 keys first). `/api/meta` lists `setting_keys` (molecule)
  and `setting_keys_by_kind`; the page compares these keys for staleness.
- **Cost estimate** (`engine.options`): `register_estimate(key, fn(ctx) -> seconds | None)`;
  `fn` returns calibration-machine seconds *without* the safety factor (multiplied
  by `SAFETY` and classed light/medium/heavy like the core keys); `ctx` =
  `{nao, natoms, nelec, settings, n_scan, unrestricted, request (the estimate
  body), times (core keys, safety included), raw_times}`. The key appears in
  `cost` and `seconds` of `/api/estimate`; core numbers are unchanged.
  `/api/meta.estimate_keys` = `{kind: JobKind.estimate_key}`: the entry the page
  uses for the heavy-job confirmation.
- **Per structure kind** (`orbitus.registry`): `register_settings_check(kind,
  fn(app, structure, settings))` (raise ApiError) is run by `settings_for` after
  `normalize_settings(settings, kind)`; `register_estimator(kind, fn(app, body) ->
  dict)` answers `/api/estimate`. Kind `molecule` (features/core.py): parity,
  basis data per element, functional available; the 0.2.3 estimate. A kind
  without an estimator answers `ok: false, code: "no_estimate"`.
- **Mean-field hook** (`engine.calc`): `MF_HOOKS.append(fn(mf, mol, settings) -> mf)`,
  applied in order at the end of `make_mf` (single point, optimisation, Hessian,
  scan; not the CrystOD MO diagram). Empty in 0.3.0 core.
- **SCF result hook** (`engine.calc`): `SCF_RESULT_HOOKS.append(fn(res, mf, mol, settings))`,
  called at the end of `scf_result` with the `mf` of `make_mf` (after `MF_HOOKS`); may add JSON-ready
  keys to `res`; an exception is logged (`log` event) and ignored. Empty in the core. Since 0.3.0 a hook
  may also take an `emit=` keyword (it is then called with the job's event function and can write to the
  job log; `environment` logs E_solv this way). `mf.chkfile` is None (no checkpoint file is written).

Example (`src/orbitus/features/thermo.py` + `"orbitus.features.thermo"` in `FEATURES`):

```python
from ..errors import ApiError
from ..jobkinds import JobKind, register
from ..registry import register_route

def validate(app, structure, settings, opts):
    if len(app.session.symbols) < 2:
        raise ApiError(400, "needs_molecule", "原子 1 個では熱化学量は計算できません．")
    return {"temperature": float(opts.get("temperature", 298.15))}

def run(payload, emit):                       # worker
    from ..engine import thermo               # heavy imports inside
    res, hess = thermo.run(payload, emit)
    return {"thermo": res, "hessian": hess}   # hess: numpy array

def apply(session, out, revision):            # server
    out["thermo"]["revision"] = revision
    session.results["thermo"] = out["thermo"]
    session.store["thermo"] = out["hessian"]
    return out["thermo"]

register(JobKind("thermo", "orbitus.features.thermo:run", validate=validate,
                 apply=apply, result_key="thermo"))
register_route("GET", "/api/thermo", lambda app, q: (200, app.session.results["thermo"]))
```

### 10.0a What 0.3.0 registers

Taken from the registries of the running code (`features.load_all()`).

**Job kinds** (`POST /api/jobs`). "Kept" = `cleared_by_new_geometry=False`
(the result stays when the working geometry changes; every result is dropped
with a new structure). Kinds starting with `_` are internal.

| kind | result key | structure kind | kept | section |
|---|---|---|---|---|
| `scf` | `scf` | molecule | | 3 |
| `optimize` | `optimize` | molecule | | 3 |
| `vibration` | `vibration` | molecule | | 3, 10.3 |
| `modiagram` | `modiagram` | molecule | | 3 |
| `scan` | `scans` (list, last 8) | molecule | yes | 6.3, 10.7 |
| `raman` | `raman` | molecule | | 10.3 |
| `excited` | `excited` | molecule | | 10.4 |
| `tsearch` | `ts` | molecule | | 10.7 |
| `irc` | `irc` | molecule | yes | 10.7 |
| `casscf` | `casscf` | molecule | | 10.8 |
| `orbpath` | `orbpath` | molecule | yes | 10.9 |
| `fragdiagram` | `fragdiagram` | molecule | | 10.10 |
| `crystal_scf` | `cscf` | crystal | | 10.11 |
| `crystal_bands` | `cbands` | crystal | | 10.11 |
| `crystal_dos` | `cdos` | crystal | | 10.11 |
| `crystal_bridge` | `cbridge` | crystal | | 10.11 |

**Exports** (`POST /api/export`, `what`): 0.2.3: `structure_xyz`, `orbital_cube`,
`vibration_xyz`, `modiagram_html`, `results_json`, `dos_csv`, `scan_csv`,
`figure_png`. 0.3.0: `ir_csv`, `raman_csv`, `thermo_csv` (10.3); `excited_csv`,
`uvvis_csv`, `excited_cube` (10.4); `scan_xyz`, `irc_csv`, `irc_xyz` (10.7);
`casscf_csv` (10.8); `orbpath_csv`, `orbpath_xyz` (10.9); `fragdiagram_csv`,
`ligandfield_csv` (10.10); `crystal_cif`, `crystal_poscar`, `cbands_csv`,
`cdos_csv`, `crystal_orbital_cube` (10.11).

**Routes** added by features:

| route | section |
|---|---|
| `GET /api/thermo`, `GET /api/thermo/curve` | 10.3 |
| `GET /api/excited/cube` | 10.4 |
| `GET /api/environment/solvents` | 10.5 |
| `GET /api/dispersion` | 10.6 |
| `POST /api/geometry/use`, `POST /api/irc/keep_cancelled` | 10.7 |
| `GET /api/casscf/space`, `GET /api/casscf/cube` | 10.8 |
| `GET /api/orbpath/options`, `GET /api/orbpath/cube` | 10.9 |
| `GET /api/fragdiagram/guess`, `GET /api/fragdiagram/cube`, `GET /api/ligandfield` | 10.10 |
| `GET /api/crystal/samples`, `GET /api/crystal/dos`, `GET /api/crystal/orbital`, `GET /api/crystal/orbital_info` | 10.11 |

**Settings**: molecule `theory xc basis charge spin method` (0.2.3), `solvent`
(default `"none"`, 10.5), `dispersion` (`"none"`, 10.6); crystal `crystal_xc`
(`"lda"`), `crystal_basis` (`"gth-szv"`), `kmesh` (4), `ke_cutoff` (`"auto"`),
`smearing` (`"auto"`) (10.11).

**Estimate keys** (`cost` / `seconds` of `/api/estimate`): 0.2.3 `scf optimize
vibration scan`; 0.3.0 `raman`, `excited`, `scan_relaxed`, `tsearch`, `irc`,
`casscf`, `orbpath`, `fragdiagram`, `fragdiagram_reuse`. Some appear only when
the request asks for them (10.7, 10.8, 10.9). Crystals have their own estimator
(10.11). `/api/estimate` also returns `theory_label` since 0.3.0.

**Error codes added in 0.3.0** (Japanese `message` as always; details in the
sections):

| section | codes |
|---|---|
| registries (10.0) | `wrong_structure_kind`, `bad_export`, `no_estimate` |
| 10.3 | `needs_vibration`, `settings_changed`, `solvent_unsupported` |
| 10.1 | `modiagram_symmetry` |
| 10.4 | `rohf_excited`, `no_excitation`, `unstable_scf` |
| 10.5 | `bad_solvent` |
| 10.6 | `dispersion_correlated`, `dispersion_no_params`; worker: `d3_element`, `no_d3_params`, `d3_version` |
| 10.7 | `bad_coordinate`, `ring_bond`, `not_bonded`, `linear_dihedral`, `posthf_relaxed`, `posthf_hessian`, `needs_polyatomic`, `needs_ts`, `bad_coords`, `not_cancelled`, `stale`; worker: `ts_scf_failed`, `ts_hessian_failed`, `ts_failed`, `ts_frequency_failed`, `irc_scf_failed`, `irc_hessian_failed`, `irc_finish_failed`, `irc_failed` |
| 10.8 | `needs_scf`, `needs_hf`, `scf_not_converged`, `cas_empty`, `cas_no_electrons`, `cas_no_holes`, `cas_open_shell`, `cas_split_set`, `cas_too_large`, `orbital_mismatch` |
| 10.9 | `bad_atoms`, `atoms_clash`, `no_target`, `bad_target`, `atoms_differ`, `atoms_order`, `same_structure` |
| 10.10 | `bad_fragment_charge`, `bad_fragment_spin`, `no_metal`, `several_metals`, `no_d_basis` |
| 10.11 | `disordered`, `too_large`, `bad_element`, `no_periodic`, `odd_electrons`, `stale_scf`, `not_chain`, `not_s_basis`, `too_much_memory` |
| worker-side, any feature | `bad_value`, `bad_geometry` (moving atoms, thermochemistry), `bad_occupation` (CASSCF), `bad_size` (molecule → crystal), `d4_unavailable` |

### 10.1 Symmetry helpers

`engine/symmetry.py`, all in the working frame of the structure (the frame of
`sym["ops"]`, 3×3 matrices on Cartesian column vectors). Functions transform as
(O_R f)(r) = f(R⁻¹ r). Irrep names are lower case (`a1`, `e1u`, `e'`).

- `table_info(sym)` → `{irreps, dims, characters (n_irreps × n_ops, same order as
  sym["ops"]), classes, norms}` for kind `table`, else `None`. CrystOD tables
  are real: a complex-conjugate pair is one row of dimension 2 with norm 2.
- `ao_representations(mol, sym)` → `(S, [G_R])`: `S` the AO overlap, `G_R` the AO
  representation (not multiplied by S): `G_R @ c` are the coefficients of the
  rotated orbital; character of a set of MOs = `tr(Cᵀ S G_R C)`. Empty list for
  kinds without operations; ValueError if the geometry lacks the symmetry.
- `function_irreps(sym)` → `{"x": "b1", …, "rz": …, "x2": …, "yz": …, "vector":
  {irrep: [...]}, "rotation": {...}, "quadratic": {...}}` by projection with the
  characters; partners listed together (`"e1u": ["x", "y"]`), quadratics named
  `x2+y2`, `x2-y2`, `2z2-x2-y2`, … when single monomials are not basis
  functions (then the single key is `null`). Linear: closed form σ+/π/δ (C∞v),
  σg+/σu+/πg/πu/δg (D∞h), rz = σ-(g). `c1`: all `a`. `atom`, `no_table`: `None`.
- `direct_product(sym, a, b)` → `{irrep: multiplicity}` (kind `table` only).
- **Point-group repair (0.3.0).** `analyze` compares the order of the group name returned by the
  detection (pymatgen, through CrystOD) with the number of operations found. Only when they differ it
  recounts the operations (`group_order`, `_all_operations`, `group_name`, `_repair_group`) and uses
  the group whose name and order agree; the structure's notes then start with a Japanese sentence such
  as 「自動判定の点群 Th は見つかった対称操作の数と合わないため，対称操作を数え直して点群 S6 としました．」
  (shown in the 構造 tab). If no consistent group is found the search is repeated with half the
  tolerance (`point_group.tolerance`, section 2). Every structure whose name fits its operation count takes the 0.2.3 path unchanged. Among
  the 157 samples this concerns [Co(NH3)6]3+ (now S6, irreps Ag Eg Au Eu) and [Fe(H2O)6]2+ (Th of
  order 24, irreps Ag Au Eg Eu Tg Tu); both were added in 0.3.0.
- **`modiagram_symmetry`** (400, `POST /api/jobs` kind `modiagram`, refused at validation before any
  SCF; the same error if it reaches the worker): CrystOD's own point-group detection inside
  `PyscfDiagram` gives a group name whose order differs from the number of operations it found
  (pymatgen: the S6 / Th complexes above come out as "Th" with 6 operations). `detail` names the group
  and the operation count, e.g. `crystod.mol.get_symmetry: Th with 6 operations (order of Th: 24)`. The
  message says that the labelled levels are in ① (`engine/modiagram.check_symmetry`).

### 10.2 Page registries

A page feature is a module `web/js/features/<name>.js` plus one line
`import './<name>.js';` in `web/js/features/index.js`. It calls the functions of
`web/js/registry.js` when it is evaluated; `main.js`, `actions.js`,
`panel-left.js`, `store.js`, `selftest.js`, `strings.js` and `index.html` are
not edited. `features/core.js` registers what 0.2.3 had (six tabs, ①–⑤, five
job kinds, result keys `scf optimize vibration modiagram scans`, the 15
self-test steps in `features/core-selftest.js`).

- `registerStrings({ja: {key: text}, en: {key: text}})` merges the page's language into `S` (10.14); `registerCss('css/x.css')`
  adds a `<link>`. A duplicate key (string, tab, action, job, result, step) is
  logged (`console.error`) and ignored; the self-test reports it as an error.
- `registerResult(key, initial, {settingsSource})` → `state.results[key]`:
  reset to a copy of `initial` on a new structure, taken from
  `GET /api/state` `results[key]` on reload (`initial` again when missing).
- `registerTab({id, label, order, init(pageEl), visible(state)?, orbitalKeys?,
  structureKinds?})`: button `#tabs button[data-tab=id]` and
  `div.tab-page#page-<id>`, sorted by `order` (core: 10…60); `init` runs once.
  A tab whose `visible(state)` is false is hidden (the first visible tab is
  selected instead). Two rows: tabs without `visible` (always present) fill
  the first row as in 0.2.3; tabs with `visible` (result tabs) go to a second
  row below it (natural width, left-aligned, wraps when full; no space while
  none of them is shown). `row: 'main' | 'extra'` overrides the default.
- `registerAction({id, kind, section: 'basic'|'advanced', order, title, desc,
  blockReason(state) → ''|text, done(state)?, onClick(state)?, estimate?,
  structureKinds?})`: a button `#left .action[data-kind=kind][data-action=id]`.
  Defaults: click = `runJob(kind)`; done = the job's result is present. The
  common reasons (no structure, job running, estimate refused) come first.
  `basic` actions are numbered 1, 2, … in 「計算」, `advanced` ones continue in
  the collapsible 「発展」 (`<details>`, open state in localStorage
  `orbitus.advancedActionsOpen`; not rendered when no advanced action exists).
  `estimate: true` lists the action's time in the estimate box as ①…, under
  the key `meta.estimate_keys[kind]` (else `kind`); `estimateKey: 'x'` uses
  `estimate.seconds.x` instead. The heavy-job confirmation of `runJob` reads
  `estimate.cost[meta.estimate_keys[kind]]` (else `cost[kind]`, as in 0.2.3).
- `registerJob({kind, label?, resultKey?, listMax?, apply(res, state)?, tab?,
  tabOnStart?, onStart(job)?, onEvent(ev, job)?, onRetry(job)?,
  onFinish(job, response)?, jobPlot(job)?, progressText?})`. Default `apply`: `results[resultKey] = res`,
  or for a list result replace the entry with the same `id`, append, keep the
  last `listMax`. `tab` is shown when the job is done. `onEvent` gets every
  event after the built-in handling (`stage log scf_iter geom_step progress
  cc_iter`). `jobPlot(job)` → `{title, points: [{x, y}]}` or `null` (= CC
  iterations, else SCF cycles) is the job card's live plot. `label` fills
  `S.kindNames[kind]`.
  `onRetry(job)` is called with the page's job object when the worker died and
  the job starts again in safe mode (`stage` event with `attempt` > 1, 9.3),
  before any event of the new attempt. The core has by then emptied `progress`,
  `scfIters`, `geomSteps`, `ccIters` and `scanPoints`; the feature must drop
  whatever else its `onEvent` collected and put the working geometry back if it
  showed trial geometries. Set by `optimize`, `scan`, `tsearch`, `irc` (working
  geometry), `orbpath` (`job.odPoints`) and `casscf` (`job.casIters`).
- `registerSettingControl({key, section: 'main'|'advanced', order,
  render(box, state, onChange(value)), update(state)?, summary(state)?,
  structureKinds?})`: placed after the built-in controls of its section
  (`advanced` = inside 「詳細設定」). `onChange` goes through `updateSettings`
  (estimate and staleness react). A key missing from `state.settings` takes
  `meta.defaults.settings[key]`. `summary` (e.g. 「水中」) is appended to the
  method line of 「エネルギー準位」 for the result's settings.
- Structure kinds: tabs, actions and setting controls carry `structureKinds`
  (default `['molecule']`) and are shown only when it contains
  `state.structure.kind` (absent = `'molecule'`, also with no structure).
- `registerSelfTest({name, order, run(T), timeout?})`: `run` returns the detail
  text or throws; `T` = harness helpers (`$ $$ flushNow sleep waitFor check report
  actionButton(kind) tabButton(id) runAction(kind) loadExampleViaMenu
  loadExampleViaSearch waitSettled setTheory setHfSto3g grab colourStats
  imageDiff pct …`). Core steps use orders 10…150; the report format is unchanged.
- Staleness: `store.sameSettings` compares every key of `meta.setting_keys`
  (the six 0.2.3 keys when the server does not send it); `xc` only for DFT.

Reusable chart: `web/js/chart.js` `new Chart(box, {xLabel, yLabel, xReversed,
topAxis: {label, map, inverse?}, onPick(seriesId, i), onHover})`,
`setSeries([{id, type: 'line'|'sticks'|'markers'|'segments', x, y |
segments: [{x0, x1, y}], color, width, dash, label, pickable, labels}])`,
`setRange({x, y})`, `setSelection(id, i)`, `setVerticalLines([{x, label}])`,
`toSvg()` (for `figure.saveSvgFigure`). Usage notes at the top of the file.

Viewer helpers for features (`web/js/actions.js`; pure parts in `web/js/frames.js`):
- `showCustomCube({key, title, subtitle?, load, coords?, kind?})` shows an
  isosurface from a cube text the feature fetched itself (`load: async () =>
  cubeText`) in the orbital card: title line, isovalue / opacity sliders, close
  (the grid-point buttons and 「cube ファイルを保存」 are hidden; 「画像を保存」 in the
  toolbar works as usual). Same two colours for `kind: 'orbital'` (± lobes,
  default) and `'density'` (± difference density). Cached on the page under
  `custom|<structure revision>|<key>` in the orbital cube cache (48 entries in
  all); a newer call, a normal orbital, a job start, a new structure or 「軌道を消す」
  cancels a pending load. `coords` (N×3 Å, same atoms) is shown while the cube
  is displayed; without it the working geometry is shown. Resolves `true` when
  shown. `state.orbital` is then `{custom: key, title, subtitle, kind}`
  (normal orbitals: `{channel, index}`), so panels can mark their own
  selection; ↑/↓ stepping does nothing for it.
- `previewGeometry(coords | null, {label}?)` shows another geometry of the
  same atoms (scan point, IRC frame, Walsh point); `null` restores the working
  geometry. It stops the vibration, an orbital or custom cube, the optimisation
  replay and the bond-length view; any of those (and a job start or a new
  structure) restores the working geometry in turn. `state.preview` is
  `{label, playing}` or `null`; the label replaces the measuring hint chip.
  Returns `false` for coords that are not N×3 finite numbers.
- `playGeometries(frames, {fps = 10, loop = false, onFrame(i)?, label?})`
  animates N×3 frames with the fast `viewer.setCoords` path and returns
  `stop()`. Timing follows the clock, so a throttled page may skip frames (and
  `onFrame` calls). Without `loop` the last frame stays after one pass;
  `stop()` halts on the frame shown; `previewGeometry(null)` goes back.

Feature loading (`web/js/features/index.js`, logic in `web/js/featureloader.js`):
one line per feature, `{ module: './x.js', selftest: './x-selftest.js' }`, in
registration order. The modules are loaded one after the other with `import()`
(same-origin URLs served like every other web file; no build step), and
`main.js` starts only when all have loaded or failed (top-level await). A
missing or broken module costs only its own feature: it is written to the log
tab and `console.error`, listed in `featureFailures`, and registered as a
failing self-test step `load_feature ./x.js` (order 5). The self-test module is
loaded right after its feature and only if that loaded; a feature must not
import its `*-selftest.js` itself. Test hook: `?orbitus_fail_feature=./x.js`
loads a non-existent file in place of that entry.

Generic calls for feature routes (`web/js/api.js`): `api.get(path, params?,
{text}?)` and `api.post(path, body?, {text}?)`, with the token, errors
(`ApiError`) and connection hooks of the built-in calls. `path` is
`'/api/x/y'` or `'x/y'` (= `/api/x/y`); `params` becomes the query string
(`undefined` / `null` values left out); `{text: true}` returns the answer as
text (e.g. a cube file) instead of JSON.

### 10.3 Vibrational spectra and thermochemistry (feature `vibspec`)

Feature module `features/vibspec.py` (engine: `engine/vibspec.py`, `engine/thermo.py`); page
`web/js/features/vibspec.js` (views in `vibspec-views.js`, helpers `vibspec-math.js`).

#### VibrationResult: new fields

The vibration job (kind `vibration`, unchanged request) adds IR intensities, the selection
rules and the thermochemistry at 298.15 K / 1 atm. No extra SCF: the IR intensities come from
the CPHF solution the analytic Hessian solves anyway.

```json
{
  "vib_id": "v1765472316123456789",
  "modes": [{"index": 0, "label": "ν1", "freq_cm": 2170.0, "irrep": "a1", "...": "...",
             "ir_intensity": 7.2314}],
  "levels": [{"label": "ν1", "modes": [0], "degeneracy": 1, "...": "...", "ir_intensity": 7.2314}],
  "ir": {"method": "analytic", "method_label": "解析的（ヘシアンの CPHF 解から）", "unit": "km/mol",
         "sum_rule_error_au": 3.4e-15, "max_intensity": 44.2896, "timing_s": 0.0, "note": ""},
  "selection": {
    "point_group": "C2v", "point_group_html": "C<sub>2v</sub>", "kind": "table",
    "gamma_vib": "2A1 + B2", "gamma_vib_html": "2A<sub>1</sub> + B<sub>2</sub>",
    "centrosymmetric": false, "mutual_exclusion": false,
    "irreps": [{"irrep": "a1", "irrep_html": "A<sub>1</sub>", "count": 2, "ir_active": true,
                "components": ["z"], "raman_active": true, "quadratic": ["x2", "y2", "z2"]},
               {"irrep": "b2", "irrep_html": "B<sub>2</sub>", "count": 1, "ir_active": true,
                "components": ["y"], "raman_active": true, "quadratic": ["yz"]}],
    "note": ""},
  "thermo": {"temperature_k": 298.15, "pressure_atm": 1.0, "...": "ThermoResult, see below"}
}
```

- `ir_intensity` (km/mol) = 974.88011 · |Σ_A,j APT_aAj · L_iAj|² with the atomic polar tensor
  (dμ/dR, a.u.) and the normal mode L of `harmonic_analysis` (amu^-1/2). A level carries the
  sum over its degenerate modes. Imaginary modes get an intensity too (not drawn in spectra).
- `ir.method`: `analytic` (route c: CPHF of the Hessian, captured by wrapping the private
  `hobj.solve_mo1` of PySCF 2.15.0), `finite_field` (fallback: 6 SCF + gradient runs in fields
  ±0.001 a.u. when the capture fails or the acoustic sum rule Σ_A APT = q·I is violated by more
  than 1e-3 a.u.; `note` says so, `detail` has the reason), or `none` (both failed: every
  `ir_intensity` is `null`, `note` explains). `sum_rule_error_au` = max |Σ_A APT − q I|.
- `selection.irreps`: one entry per irrep of Γ_vib (order of Γ_vib), from
  `symmetry.function_irreps` (components in the working frame; quadratic names as there,
  e.g. `x2-y2`). `mutual_exclusion` is true when the group has an inversion centre and no irrep
  is both IR and Raman active. Kinds `no_table`/`atom`: `irreps: []` and a `note`; `c1`: one row `a`.
- `vib_id`: set by the server when the result is stored; a Raman result belongs to one `vib_id`.
- Stored arrays (`session.store["vibration"]`, never in JSON): `norm_mode` (nmode × natm × 3),
  `apt` (3 × natm × 3, or None) and `thermo_input`.
- A new vibration result drops the `raman` result (server and page).

#### Job kind `raman`

`POST /api/jobs {"kind": "raman", "settings": {...}, "options": {}}`. 19 SCF + analytic gradient
runs in homogeneous fields (0, ±F e_a, ±F e_a ± F e_b; F = 2e-3 a.u., conv_tol 1e-12,
conv_tol_grad 1e-9, DFT grid level 4); dα/dR = −∂²g/∂F_a∂F_b, projected on the stored normal
modes. Events: `stage`, `progress` (one per run, `text` 「電場をかけた SCF と勾配 k/19」), `log`.
Result key `raman` (cleared by a new geometry, dropped by a new vibration result):

```json
{
  "settings": {"theory": "hf", "basis": "sto-3g", "...": "..."}, "method_label": "RHF",
  "vib_id": "v1765472316123456789", "revision": 3,
  "field_au": 0.002, "n_runs": 19, "unit": "Å⁴/amu",
  "modes": [{"index": 0, "label": "ν1", "irrep": "a1", "freq_cm": 2170.0,
             "raman_activity": 9.2676, "depolarization": 0.7246}],
  "levels": [{"modes": [0], "raman_activity": 9.2676, "depolarization": 0.7246}],
  "max_activity": 47.8144,
  "polarizability_au": [[0.04, 0, 0], [0, 5.508, 0], [0, 0, 2.567]],
  "polarizability_iso_au": 2.705, "polarizability_iso_a3": 0.4008,
  "dipole_au": [0, 0, 0.67],
  "apt_max_diff_au": 1.3e-05, "apt_check_ok": true, "note": "", "timing_s": 1.1
}
```

- Activity S = 45 a′² + 7 γ′² (Å⁴/amu) of dα/dQ; depolarisation ratio
  ρ = 3γ′² / (45a′² + 4γ′²), `null` when S < 1e-4. A level: invariants summed over its modes.
- `apt_max_diff_au`: the same 19 runs give the APT again; compared with the stored APT of the
  vibration job. Above 1e-3 a.u. `apt_check_ok` is false and `note` warns.
- Refusals (400 unless noted): `needs_molecule` (one atom), `needs_vibration` (MP2/CCSD, ROHF),
  `no_result` (404: no vibration result of this structure), `settings_changed` (settings differ
  from the vibration result's), `solvent_unsupported` (setting `solvent` not `none`).
- Estimate: `/api/estimate` has `cost.raman` / `seconds.raman` = 19 × 2.5 × t_SCF (× 1.4 for DFT),
  `/api/meta.estimate_keys.raman = "raman"`; absent for one atom, MP2/CCSD, ROHF.

#### Thermochemistry

`GET /api/thermo?T=298.15&P=1` (T in K, 1–5000; P in atm, 1e-6–1e4) → ThermoResult of the current
structure, computed from the stored vibration result (molecule) or the SCF result (one atom:
translation and electronic terms only). No job; rigid rotor, harmonic oscillator, ideal gas.

```json
{
  "source": "vibration", "method_label": "RHF", "theory_label": "HF", "settings": {"...": "..."}, "revision": 3,
  "temperature_k": 298.15, "pressure_atm": 1.0, "pressure_pa": 101325.0,
  "rotor": "nonlinear", "point_group": "C2v", "symmetry_number": 2, "symmetry_number_known": true,
  "multiplicity": 1,
  "rotational_constants_ghz": [823.5, 413.4, 275.2], "rotational_constants_cm": [27.47, 13.79, 9.18],
  "rotational_temperatures_k": [39.5, 19.8, 13.2],
  "n_modes_used": 3, "n_imaginary": 0,
  "e_el_ha": -74.9659, "e_el_ev": -2039.9, "zpe_ha": 0.02437, "zpe_kjmol": 63.996, "zpe_ev": 0.6633,
  "e0_ha": -74.9415, "e0_ev": -2039.2,
  "u_trans_kjmol": 3.718, "u_rot_kjmol": 3.718, "u_vib_kjmol": 0.0049, "pv_kjmol": 2.479,
  "u_ha": -74.9387, "u_ev": -2039.18, "h_ha": -74.9377, "h_ev": -2039.15, "g_ha": -74.9592, "g_ev": -2039.73,
  "u_minus_e0_kjmol": 7.44, "h_minus_e0_kjmol": 9.92, "g_minus_e0_kjmol": -46.57, "ts_kjmol": 56.49,
  "h_corr_kjmol": 73.91, "g_corr_kjmol": 17.42,
  "s_trans_jmolk": 144.8, "s_rot_jmolk": 44.6, "s_vib_jmolk": 0.02, "s_elec_jmolk": 0.0, "s_tot_jmolk": 189.46,
  "cv_trans_jmolk": 12.47, "cv_rot_jmolk": 12.47, "cv_vib_jmolk": 0.1, "cv_tot_jmolk": 25.04, "cp_tot_jmolk": 33.36,
  "warnings": []
}
```

- E₀ = E_el + ZPE; U = E₀ + U_trans + U_rot + U_vib (thermal, without ZPE); H = U + RT; G = H − TS.
  `*_kjmol` are corrections (per mole), totals are given in Hartree and eV.
- Electronic energy: `e_tot_ha` of the vibration result (for one atom: of the SCF result,
  including the correlation energy for MP2/CCSD); electronic entropy R ln(2S+1).
- σ from the point group OrbiTUS shows (`thermo.symmetry_number`: C1, Cs, Ci → 1; Cn, Cnv, Cnh → n;
  Dn, Dnd, Dnh → 2n; S2n → n; T, Td, Th → 12; O, Oh → 24; I, Ih → 60; C∞v → 1; D∞h → 2; atom → 1),
  not PySCF's own detection. Unknown group (`?`): σ = 1, `symmetry_number_known: false`, warning.
- Imaginary modes are left out; `warnings` says how many and that the structure is not a minimum.
  A warning also names modes below 50 cm⁻¹.
- Constants: those of PySCF 2.15 (`pyscf.data.nist`, CODATA 2014), so the numbers agree with
  `pyscf.hessian.thermo.thermo` (with the same σ) to rounding.

`GET /api/thermo/curve?P=1&Tmin=50&Tmax=1000&n=96` →
`{"pressure_atm", "temperature_k": [...], "h_minus_h0_kjmol": [...], "minus_ts_kjmol": [...],
"g_minus_e0_kjmol": [...], "revision"}` (H(0) = E₀).

Errors: `no_structure` (400), `no_result` (404: no vibration result, or for an atom no SCF result),
`bad_options` (400: T, P, Tmin, Tmax, n not numbers or out of range).

#### Exports (`POST /api/export`)

- `{"what": "ir_csv", "fwhm_cm": 20, "scale": 1.0}` → `<name>-IR.csv`: one row per mode
  (`mode,label,irrep,wavenumber_cm-1,scaled_wavenumber_cm-1,IR_intensity_km/mol`), an empty
  line, then the Lorentzian curve on a 1 cm⁻¹ grid (peak height of an isolated line = its
  intensity; imaginary modes left out). `fwhm_cm` 1–200, `scale` 0.5–1.5 (`bad_options`).
- `{"what": "raman_csv", "fwhm_cm": 20, "scale": 1.0}` → `<name>-Raman.csv`, same layout
  (Å⁴/amu); 404 `no_result` without a Raman result of the current vibration result.
- `{"what": "thermo_csv", "T": 298.15, "P": 1}` → `<name>-thermo.csv`: `quantity,value,unit`
  rows, an empty line, then the curve 50–1000 K (`T_K,H(T)-H(0)_kJ/mol,-TS_kJ/mol,G(T)-E0_kJ/mol`).

#### Page

- `panel-vib.js` exports `registerVibView({id, label, order, init(box), onShow?})`,
  `showVibView(id)`, `currentVibView()`. With views registered, the tab 「振動準位」 gets the switch
  準位 | IR | ラマン | 熱化学 (`.seg.vib-views`, buttons `[data-view]`); 「準位」 is the 0.2.3 view.
- Result key `raman` (`registerResult('raman', null)`), job `raman` (label 「ラマン活性の計算」).
- Self-test steps `vibspec_ir_h2o` (200) and `vibspec_raman_thermo_h2o` (210).

#### Further fields and page rules

- VibrationResult `low_freq_note`: Japanese text or `null`. Set when `theory` is `dft` and a real mode is below
  100 cm⁻¹ (low DFT frequencies depend on the XC integration grid; measured: Ar₂ B3LYP-D3(BJ)/def2-SVP
  49 cm⁻¹ at PySCF grid level 3 against 64 cm⁻¹ converged). The page shows it as a banner in 「準位」 and in the
  IR/Raman info line.
- `GET /api/thermo`, `GET /api/thermo/curve`, `ir_csv`, `raman_csv`, `thermo_csv` on a crystal: 400
  `wrong_structure_kind` (before: 404 `no_result` pointing to ③).
- CSV `mode` column: 1-based (`ν1` = 1); the API's `modes[].index` is 0-based.
- Page: the sentence about group-theory-forbidden levels follows the computed numbers. A forbidden level counts
  as zero when its value is ≤ max(1e-4, 1e-5 × the largest value) (km/mol, Å⁴/amu). If a forbidden level is not
  zero (structure loaded with 対称化 off), the level is marked `*` and a note names the largest such value and
  explains it; levels without an irrep get a note too. Nothing is said when no table of values is shown
  (Raman before the calculation) or when no level is forbidden. Helpers: `vibspec-math.js`
  `forbiddenCheck`, `parseThermoInputs`, `pgHtml`.
- Page: the FWHM and scale factor stay shared between IR and Raman; the view shown is redrawn with them, and
  「CSV を保存」 sends the values that are drawn.
- Page: invalid T or P → message under the field; the last valid result stays, labelled; the line above the
  tables always states T and P of the values shown.
- Page: `GET` calls use `api.get` (private fetch removed).

### 10.4 Excited states and UV-vis (feature `excited`)

CIS / TDHF (HF) and TDA / TDDFT (DFT) through PySCF's `tdscf`, after an SCF built by `calc.make_mf`
(so the solvent and dispersion hooks apply). Code: `engine/excited.py`, `features/excited.py`.

**Job kind** `excited` (molecule only; result key `excited`, cleared by a new geometry, stale when the
settings differ from `excited.settings`). Options:

| option | type | default | meaning |
|---|---|---|---|
| `nstates` | int 1–30 | 10 | number of states (a degenerate set cut by the limit is completed) |
| `triplet` | bool | false | triplets of a closed-shell reference (refused for UHF / UKS) |
| `tda` | bool | = `triplet` | TDA (CIS for HF); false = TDHF / TDDFT |

- HF → CIS (`tda`) or TDHF; DFT → TDA or TDDFT. Theory `mp2`, `ccsd`, `ccsd_t` → HF reference (a note
  says so); the ScfResult is then **not** replaced. For HF / DFT the job also replaces `results.scf`
  (same SCF, as the vibration job does).
- Unrestricted references (UHF / UKS) are supported; ROHF / ROKS are refused.
- Events: `stage` (SCF, TD solver, symmetry), `scf_iter`, `log` (`TD: n roots … s`), `progress`.

Refusals (`POST /api/jobs` → 400): `bad_options` (nstates not an int in 1–30, `triplet`/`tda` not
bool, `triplet` with an unrestricted reference), `rohf_excited` (ROHF / ROKS). Worker errors:
`rohf_excited`, `no_excitation` (no virtual orbital), `unstable_scf` (400: TDHF / TDDFT without TDA
fails because the SCF solution is unstable, e.g. UHF O2 / STO-3G; the message asks for TDA), `calc_failed`.

**Result** `excited` (`POST /api/jobs` result is `{"excited": {...}, "scf": ScfResult | null}`):

```json
{
  "revision": 3, "settings": {"theory": "dft", "xc": "b3lyp", "basis": "def2-svp", "...": "..."},
  "method": "TDA", "tda": true, "multiplicity": "singlet",          // singlet | triplet | unrestricted
  "reference": "RKS B3LYP", "reference_theory": "B3LYP", "method_label": "TDA（B3LYP/def2-SVP）",
  "nstates_requested": 10, "n_states": 10, "n_roots_computed": 10,
  "point_group": "C2v", "sym_kind": "table",                          // table | linear | c1 | atom | no_table
  "ground": {"irrep": "A1", "term_html": "<sup>1</sup>A<sub>1</sub>", "e_tot_ev": -2077.4, "e_tot_ha": -76.34,
             "converged": true},
  "function_irreps": {"x": "B1", "y": "B2", "z": "A1"},               // null for atoms / no table
  "allowed_irreps": ["A1", "B1", "B2"],
  "states": [{
    "index": 1, "name": "S1", "energy_ev": 7.627, "energy_ha": 0.2803, "wavelength_nm": 162.6,
    "wavenumber_cm": 61515.0, "f": 0.01798, "transition_dipole_au": [0.31, 0.0, 0.0],
    "irrep": "B1", "transition_irrep": "B1", "term": "1 ¹B1", "term_html": "1 <sup>1</sup>B<sub>1</sub>",
    "allowed": true, "rule": "allowed", "rule_text": "許容（x 偏光）", "polarization": ["x"],
    "set": 0, "converged": true,
    "configs": [{"from": {"channel": "restricted", "index": 5, "label": "1b1", "irrep": "b1", "rel": "HOMO",
                          "energy_ev": -7.3, "energy_ha": -0.27},
                 "to": {"channel": "restricted", "index": 6, "label": "4a1", "irrep": "a1", "rel": "LUMO", "...": "..."},
                 "weight": 0.99, "amplitude": 0.70}],
    "nto": {"weight": 0.996, "weights": [0.996, 0.003], "channel": "restricted"}
  }],
  "sets": [{"set": 0, "states": [1], "names": ["S1"], "degeneracy": 1, "energy_ev": 7.627,
            "wavelength_nm": 162.6, "f": 0.01798, "irrep": "B1", "term": "1 ¹B1", "term_html": "…",
            "allowed": true, "rule": "allowed", "rule_text": "許容（x 偏光）", "polarization": ["x"]}],
  "solvent": null,                       // the ScfResult `solvent` entry when a solvent is set
  "equilibrium_solvation": null,         // false with a solvent (non-equilibrium, eps_optical = n²)
  "notes": [], "note": "", "timing_s": 12.3, "td_timing_s": 9.8, "scf_timing_s": 2.1
}
```

- `f`: length gauge. `weight` of a configuration: |X|² of the normalised X (X+Y for TDHF / TDDFT is
  used for the symmetry only); configurations with weight ≥ 5 % are listed. Unrestricted: `channel`
  `"alpha"` / `"beta"`; restricted: `"restricted"` (the weight is that of the singlet / triplet combination).
- Orbital `index` is 1-based (as everywhere in the API); `label` is the orbital label of the ScfResult.
- State irreps from the characters of the transition density under the operations of the group
  (degenerate sets labelled once); linear molecules Σ⁺/Σ⁻/Π/Δ/Φ with g/u (`"Σu+"`, `"Πg"`, ASCII `+`/`-`);
  c1: all `A`; atoms: `""`. Unrestricted: only when the ground irrep follows safely from the occupied
  orbitals (abelian groups), otherwise `""` and a note. Never guessed: an unclear state gets `""`.
- `allowed` agrees with `f` (`f > 1e-5` ⇔ allowed; forbidden ⇒ `f < 1e-8`); `null` when the irreps are unknown.
  Triplets: `f = 0`, `rule = "spin"`.
- Term numbering per (multiplicity, irrep); the totally symmetric singlet starts at 2 (the ground state is 1).
- `session.store["excited"]` keeps the X vectors and MO coefficients (for the cube route); they are not in
  the JSON.

**Route** `GET /api/excited/cube?state=<1-based>&which=hole|particle|density&points=30–120` →
`text/plain` cube of the leading natural transition orbital (hole or particle, sign as from the SVD) or of
the difference density ρ(excited) − ρ(ground) (unrelaxed, from X); 404 `no_result` without a current result,
400 `bad_options`. The first comment line names the state, the NTO weight and the channel.

**Exports** (`POST /api/export`):

| what | body | file |
|---|---|---|
| `excited_csv` | – | `<name>-excited.csv`: one row per state (E eV / Ha, λ, f, μ, irreps, rule, leading configurations) |
| `uvvis_csv` | `sigma_ev` (0.01–2, default 0.3), `points` (50–20000, 1200), `e_min`, `e_max` (eV) | `<name>-uvvis.csv`, long format: `kind` (`stick` / `curve`), state, energy_eV, wavelength_nm, wavenumber_cm-1, epsilon, f |
| `excited_cube` | `state`, `which`, `points` (80) | `EXC_<S1>_<which>.cube` |

Spectrum: ε(ν̃) = K Σₙ (fₙ/σ) exp(−((ν̃ − ν̃ₙ)/σ)²) in L mol⁻¹ cm⁻¹, K = 1/(F√π), F = 4 ln10 ε₀ mₑc² /
(N_A e²) = 4.319 × 10⁻⁹ mol L⁻¹ cm² (so that f = F ∫ε dν̃); σ is the 1/e half-width (eV → cm⁻¹). The
page draws sticks at K f/σ (the top of each band alone).

**Estimate** key `excited`: `POST /api/estimate` body may carry `"excited": {"nstates", "tda", "triplet"}`;
`seconds.excited` / `cost.excited`. ROHF → no entry.

### 10.5 Solvent (feature `environment`)

**Setting** `solvent` (molecule only), default `"none"`; values `water`, `methanol`, `ethanol`,
`acetonitrile`, `dmso`, `dmf`, `acetone`, `dichloromethane`, `thf`, `chloroform`, `diethylether`,
`toluene`, `benzene`, `ccl4`, `cyclohexane`, `hexane` (case-insensitive; a few aliases such as `"H2O"`,
`"MeOH"`). Anything else → 400 `bad_solvent` (raised as `options.SettingsError`).

- Model: IEF-PCM through `mf.PCM()` of PySCF (`with_solvent.method = "IEF-PCM"`, default cavity
  and Lebedev grid). ε and n from PySCF's solvent table (`pyscf.solvent._solvent_data`, the Minnesota
  Solvent Descriptor Database; n at 293 K); water ε = 78.3553.
- Applies to every job that builds its SCF through `calc.make_mf`: SCF, optimisation, vibrations
  (analytic PCM Hessian), scans, MP2 / CCSD / CCSD(T) (on the solvated HF reference; the correlation
  treatment itself does not see the solvent), excited states (non-equilibrium: `eps_optical = n²`).
- The MO diagram (CrystOD) is computed in the gas phase.

**ScfResult** gains `solvent` (`null` without a solvent):

```json
"solvent": {"key": "water", "label": "水", "short": "水中", "eps": 78.3553, "n": 1.3328,
            "eps_optical": 1.7764, "model": "IEF-PCM",
            "e_solvent_ha": -0.0107, "e_solvent_ev": -0.291, "e_solvent_kjmol": -28.1}
```

- `e_solvent_*` = PySCF's `with_solvent.e`, the electrostatic solvation energy ½ q·V at the converged
  density (already contained in `e_tot`); no cavitation / dispersion terms.

**Route** `GET /api/environment/solvents` →
`{"solvents": [{"key", "label", "short", "eps", "n", "eps_optical", "model"}, …], "model": "IEF-PCM",

"source": "PySCF solvent database (Minnesota Solvent Descriptor Database): n (293 K) and ε"}`.
The first entry is `none` (label 「なし（気相）」, `eps` = `n` = `eps_optical` = 1, `model` `null`).


#### Further fields of `excited` and the solvent entry
- `excited.result.solver`: `{solver: "full"|"davidson", nov, n_roots, complete, checked, changed_on_check, converged, n_classes, start_space}`; `complete=false` comes with a note in `notes`.
- `excited.result.allowed_state_irreps` = Γ0 ⊗ Γ(x, y, z) (final-state irreps); `allowed_irreps` = transition irreps (= state irreps when the ground state is totally symmetric); `ground_totally_symmetric`.
- `f > 1e-5 ⇔ allowed` holds for closed shells only; unrestricted allowed states can have smaller f.
- `excited_csv` term column: `1(1)B1`.
- `scf.result.solvent.correlation_model = "frozen_hf_reaction_field"` and `solvent.note` for MP2 / CCSD in a solvent.
- Module `engine/excited_solver.py`: `solve(td, nstates, tda, unrestricted, orb_irreps, extra, emit, theory)`, `full_max(tda, theory)`.

### 10.6 Dispersion correction D3(BJ) (feature `dispersion`)

Two-body DFT-D3 with Becke–Johnson damping, written for OrbiTUS in NumPy (`engine/d3/`), reference
data in `data/d3/d3bj_reference.npz` (+ `NOTICE`). It is registered as PySCF's dispersion backend,
so the correction enters the SCF energy, analytic gradients (optimisation, TS/IRC), Hessians
(vibrations) and every point of a scan through PySCF's own code paths. No job kind of its own.

**Setting** `dispersion` (molecule only):

| value | meaning |
|---|---|
| `"none"` (default) | no correction |
| `"d3bj"` | D3(BJ), two-body; also accepted: `"D3(BJ)"`, `"d3-bj"` |

Refusals (`POST /api/jobs` → 400, `/api/estimate` → `ok: false` with the message):

| code | when |
|---|---|
| `bad_settings` | any other value (`"d4"`, `"d3"`, …) |
| `dispersion_correlated` | theory `mp2`, `ccsd`, `ccsd_t` (the correlation energy already contains dispersion) |
| `dispersion_no_params` | DFT with a functional without published D3(BJ) parameters: `lda,vwn`, `m06`, `m06-2x` (and `wb97x-d`, which is unavailable anyway) |

Errors from the worker (job `error`): `d3_element` (an element beyond Rn, Z > 86),
`no_d3_params`, `d3_version` (internal; not reachable from the page).

Functionals with parameters: HF, PBE, PBE0, B3LYP, BLYP, BP86, ωB97X. For `xc = "wb97x"` the
hook sets PySCF's `xc = "wb97x-d3bj"`: the exchange-correlation part of ωB97X-V without VV10 plus
D3(BJ) (the functional the parameters were fitted for), i.e. not plain ωB97X.

**ScfResult** gains (only when `dispersion = "d3bj"`; `e_tot_*` already includes `e_disp`):

```json
"dispersion": {
  "model": "D3(BJ)",
  "e_disp_ha": -0.0053152334, "e_disp_ev": -0.144634, "e_disp_kjmol": -13.955,
  "e_scf_ha": -80.97405033, "e_scf_ev": -2203.38,
  "in_e_tot": true,
  "parameters": {"functional": "b3lyp", "table_name": "b3lyp", "s6": 1.0, "s8": 1.9889,
                 "a1": 0.3981, "a2": 4.4211, "three_body": false, "doi": "10.1002/jcc.21759",
                 "source": "dftd3 1.7.0 parameters.toml (d3.bj)"},
  "functional_changed": true,        // only for ωB97X: the next four keys
  "functional_label": "ωB97X-D3(BJ)",
  "functional_xc": "wb97x-d3bj (libxc HYB_GGA_XC_WB97X_V, VV10 off)",
  "functional_note": "…"             // Japanese: the functional itself changed; ΔE_tot to plain ωB97X ≠ e_disp
}
```

- ωB97X: the SCF result's `theory_label` becomes `"ωB97X-D3(BJ)"` (the functional that ran); the total energy
  differs from plain ωB97X by about 1 eV for water, far more than `e_disp` (−0.0006 Eh).
- Method labels in other result views: append the setting summaries of the result's own settings with
  `settingSummaries(result.settings).map((x) => ` / ${x}`).join('')` (`registry.js`; gives 「 / D3(BJ)」), and prefer
  the result's `theory_label` (or `scf.theory_label`) over a label rebuilt from the settings, so that ωB97X shows
  「ωB97X-D3(BJ)」.

- The vibration result's `scf` part carries the same entry (it is built by `scf_result`).
- Scan points (`scans[].points[].e_tot_ha`) and optimisation steps (`trajectory[].energy_ha`)
  include the correction; they have no separate `e_disp` field.
- Without the option the key is absent (older results, other settings).

**Route** `GET /api/dispersion` →

```json
{"model": "D3(BJ)", "values": ["none", "d3bj"], "max_z": 86,
 "hf": {"functional": "hf", "s6": 1.0, "s8": 0.9171, "a1": 0.3385, "a2": 2.883, "...": "..."},
 "functionals": [{"id": "lda,vwn", "label": "LDA (SVWN)", "available": false, "parameters": null},
                 {"id": "b3lyp", "label": "B3LYP", "available": true, "parameters": {"...": "..."}}, "..."]}
```

**Data files**: `data/d3/d3bj_reference.npz`, `NOTICE`, `LICENSE-Apache-2.0` (bundled by the wheel and by
`packaging/orbitus.spec`'s `orbitus/data` entry).

**Engine** (`orbitus.engine.d3`):

- `d3bj.dispersion(numbers, xyz_bohr, params, grad=False)` → `E` (Hartree) or `(E, gradient (natm, 3) Hartree/Bohr)`;
  `d3bj.hessian(numbers, xyz_bohr, params, step=1e-4)` → `(natm, natm, 3, 3)` (central differences of the
  analytic gradient); `d3bj.params_for(name)` → `{s6, s8, a1, a2}` (raises `D3Error`), `d3bj.param_key(name)`,
  `d3bj.PARAMS`, `coordination_numbers`, `weights`, `c6_coefficients`. Cut-offs 40 Bohr (CN), 60 Bohr (pairs).
- `pyscf_backend.install()` registers `pyscf.dispersion.dftd3` (class `DFTD3Dispersion(mol, xc, version, atm)`,
  `get_dispersion(grad)` → `{"energy", "gradient"}`), idempotent; called by the MF hook in the worker.
  Uses true nuclear charges (not the ECP-reduced `atom_charges()`).

**Page** (`web/js/features/dispersion.js`): setting control in 「詳細設定」 (`.setting-ctl[data-key=dispersion] select`,
values `none` / `d3bj`), a warning for ωB97X (the functional changes), the correction energy of the current SCF
result under the control (plus 「汎関数は ωB97X-D3(BJ) で計算しました．」 when it changed), summary 「D3(BJ)」 on the
method line of 「エネルギー準位」. Refused combinations are shown once, by the server's message in the estimate box.
Self-test step `dispersion_ar2` (order 350).

### 10.7 Scans of polyatomic molecules, transition states, IRC (feature `reaction`)

Code: `engine/geomove.py` (rigid internal-coordinate moves, shared), `engine/reaction.py` (scan, TS search,
IRC through geomeTRIC 1.1.1 with PySCF's `PySCFEngine`), `features/reaction.py` (job kinds, route, exports,
estimates), the `scan` entries of `features/core.py`. Page: `web/js/features/reaction.js` (tab 「反応経路」),
`web/js/panel-scan.js` (generalised scan dialog and tab), `web/js/coordpicker.js` + `reaction-coords.js`
(coordinate picker, shared), `web/js/reaction-api.js` (`useGeometry`, `postJson`).

Atoms are 0-based everywhere in the API; labels show them 1-based (`H3–C1–C2–H6`). Angles in degrees,
lengths in Å, energies in eV and Hartree, barriers in kJ/mol (1 Ha = 2625.499639479 kJ/mol).

#### Generalised `scan` job

Options with a `coordinate` go through the new path; options without one are the 0.2.3 bond scan
(`r_min`, `r_max`, `n_points`) unchanged. A bond of a two-atom molecule always runs the 0.2.3 path
(the new options are translated), so diatomic numbers are identical to 0.2.3.

| option | type | default | meaning |
|---|---|---|---|
| `coordinate` | `{type, atoms}` | – | `type` = `bond` (2 atoms) / `angle` (3) / `dihedral` (4) |
| `start`, `stop` | number | – | bond 0.3–10 Å, angle 1–180°, dihedral −360–360° with span ≤ 360°; start ≠ stop |
| `n_points` | int 3–101 | 13 | equally spaced values, both ends included |
| `mode` | `rigid` / `relaxed` | `rigid` | rigid: only the coordinate moves (SCF per point); relaxed: constrained optimisation per point (geomeTRIC `$set`) |
| `max_steps` | int 1–300 | 60 | optimisation steps per point (relaxed) |

- Move rule (`geomove.set_coordinate`): the smaller side of the cut bond moves (tie: the side of the last
  atom); atoms off the moving side keep their coordinates; the frame is not re-centred. Bonded atoms in a
  ring are refused; two atoms in one molecule that are not bonded are refused; two separate fragments
  (e.g. a water dimer) move rigidly.
- Rigid points always start from the working geometry. Relaxed point k starts from point k−1's converged
  geometry moved rigidly to the new value, and is aligned to that start (mass-weighted Kabsch) so the frames
  play smoothly.
- Events: `scan_point` `{index, q, q_measured, e_tot_ha, e_tot_ev, converged, coords, r (bond scans), …}`,
  `progress`, and `geom_step` is **not** sent per inner step.
- Refusals (`POST /api/jobs` → 400): `bad_coordinate` (wrong type / atom count / index / repeated atom),
  `bad_options` (range, n_points, mode, max_steps), `ring_bond`, `not_bonded`, `linear_dihedral`,
  `posthf_relaxed` (relaxed with MP2 / CCSD / CCSD(T); rigid works with them).

Result (an entry of `results.scans`; the 0.2.3 fields stay, these are added):

```json
{
  "id": "s2", "label": "HF / STO-3G，二面角 H3–C1–C2–H6，固定",
  "coordinate": {"type": "dihedral", "atoms": [2, 0, 1, 5], "label": "H3–C1–C2–H6", "unit": "°", "name": "二面角"},
  "mode": "rigid", "q_current": 60.0,
  "points": [{"index": 0, "q": 0.0, "q_measured": 0.0, "e_tot_ha": -78.30, "e_tot_ev": -2130.6,
              "converged": true, "coords": [[0, 0, 0.77], "..."], "n_grad": 7, "note": ""}],
  "minimum": {"index": 2, "q": 60.0, "e_tot_ha": -78.31, "e_tot_ev": -2130.7},
  "maximum": {"index": 0, "q": 0.0, "...": "..."},
  "barrier": {"kjmol": 11.9, "ev": 0.123, "ha": 0.00453, "max_inside": false},
  "atoms": ["C", "C", "H", "…"], "settings": {"...": "..."}, "method_label": "HF", "theory_label": "HF", "timing_s": 4.1
}
```

`q` is the requested value, `q_measured` the value measured in the final geometry (equal for rigid; within
the constraint tolerance for relaxed). Non-converged points are kept with `converged: false` and are not used
for minimum / maximum / barrier. `max_inside: false` = the maximum is at an end of the range. Diatomic results
gain `coordinate`, `mode`, `q_current`, per point `q` and `coords`, `maximum` and `barrier`.

Exports: `scan_csv` — the 0.2.3 header `series,label,r_A,E_Ha,E_eV,converged` when every scan is a diatomic
bond scan, otherwise `series,label,coordinate,type,mode,q,unit,q_measured,E_Ha,E_eV,E_rel_kJmol,converged`;
`scan_xyz` `{id}` — multi-frame XYZ of one scan (`<name>-scan-<id>.xyz`).

#### Job kind `tsearch` (result `ts`, cleared by a new geometry)

Molecules with ≥ 3 atoms, HF / DFT only (`posthf_hessian`, `rohf_hessian` otherwise). Options:
`max_steps` int 5–500 (default 100), `tolerance` (point-group tolerance, default the load tolerance).

1. SCF at the working geometry, analytic Hessian (the guess Hessian; its negative eigenvalues are counted).
2. geomeTRIC `transition=True`, `coordsys="dlc"`, `hessian=file:` (the guess Hessian); `geom_step` events.
3. The final geometry is aligned to the start, its point group detected with tol = min(tol, 0.01) **without
   symmetrising**, then `calc.vibration` runs there (the app's own frequency route; nothing is patched on the
   mean-field object, so IEF-PCM and D3(BJ) work). When the verdict is `ts`, `vibration.note` says that the
   one imaginary mode is the reaction coordinate and points to IRC (`vibration.ts_verified = true`), unless
   the final point is not stationary.

Every vibration job with imaginary modes (any route) also computes the gradient (`engine/reaction.py
annotate_stationarity`, called from `calc.vibration`): `vibration.grad_max_au`, `vibration.stationary`
(max|g| < 4.5e-4 Ha/Bohr, geomeTRIC's optimisation threshold). Only a stationary point is called a transition
state (1 imaginary mode) or a higher-order saddle (≥ 2); otherwise the note says the point is not stationary,
so its frequencies have no strict meaning, and advises an optimisation or a TS search.
4. Verdict from the final frequencies only (geomeTRIC reports "converged" at minima too): number of
   imaginary frequencies with |ν| ≥ 20 cm⁻¹ — 1 → `ts`, 0 → `minimum`, ≥ 2 → `higher_order`.

The job replaces the working geometry (`structure.geometry_source` = 「遷移状態の探索」), `results.scf` and
`results.vibration` (as an optimisation followed by a frequency job would). The TS frequencies are stored
through the same path as a ③ job (`core.apply_vibration`): `results.vibration` is a complete vibration
result (`vib_id`, IR, selection rules, thermochemistry), `results.raman` is dropped, and
`GET /api/thermo`, `GET /api/thermo/curve` and the `raman` job work after ⑦ exactly as after ③.
Result of the job
`{"ts": …, "structure": Structure, "scf": ScfResult, "vibration": VibrationResult}`; `results.ts`:

```json
{
  "revision": 5, "verdict": "ts", "message": "遷移状態です（虚数振動数 1 つ: 1249i cm⁻¹）．…",
  "converged": true, "n_imag": 1, "imag_cm": -1249.1, "imag_all_cm": [-1249.1], "small_imag_cm": [],
  "e_tot_ha": -91.564851, "e_tot_ev": -2491.6, "e_guess_ha": -91.53, "e_guess_ev": -2490.7,
  "n_steps": 7, "n_gradients": 7, "steps": [{"energy": -91.53, "grad_max": 0.05, "grad_rms": 0.03}],
  "guess": {"n_negative": 1, "lowest_cm": -1500.0, "e_tot_ha": -91.53, "hessian_s": 0.4, "warning": ""},
  "point_group": "Cs", "max_steps": 100, "geometric_error": "", "settings": {"...": "..."},
  "method_label": "HF", "structure": Structure, "timing_s": 4.8
}
```

`guess.warning` is set when the start has no negative Hessian eigenvalue (it is a minimum region).
Errors inside a stage carry their own code and Japanese message (with a hint about solvent / dispersion
when one is set): `ts_scf_failed`, `ts_hessian_failed`, `ts_failed` (geomeTRIC), `ts_frequency_failed`;
for IRC `irc_scf_failed`, `irc_hessian_failed`, `irc_finish_failed`, `irc_failed` (no step at all).

#### Job kind `irc` (result `irc`, **kept** when the geometry changes)

Needs `results.ts` at the current revision with `verdict == "ts"` and the same settings (else 400
`needs_ts` / `settings_changed`); HF / DFT only. Options `max_steps` int 10–1000 (default 150, per
direction), `step` float 0.01–0.3 Å (default 0.1; geomeTRIC `trust` = `tmax`; 400 `bad_options` otherwise).
The SCF uses `conv_tol = min(conv_tol, 1e-11)` (DFT gradient noise at 1e-9 made directions stall). The TS
Hessian is computed at the start through the app's Hessian route and given to geomeTRIC as `hessian=file:`;
the imaginary mode of `results.vibration` fixes the phase. geomeTRIC `irc=True`, **one run per direction**
(`irc_direction` forward, then backward). A direction that stops moving (4 gradients in a row with every atom
moving < 5e-5 Å while max|g| > 3e-4 Ha/Bohr) or reaches `max_steps` is finished by an ordinary optimisation
(≤ 100 steps) from its last frame (`relax: true` frames, `finished_by_opt: true`); if that fails too, the side
is kept as computed with `complete: false` (「途中まで」) and the other side stays as it is. Events `geom_step`
(one per gradient), `progress`.

```json
{
  "revision": 5, "ts_index": 32, "s_unit": "amu^1/2 Bohr",
  "points": [{"s": -3.55, "e_ha": -91.67, "e_ev": -2494.5, "e_rel_kjmol": 0.0, "e_rel_ts_kjmol": -289.7,
              "relax": false, "coords": [["…"]]}],
  "e_ts_ha": -91.564851, "e_ts_ev": -2491.6,
  "barrier_forward_kjmol": 289.7, "barrier_forward_ev": 3.003,
  "barrier_reverse_kjmol": 209.0, "barrier_reverse_ev": 2.166,
  "reaction_kjmol": 80.8, "reaction_ev": 0.837, "reference_end": "A",
  "ends": [{"label": "端 A", "e_ha": -91.67, "e_ev": -2494.5, "e_rel_ts_kjmol": -289.7, "coords": [["…"]],
            "changes": [{"label": "C1–H3", "r_ts": 1.20, "r_end": 1.07}], "bonds_only_here": ["C1–H3"],
            "relax_frames": 0, "complete": true, "reason": "", "reason_text": "", "n_frames": 32,
            "n_gradients": 34, "finished_by_opt": false}, {"label": "端 B", "...": "..."}],
  "tracked": [{"i": 0, "j": 2, "kind": "distance", "unit": "Å", "atoms": [0, 2], "label": "C1–H3",
               "values": [1.07, "…"], "span": 0.9}],
  "tracked_angles": [{"kind": "dihedral", "unit": "°", "atoms": [2, 0, 1, 3], "label": "H3–O1–O2–H4",
                      "values": [112.0, "…"], "span": 40.0}],
  "n_gradients": 70, "n_frames": 67, "converged": true, "complete": true, "relax_known": true,
  "max_steps": 150, "step": 0.1, "scf_conv_tol": 1e-11,
  "settings": {"...": "..."}, "method_label": "HF", "note": "", "geometric_error": "", "timing_s": 13.4
}
```

- `s` is measured from the TS (0), negative towards end A; frames are aligned outward from the TS.
- End B is the side reached by moving along the **positive** phase of the stored imaginary mode
  (`vibration.modes[0].displacements`).
- `e_rel_kjmol` is relative to the lower end; `barrier_forward` = E(TS) − E(A), `barrier_reverse` =
  E(TS) − E(B), `reaction` = E(B) − E(A).
- `relax` marks frames from geomeTRIC's final optimisation phase (when its log says so).
- `tracked`: the three atom pairs whose distance changes most along the path; `tracked_angles`: the three
  bond angles / dihedrals (along the bonds of the TS and the ends, dihedrals unwrapped) that change most
  (a torsion leaves the distances almost flat).
- `ends[].complete = false` with `reason` `stalled` / `max_steps` / `error` and a Japanese `reason_text`:
  that side stops where the computation stopped; `converged = complete = false`; `note` explains and
  advises (smaller `step`, the partial end as a start for an optimisation, HF first).
- `ends[].finish_reason` (`stalled` / `max_steps`) says why a side was finished by optimisation; `reason_text`
  and the `note` name the real reason (stall → smaller `step`, HF; step limit → more `max_steps` or continue
  from the last point; cancel → run again).
- After direction 1 the job emits `irc_side {direction, side, e_ts, coords_ts, mode, n_gradients, conv_tol,
  max_steps, step}`. If the job is then cancelled, `POST /api/irc/keep_cancelled {job_id}` builds a one-sided
  result from that event (the other end = the TS frame, `complete: false`, `reason: "cancelled"`, badge
  「片側のみ（取り消し）」) and stores it as `results.irc`; answer `{results}`. Refusals: 404 `no_job` (unknown or
  not an IRC), 400 `not_cancelled`, 404 `no_result` (cancelled before direction 1 finished), 409 `stale`
  (the structure changed). Repeating the call is harmless. The page calls it automatically after a cancel.
- A snapshot of the TS (geometry, SCF, vibrations with their arrays, Raman) is kept for `restore: "irc_ts"`.

Exports: `irc_csv` (`<name>-IRC.csv`: `index,s_amu05_bohr,E_Ha,E_eV,E_rel_kJmol,E_minus_TS_kJmol,part`,
then one `r_<pair>_A` column per tracked pair and one `ang_<i-j-k>_deg` / `dih_<i-j-k-l>_deg` column per
tracked angle; `part` = `A`, `TS`, `B`, with `_opt` for relaxation frames),
`irc_xyz` (`<name>-IRC.xyz`, one frame per point). 404 `no_result` without an IRC.

#### `POST /api/geometry/use`

Body `{coords: N×3 (Å, same atoms and order), label?: str, symmetrize?: bool = false}` or
`{restore: "irc_ts", label?: str}`. Makes the geometry the working geometry as at the end of an
optimisation: results with `cleared_by_new_geometry=True` are cleared (scf, vibration, ts, …), list results
and `irc` are kept. Without `symmetrize` the point group is only detected (tol = min(load tol, 0.01)) and the
atoms are not moved relative to each other; the molecule is put into the standard frame of its point group
(centre of mass at the origin, symmetry axes along x, y, z), as on load, because the irreducible-
representation labels of orbitals and vibrations are computed from symmetry operations in that frame
(`engine/symmetry.analyze`). The rigid move is returned as `frame: {rotation: 3×3 Q, translation: t,
residual}` (new = old·Qᵀ + t, a proper rotation whenever one fits) and applied to every kept IRC and scan
frame, so the kept frames and the working structure stay in one frame; the page turns the 3Dmol camera by
the same move, so the picture does not jump. `restore: "irc_ts"`
brings back the TS geometry, SCF (orbitals work again), vibrations, Raman and `ts` from the IRC snapshot
(thermochemistry works again). A geometry taken with 「この構造を使う」 clears vibration, Raman and TS.

Answer 200 `{structure: Structure, results: {...}, frame: {...}}` (results as in `/api/state`). Refusals: 409 `busy` (a job is
running), 400 `bad_coords` (shape not N×3, non-finite, two atoms closer than 0.3 Å), 400
`wrong_structure_kind`, 404 `no_structure`, 404 `no_result` (restore without an IRC).

#### Estimates

`POST /api/estimate` gains `cost` / `seconds` entries only when asked (so the 0.2 cost keys stay as they
were): `scan_relaxed` when `scan.mode == "relaxed"` or `reaction` lists it; `tsearch`, `irc` when
`reaction: true` or `reaction: ["tsearch", "irc"]`. Formulas: relaxed scan n × 5 × 3 t_SCF;
TS search 2 t_vib + (10 + N_atoms) × 3 t_SCF; IRC (40 + 10 N_atoms) × 3 t_SCF.

#### Page

- Action ⑤ 「走査」 (basic): any molecule with ≥ 2 atoms. Two atoms → the 0.2.3 dialog; otherwise a dialog with
  the coordinate picker, start / stop / points, rigid / relaxed. The scan tab draws curves of one coordinate
  type at a time (others greyed in the legend), marks the minimum (circle) and maximum (square), shows a
  barrier card, and a clicked point is shown in the viewer (`previewGeometry`) with 「この構造を使う」.
- Advanced actions 「遷移状態の探索」 (`tsearch`) and 「反応経路（IRC）」 (`irc`; blocked until a verified TS exists).
- Tab 「反応経路」 (second row, visible with a `ts` or `irc` result): TS card (verdict, imaginary frequency,
  guess warning, 「反応座標の振動を見る」, 「反応経路（IRC）をたどる」), IRC chart (`Chart`, kJ/mol vs s, clickable
  frames), player (play / pause / slider through `playGeometries`), end cards, 「端 A/B の構造を使う」,
  「遷移状態に戻る」, tracked-distance chart, CSV / XYZ / 「図を保存」.
- Viewer measurement picks go up to 4 atoms (dihedral label) and `viewer.getPicks()`,
  `addPickListener(fn)`, `showPicks(indices)` feed the coordinate picker.
- Shared: `coordPicker(container, {types, onChange, value}) -> {el, get(), set(def), destroy()}`,
  `get()` = `{type, atoms, value, unit, label}` or null; `useGeometry(coords, {label, symmetrize} | {restore})`.

#### Self-test

`scan_water_angle` (400): H₂O HF/STO-3G rigid angle scan 90–150°, 3 points; checks the drawn points, the
barrier, the point preview and 「この構造を使う」 (working angle 150.00°). `tsearch_hcn` (410): HCN TS guess →
verdict `ts`, imaginary frequency ≈ 1249i cm⁻¹. `irc_hcn` (420): IRC from that TS, barriers 209.0 / 289.7
kJ/mol ± 3, markers drawn.

### 10.8 CASSCF / CASCI with the active space chosen on the level diagram (feature `casscf`)

Feature modules `src/orbitus/features/casscf.py` (job kind, routes, export, estimate) and
`src/orbitus/web/js/features/casscf.js` (action, selection mode, result tab); engine
`src/orbitus/engine/casscf.py`; pure page logic `web/js/casscf-select.js`.

#### Job kind `casscf`

`POST /api/jobs {"kind": "casscf", "settings": {...}, "options": {...}}`

```json
{"orbitals": [5, 6, 7, 8, 9, 10], "spin": 0, "casci": false, "nroots": 1}
```

- `orbitals`: 1-based MO indices of the last SCF (restricted channel) that form the active space.
  The page always sends whole degenerate levels; the server does not require it.
- `spin`: 2S of the CAS wavefunction (default: `settings.spin`). `nelecas = [(n + 2S)/2, (n − 2S)/2]`,
  `n` = sum of the SCF occupations of the chosen orbitals.
- `casci`: `true` = CASCI (orbitals of ① kept), else CASSCF.
- `nroots`: 1–4. CASSCF with `nroots > 1` is state-averaged with equal weights; CASCI gives the lowest
  `nroots` roots. A spin penalty (`fix_spin_`, shift 0.2 Ha, 1.0 Ha for several roots) keeps every
  root at the requested 2S.
- The worker uses **the orbitals of the stored SCF** (`validate` puts `mo_coeff`, `mo_energy`, `mo_occ`
  and the stored energy into the payload): it builds an `RHF` / `ROHF` object with them, no new SCF,
  and refuses (`orbital_mismatch`) when E[stored density] differs from the stored energy by more than
  1e-8 Ha. Then `mcscf.CASSCF` / `CASCI`, `sort_mo(orbitals, base=1)`, `fix_spin_`, `natorb = True`.

Refusals (HTTP 400, `{error: {code, message}}`, messages in Japanese):

| code | when |
|---|---|
| `needs_scf` | no SCF result of this geometry, or the settings differ from the ones of the SCF (「先に ① エネルギー準位を計算してください．」 / 「設定が ① を計算したときと変わっています…」) |
| `needs_hf` | theory DFT, MP2, CCSD, CCSD(T) |
| `needs_restricted` | the SCF is unrestricted (UHF) |
| `solvent_unsupported` | setting `solvent` is not `none` |
| `scf_not_converged` | the SCF did not converge |
| `cas_empty`, `cas_no_electrons`, `cas_no_holes` | no orbital; no electron; no empty spin-orbital |
| `cas_open_shell` | a singly occupied (ROHF) orbital is outside the active space |
| `cas_split_set` | only part of a degenerate set is chosen: orbitals that share a label of a degenerate irrep (e, t, π, δ, …), also when an ROHF gives the components different energies |
| `cas_too_large` | more than 12 active orbitals (CASSCF) or 14 (CASCI) |
| `bad_spin` | parity of electrons and 2S, or 2S too large for the active orbitals |
| `bad_options` | orbital index out of range, non-integer values, `nroots` outside 1–4 |

For `nroots > 1` the worker first runs a CASCI with `nroots + 3` roots on the SCF orbitals to see
whether the last requested state belongs to a degenerate level (→ `degenerate_cut`, `warning`).

Events: `stage`, `log`, `cas_iter {cycle, e_tot_ha}` (start, then the end of every macro iteration;
the average energy for a state-averaged run), `progress {fraction, text}`.

#### Result `casscf` (result key `casscf`, cleared by a new geometry, stale on a settings change)

The job's `result` is this object itself (not wrapped in `{"casscf": …}`).

```json
{"casci": false, "method": "CASSCF", "ncas": 6, "nelecas": [3, 3], "spin": 0, "nroots": 1,
 "n_det": 400, "converged": true, "macro_iterations": 9,
 "e_hf_ha": -107.4959, "e_hf_ev": -2925.13, "e_cas_ha": -107.6371, "e_cas_ev": -2928.97,
 "e_diff_ev": -3.8405, "e_diff_ha": -0.14113, "e_average_ha": null, "s2": 0.0, "ncore": 4,
 "active": [{"mo_index": 5, "label": "1πu"}, ...],
 "natural": [{"index": 5, "occupation": 1.9828, "label": "3σg", "irrep": "σg", "label_html": "3σ<sub>g</sub>"}, ...],
 "configurations": [{"pattern": "2 2 2 0 0 0", "weight": 0.925, "coefficient": 0.9618}, ...],
 "states": [{"state": 0, "e_ha": -107.6371, "e_ev": -2928.97, "excitation_ev": 0.0, "s2": 0.0,
             "configurations": [...]}],
 "interpretation": "占有数はどれも 2，1，0 のどれかに近く…", "note": "",
 "reference": "RHF", "reference_spin": 0, "diff_note": "この差について：選んだ活性空間の中で…",
 "warning": "", "swap": null, "symmetry_problems": [], "degenerate_cut": null,
 "settings": {...}, "timing_s": 0.77, "revision": 3}
```

- `natural`: the active natural orbitals (only the active block is rotated, `natorb = True`), sorted by
  occupation (2 → 0); `index` = MO number in the CASSCF orbital set (`ncore + k + 1`). Labels come from
  `symmetry.mo_labels` with the energies replaced by −occupation inside the active space, so that a
  degenerate pair is labelled as one set; core/virtual keep their canonical order for the numbering.
- `configurations`: determinants of the lowest state in the natural-orbital basis with weight c² ≥ 1 %,
  sorted; `pattern` per active NO (left = largest occupation): `2`, `↑` (α), `↓` (β), `0`.
  The page shows the sum of the listed weights.
- `e_cas_*` is the lowest state; for `nroots > 1` `states` lists every state with `excitation_ev`
  and ⟨S²⟩; `e_average_ha` is the state-averaged energy (CASSCF only).
- `interpretation`: one Japanese sentence that reads the occupations of this result (small / some /
  strong multi-configurational character, biradical when two NOs are near 1 in a singlet; a separate
  sentence for state-averaged runs; a degenerate set is named once; a remark when the active orbitals
  were swapped). `note`: not converged, state-averaged, ⟨S²⟩ off target, dispersion, same-symmetry
  relaxation of the active orbitals.
- `reference`: `"RHF"` / `"ROHF"` = the SCF really used; `reference_spin`: its 2S (the CAS `spin` may differ).
- `diff_note`: Japanese text on what ΔE compares, chosen for the run: different 2S of reference and CAS
  (spin-state difference, not only static correlation); E(CAS) > E(HF); state-averaged orbitals; CASCI on
  the HF orbitals; plain CASSCF; plus a sentence when dispersion is set.
- `warning`: Japanese, lines separated by `\n`, shown as a warning banner: (1) the orbital optimisation
  swapped orbitals of another symmetry into the active space; (2) natural orbitals with blank labels,
  incomplete degenerate sets or unequal occupations inside a set; (3) the last state cuts a degenerate
  level (with the number of states to use). Each says what to try.
- `swap`: `null`, or `{min_overlap, left: [SCF MO], entered: [SCF MO], same_symmetry}` when the smallest
  singular value of C_selᵀ S C_act is < 0.9 (CASSCF only). `left`: selected MOs whose projection on the
  final active space is < 0.5; `entered`: other SCF MOs with projection > 0.5. `same_symmetry` (the same
  irreps left and came in, typically an empty canonical orbital replaced by a compact one) gives only a `note`.
- `symmetry_problems`: the phrases behind (2) (point groups other than C1). `degenerate_cut`: `null` or
  `{multiplicity, suggested_nroots}` (roots closer than 1e-5 Ha count as degenerate).
- `session.store["casscf"]` holds the NO coefficients (`no_coeff`, nao × ncas) with the geometry and
  settings; arrays never reach JSON.

#### Routes

- `GET /api/casscf/space` → `{"max_casscf": 12, "max_casci": 14, "max_roots": 4, "nao": 20,
  "pi": [17, 20, 21, 22, 23, 24] | null, "pi_note": ""}` (404 `no_result` without an SCF). `pi`: the
  preset 「π 軌道」, only for planar non-linear molecules of H–Ar whose point group contains the reflection
  through the molecular plane: MOs with ⟨φ|σ|φ⟩ < −0.9 (AO representation of that reflection), every
  occupied one above HOMO − 60 eV, filled up with the lowest empty ones to one π orbital per non-H atom;
  `null` with a reason otherwise. Cached per SCF.
- `GET /api/casscf/cube?index=&points=` → cube text (`text/plain`) of the natural orbital `index`
  (an `index` of `natural`; 400 `bad_options` otherwise, 404 `no_result` without a result of this
  geometry). `points` 30–120 as for `/api/orbital`. 24 cubes cached per result.

#### Export

`POST /api/export {"what": "casscf_csv"}` → `<name>-CASSCF_6_6.csv` (or `CASCI_…`): sections
`energy` (HF, CAS, difference; Ha and eV), `natural` (MO index, label, occupation), `configuration`
(state, rank, pattern, weight %, coefficient) and, for several states, `state` (E, excitation, ⟨S²⟩).
The figure of the occupation numbers goes through `figure_png` (`casscf_occupations`).

#### Estimate

`options.register_estimate("casscf", fn)`; `JobKind.estimate_key = "casscf"`. The entry appears only
when the `/api/estimate` body has `"casscf": {"ncas": 6, "nelecas": [3, 3], "casci": false,
"nroots": 1}` (the selection bar sends it); seconds from `engine.casscf.cas_seconds(n_det, nao, ncas,
casci, nroots)` × SAFETY, classified light / medium / heavy as the core keys.

#### Solvent and dispersion settings

- `solvent` ≠ none: refused (`solvent_unsupported`).
- `dispersion` ≠ none: allowed. The CASSCF and HF energies of the result are **without** the dispersion
  term (a constant of the geometry; ΔE is unaffected); `note` and `diff_note` say so. The 1e-8 Ha check of
  the rebuilt orbitals compares with `scf.dispersion.e_scf_ha` (the SCF energy without the term); it is
  skipped only if that field is missing.

#### Page

- Action ⑨ 「CASSCF（活性空間を選ぶ）」 (advanced, order 50). Blocked without a fresh restricted HF result.
  It switches tab エネルギー準位 into the selection mode through `panel-levels.setLevelPicker({bar,
  selected, onToggle, onShow, onCrowd, showTitle})` (`null` = back to normal). `LevelDiagram.setPick(p)`:
  a click on a level toggles the whole selection unit (degenerate level, or all orbitals with the same
  degenerate label) with band + check mark; the round button right of a level shows its orbital in 3D
  (repeated clicks cycle through a degenerate set). Levels closer than 10 px on screen form a group: one
  band (dashed when only part of it is chosen) and one round button with the number of levels; a click
  on any of them calls `onCrowd({levels, x, y})`, and the page opens a small list (checkbox + 「形を見る」
  per level; closes on 閉じる, Escape or a click outside). Without the mode nothing changes.
- The bar shows 「活性空間 CAS(n 電子，m 軌道)」, the determinant count and the time class from
  `/api/estimate`; presets HOMO−1〜LUMO+1, HOMO−2〜LUMO+2, π 軌道 (when `pi` is not null), 選択を消す.
  The mode opens with the π space when `pi` is offered and valid, else HOMO−1〜LUMO+1, else HOMO〜LUMO
  (always whole sets);
  options CASCI, 2S, number of states; 実行 / キャンセル. Heavy runs ask for confirmation.
- Job card plot: `cas_iter` energies (eV). Result tab 「CASSCF」 (second row, order 75): warning banner,
  energies, 方法 row with 「参照 RHF / ROHF」 from `reference`, `diff_note`, natural orbitals (Chart sticks + table, click = `showCustomCube` with key
  `casscf|…`), configurations, states, 「CSV を保存」, 「図を保存」, 「活性空間を選び直す」.
- Self-test steps `casscf_ethylene_pick` (500) and `casscf_natural_orbital` (510).

### 10.9 Walsh diagrams and orbital correlation diagrams (feature `orbdiagram`)

Orbital energies followed along a structural path, lines connected by orbital
overlap, labelled by irreps. Backend: `features/orbdiagram.py`,
`engine/orbpath.py` (paths, SCF, tracking), `engine/sympath.py` (labels along a
path, correlation of irreps). Page: `web/js/features/orbdiagram.js`,
`web/js/orbdiagram-chart.js` (pure SVG builder), self-test step `orbpath_h2o`
(order 600).

#### Job kind `orbpath`

`POST /api/jobs {kind: "orbpath", settings, options}`. Options, one internal
coordinate (Walsh diagram):

```json
{"kind": "coordinate", "type": "angle", "atoms": [1, 0, 2], "start": 90, "end": 180,
 "n_points": 19, "n_virtual": 8}
```

- `type`: `bond` (Å, 0.3–6), `angle` (°, 10–180), `dihedral` (°, −360–360) or
  `umbrella` (°, 20–160; `atoms` = `[A, X1, X2, X3]` of an AX3 molecule with 4
  atoms; the angle between every A–X bond and the three-fold axis, 90° = planar).
  Atoms 0-based.
- Every geometry is made from the working geometry in its frame (never
  re-centred, re-oriented or symmetrised). Bond and dihedral: `engine/geomove.py`
  (section 10.7; the smaller side moves). Angle i–j–k whose two arms are separate
  groups: both arms turn by half the change about the fixed bisector (the C2 axis
  of H2O stays put); otherwise geomove. Umbrella: bond lengths and azimuths kept,
  A fixed.

Two structures (correlation diagram):

```json
{"kind": "interpolate", "target_text": "5\n\nC 0 0 0\nH ...", "target_filename": "planar.xyz",
 "method": "auto", "n_points": 15, "n_virtual": 8}
```

- the second structure as XYZ/SDF text (`target_text`, `target_filename`) or a
  sample (`target_example: "<id>"`); same elements in the same order as the
  working structure, else `atoms_differ`. It is analysed with the structure's
  tolerance (and symmetrised if the working structure was), then moved rigidly
  onto the working geometry (mass-weighted Kabsch about the centre of mass or
  the central atom; its mirror image when that fits better by > 1e-3 Å).
- `method`: `auto` = `radial` when one atom is bonded to every other atom in
  both structures (directions from that atom by spherical interpolation, bond
  lengths linearly: Td CH4 → D2d → D4h keeps every C–H length; octahedron →
  elongated octahedron changes only the axial lengths), else `cartesian`
  (linear in Cartesian coordinates). `radial` without a central atom is refused.
- x of the path = interpolation fraction 0 … 1.

Common: `n_points` 3–61 (coordinate default 19, interpolation default 15 on the
page), `n_virtual` 0–40 (default 8: empty orbitals tracked above the occupied
ones). The path is refused before the job starts when two atoms come closer
than 0.5 Å anywhere on it (`atoms_clash`).

Events: `stage`, `progress`, `log`, and one `orbpath_point` per computed point:
`{index, x, e_tot_ha, point_group, converged}` (inserted points too).

What runs at each point: SCF with the current settings (`calc.make_mf`,
`MF_HOOKS` included, so solvent and dispersion apply), started from the previous
point's density; point group and orbital labels of that geometry with tolerance
0.01 Å and no symmetrisation (`symmetry.analyze` + `symmetry.mo_labels` on the MO
coefficients rotated into the working frame of that point; no second SCF).
Correlated theories (MP2, CCSD, CCSD(T)): HF orbitals and HF total energies
(a note says so). Restricted and ROHF: one set of lines; unrestricted: α and β
lines tracked separately.

Tracking: the orbitals of neighbouring points are compared in the orthonormal
Löwdin AOs that travel with their atoms, O = (S_k^{1/2} C_k)ᵀ (S_{k+1}^{1/2} C_{k+1})
with AOs matched by index (orientation in the fixed frame; a rotation of the
whole molecule between two points is removed by the best rigid rotation, applied
to the AO coefficients). So the connection does not depend on which atom moves,
on a translation or rotation of the whole molecule, or (within reason) on the
step. (The real-space overlap of the two geometries, used before, fails for a
compact core function on a moving atom: LiF with F moving 0.2 Å per step.)
Degenerate sets of point k+1 (same label within 2 meV) are rotated onto their
predecessors, the degenerate sets of the first point onto their successors;
Hungarian assignment on O². A step is refined by a midpoint (at most 10 in all,
3 halvings per step) when its smallest matched O² is < 0.5 or its smallest
margin (matched O² minus the best competitor in its row or column) is < 0.2;
otherwise a note. Every MO is tracked (the assignment is over the complete set,
so the partner of an avoided crossing is never outside it); the lines in the
result are those among the lowest occ + `n_virtual` orbitals of their channel at
some point of the path (a level that comes down into that window is shown, so a
result can hold more lines than occ + `n_virtual`). Refinement is judged on the
lines in that window and the two orbitals above it only (diffuse virtuals far
above do not trigger it). No energy window is used in the assignment. Lines of the same path-group irrep
that exchange order by more than 1 meV between neighbours are put back in energy
order (note), except across a step that stayed unclear.

Labels along the path: every point is labelled in its own standard frame; where
the path group has equivalent two-fold axes (D2, D2h, C2v), the names b1/b2/b3
of each point are renamed to those of the first point with the path group (the
permutation of the digits that the lines carry), so a line keeps one name and the
warning `path_consistent: false` reflects only real problems.

#### Result `orbpath`

Kept when the working geometry changes (`cleared_by_new_geometry=False`: it
carries its own geometries); dropped with a new structure.

```json
{"id": "op3", "revision": 2, "settings": {...}, "method_label": "RHF", "theory_label": "HF",
 "symbols": ["O", "H", "H"],
 "path": {"kind": "coordinate", "type": "angle", "atoms": [1, 0, 2], "start": 90.0, "end": 180.0,
          "unit": "°", "label": "結合角 H2–O1–H3 (°)", "n_points": 19, "n_requested": 19,
          "x": [90.0, 95.0, ...], "current": 104.6, "symmetric": true},
 "points": [{"index": 0, "x": 90.0, "inserted": false, "e_tot_ha": -74.95, "e_tot_ev": -2039.5,
             "e_rel_kjmol": 31.2, "converged": true, "point_group": "C2v",
             "point_group_html": "C<sub>2v</sub>", "sum_occ_ev": -1187.3, "coords": [[...], ...]}],
 "start_group": "C2v", "path_group": "C2v", "end_group": "Dinfh",
 "start_group_html": "…", "path_group_html": "…", "end_group_html": "…",
 "channels": ["restricted"],
 "lines": [{"id": "r3", "channel": "restricted", "occupation": 2.0, "occ": [2.0, ...],
            "occupied_start": true, "occupied_end": true,
            "energies_ev": [...], "energies_ha": [...], "mo_index": [4, 4, ...],
            "labels": ["3a1", "3a1", ..., "1πu"], "irrep_path": "a1", "irrep_path_html": "a<sub>1</sub>",
            "path_consistent": true, "label_start": "3a1", "label_end": "1πu",
            "label_start_html": "3a<sub>1</sub>", "label_end_html": "1π<sub>u</sub>", "delta_ev": 5.04}],
 "homo": ["r4", "r4", ..., "r3"],
 "sum_occ_ev": [...], "min_overlap2": [0.994, ...], "inserted": 0,
 "correlation": [{"end": "end", "group": "Dinfh", "group_html": "…", "path_group": "C2v",
                  "path_group_html": "…",
                  "rows": [{"irrep": "πu", "irrep_html": "…", "sets": ["1πu"], "path": {"a1": 1, "b1": 1},
                            "path_text": "a1 + b1", "path_html": "…", "consistent": true}],
                  "crystod": null}],
 "walsh": {"x_min_e_tot": 100.0, "x_min_sum_occ": 90.0, "x_max_e_tot": 180.0, "x_max_sum_occ": 180.0},
 "summary": ["右端（終わり）に向かってエネルギーが下がる占有軌道: 1b2→1σu．", "..."],
 "broken": [], "min_margin": [0.994, ...],
 "notes": [], "n_virtual": 2, "timing_s": 1.6}
```

- `lines[].id` = channel initial + number (`r0`, `a3`, `b2`); `mo_index` is
  1-based per point; `labels[k]` is the label at point k in **that point's own
  point group** (`label_start` / `label_end` = the two ends); `irrep_path` is the
  single irrep of the line in the path group (the group of the interior points;
  if they differ the lowest one and a note); `path_consistent: false` when the
  interior labels of a line are not all equal (tracking problem, note).
- `homo[k]` = id of the highest occupied line at point k (over the channels).
- `sum_occ_ev[k]` = Σ n_i ε_i (eV) over the occupied orbitals of all channels
  (Walsh's rule); `e_rel_kjmol` relative to the lowest point.
- `min_overlap2[k]` = smallest squared overlap of the assignment k → k+1 (shown
  lines); `min_margin[k]` = smallest margin of that assignment.
- `broken`: `[{index, x, channel, label, label_html, ids, spread_ev, occ}]`, sets of
  lines that carry one degenerate label (e, t, π, …) at a point but differ in
  energy by more than 5 meV or in occupation: the single-determinant SCF breaks
  the symmetry of the nuclei there (partly filled degenerate shell: twisted
  ethylene RHF, NH2 UHF linear). A Japanese note explains it and names CASSCF; the
  diagram marks those points with ▲.
- `correlation`: for every end whose group differs from the path group, the
  decomposition of its irreps into path-group irreps **as found along the
  lines** (a degenerate path irrep counted once per `dim` lines), plus, when both
  groups have CrystOD tables, `crystod: {columns: [headers of
  crystod.group.correlation_table(G, H)], matching: [columns that agree with
  every row]}`.
- MO coefficients of every point (tracked, degenerate sets rotated) live in
  `session.store["orbpath"]`.

#### Routes

- `GET /api/orbpath/options` → `{natoms, point_group, bonds: [[i, j, r]], ax2:
  [X, A, X'] | null, angle_current, ax3: [A, X1, X2, X3] | null (only with a C3v,
  D3h, C3, D3 or C3h working structure), umbrella_current, targets: [{id, label,
  formula_html}] (samples with the same elements in the same order),
  n_virtual_default, n_virtual_max}`: what the dialog offers.
- `GET /api/orbpath/cube?point=K&line=ID&points=60` → cube text (`text/plain`) of
  line ID at point K (0-based), built at that point's geometry. `points` 30–120.
  404 `no_result` without a result; 400 `bad_options` for a bad point or line.
  The page shows it with `showCustomCube({key: "orbpath:<id>:<line>:<point>",
  coords: points[K].coords})`.

#### Exports

- `orbpath_csv` → `<name>-orbital_path.csv`: x, point group, E_tot (Ha), E_rel
  (kJ/mol), Σ occupied ε (eV), smallest squared overlap to the next point, then
  one column per line (eV) headed `3a1 -> 1πu [a1] occ 2 (eV)` (UHF: `alpha …`).
- `orbpath_xyz` → `<name>-orbital_path.xyz`: every geometry of the path as frames
  (ASCII comment lines: `x = 100.0000 deg C2v E = … Ha`; units `deg`, `Angstrom`,
  `(fraction)`).
- The figure goes through the existing `figure_png` (`orbital_path`,
  `orbital_path_energy`).

#### Estimate

`options.register_estimate("orbpath", …)`; `/api/estimate` body
`{"orbpath": {"n_points": n}}` (default 19): n × (SCF without correlation + 0.05 s)
+ 0.5 s, before the safety factor. `meta.estimate_keys.orbpath = "orbpath"`.

#### Error codes (400 unless noted)

`needs_molecule`, `bad_options`, `bad_atoms`, `ring_bond` / `not_bonded` /
`bad_coordinate` (from geomove), `atoms_clash`, `no_target`, `bad_target`,
`atoms_differ`, `atoms_order` (same elements, but the Hungarian assignment of
same-element atoms after alignment fits clearly better in another order: RMSD
lower by 0.1 Å and by a quarter; the message names the atoms to exchange),
`same_structure`, `no_example` (404). Interpolated paths are also refused
(`atoms_clash`, naming the atoms) when two atoms come closer than half the sum
of their covalent radii anywhere on the path (sampled 4× finer than the points).
`/api/orbpath/options` lists as `targets` only samples that differ from the
working structure.

### 10.10 Fragment-orbital interaction diagram and ligand-field splitting (feature `ligandfield`)

Feature modules `src/orbitus/features/ligandfield.py` (job kind, routes, exports, estimate) and
`src/orbitus/web/js/features/ligandfield.js` (action, dialog, result tab 「配位子場」); engine
`src/orbitus/engine/fragments.py` (fragment SCFs, composition, labels) and
`src/orbitus/engine/ligandfield.py` (d-level selection, Δ); pure page logic `web/js/ligandfield-math.js`
(node test `tests/ligandfield_check.mjs`).

#### Job kind `fragdiagram`

`POST /api/jobs {"kind": "fragdiagram", "settings": {...}, "options": {...}}`

```json
{"fragments": [{"atoms": [0], "charge": 4, "spin": 0},
               {"atoms": [1, 2, 3, 4, 5, 6], "charge": -6, "spin": 0}]}
```

- Exactly two fragments, A and B. Together their `atoms` (0-based) cover every atom once. The
  charges add up to `settings.charge`. `spin` = 2S must have the parity of the fragment's electron count.
- **Molecule:** the job reuses the arrays of ① when they belong to this geometry and these settings
  (single restricted channel). Otherwise it runs a new SCF and stores it as ① (`set_scf`). For MP2 /
  CCSD / CCSD(T) settings the orbitals are the HF ones; that SCF is not stored as ①.
- **Fragments:** each fragment runs its own SCF in its own basis, at the fragment's own atom positions
  (no ghost atoms), with the same theory, functional, basis and registered mean-field hooks (solvent).
  - A single-atom fragment is spherical. The Fock matrix is averaged over m within every l block, as
    in `pyscf.scf.atom_hf`, and the occupations of every l shell are fixed and fractional:
    - for a d-block ion, [core] dⁿ with n = group − charge;
    - for other atoms, aufbau in Madelung order;
    - electrons in an ECP core are subtracted.

    Restricted RHF/RKS; `spin` is used only for the parity check.
  - A many-atom fragment first runs a restricted closed-form SCF whose occupation is aufbau, except
    that the electrons of a partly filled degenerate set (energies within 1e-4 Ha) are spread equally
    over it (spin-averaged, as for atoms). For a closed shell without such a set this is the ordinary
    RHF/RKS. If the set at the Fermi level is degenerate and partly filled (H₃ in NH₃ = N + H₃;
    singlet O₂ in CO₂ = C + O₂), that solution is kept and the fragment gets
    `averaged: {orbitals, electrons, e_ordinary_ha, ordinary_method, cost_ha}` and a note; it keeps
    the symmetry, so levels, labels and the composition do not depend on the orientation. To state what
    the averaged occupation costs, the ordinary SCF with the entered spin (ROHF/ROKS, or RHF/RKS for
    2S = 0) is run as well, following internal instabilities (`mf.stability`, up to 5 times) to the
    lowest solution; `cost_ha` = E(averaged) − E(ordinary) is printed in the note (computed, never
    typed; H₃ in NH₃ at HF/def2-SVP: 0.14 Ha in every orientation). The three keys are missing when the
    ordinary SCF does not converge. Otherwise, with 2S > 0, ROHF/ROKS runs as before
    (also when every orbital of the set is singly occupied with 2S equal to their number).
  - A fragment SCF that has not converged is retried with level shift 0.3 and damping 0.3. If it still
    fails, the fragment gets `rough: true` and a note.
- **Composition:** C_F holds the fragment MOs placed on the molecule's AO rows. It is square, so
  X = C_F⁻¹ C_mol is exact and W = X ∘ (C_Fᵀ S C_F X). Every column of W sums to 1; `sum_rule_max_dev`
  reports the deviation. The total weight of fragment k equals the Mulliken gross population of its
  atoms. Before the expansion, each degenerate fragment level is rotated so that the molecular Fock
  matrix is diagonal within it, but only when its occupations are equal.

Refusals (HTTP 400, `{error: {code, message}}`, Japanese messages):

| code | when |
|---|---|
| `needs_molecule` | one atom |
| `needs_restricted` | method `unrestricted`, or `auto` with spin ≠ 0. The splitting view still works from an unrestricted ① |
| `bad_fragment` | not two fragments; empty; overlapping; not covering all atoms; non-integer values |
| `bad_fragment_charge` | the charges do not add up to the molecule's charge, or a fragment has ≤ 0 electrons |
| `bad_fragment_spin` | parity of electrons and 2S, or 2S larger than the electron count |

Events: `stage`, `log`, `progress`; the molecule's `scf_iter` when a new SCF runs. Estimate keys
(none for unrestricted settings): `fragdiagram` = 1.5 × the ① SCF estimate + 0.3 s (a new
molecular SCF), `fragdiagram_reuse` = 0.5 × the ① SCF estimate + 0.3 s (① reused: fragment SCFs
only; the dialog shows this key when ① matches the structure and settings).

#### Result `fragdiagram` (result key `fragdiagram`; the job returns `{"fragdiagram": …, "scf": … | null}`)

```json
{"id": "fd1797…", "revision": 3, "settings": {…}, "method_label": "RKS B3LYP", "reused_scf": true,
 "fragments": [{"key": "A", "name": "Ti", "label": "Ti⁴⁺", "name_html": "Ti<sup>4+</sup>", "formula": "Ti",
                "atoms": [0], "charge": 4, "spin": 0, "nelec": 18, "single_atom": true, "spherical": true,
                "converged": true, "rough": false, "e_tot_ha": …, "e_tot_ev": …, "symmetric": true,
                "timing_s": 1.85, "homo_ev": …, "lumo_ev": …, "d_count": 0,
                "display_shift_ev": 61.7, "averaged": null,
                "config": [6, 12, 0, 0], "config_kind": "ligand_field",
                "orbitals": [{"index": 1, "energy_ev": …, "energy_ha": …, "occupation": 2.0,
                              "irrep": "a1g", "label": "1a1g", "label_html": "…", "atomic": "1s"}, …],
                "levels": [{"energy_ev": …, "orbitals": [9, 10, 11], "label": "1t2g"}, …]}, {…B…}],
 "molecule": {"name": "[TiF₆]²⁻", "converged": true, "e_tot_ev": null,
              "orbitals": [{…same keys…, "fragment_weights": [0.87, 0.13]}, …], "levels": [...]},
 "links": [{"mo": 41, "fragment": 0, "orbital": 9, "weight": 0.29}, …],
 "link_min": 0.01, "homo": {"index": 39, "energy_ev": …}, "lumo": {…},
 "sum_rule_max_dev": 1.7e-14, "notes": ["…Japanese…"], "timing_s": 15.7}
```

- Indices are 1-based within each column. `links` lists every W ≥ 0.01; `fragment` is 0 (A) or 1 (B).
- Fragment-orbital labels:
  - `irrep` / `label` come from `symmetry.mo_labels` on the embedded orbitals, in the molecule's point
    group and frame. They are blank when the fragment is not mapped onto itself by every operation
    (`symmetric: false`).
  - `atomic` (`2s`, `3d`, …) is set only for single-atom fragments.
- `levels`: degenerate groups (same rule as the level diagram).
- `display_shift_ev`: the shift with which the page draws a charged fragment's column (0 for a neutral
  fragment), rounded to 0.1 eV: the weighted mean of ε(MO) − ε(FO) over the links with W ≥ 0.1 into
  MOs between HOMO − 30 eV and LUMO + 10 eV, using only the five valence d orbitals of a metal ion and
  only the occupied orbitals of any other charged fragment. Energies in the result are never shifted.
- `molecule.name`: metal first for one d-block atom (`[TiF₆]²⁻`, `Cr(CO)₆`), else the formula with
  the charge.
- `notes` (Japanese) now also: why charged fragment columns are shifted; that weights are Mulliken
  type and can exceed 100 % or be negative (only when the result has such weights); averaged
  occupation of a fragment; an impossible oxidation state of a metal-ion fragment; a point group
  without a label table (no sample has one since the point-group repair of 0.3.0, section 10.1).

#### Routes

- `GET /api/fragdiagram/guess?charge=&spin=`: default fragments for the dialog.
  - `preset`: `metal` (exactly one d-block atom) or `split` (otherwise: the heaviest atom + the rest).
  - `ligands`: covalently connected groups (d ≤ 1.25 × the sum of covalent radii, with no
    nearest-neighbour fallback), each `{atoms, formula, hill, charge, name}`.
  - Charges of common ligands (F⁻, Cl⁻, Br⁻, I⁻, CN⁻, OH⁻, O²⁻, H⁻, NCS⁻, NO₂⁻, C₅H₅⁻, C₂O₄²⁻,
    H₂O, NH₃, CO, PH₃, N₂, en, py); `null` = unknown.
  - Also returned: `natoms`, `charge`, `spin`, `metal` (`{index, symbol, group, period}` or `null`),
    `fragments` (with `name`, `electrons` and, for the metal, `d_count`), `atoms` (`{index, symbol}`),
    `d_block`, `groups`; `charges_known` only with the preset `metal`.
- `GET /api/fragdiagram/cube?column=A|B|M&index=&points=`: cube text of a fragment orbital (at the
  molecule's atom positions) or of a molecular orbital. Up to 24 cubes are cached per result.
  `no_result` (404) when there is no result for this geometry.
- `GET /api/ligandfield`: the d-splitting analysis of ① (restricted or unrestricted). It needs exactly
  one d-block atom (`no_metal`, `several_metals`, `no_d_basis` otherwise; `no_result` without ①).
  Results are cached per SCF and fragment result.

```json
{"revision": 3, "settings": {…}, "method_label": "RKS B3LYP", "theory_label": "B3LYP", "symbols": ["Ti", "F", …],
 "metal": {"index": 0, "symbol": "Ti", "group": 4, "period": 4}, "point_group": "Oh",
 "coordination": 6, "donors": [1, 2, 3, 4, 5, 6], "planar": false, "geometry": "正八面体",
 "expected": [{"irrep": "t2g", "count": 1}, {"irrep": "eg", "count": 1}], "source": "lowdin" | "fragment",
 "formal": {"charge": 4, "d_count": 0, "source": "guess" | "fragment", "ion": "Ti⁴⁺"} | null,
 "unrestricted": false, "open_shell": false,
 "channels": [{"channel": "restricted",
   "levels": [{"label": "2t2g", "label_html": "…", "irrep": "t2g", "energy_ev": 8.878, "energy_ha": …,
               "degeneracy": 3, "orbitals": [41, 42, 43], "d_weight": 0.877, "d_weight_lowdin": 0.856,
               "electrons": 0, "relative_ev": −1.07, "label_irrep": "t2g", "set": ["t", "t", "t"],
               "eg_type": 0.0, "partner": {…same fields, no label_html…} (only when present),
               "composition": {"metal_d": 0.856, "metal_s": 0, "metal_p": 0, "metal_sp": 0, "metal_other": 0,
                               "ligand_sigma": 0.003, "ligand_pi": 0.139, "ligand_other": 0.002,
                               "ligand": 0.144}}, …],
   "barycenter_ev": …,
   "delta": {"ev": 2.677, "cm1": 21591, "label": "Δo", "kind": "sets" | "d4h" | "top",
             "text": "Δo = ε（eg）− ε（t2g）", "lower_name": "t2g", "upper_name": "eg",
             "lower": [0], "upper": [1], "lower_orbitals": [41, 42, 43], "upper_orbitals": [44, 45],
             "lower_electrons": 0, "upper_electrons": 0, "e_lower_ev": …, "e_upper_ev": …,
             "inverted": false, "class_source": "irreps" | "shape" | null},
   "gaps_ev": […], "spread_ev": …, "electrons": 0, "selection": "irreps" | "weights", "homo_ev": …,
   "lumo_ev": …, "symmetry_broken": null | {"set": "eg 型", "spread_ev": 0.35, "count": 2},
   "d_weights": […per MO…], "target_electrons": 0 | null, "count_matched": true | false | null,
   "delta_withheld": true (only when set: see below),
   "covalent": [{"irrep": "b1g", "chosen": {…level…}, "partner": {…level…}, "partner_below": true}]}],
 "warnings": ["…Japanese: inverted order, impossible oxidation state, symmetry-broken SCF, d¹⁰…"],
 "cautions": ["…4 Japanese texts generated from the data…"], "notes": […], "fragdiagram_id": "fd…" | null}
```

- **d weight:** the Löwdin d population of the metal, the same as the DOS. When a fragment result
  exists for the same geometry and settings, and fragment A or B is the bare metal, the route uses
  instead the summed W over the metal's five lowest d-type fragment orbitals (the valence d shell).
- **Expected irreps:** from χ_d(R) = (tr R² + (tr R)²)/2 − 1 and the character table:
  n_Γ = Σ_R χ_d(R) χ_Γ(R) / h. For C1 the expectation is a×5; for a linear molecule σ, π, δ.
- **Level selection:**
  - candidates lie between HOMO − 30 eV and LUMO + 10 eV;
  - `target_electrons` is the formal d count of the channel: dⁿ (restricted), or n_α = (n + 2S)/2,
    n_β = (n − 2S)/2 (unrestricted; null when these are not integers in 0…5, or without a formal dⁿ);
  - with a target: among all choices of n_Γ levels per expected Γ (the 4 levels of Γ with the most d,
    each with d weight ≥ 0.20) that give 5 orbitals holding exactly the target electrons, the one with
    the largest Σ (d weight × degeneracy) is taken (`count_matched: true`). Without irrep labels the
    same search runs over the 10 levels with the most d;
  - when no choice holds the target (non-innocent ligand, wrong charge or spin entered):
    `count_matched: false`, the levels with the most d are shown, `delta` is null and a warning says
    why no Δ is given;
  - without a target (`count_matched: null`): for each Γ the n_Γ levels with the largest d weight; if
    that does not give 5 orbitals, levels are added greedily by d weight;
  - **inverted ligand field:** when the chosen level of an irrep has less d than a level of the same
    irrep the weight choice would take (the filled σ-bonding b1g of [AuCl4]⁻, d 0.557, against the
    empty σ* b1g, d 0.392), that level is the `partner` of the chosen one and is listed in `covalent`;
    the page shows it as a grey level and a table row, and a warning explains the strong covalency.
- **The two textbook sets** (`set` per orbital, `"t"` or `"e"`):
  - from the irreps when the selection used them: t2g / eg (Oh), t2 / e (O, Td), t / e (T),
    tg / eg (Th), b2g + eg / a1g + b1g (D4h with six ligands);
  - otherwise (no usable labels: symmetry-broken SCF; or an octahedral first shell in a lower point
    group, e.g. the S6 [Co(NH3)6]3+ sample) from the shape of each orbital's d part in
    the frame of the ligands (`eg_type` = the d(z²) + d(x²−y²) fraction: M–L bond axes of an
    octahedron, S4 axes of a tetrahedron, recognised within about 15°); the two orbitals with the
    largest `eg_type` form the "e" set (`class_source: "shape"`).
- **Octahedral shell, lower point group:** `octahedral_shell` is true when the six donors
  are within ~15° of a regular octahedron and the M–L distances agree within 5 %. If the point group
  is not Oh / O / Th, `geometry` is 「八面体配位（配位原子は正八面体の位置）」 (the point group is shown beside it), the sets
  come from the d shape and are named 「t2g 由来」 / 「eg 由来」, every such level gets `parent`
  ("t2g" / "eg"), and Δo（平均） = mean ε(eg-derived pair) − mean ε(t2g-derived three); its `text`
  names the point group, the descent (t2g → ag + eg, eg → eg in S6) and the width of the
  t2g-derived set. `delta` also carries `lower_spread_ev` / `upper_spread_ev` (widths of the sets).
- **Δ, with its sign** (`kind: "sets"`): Δo = ε(eg) − ε(t2g) for six ligands, Δt = ε(t2) − ε(e) for a
  tetrahedron (degeneracy-weighted means). Square planar D4h (`kind: "d4h"`): Δ = ε(b1g) − ε(b2g).
  Other shapes (`kind: "top"`): the highest level − the one below it, called an estimate. A negative
  Δ is kept, `inverted: true`, and a warning says so. cm⁻¹ = eV × 8065.543937.
- **Unrestricted:** one Δ per channel; the page shows no single headline value. When one channel has
  `count_matched: false`, the Δ of every channel is withheld (`delta: null`, `delta_withheld: true`) and a
  warning gives the reason. Neither value is
  called the ligand-field Δ (there is no `ligand_field_channel` field): occupied d levels are
  lowered by exchange, empty levels are virtual orbitals; the measurable Δ is a d–d excitation energy,
  and the page has a button that opens ⑦ 励起状態 (`actionFor('excited').onClick`).
- **Composition** of every d level (Löwdin, averaged over its orbitals, sums to 1): metal d / s / p /
  other; ligand σ = s functions plus p along the metal–atom direction, π = p across it, other = d, f.
- **Warnings:** impossible oxidation state (dⁿ outside 0–10), inverted order, no choice of d levels
  holds dⁿ (no Δ), inverted ligand field (both levels with energy, d weight and electrons), symmetry-broken SCF (a
  set spread over more than 0.02 eV in a cubic group, for levels with ≥ 40 % d), filled d shell (d¹⁰,
  with the depth below the HOMO).
- **Cautions** (in order): what Δ is (closed shell; ROHF/ROKS Fock convention; UHF/UKS α and β side by
  side: neither is the Δ of ligand-field theory, exchange lowers the occupied d levels, empty levels are
  virtual orbitals), and that the measurable Δ comes from d–d excitation energies
  (⑦ / ⑧); the charge and the environment (solvent named when set); the method (functional, HF
  virtual levels, D3(BJ)); the composition sentences per d level.

#### Exports

- `{"what": "fragdiagram_csv"}`: `<name>-fragdiagram.csv`. One block per column with energy,
  occupation, label and weights, then the list of links.
- `{"what": "ligandfield_csv"}`: `<name>-ligandfield.csv`. The selected d levels per channel (with
  set, Löwdin metal s/p, ligand σ, ligand π), one `#` line per channel with Δ = e(upper) − e(lower),
  its kind, "inverted order" when so, and the electrons of both sets; a `#` line per partner level
  ("used MO … more d in MO …") and per channel without Δ; then every MO with its d weight.
- Figures go through `figure_png` (「図を保存」 of either view).

### 10.11 Crystals (feature `crystal`)

> This section describes the code of 2026-12-12; crystals were still being checked when it was
> written, so details may change before the release.

Feature module `features/crystal.py` (engines `engine/crystal_struct.py`, `crystal_calc.py`,
`crystal_sym.py`, `crystal_dos.py`, `crystal_orbital.py`); page `web/js/features/crystal.js`
(+ `crystal-selftest.js`, `web/js/crystal-structure.js`, `web/js/crystal-viewer.js`,
`web/css/crystal.css`). Samples in `orbitus/data/crystals/` (CIF and POSCAR).

A crystal is a second structure kind: `structure.kind == "crystal"`. Every molecular job kind,
route and export refuses it with `wrong_structure_kind`; every crystal one refuses a molecule
the same way.

#### Loading: `POST /api/structure`

A structure loader (`registry.register_structure_loader`) claims the request before the
molecular path when

- `example` is a crystal sample id (`"crystal-C"`, …, list: `GET /api/crystal/samples`), or
- `kind == "crystal"`, or
- `filename` ends in `.cif`, `.vasp`, `.poscar`, or starts with `POSCAR` / `CONTCAR`.

```json
{"kind": "crystal", "text": "<CIF or POSCAR text>", "filename": "GaAs.cif", "format": "cif"}
```

`format` (`cif` | `poscar`) is optional (guessed from the file name / content). The calculation
cell is the primitive cell of spglib (symprec 1e-3 Å, through CrystOD's conventions).

```json
{
  "kind": "crystal", "revision": 3, "name": "C", "formula": "C", "formula_html": "C",
  "example": "crystal-C", "label": "ダイヤモンド",
  "natoms": 2, "n_input_atoms": 8, "n_electrons": 8, "suggested_spin": 0,
  "lattice": [[0.0, 1.7835, 1.7835], [1.7835, 0.0, 1.7835], [1.7835, 1.7835, 0.0]],
  "symbols": ["C", "C"], "frac": [[0, 0, 0], [0.25, 0.25, 0.25]],
  "coords": [[0, 0, 0], [0.89175, 0.89175, 0.89175]],
  "atoms": [{"el": "C", "x": 0.0, "y": 0.0, "z": 0.0}, {"el": "C", "x": 0.89175, "y": 0.89175, "z": 0.89175}],
  "bonds": [],
  "cell": {"a": 2.5222, "b": 2.5222, "c": 2.5222, "alpha": 60.0, "beta": 60.0, "gamma": 60.0, "volume": 11.3462},
  "spacegroup": {"number": 227, "symbol": "Fd-3m", "symbol_html": "Fd3̅m", "crystal_system": "cubic",
                 "crystal_system_ja": "立方晶系", "point_group": "m-3m"},
  "equivalent_atoms": [0, 0], "dimensionality": 3, "periodic": [true, true, true],
  "vacuum": [1.545, 1.545, 1.545],
  "conventional": {"lattice": [[3.567, 0, 0], [0, 3.567, 0], [0, 0, 3.567]], "symbols": ["C", "..."], "frac": [["..."]]},
  "neighbors": [{"atom": 0, "el": "C", "shells": [{"el": "C", "d": 1.545, "n": 4}, {"el": "C", "d": 2.522, "n": 12}]}],
  "warnings": [], "source_format": "cif"
}
```

- `n_electrons`: valence electrons of the GTH pseudopotentials (of the chosen basis plan).
- `dimensionality` 3 / 2 / 1: a direction with ≥ 7 Å of vacuum is not periodic (`periodic`
  false; 1 k point, no band-path segment along it). Below 10 Å a warning is added.
- `symbol_html` puts the bar as a combining overline (U+0305): the page keeps only `<sub>`.
- Refusals (400): `bad_file` (unreadable), `disordered` (partial occupancies), `too_large`
  (> 16 atoms in the primitive cell), `bad_element` (an element without a GTH basis),
  `no_periodic` (no periodic direction), `no_example` (404).

#### Settings (structure kind `crystal`)

| key | default | values |
|---|---|---|
| `crystal_xc` | `lda` | `lda` (`lda,vwn`), `pbe` |
| `crystal_basis` | `gth-szv` | `gth-szv`, `gth-dzvp` (`-molopt-sr` + `gth-pbe` for elements without the plain set, e.g. Zn) |
| `kmesh` | 4 | 2, 3, 4, 6, 8 per periodic direction (Γ-centred; 1 along vacuum; a chain uses 4× the value) |
| `ke_cutoff` | `auto` | `auto` (max over the elements of a step in the tightest basis exponent α: α < 5 → 80, < 12 → 120, < 20 → 200, else 300 Ha) or 40–300 Ha |
| `smearing` | `auto` | `auto`, `none`, 0.01–1 eV (Fermi–Dirac) |

`meta.setting_keys_by_kind.crystal` lists them; `meta.defaults_by_kind` (new) gives the defaults
per kind. Settings check: `bad_basis`, `odd_electrons` (an odd valence count with
`smearing: "none"`).

`POST /api/estimate` for a crystal: `{nao, n_electrons, ok, cost, seconds, hint, memory_gb,
method_label, theory_label}` with the keys `crystal_scf`, `crystal_bands`, `crystal_dos` (model
fitted to measured timings, × `SAFETY`; see below).

#### Job kinds

| kind | result key | needs | options |
|---|---|---|---|
| `crystal_scf` | `cscf` | – | – |
| `crystal_bands` | `cbands` | fresh `cscf` | – |
| `crystal_bridge` | `cbridge` | fresh `cscf` of a straight chain, all-s basis (`gth-szv`) | `sizes`: list of N from 6, 10, 14, 18, 22 (≤ 4, ≤ 60 ring atoms; default [6, 10, 14]) |
| `crystal_dos` | `cdos` | fresh `cscf` | `mesh` (2–32 per periodic direction; default 8, 6 above 4 atoms, 4 above 8) |

A new `crystal_scf` drops `cbands` and `cdos`. Bands / DOS refuse with `needs_scf` without an
SCF of the current structure and `stale_scf` when the crystal settings changed since. Events:
`stage`, `progress`, `log`, `scf_iter`.

`cscf` (KRKS, FFTDF, PySCF PBC):

```json
{"e_tot_ha": -11.352706, "e_tot_ev": -308.92287, "e_per_atom_ev": -154.46143, "converged": true,
 "kmesh": [4, 4, 4], "nk": 64, "nelectron": 8, "nao": 8, "natoms": 2, "fft_mesh": [21, 21, 21],
 "basis": "gth-szv", "pseudo": "gth-pade", "xc": "lda", "ke_cutoff": 80.0, "smearing_ev": null,
 "metal": false, "fermi_ev": null, "e_ref_ev": 13.13, "e_ref_kind": "vbm",
 "vbm_ev": 13.13, "cbm_ev": 19.36, "gap_ev": 6.231, "direct_gap_ev": 6.266,
 "vbm_label": "GAMMA", "cbm_label": null, "searched": "SCF の k 点と Brillouin ゾーンの対称点",
 "lowdin": [{"atom": 0, "el": "C", "valence": 4, "population": 4.0, "charge": 0.0}],
 "method_label": "KRKS LDA / gth-szv (gth-pade)", "notes": [], "timing_s": 25.1, "scf_s": 20.3,
 "settings": {"crystal_xc": "lda", "...": "..."}, "revision": 3}
```

- Energies of the orbitals are on PySCF's scale (not a vacuum level): `e_ref_ev` = VBM
  (insulator) or the Fermi level (metal) is the zero of every band / DOS plot.
- `smearing: auto`: an odd electron count uses 0.2 eV at once; an even count runs without
  smearing first and reruns with 0.2 eV when the SCF does not converge or the gap on the mesh is
  ≤ 0.1 eV. `fermi_ev` is computed by bisection (PySCF's `mf.mu` is NaN with `smearing_`).

`cbands` (non-SCF eigenvalues along the seekpath path, about 90 points):

```json
{"x": [0.0, "..."], "kfrac": [[0, 0, 0], "..."], "energies_ev": [[-20.72, 0.0, 0.0, 0.0, 6.27, "..."]],
 "n_bands": 8, "nelectron": 8, "metal": false, "e_ref_ev": 13.13, "e_ref_kind": "vbm",
 "ticks": [{"i": 0, "x": 0.0, "label": "GAMMA", "label_html": "Γ"}, {"i": 26, "x": 1.17, "label": "U|K", "label_html": "U|K"}],
 "breaks": [26],
 "special": [{"label": "GAMMA", "label_html": "Γ", "index": 0, "x": 0.0, "k": [0, 0, 0],
              "levels": [{"energy_ev": 0.0, "degeneracy": 3, "bands": [1, 4], "irreps": {"GM5+": 1},
                          "label": "GM5+", "label_text": "Γ5+", "label_html": "Γ<sub>5</sub><sup>+</sup>"}],
              "checks": {"dsd_residual": 1e-15, "dfd_residual_ha": 1e-5, "max_shift_ev": 4e-4,
                         "characters_integral": true, "dimensions_add_up": true, "ok": true}}],
 "labels_ok": true, "gap_ev": 6.196, "direct_gap_ev": 6.266, "vbm_where": "Γ", "cbm_where": "GAMMA–X の 0.40",
 "nocc": 4, "segments": [["GAMMA", "X"], "..."], "notes": [], "timing_s": 6.2}
```

- `bands` of a level = `[first, stop)` (0-based band indices).
- At a break (`"U|K"`) U is point `i`, K point `i + 1` (same `x`); the page breaks the lines.
- Irreps: CrystOD's notation (`GM5+`), shown as Γ₅⁺. F is group-averaged before labelling; the
  `checks` report how far the representation deviates from a symmetry of S and F.

`cdos`:

```json
{"mesh": [8, 8, 8], "nk": 512, "nelectron": 8, "metal": false, "e_ref_ev": 13.13, "e_ref_kind": "vbm",
 "groups": [{"key": "C:s", "element": "C", "l": "s", "population": 1.84, "color": "#4c4c4c"}],
 "atoms": [{"atom": 0, "el": "C", "population": 4.0}],
 "bonds": [{"key": "C-C@1.545", "a_el": "C", "b_el": "C", "d": 1.5446, "n_per_atom": 4, "n_bonds": 4.0,
            "label": "C–C 1.545 Å ×4", "icoop_bond": 0.833, "icohp_bond_ev": -12.577, "icohp_raw_bond_ev": -1.944}],
 "minimal_basis": true,
 "sum_rules": {"electrons": 8.0, "sum_icoop_all_pairs": 8.0000, "sum_icohp_all_pairs_raw_ev": 31.8596,
               "band_energy_ev": 31.8596, "lowdin_total": 8.0},
 "timing_s": 22.0}
```

- COOP / COHP of a bond type: both directions of every pair (as `engine/dos.py`), COOP > 0 and
  COHP < 0 bonding. COHP uses H′ = F − E_ref·S (`icohp_*`); `icohp_raw_*` uses F itself.
  S(T) from direct overlaps, F(T) from the inverse Fourier transform on the DOS mesh with
  Wigner–Seitz minimum images (weight 1/m).
- Bond types: pairs up to the second distinct distance, grouped by equivalent atoms + distance
  (at most 12). COOP is shown by the page only with `gth-szv` (`minimal_basis`).

#### `crystal_bridge` → `cbridge` (molecule → crystal)

Only for a crystal whose `structure.chain` is set (one periodic direction, all atoms on one
line: `{a, spacings, symbols}` in chain order, Å; the hydrogen chain samples). Refusals:
`not_chain`, `not_s_basis` (checked from the settings before the SCF), `needs_scf`, `stale_scf`,
`bad_options`. Worker (`engine/crystal_bridge.py`): the chain band from the stored SCF on 121 k
points of [−π/a, π/a] plus every k_j; for each N a ring of N cells whose consecutive distances
(chords) equal the chain's spacings, computed as a molecule (`pyscf.gto.M` + `dft.RKS`, same
basis, pseudopotential and functional, conv_tol 1e-9); the index j of every ring orbital from
the eigenvalues e^{−i2πj/N} of U = C_Dᵀ S P C_D (P = AO permutation of the rotation by one
cell; D = orbitals within 1e-3 Ha; each eigenvector gets its own energy ⟨v|ε|v⟩).

```
cbridge = {a_ang, nat_cell, spacings_ang, dimerised, n_bands, metal, e_ref_kind ("fermi"|"vbm"),
  band: {k: [−1…1] (units π/a), energies_ev: [nk][n_bands] (relative to E_ref)},
  bottom_ev (band minimum at k = 0), gap_zone_edge_ev (2 atoms per cell, else null),
  rings: [{N, natoms, formula, radius_ang, bonds_ang, e_tot_ha, converged,
           shift_ev (one common shift: lowest ring level → bottom_ev),
           levels: [{j, k (units π/a = 2j/N), energy_ev (molecular, raw), shifted_ev, band (index
                     among the levels of the same j), band_ev (chain band at that k), occ}],
           max_dev_ev, max_dev_occ_ev (|shifted − band| max over all / occupied levels),
           homo_lumo_gap_ev, checks: {perm_symmetry_err, max_modulus_err, max_offset,
           max_unitarity_err}, seconds}],
  sizes, basis, pseudo, xc, shift_rule (Japanese sentence), timing_s, revision, settings}
```

Estimate key `crystal_bridge` (only for chains). Page: advanced action 「分子から結晶へ」
(order 630; shown only for a chain: new optional `visible(state)` of `registerAction`, read by
`panel-left.js`), tab `cbridge` 「分子から結晶へ」 (order 13, visible for a chain) with the N
check boxes, the plot (band lines + one marker colour per N, k = ±π/a drawn at both ends), the
shift sentence and a table per N. Self-test step `crystal_bridge_hchain` (order 735).

#### Further fields (checked on the running code, diamond and the dimerised H chain)

- Structure: also `chain` (null unless the crystal is a straight chain).
- `cscf`: also `vbm_k`, `cbm_k`, `direct_k`, `direct_label`, `basis_upgraded`, `init_guess`,
  `no_empty_band` (see below).
- `cbands`: also `vbm_ev`, `cbm_ev`, `vbm_k`, `cbm_k`, `vbm_x`, `cbm_x`, `direct_k`,
  `direct_where`, `fermi`, `renamed_points`, `seekpath_same_lattice`, `revision`, `settings`;
  `special[].checks` also has `order`, `irreps`, `dfd_after_average_ha`.
- `cdos`: also `defaults`, `energy_range_ev`, `e_ref_scf_ev`, `fermi_dos_ev`, `fermi_shift_ev`,
  `smearing_ev`, `vbm_mesh_ev`, `cbm_mesh_ev`, `revision`, `settings`, the reliability fields and
  `sum_rule_checks` (see below); `bonds[]` also has the per-cell values `icoop_cell`,
  `icohp_cell_ev`, `icohp_raw_cell_ev`.
- `/api/estimate` for a crystal also returns `message`; `cscf` also `large_core`, `cdos` also
  `bonds_basis_fixable` (see below).

#### Routes

| route | answer |
|---|---|
| `GET /api/crystal/samples` | `{samples: [{id, label, name_en, group: "crystal", formula, formula_html}], group: {id, label}}` |
| `GET /api/crystal/dos?sigma_ev=0.2&points=1500&e_min=&e_max=&bond=C-C@1.545&atoms=0` | `{grid, columns: [{name, values}], info: {electrons, electrons_broadened, integrated_to_ev, icoop, icohp_ev}, sigma_ev}`; columns `total`, `<El>:<l>`, (`atom<i>`), `COOP_<bond>`, `COHP_<bond>`, `ICOOP_<bond>`, `ICOHP_<bond>` (running integrals over the occupied states) |
| `GET /api/crystal/orbital?k=<path index>&band=<1-based>&cells=1\|2&points=24–90` | cube text (orthogonal grid over the shown cells; Re ψ, or \|ψ\|² when the Bloch function stays complex) |
| `GET /api/crystal/orbital_info?…` | `{shape, origin, spacing, cells, shown: "real"\|"density", imag_over_real, norm_home_cell, energy_ev}` |

Errors: `wrong_structure_kind`, `no_result` (404), `bad_options`.

#### Exports (`POST /api/export`)

`crystal_cif` (primitive cell, `<name>-primitive.cif`), `crystal_poscar`
(`<name>-primitive.vasp`), `cbands_csv` (`BANDS_<name>.csv`: x, k, special label, one column
per band, eV relative to E_ref), `cdos_csv` (`DOS_<name>.csv`; body `sigma_ev`, `points`, `e_min`,
`e_max`, `bond`), `crystal_orbital_cube` (`CO_k<k>_band<n>.cube`; body `k`, `band`, `cells`,
`points`). `structure_xyz` refuses a crystal.

#### Registry additions (core)

- `registry.register_structure_loader(fn)` / `unregister_structure_loader` /
  `structure_loaders()`: `fn(app, body) -> Structure | None`, called by
  `App.load_structure` after the tolerance check.
- `Session.load_kind(structure, symbols, coords, kind_data)`; `Session.kind_data`.
- `App.require_molecule()`: the molecular `/api/orbital` and `/api/dos` refuse other kinds.
- `meta.defaults_by_kind`.
- Page: `sample-picker.js: addExampleGroup(group, examples)` (a feature adds its
  own group after `meta.example_groups`; used for 「結晶」); `main.js: renderMolInfo` shows
  空間群 and 価電子 for a crystal; the file input of `index.html` has no `accept` filter
  (POSCAR / CONTCAR have no suffix; `loadFile` still refuses unknown files);
  `registerAction({visible})`.
- Page: `Viewer.setCrystalOptions({cell, images, repeat})`; a crystal structure is drawn with its
  cell edges (`crystal-viewer.js: crystalDisplay`).

#### Metals, k mesh, cutoff, loading, k-point names, estimate

- **Metals, E_F.**
  - `cbands.fermi` = `{fermi_ev, fermi_mesh, fermi_scf_ev, fermi_shift_ev, sigma_ev}`. The E_F comes from a non-SCF pass (`crystal_calc.dense_fermi`: stored density, `bands_fock`, same Fermi–Dirac σ) on the dense Γ-centred mesh `crystal_calc.fermi_mesh` (defined below).
  - For a metal, `cbands.e_ref_ev` is this E_F. Insulators are unchanged.
  - `cdos` for a metal:
    - the default `mesh` is the dense Fermi mesh;
    - `e_ref_ev` is the E_F of the DOS mesh (the 0 eV of every DOS / COOP / COHP curve and the E_ref of COHP);
    - new `e_ref_scf_ev` and `fermi_shift_ev`.
  - `cdos` for an insulator: new `vbm_mesh_ev` and `cbm_mesh_ev`, relative to `e_ref_ev`.
  - `GET /api/crystal/dos` info:
    - `integrated_to_ev`: 0 for a metal, the mid-gap of the DOS mesh for an insulator;
    - `count_tolerance`: 0.02, the stated bound on |∫ broadened DOS − N|;
    - `fermi_broadened_ev` (metal only): where the broadened DOS reaches N.
  - The page shifts the band plot to the `cdos` E_F when ③ used another mesh, and says so.
  - `crystal_bridge` for a metal chain uses the dense E_F.
- **k mesh.** `kmesh` accepts 8. A chain (one periodic direction) uses 4 × `kmesh` k points, with a note in `cscf.notes`.
- **Cutoff.** `auto` follows the tightest exponent α of each element's basis (`crystal_struct.element_ke_cutoff`): α < 5 → 80 Ha, < 12 → 120 Ha, < 20 → 200 Ha, else 300 Ha. For the samples: C, Si, Ge, Al and graphene 80 Ha; GaAs, ZnS, LiF and the H chains 120 Ha; NaCl 200 Ha; MgO 120 Ha (Mg uses the large-core set, 80 Ha, see below).
- **Notes.** If `solvent` / `dispersion` are set, `cscf.notes` says they are not used for crystals.
- **Loading.**
  - POSCAR / CONTCAR / .vasp are read and written by `crystal_struct.read_poscar` / `poscar_text`, without `pymatgen.io.vasp`, which imports lxml. The reader handles:
    - VASP 5/6 with an element line;
    - a scale factor (negative = volume; three factors);
    - Selective dynamics;
    - Direct / Cartesian coordinates;
    - `Si_pv`-style element tokens.
  - VASP 4 (no element line) → `bad_file`.
  - `.xyz` / `.sdf` / `.mol` sent with `kind: "crystal"` → `bad_file` 「分子のファイルです…」.
  - Elements are checked against PySCF's own GTH tables (`crystal_struct.missing_message`):
    - `bad_element` names the element and what exists, e.g. Pu (no GTH basis or GTH pseudopotential), Eu (gth-pade and gth-pbe pseudopotentials but no GTH basis);
    - the same message comes from `recipe` (`bad_basis`) at job start.
- **k-point names.** Special points use the names of CrystOD's irreps (standard setting): `crystal_sym.path_with_iso_names`. seekpath's names are permuted when its reduced cell differs (triclinic Y↔Z, U↔V; some orthorhombic cells). `cbands.renamed_points` lists the renames, and a note says so.
- **Estimate.** `seconds` = fit × 1.2:
  - SCF: 3.6 + (2.0e-5·ng·nao + 6.4e-7·nk·ng·nao) × (2.5 for a metal);
  - bands: 2 + 9.3e-6·ng·nao, plus the dense E_F for a metal;
  - DOS: 1 + 8.9e-8·nk·ng·nao + 2e-6·nk·nao².
  - Here ng is the FFT mesh of the chosen cutoff, and for a metal the DOS mesh is the dense Fermi mesh.

#### Basis upgrades, empty bands, removed directions, sum rules, dense Fermi level

- **Full-shell elements.** `basis_plan` returns:
  - `upgraded` {element: larger set}: an element whose valence electrons fill its minimal set (2·nao ≤ q) gets `gth-dzvp` (or `gth-dzvp-molopt-sr`);
  - `basis_map` {element: basis}, used by `build_cell` and by the bridge ring molecules;
  - `full_shell`: elements still full without a larger set.

  The recipe carries `basis_map` and `upgraded` and adds a note. `cscf.method_label` names the upgrade (e.g. `gth-szv（Mg: gth-dzvp）`), and `cscf.basis_upgraded` holds the same map. The auto cutoff and the estimate's nao follow the map.
- **No empty band.** `band_edges` returns `cbm: None` when no band is above the occupied ones. Then:
  - `cscf.no_empty_band` is true and `gap_ev`, `cbm_ev`, `cbm_k` are null;
  - `cbands.no_empty_band` is true and the gap fields are null;
  - `cdos.no_empty_band` is true, `cbm_mesh_ev` is null, and the DOS count runs to VBM + 10σ;
  - the note 「この基底には空のバンドがありません…GTH-DZVP を選んでください．」 is the first note.

  With `smearing: "auto"` such a cell runs without smearing.
- **Initial guess.** `crystal_calc.initial_guess(mf)` tries `minao`, then `atom`, then `1e`. `cscf.init_guess` says which one was used, and a note appears when it is not minao. Sc and Y with the molopt set use `1e`.
- **The SCF with `smearing: "auto"` and an even electron count.** The unsmeared trial now has at most 40 cycles and no damped retry before the smeared run.
- **Removed directions.** PySCF returns 1e30 Ha, with zero coefficients, for directions it removes as linearly dependent.
  - `crystal_calc.valid_mask` / `n_valid` mark them. `cbands` keeps the bands valid at every path point and adds a note with the number removed.
  - `cdos` stores their energies as NaN, so they drop out of the grid, `energy_range_ev`, the counts and `broadened_fermi`.
  - New `cdos` fields:
    - `removed_directions`;
    - `overlap_min_eig` (min eigenvalue of S(k) on the DOS mesh);
    - `amplification_occ` (max ‖C‖² of an occupied state);
    - `bonds_trusted` (true only for the minimal basis without upgrades, with ‖C‖² < 50 and the ICOOP sum rule passing);
    - `bonds_note` (the Japanese reason).
  - The page hides COOP and COHP when `bonds_trusted` is false and offers 「基底を GTH-SZV にする」.
- **Sum rules as checks.** `cdos.sum_rule_checks` holds `{electrons, lowdin, icoop, icohp, ok}`; each item is `{value, expected, diff, tol, ok}`. Tolerances:
  - electrons: 1e-6;
  - Löwdin: 1e-3;
  - Σ ICOOP(all pairs) against N: 5 %;
  - Σ ICOHP(raw) against the band energy: 1e-6 relative.

  The 和則 card marks each row ✓ / ✗ and shows a warning when one fails.
- **Dense Fermi level.**
  - `crystal_calc.fermi_mesh(lattice, periodic)` gives n_i = round(46 Å / |a_i|), clipped to 4–48 (Al 16, Li 15, Al3Li 11, H chain 46).
  - `dense_fermi(mf, cell, dm, rc, σ)` diagonalises only the irreducible points (`irreducible_kpts`, spglib, time reversal included) with their weights, and returns `(μ, mesh, n_irreducible)`.
  - `cbands.fermi.fermi_k_irreducible` is new.
  - The DOS of a metal uses the same full mesh.
- **Estimate.**
  - Metal guess before ①: an odd electron count, or only metallic elements.
  - Bands of a metal: + 1 + 1e-7·n_irr·ng·nao.
  - DOS of a metal: the full Fermi mesh.
  - SCF of an even-electron metal with auto smearing: + the unsmeared trial.
- **k-point names on lines.** A path point whose irreps carry a line's name gets `special[].on_line` (e.g. `"SM"` for fcc K and U, `"LD"` / `"U"` for C2/m C and D), and the note 「K 点は Σ 線の上の点です…」.
- **POSCAR.** A species line with a different number of names than the counts line → `bad_file` 「…数が合いません」. A trailing `!` / `#` comment on lines 6–7 is ignored.

#### Memory guard, large-core Mg, COOP / COHP basis

- **New error code `too_much_memory` (400)** for `POST /api/jobs` with kind `crystal_scf`, `crystal_bands`, `crystal_dos` or `crystal_bridge`.
  - When: the estimated peak memory of the job is above 60 % of the physical memory (`features.crystal.MEMORY_FRACTION`).
  - Message (Japanese) gives:
    - the estimate and the RAM;
    - why it refuses;
    - what to change: gth-szv, a lower cutoff, fewer k points (③: fewer DOS k points).
  - Unknown physical memory blocks nothing.
- **`POST /api/estimate` for crystals: new fields.**
  - `memory`: `{crystal_scf, crystal_bands, crystal_dos[, crystal_bridge]}` in GB.
  - `memory_gb`: the largest of them.
  - `memory_limit_gb`: 60 % of the RAM, or null.
  - `memory_refused`: the job kinds above the limit.
  - `hint`: always contains 「メモリー: ① 約 …，② 約 …，③ 約 …（このコンピューターは … GB，上限はその 60 %）」, plus a sentence naming the refused jobs.
- **Python.**
  - `engine.crystal_calc`:
    - `physical_memory_gb()` (`os.sysconf`; ctypes `GlobalMemoryStatusEx` on Windows);
    - `max_memory_mb()` = min(4000, 20 % of RAM, at least 1000) in MB, used for the server's memory estimate;
    - `cell_max_memory_mb()` = min(`max_memory_mb()`, `sysinfo.max_memory_mb()`), used for `cell.max_memory` and
      the ring molecules of `crystal_bridge` (10.13);
    - `K_BATCH = 128`: `bands_fock` calls `get_veff` per batch.
  - `features.crystal`: `crystal_memory_gb(rc, metal, nel=None, dos_mesh=0)`, `check_memory(kind, gb)`, `MEM_FIT`, `MEM_MARGIN = 1.1`.
  - Environment variable `ORBITUS_TEST_MEMORY_GB` (tests only): pretend the RAM size; `0` = unknown.
- **Mg large core.**
  - `crystal_struct.LARGE_CORE["Mg"]`: basis `DZVP-MOLOPT-SR-GTH-q2`, pseudo `gth-pade-q2` (LDA) / `gth-pbe-q2` (PBE), q 2.
  - `basis_plan(...)` returns `large_core`, `basis_map`, `pseudo_map`. The recipe passes `pseudo_map` to `cell.pseudo`, and `cscf.large_core` lists such elements.
  - `basis_label` names the q2 basis and pseudo.
  - Auto cutoff for Mg: 80 Ha.
- **COOP / COHP.**
  - `cdos.bonds_note`: two sentences plus the diamond numbers.
  - `cdos.bonds_basis_fixable`: false when an element of the cell is upgraded automatically (Mg, Be, Ca, …), so that switching to GTH-SZV would not help.
  - The page's button 「GTH-SZV で SCF をやり直す」 sets `crystal_basis: "gth-szv"` and starts `crystal_scf`.

#### k plan (batches), memory advice, display

- **k plan.** The validators of `crystal_bands`, `crystal_dos` and `crystal_bridge` add `k_batch` to the payload.
  - `0` means one `get_veff` call for all points; `128` means batches.
  - Batches are chosen when the unbatched estimate is above 80 % of the 60 % limit (`BATCH_ROOM`) and there are more points than one batch.
  - The worker calls `crystal_calc.use_k_batch(n, emit)`, which writes the log line `k plan: unbatched` or `k plan: batched 128`.
- **`POST /api/estimate` (crystals).**
  - New field `k_plan`: `{crystal_scf: 0, crystal_bands: 0|128, crystal_dos: 0|128[, crystal_bridge]}`.
  - `memory` and `seconds` are those of the plan that will run.
  - The ③ time includes one density per batch.
- **`too_much_memory` message.** It names only the remedies that can help:
  - 「基底を gth-szv にする」 only when GTH-DZVP is selected;
  - 「平面波カットオフを下げる」 always;
  - 「k 点を減らす」, or for ③ 「状態密度の k 点の数を減らす（③ の「k 点の数」）」.

  If an element uses a larger basis automatically, it adds 「（Ca には大きな基底を自動で使っているので，基底を変えても小さくなりません）」.
- **Python.**
  - `features.crystal.crystal_memory_plan(rc, metal, dos_mesh=0)` returns `(memory GB, k_batch)` per job kind.
  - `memory_advice(kind, rc, settings)`.
  - `check_memory(kind, gb, rc=None, settings=None)`.
  - `MEM_FIT` (constants fitted on 49 measured peaks; estimate / measured 1.10–2.5), `BATCH_ROOM = 0.8`.
- **Display.**
  - The SCF card shows the energy as 「… eV (… Hartree)」, as for molecules.
  - The CSV buttons read 「CSV を保存」.
  - The method line writes the basis and pseudopotential in capitals (`KRKS LDA / GTH-SZV（Mg: DZVP-MOLOPT-SR-GTH-Q2 / GTH-PADE-Q2） (GTH-PADE)`).

### 10.12 Window self-test (0.3.0)

`python -m orbitus --self-test DIR` (section 5) runs 32 steps: the 15 steps of 0.2.3
(`features/core-selftest.js`) and 17 steps registered by the features with
`registerSelfTest` (section 10.2): `vibspec_ir_h2o`, `vibspec_raman_thermo_h2o`, `excited_h2o`,
`dispersion_ar2`, `scan_water_angle`, `tsearch_hcn`, `irc_hcn`, `casscf_ethylene_pick`,
`casscf_natural_orbital`, `orbpath_h2o`, `ligandfield_water_fragments`, `crystal_load_diamond`,
`crystal_scf_hchain`, `crystal_bands_hchain`, `crystal_orbital_hchain`, `crystal_dos_hchain`,
`crystal_bridge_hchain`. A feature module that fails to load adds the failing step
`load_feature ./x.js` (10.2). The step `layout` also draws the tab 「振動準位」 from a fixed benzene
result (`js/viblayout-selftest.js`, no job) at the three panel widths of `css/app.css` (390, 420,
470 px): no broken summary label, nothing cut at the right edge, no overlapping labels in the figure, a
correct note on levels without a label, and everything within reach by scrolling at a height of 650 px.

### 10.13 The worker of 0.2.4 with the job registry (0.3.0)

Section 9 holds for every registered job kind; nothing is specific to the kinds of 0.2.x.

- **Runner.** `JobManager._spawn` looks the kind up in the registry and sends its runner to the worker as
  `options["kind_runner"]`. The worker sets the threads and the memory limit first, then loads the
  features (`features.load_all()`) and calls the runner. `options["runner"]` is the hook of the tests
  (`JobManager.start(..., runner=)`): it is called without loading the features.
- **Page.** A retry (event with `attempt` > 1) empties the lists that the core keeps on the job object and
  calls the job spec's `onRetry(job)` (10.2). A feature uses it to drop what its `onEvent`
  collected and to put the working geometry back.
- **Molecules.** `engine.calc.build_mol` sets `mol.max_memory = sysinfo.max_memory_mb()`. PySCF's post-HF,
  TDDFT and CASSCF objects take the value from the `Mole`.
- **Crystals.** `engine.crystal_calc.cell_max_memory_mb()` = `min(max_memory_mb(), sysinfo.max_memory_mb())` is used
  for the `Cell` and for the rings of `crystal_bridge`. `max_memory_mb()` (a fifth of the installed memory,
  1000–4000 MB) stays the rule of the server's estimate, which is therefore an upper bound. The number of
  k points per batch is decided in the server (`crystal_memory_plan`) and sent as `k_batch`, so a safe-mode
  worker uses the plan that was announced.
- **Self-test.** `$`, `$$`, `waitFor` and `sleep` of the harness run `store.flushNow()`. Step files read the DOM
  only through `$` / `$$`; a step that reads a layout figure itself calls the harness's `flushNow()` first.

### 10.14 Interface language and edition (0.3.0)

Japanese (`ja`) and English (`en`) are in every build. `src/orbitus/i18n.py` (Python) and
`web/js/strings.js` (page) hold the mechanism. Calculations, numbers, codes, keys and file names do not
depend on the language.

**Which language.** The first valid one of: `--lang ja|en` → `$ORBITUS_LANG` → key `language` of the
settings file (7.2) → the edition → `ja`. The edition is the packaged file `orbitus/edition.txt` (`en` in the
English edition; absent in the standard edition and in the source tree: the build writes it into the
bundle only). Both take any letter case (`EN`) and locale names (`en_US.UTF-8`). An unknown `--lang` stops the start
with the list of choices; an unknown `$ORBITUS_LANG` is skipped. `--lang` and `$ORBITUS_LANG` decide the start; they do not lock the choice in the dialog.

**HTTP.**

- `GET /api/settings` has four more fields: `language`, `language_source` (`"option"`, `"environment"`,
  `"settings"`, `"edition"`), `edition_language`, `languages` (`["ja", "en"]`). `GET /api/meta` has `language` and
  `edition_language`; its texts are in the current language.
- `POST /api/settings/language {"language": "en"}` saves the key, switches the server at once and answers like
  `GET /api/settings`. Allowed while a job runs. Errors: 400 `bad_language`; 500 `settings_not_saved` (nothing
  changes).
- `index.html` is served with `<html lang="…">` and `<meta name="orbitus-lang" content="…">` (`__ORBITUS_LANG__` in the
  file). CSS for one language only: `html[lang="en"] …`.
- 「設定」 → 「言語 / Language」 (`.lang-field button[data-lang]`) posts the choice and loads the page again. The
  structure and the results stay (they live in the server). `web/js/handover.js` carries the calculation settings, the
  symmetry options and the tab over this one reload (`sessionStorage`, used once and removed before it is read, within 60 s, only for the same structure
  revision; a running calculation keeps its own settings). The log lines of the page are not kept.

**Python.** `from .i18n import Text, localize, plural, tr` (`from ..i18n …` in `engine/` and `features/`).

- `tr("日本語", "English")` where the text is used, never at import time. f-strings are fine; both are evaluated.
- Module-level tables and constants hold `Text("日本語", "English")`. `str(x)`, an f-string and the JSON answers of the
  server give the current language; `localize(obj)` returns a copy of a dict / list / tuple with plain strings. A
  `Text` equals its current string, but is not a `str`: no `+`, no `join`, no dictionary key.
- `plural(n, "atom", "atoms")`. Texts are not cached across a change of the language. Codes are compared, never texts.
- The language belongs to the process. The server sets it in `App.__init__`; a job keeps the language of its start
  (`Job.language`), `JobManager._spawn` sends it as `options["language"]`, and `_worker_main` sets it before anything else (also for a safe-mode retry, also in the frozen
  app). Without a server (tests, scripts) it is `ja` until `i18n.set_language`.
- What a calculation writes into its result stays in the language of that calculation (`tr` there). Notes of a structure
  (`warnings`) are `Text` and follow the page.
- Tracebacks in `detail` and in the app log come from `jobs.traceback_text`: file, line number and function, without the
  quoted source line (it would show both languages; the packaged app has no source lines anyway).
- `sysinfo.decode_exit_code` answers carry the explanation as `ja` and `en`: clauses without a final full stop (`jobs.py` adds it).

**Page.** `import { S, t, L, LANG } from './strings.js';` (no imports of its own). `LANG` is fixed until the page is loaded
again, so module-level constants may use `S` and `L`.

- `registerStrings({ ja: {…}, en: {…} })`: the same keys in both; a key missing in one is a registration problem (10.2).
  A plain `{key: text}` counts as Japanese only and fails the guard.
- `L('日本語', 'English')`: a literal outside a dictionary (template literals too). A pair in a table:
  `{ ja: '…', en: '…' }`, read as `x[LANG]`. `COMMA`: the separator between parts of one line (`，` or `, `).
- `{n|atom|atoms}` in a string of `t()`: the second word unless `n` is exactly 1.
- Under node, `globalThis.ORBITUS_LANG = 'en'` before the first import selects English.

**Guards** (`tests/test_i18n_guards.py`, scanner `tests/_i18n_scan.py`; no calculation, no node). Dictionaries: same keys, same
list lengths, same `{placeholders}`, no empty English text for a Japanese one. `.py` (AST, without docstrings) and `web/js/**/*.js` (strings, templates and regular
expressions, without comments): no Japanese character, 「」 or full-width form outside the Japanese half of `tr`, `Text`, `L`
or a dictionary; none in an English half; no 「、」「。」 in a Japanese half; the variables of the Japanese half also appear in
the English one. Japanese on purpose: a comment `i18n-ok: reason` on the literal's line.
`.venv/bin/python tests/_i18n_scan.py [part of a path]` lists the findings.

**Self-test.** `--self-test DIR --lang en` runs the same 32 steps; `report.json` has `language`. With `en` a step also fails when
Japanese is visible at its end or after any `sleep` / `waitFor` in it: text, SVG text, tooltips, placeholders, field values
and options of visible elements, a diagram in an iframe, and new log lines. The findings are in `steps[].japanese`
(`[{text, where}]`), and `steps[].run_ok` is what the step itself said. On purpose: elements inside `[data-ja-ok]`, strings
given to `T.allowJapanese(text)`, and the folder names in the paths of the settings.
Steps find texts by key: `T.str(key, vars)`, `T.textIs(el, key, vars)`, `T.byText(selector, key, vars, root)`,
`T.waitText(selector, key, vars, ms)`. A placeholder left out of `vars` matches anything. `T.LANG` and `T.japaneseIn(text)`
are there too; for a text made with `L` or in Python use a `data-*` attribute or the store.
