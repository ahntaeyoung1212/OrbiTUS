// Guarded, ordered loading of the feature modules (used by features/index.js).
// Pure: the import function and the failure callback are passed in, so tests/featureloader_check.mjs
// runs it under node with fake modules.

/**
 * Load features one after the other, in list order (= registration order, as with the former
 * static imports). entries: [{module: './x.js', selftest?: './x-selftest.js'}]. A failing
 * module is caught and reported through onFail(path, error); its self-test module is then not
 * loaded. A failing self-test module is reported the same way (the feature itself stays).
 * Resolves to the list of failures [{module, error}] once every entry has loaded or failed.
 */
export async function loadFeatures(entries, importFn, onFail) {
  const failures = [];
  const fail = (module, error) => {
    failures.push({ module, error });
    if (onFail) {
      try { onFail(module, error); } catch (e) { /* reporting must not stop loading */ }
    }
  };
  for (const entry of entries || []) {
    const e = typeof entry === 'string' ? { module: entry } : entry;
    try {
      await importFn(e.module);
    } catch (err) {
      fail(e.module, err);
      continue;
    }
    if (e.selftest) {
      try {
        await importFn(e.selftest);
      } catch (err) {
        fail(e.selftest, err);
      }
    }
  }
  return failures;
}

/** One-line description of a load failure (module path and the error message). */
export function failureText(module, error) {
  const msg = error && error.message ? error.message : String(error);
  return `${module}: ${msg}`;
}
