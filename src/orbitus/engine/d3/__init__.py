"""D3(BJ) dispersion correction written for OrbiTUS (pure NumPy) and its PySCF backend.

- ``d3bj``: energy, analytic gradient, finite-difference Hessian, reference data, damping parameters.
- ``pyscf_backend``: the ``pyscf.dispersion.dftd3`` module object PySCF 2.15 looks for
  (``install()`` registers it), so that SCF energies, gradients and Hessians carry the correction
  through PySCF's own code paths.
"""

from .d3bj import PARAMS, D3Error, dispersion, hessian, param_key, params_for  # noqa: F401
