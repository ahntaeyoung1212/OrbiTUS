"""Repeat one numerically delicate calculation and record every run (for the Windows runner).

    python packaging/windows/diag_irc.py --out DIR [--repeat N]

HCN <-> HNC in water (IEF-PCM), HF/STO-3G: transition-state search, then the IRC, as in
tests/test_reaction_env.py (case pcm_hf). On the Windows runner that test passed in one run and
failed in the next: one point of the path had an energy above the transition state. This script
writes the energies and structures of all points of every repeat to DIR/irc-repeats.json and
prints one line per repeat. It never fails; it only records.
"""
import argparse
import json
import os
import sys
import time

import numpy as np


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--repeat", type=int, default=6)
    a = p.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)

    from pyscf import lib
    import orbitus.features.environment  # noqa: F401  (registers the solvent setting)
    import orbitus.features.dispersion   # noqa: F401
    from orbitus.engine import options, reaction

    s = dict(options.DEFAULT_SETTINGS)
    s.update(solvent="water")
    st = options.normalize_settings(s)
    S, X0 = ["C", "N", "H"], np.array([[0, 0, 0], [0, 0, 1.18], [1.05, 0, 0.45]], float)

    runs = []
    for i in range(a.repeat):
        t0 = time.time()
        logs = []

        def emit(kind, **kw):
            if kind == "log":
                logs.append(str(kw.get("text", "")))

        rec = {"repeat": i, "threads": int(lib.num_threads())}
        try:
            out = reaction.ts_search(S, X0, st)
            ts = out["ts"]
            X = np.array(out["final"]["coords"])
            mode = min(out["vibration"]["modes"], key=lambda m: m["freq_cm"])["displacements"]
            irc = reaction.irc(S, X, st, mode=mode, emit=emit)
            E = np.array([pt["e_ha"] for pt in irc["points"]])
            k = int(irc["ts_index"])
            j = int(np.argmax(E))
            rec.update(
                ts_e_ha=float(ts["e_tot_ha"]), ts_imag_cm=float(ts["imag_cm"]), ts_coords=X.tolist(),
                complete=bool(irc["complete"]), n_points=len(E), ts_index=k, i_max=j,
                e_max_minus_e_ts=float(E[j] - E[k]), e_ts_minus_ts=float(E[k] - ts["e_tot_ha"]),
                n_above_ts=int(np.sum(E > E[k] + 1e-9)),
                energies=E.tolist(),
                points=[{kk: vv for kk, vv in pt.items() if isinstance(vv, (int, float, str, bool, list))}
                        for pt in irc["points"]],
                ends=[{kk: vv for kk, vv in e.items() if isinstance(vv, (int, float, str, bool))} for e in irc["ends"]],
                note=str(irc.get("note", "")), geometric_error=str(irc.get("geometric_error", "")),
                n_gradients=int(irc.get("n_gradients", -1)), logs=logs,
            )
            print(f"repeat {i}: {len(E)} points, TS at {k}, max at {j}, E_max - E_TS = {E[j] - E[k]:+.3e} Ha, "
                  f"points above the TS: {rec['n_above_ts']}, complete {irc['complete']}, {time.time() - t0:.0f} s", flush=True)
        except Exception as exc:  # record and go on
            rec.update(error=f"{type(exc).__name__}: {exc}", logs=logs)
            print(f"repeat {i}: error {type(exc).__name__}: {exc}", flush=True)
        rec["seconds"] = round(time.time() - t0, 1)
        runs.append(rec)
        with open(os.path.join(a.out, "irc-repeats.json"), "w", encoding="utf-8") as f:
            json.dump({"platform": sys.platform, "runs": runs}, f, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
