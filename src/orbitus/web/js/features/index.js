// The page's features: one line each.  A feature module registers its tabs, actions,
// job kinds, result keys, strings, styles and self-test steps (see ../registry.js and
// docs/API.md section 10.2).  Order of the lines = order of registration (ties in `order`).
//
// The modules are loaded one after the other with import() (../featureloader.js), so a missing
// or broken file costs only its own feature: the failure goes to the log tab and console.error
// and becomes a failed step of the window self-test.  A feature's self-test module is listed
// here as `selftest` (loaded right after the feature, only if the feature loaded); a feature
// must not import its *-selftest.js itself.  main.js waits for this module (top-level await).
import { loadFeatures, failureText } from '../featureloader.js';
import { registerSelfTest } from '../registry.js';
import { addLog } from '../ui.js';
import { L } from '../strings.js';

const FEATURES = [
  { module: './core.js', selftest: './core-selftest.js' },
  { module: './vibspec.js', selftest: './vibspec-selftest.js' },
  { module: './environment.js' },
  { module: './dispersion.js', selftest: './dispersion-selftest.js' },
  { module: './excited.js', selftest: './excited-selftest.js' },
  { module: './reaction.js', selftest: './reaction-selftest.js' },
  { module: './casscf.js', selftest: './casscf-selftest.js' },
  { module: './orbdiagram.js', selftest: './orbdiagram-selftest.js' },
  { module: './ligandfield.js', selftest: './ligandfield-selftest.js' },
  { module: './crystal.js', selftest: './crystal-selftest.js' },
];

// Test hook: ?orbitus_fail_feature=./x.js loads a file that does not exist in its place.
let forceFail = null;
try { forceFail = new URLSearchParams(window.location.search).get('orbitus_fail_feature'); } catch (e) { /* no location */ }

export const featureFailures = await loadFeatures(
  FEATURES,
  (m) => import(m === forceFail ? m.replace(/\.js$/, '-missing-test-hook.js') : m),
  (m, err) => {
    const text = failureText(`features/${m.replace(/^\.\//, '')}`, err);
    console.error(`feature not loaded: ${text}`);
    addLog('error', L(`機能を読み込めませんでした（${text}）．この機能なしで起動しています．`,
      `A feature could not be loaded (${text}). OrbiTUS is running without it.`));
    registerSelfTest({
      name: `load_feature ${m}`,
      order: 5,
      run: () => { throw new Error(`feature module not loaded: ${text}`); },
    });
  },
);
