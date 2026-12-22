"""Run by tests/test_symmetry_runaway.py in its own process, which is killed after a time limit:
without the guard in engine/symmetry.py these calls never return. Prints one JSON object."""
import json
import sys
import time

import numpy as np

from orbitus import i18n, server as srv
from orbitus.engine import modiagram, options, symmetry


def methane(x):
    """CH4 whose first H is moved along x (0.63 = regular tetrahedron)."""
    return np.array([[0, 0, 0], [x, .63, .63], [-.63, -.63, .63], [-.63, .63, -.63], [.63, -.63, -.63]], float)


def main(workspace):
    symbols = list("CHHHH")
    out = {"load": {}, "modiagram": {}}
    app = srv.App(workspace)
    # 0.65 at 0.025 Å also stops CrystOD's own detection (one eigenvalue tolerance), used by the MO diagram
    for x, tol in ((0.68, 0.1), (0.70, 0.1), (0.65, 0.025), (0.63, 0.1)):
        for symmetrize in (True, False):
            i18n.set_language("ja")
            t0 = time.time()
            text = "5\n\n" + "".join(f"{s} {p[0]} {p[1]} {p[2]}\n" for s, p in zip(symbols, methane(x)))
            s = app.load_structure({"text": text, "filename": "a.xyz", "symmetrize": symmetrize, "tolerance": tol})
            seconds = time.time() - t0
            pg = s["point_group"]
            ja = str(pg["note"])
            i18n.set_language("en")
            session = app.session
            # the working geometry must really have the group that is reported (within the tolerance)
            limit = 1e-6 if pg["symmetrized"] else 2 * pg["tolerance"]
            holds = all(symmetry.atom_permutation(session.coords, symbols, op, limit) is not None
                        for op in session.sym["ops"])
            out["load"][f"{x} {tol} {symmetrize}"] = {
                "seconds": seconds, "group": pg["schoenflies"], "kind": pg["kind"], "used": pg["tolerance"],
                "sym_used": session.sym["tolerance"], "asked": session.load_options["tolerance"],
                "shift": pg["max_shift"], "symmetrized": pg["symmetrized"], "holds": holds, "ja": ja, "en": str(pg["note"])}
            t0 = time.time()
            try:
                modiagram.check_symmetry(symbols, session.coords, tol)
                answer = "ok"
            except modiagram.DiagramError as e:
                answer = e.code
            out["modiagram"][f"{x} {tol} {symmetrize}"] = [answer, time.time() - t0]
    settings = {"theory": "hf", "xc": "b3lyp", "basis": "sto-3g", "charge": 0, "spin": 0, "method": "auto"}
    working, _, _ = symmetry.analyze(symbols, methane(0.68), options.DEFAULT_TOLERANCE, True)
    out["diagram"] = modiagram.run(symbols, working, settings, options.DEFAULT_TOLERANCE)["schoenflies"]
    print(json.dumps(out))


if __name__ == "__main__":
    main(sys.argv[1])
