// Run by tests/test_chart_js.py under node: node registry_check.mjs <path of web/js>
// Checks web/js/registry.js and store.sameSettings without a DOM; prints {"failures": [...], "checks": n}.
import { pathToFileURL } from 'node:url';
import path from 'node:path';

const dir = process.argv[2];
const R = await import(pathToFileURL(path.join(dir, 'registry.js')).href);
const { S } = await import(pathToFileURL(path.join(dir, 'strings.js')).href);
const store = await import(pathToFileURL(path.join(dir, 'store.js')).href);
const { state, sameSettings } = store;

const failures = [];
let checks = 0;
function ok(cond, msg) {
  checks++;
  if (!cond) failures.push(msg);
}
const quiet = console.error;
console.error = () => {}; // registration problems are expected below; they are collected in R.problems

// strings
R.registerStrings({ testOnlyString: 'テスト' });
ok(S.testOnlyString === 'テスト', 'registerStrings merges into S');
R.registerStrings({ appName: 'X' });
ok(S.appName === 'OrbiTUS' && R.problems.some((p) => p.includes('appName')), 'duplicate string key ignored and reported');

// results
R.registerResult('scf', null, { settingsSource: true });
R.registerResult('scans', []);
R.registerResult('thermo', null);
R.registerResult('scf', null);
ok(R.problems.some((p) => p.includes('"scf"')), 'duplicate result key reported');
ok(JSON.stringify(R.resultKeys()) === '["scf","scans","thermo"]', `result keys ${R.resultKeys()}`);
ok(Array.isArray(state.results.scans) && state.results.scf === null, 'registerResult fills state.results');
const f1 = R.freshResults();
const f2 = R.freshResults();
ok(JSON.stringify(f1) === '{"scf":null,"scans":[],"thermo":null}' && f1.scans !== f2.scans, 'freshResults copies the initial values');
const rr = R.restoredResults({ scf: { e: 1, settings: { basis: 'sto-3g' } }, scans: 'bad', extra: 5 });
ok(rr.scf.e === 1 && Array.isArray(rr.scans) && rr.scans.length === 0 && rr.thermo === null && !('extra' in rr), `restoredResults ${JSON.stringify(rr)}`);
ok(R.settingsFromResults({ scf: { settings: { basis: 'x' } } }).basis === 'x' && R.settingsFromResults({ scf: { settings: {} } }) === null, 'settingsFromResults');
state.results = rr;
ok(R.hasResult(state, 'scf') && !R.hasResult(state, 'scans') && !R.hasResult(state, 'thermo'), 'hasResult');

// tabs and structure kinds
R.registerTab({ id: 'b', label: 'B', order: 20 });
R.registerTab({ id: 'a', label: 'A', order: 10 });
R.registerTab({ id: 'cell', label: 'C', order: 15, structureKinds: ['crystal'] });
R.registerTab({ id: 'cond', label: 'D', order: 30, visible: (st) => !!st.results.thermo });
R.registerTab({ id: 'a', label: 'dup', order: 1 });
ok(R.allTabs().map((t) => t.id).join() === 'a,cell,b,cond', `tab order ${R.allTabs().map((t) => t.id)}`);
state.structure = null;
const vis = () => R.allTabs().filter((t) => R.tabVisible(t, state)).map((t) => t.id).join();
ok(vis() === 'a,b', `visible without a structure (= molecule): ${vis()}`);
state.structure = { kind: 'crystal' };
ok(vis() === 'cell', `visible for a crystal: ${vis()}`);
state.structure = { natoms: 3 };
state.results.thermo = { x: 1 };
ok(vis() === 'a,b,cond', `visible(state) honoured: ${vis()}`);

// actions
R.registerAction({ id: 'adv1', kind: 'thermo', section: 'advanced', order: 5, title: 't' });
R.registerAction({ id: 'scf', kind: 'scf', order: 10, title: 's' });
R.registerAction({ id: 'scan', kind: 'scan', order: 50, title: 'c', done: (st) => st.results.scans.length > 0 });
R.registerAction({ id: 'xtal', kind: 'band', order: 60, title: 'b', structureKinds: ['crystal'] });
ok(R.allActions().map((a) => a.id).join() === 'scf,scan,xtal,adv1', `action order ${R.allActions().map((a) => a.id)}`);
ok(R.actionFor('thermo').id === 'adv1' && R.actionFor('nope') === null, 'actionFor');
ok(R.kindMatches(R.actionFor('band'), state) === false && R.kindMatches(R.actionFor('scf'), state) === true, 'action structureKinds');
ok(R.circled(1) === '①' && R.circled(5) === '⑤' && R.circled(20) === '⑳' && R.circled(21) === '(21)', 'circled numbers');

// jobs
R.registerJob({ kind: 'scf', resultKey: 'scf' });
R.registerJob({ kind: 'thermo', resultKey: 'thermo', label: '熱力学量' });
R.registerJob({ kind: 'scf' });
ok(S.kindNames.thermo === '熱力学量' && S.kindNames.scf === 'エネルギー準位の計算', 'job label → kindNames (existing names kept)');
ok(R.actionDone(R.actionFor('scf'), state) && R.actionDone(R.actionFor('thermo'), state) && !R.actionDone(R.actionFor('scan'), state), 'actionDone via resultKey / done()');
ok(R.jobSpec('thermo').resultKey === 'thermo' && R.jobSpec('x') === null, 'jobSpec');

// setting controls
R.registerSettingControl({ key: 'solvent', section: 'advanced', order: 10, render() {}, summary: (st) => (st.settings.solvent !== 'none' ? `溶媒 ${st.settings.solvent}` : '') });
R.registerSettingControl({ key: 'pbc', order: 5, render() {}, summary: () => '周期', structureKinds: ['crystal'] });
ok(R.allSettingControls().map((c) => c.key).join() === 'pbc,solvent' && R.allSettingControls()[0].section === 'main', 'setting controls sorted, default section main');
ok(JSON.stringify(R.settingSummaries({ solvent: 'water' }, state)) === '["溶媒 water"]', `settingSummaries ${JSON.stringify(R.settingSummaries({ solvent: 'water' }, state))}`);
ok(R.settingSummaries({ solvent: 'none' }, state).length === 0 && R.settingSummaries(null, state).length === 0, 'empty summaries');

// self-test steps
R.registerSelfTest({ name: 'z', order: 20, run() {} });
R.registerSelfTest({ name: 'y', order: 10, run() {} });
ok(R.allSelfTests().map((s) => s.name).join() === 'y,z', 'self-test order');

// sameSettings: meta.setting_keys, and the six keys without it
const base = { theory: 'hf', xc: 'b3lyp', basis: 'sto-3g', charge: 0, spin: 0, method: 'auto', solvent: 'none' };
state.meta = {};
ok(sameSettings(base, Object.assign({}, base, { solvent: 'water' })), 'without setting_keys: an unknown key is ignored');
ok(sameSettings(base, Object.assign({}, base, { xc: 'pbe' })), 'HF: the functional does not matter');
ok(!sameSettings(Object.assign({}, base, { theory: 'dft' }), Object.assign({}, base, { theory: 'dft', xc: 'pbe' })), 'DFT: the functional matters');
ok(sameSettings(base, Object.assign({}, base, { charge: '0' })) && !sameSettings(base, Object.assign({}, base, { spin: 2 })), 'numbers compared as numbers');
ok(!sameSettings(base, Object.assign({}, base, { theory: 'mp2' })) && !sameSettings(null, base), 'theory / null');
state.meta = { setting_keys: ['theory', 'xc', 'basis', 'charge', 'spin', 'method', 'solvent', 'grid'] };
ok(!sameSettings(base, Object.assign({}, base, { solvent: 'water' })), 'with setting_keys: a registered key counts');
ok(sameSettings(Object.assign({}, base, { grid: { level: 3 } }), Object.assign({}, base, { grid: { level: 3 } })), 'object values compared by content');
ok(!sameSettings(Object.assign({}, base, { grid: { level: 3 } }), Object.assign({}, base, { grid: { level: 4 } })), 'object values differ');

console.error = quiet;
console.log(JSON.stringify({ failures, checks, problems: R.problems }));
