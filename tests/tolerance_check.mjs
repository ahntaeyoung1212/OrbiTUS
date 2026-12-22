// Run by tests/test_tolerance.py under node: node tolerance_check.mjs <web/js folder>
// A result analysed with a tighter tolerance (transition state, "use this structure") must not change the user's tolerance.
import path from 'node:path';
import { pathToFileURL } from 'node:url';

globalThis.document = { querySelector: () => null, getElementById: () => null, addEventListener() {}, documentElement: {} };
globalThis.window = globalThis;
const load = (f) => import(pathToFileURL(path.join(process.argv[2], f)).href);
const { state } = await load('store.js');
const A = await load('actions.js');
const structure = (tolerance) => ({ revision: 1, name: 'x', atoms: [], point_group: { schoenflies: 'Cs', tolerance } });
state.meta = null;
state.tolerance = 0.05;                                                   // set by the user
const seen = [];
for (const tol of [0.05, 0.01, 0.05]) {                                   // loaded, result of the search, loaded again
  try { A.applyNewStructure(structure(tol), { keepResults: true }); } catch (e) { seen.push(String(e.stack)); }
  seen.push([state.tolerance, A.shownTolerance ? A.shownTolerance(state) : null]);
}
// the symmetry options after a plain reload: from the last load, but not from that of a crystal
const reload = (saved) => {
  const st = { symmetrize: true, tolerance: 0.1 };
  A.restoreLoadOptions(st, saved);
  return [st.symmetrize, st.tolerance];
};
const off = { symmetrize: false, tolerance: 0.05 };
console.log(JSON.stringify([
  reload({ structure: structure(0.05), load_options: off }),
  reload({ structure: structure(0.05), load_options: { symmetrize: true, tolerance: 0.05 } }),
  reload({ structure: { kind: 'crystal' }, load_options: { symmetrize: false, tolerance: 0.1 } }),
  reload({ structure: structure(0.05) }),
]));
console.log(JSON.stringify(seen));
process.exit(0);
