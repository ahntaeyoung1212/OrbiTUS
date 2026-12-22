"""Stage SF, E4: molecule -> crystal (rings of N cells on the band of a hydrogen chain)."""
import numpy as np
import pytest

from orbitus.engine import crystal_bridge as cb


def _ring_perm(N, nat):
    return cb.rotation_perm([(i, i + 1) for i in range(N * nat)], nat, N)


@pytest.mark.parametrize("N", [6, 10])
def test_huckel_equidistant_ring_k_exact(N):
    """Hückel ring: E_j = α + 2β cos(2πj/N); the levels come in ± j pairs (and j = 0, N/2 single)."""
    beta = -1.0
    H, S = cb.huckel_ring(N, [beta])
    e, C = np.linalg.eigh(H)
    js, chk = cb.assign_k(e, C, S, _ring_perm(N, 1), N)
    assert chk["max_unitarity_err"] < 1e-10 and chk["max_modulus_err"] < 1e-10 and chk["max_offset"] < 1e-10
    exact = 2 * beta * np.cos(2 * np.pi * js / N)
    assert np.abs(exact - e).max() < 1e-12
    assert sorted(js.tolist()) == list(range(-(N // 2) + 1, N // 2 + 1))
    for j in range(1, N // 2):                        # ± j pairs, same energy
        a, b = e[js == j], e[js == -j]
        assert len(a) == len(b) == 1 and abs(a[0] - b[0]) < 1e-12
    # the assignment does not follow the energy order: the bonding level is j = 0, the top one j = N/2
    assert js[np.argmin(e)] == 0 and js[np.argmax(e)] == N // 2


def test_huckel_ring_mixed_degenerate_pair():
    """A real (cos/sin) degenerate pair rotated arbitrarily still gives j = ±1."""
    N = 6
    H, S = cb.huckel_ring(N, [-1.0])
    e, C = np.linalg.eigh(H)
    th = 0.37
    R = np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]])
    C[:, 1:3] = C[:, 1:3] @ R
    js, _ = cb.assign_k(e, C, S, _ring_perm(N, 1), N)
    assert sorted(js[1:3].tolist()) == [-1, 1]


def test_huckel_dimerised_ring():
    """Two atoms per cell (β1, β2): E = ±|β1 + β2 e^{ika}|; gap 2|β1 − β2| at the zone edge."""
    N, b1, b2 = 6, -1.2, -0.8
    H, S = cb.huckel_ring(N, [b1, b2])
    e, C = np.linalg.eigh(H)
    js, chk = cb.assign_k(e, C, S, _ring_perm(N, 2), N)
    assert chk["max_unitarity_err"] < 1e-10
    mag = np.abs(b1 + b2 * np.exp(2j * np.pi * js / N))
    assert np.abs(np.abs(e) - mag).max() < 1e-12
    edge = np.sort(e[js == N // 2])
    assert edge[1] - edge[0] == pytest.approx(2 * abs(b1 - b2), abs=1e-12)


def test_chain_info_and_ring_geometry():
    info = cb.chain_info(np.diag([2.0, 12.0, 12.0]), [[0, .5, .5], [.45, .5, .5]], ["H", "H"], [True, False, False])
    assert info["axis"] == 0 and info["a"] == pytest.approx(2.0)
    assert sorted(info["spacings"]) == pytest.approx([0.9, 1.1])
    xyz, R = cb.ring_geometry(info["spacings"], 6)
    d = np.linalg.norm(np.roll(xyz, -1, axis=0) - xyz, axis=1)
    assert d == pytest.approx(np.tile(info["spacings"], 6), abs=1e-9)
    assert cb.ring_geometry([1.0], 6)[1] == pytest.approx(1.0, abs=1e-9)   # regular hexagon: R = side
    # not a chain: two periodic directions, or atoms off the line
    assert cb.chain_info(np.diag([2.0, 2.0, 12.0]), [[0, 0, .5]], ["H"], [True, True, False]) is None
    assert cb.chain_info(np.diag([2.0, 12.0, 12.0]), [[0, .5, .5], [.5, .6, .5]], ["H", "H"], [True, False, False]) is None


SZV = {"crystal_xc": "lda", "crystal_basis": "gth-szv", "kmesh": 4, "ke_cutoff": "auto", "smearing": "auto"}


def test_bridge_http_hchain(server):
    st, s = server.post("/api/structure", {"example": "crystal-Hchain"})
    assert st == 200 and s["chain"]["spacings"] == pytest.approx([1.0])
    st, r = server.post("/api/jobs", {"kind": "crystal_bridge", "settings": SZV, "options": {}})
    assert st == 400 and r["error"]["code"] == "needs_scf"
    st, r = server.post("/api/jobs", {"kind": "crystal_bridge", "settings": dict(SZV, crystal_basis="gth-dzvp"), "options": {}})
    assert st == 400 and r["error"]["code"] == "not_s_basis"
    job = server.run_job("crystal_scf", SZV, timeout=600)
    assert job["status"] == "done", job
    st, r = server.post("/api/jobs", {"kind": "crystal_bridge", "settings": SZV, "options": {"sizes": [7]}})
    assert st == 400 and r["error"]["code"] == "bad_options"
    job = server.run_job("crystal_bridge", SZV, options={"sizes": [6]}, timeout=600)
    assert job["status"] == "done", job
    b = job["result"]
    g = b["rings"][0]
    assert g["N"] == 6 and g["converged"] and g["checks"]["max_unitarity_err"] < 1e-6
    assert sorted(lv["j"] for lv in g["levels"]) == [-2, -1, 0, 1, 2, 3]
    lowest = min(g["levels"], key=lambda lv: lv["energy_ev"])
    assert lowest["j"] == 0 and lowest["shifted_ev"] == pytest.approx(b["bottom_ev"], abs=1e-9)
    for j in (1, 2):
        a = [lv["energy_ev"] for lv in g["levels"] if abs(lv["j"]) == j]
        assert len(a) == 2 and abs(a[0] - a[1]) < 1e-3
    # a crystal that is not a chain is refused
    server.post("/api/structure", {"example": "crystal-Si"})
    st, r = server.post("/api/jobs", {"kind": "crystal_bridge", "settings": SZV, "options": {}})
    assert st == 400 and r["error"]["code"] == "not_chain"
