// Run by tests/test_chart_js.py under node: node featureloader_check.mjs <path of web/js>
// Checks web/js/featureloader.js with real module files written to a temporary folder, one of
// them throwing at import and one missing; prints {"failures": [...], "checks": n}.
import { pathToFileURL } from 'node:url';
import path from 'node:path';
import fs from 'node:fs';
import os from 'node:os';

const L = await import(pathToFileURL(path.join(process.argv[2], 'featureloader.js')).href);
const failures = [];
let checks = 0;
function ok(cond, msg) {
  checks++;
  if (!cond) failures.push(msg);
}

const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'orbitus-loader-'));
globalThis.__order = [];
const mod = (name, body) => fs.writeFileSync(path.join(dir, name), body || `globalThis.__order.push('${name}');\n`);
mod('a.js');
mod('a-selftest.js');
mod('b.js', "globalThis.__order.push('b.js');\nthrow new Error('broken feature');\n");
mod('b-selftest.js');
mod('c.js');
mod('c-selftest.js', 'this is not javascript (');
mod('d.js');
mod('e.js', "import './dep-missing.js';\nglobalThis.__order.push('e.js');\n");
mod('f.js');
mod('f-selftest.js');

const imp = (m) => import(pathToFileURL(path.join(dir, m)).href);
const reported = [];
const fails = await L.loadFeatures([
  { module: 'a.js', selftest: 'a-selftest.js' },
  { module: 'b.js', selftest: 'b-selftest.js' },
  { module: 'c.js', selftest: 'c-selftest.js' },
  'd.js',
  { module: 'missing.js', selftest: 'missing-selftest.js' },
  { module: 'e.js' },
  { module: 'f.js', selftest: 'f-selftest.js' },
], imp, (m, e) => reported.push(m));

const order = globalThis.__order.join(',');
ok(order === 'a.js,a-selftest.js,b.js,c.js,d.js,f.js,f-selftest.js', `load order kept, failures skipped: ${order}`);
ok(fails.map((f) => f.module).join(',') === 'b.js,c-selftest.js,missing.js,e.js', `failures listed in order: ${fails.map((f) => f.module)}`);
ok(reported.join(',') === 'b.js,c-selftest.js,missing.js,e.js', 'onFail called once per failure');
ok(fails[0].error && fails[0].error.message === 'broken feature', 'throwing module: its error');
ok(fails[1].error instanceof SyntaxError, 'syntax error in a self-test module caught');
ok(!globalThis.__order.includes('b-selftest.js'), 'self-test of a failed feature not loaded');
ok(!globalThis.__order.includes('e.js'), 'feature with a missing dependency not run');
ok(L.failureText('features/b.js', new Error('x')) === 'features/b.js: x', 'failureText');
ok(L.failureText('m', 'plain') === 'm: plain', 'failureText of a non-Error');

// a throwing onFail does not stop loading
globalThis.__order = [];
mod('g.js');
const f2 = await L.loadFeatures(['missing2.js', 'g.js'], imp, () => { throw new Error('reporter broke'); });
ok(f2.length === 1 && globalThis.__order.join(',') === 'g.js', 'loading continues when onFail throws');
ok((await L.loadFeatures([], imp)).length === 0 && (await L.loadFeatures(null, imp)).length === 0, 'empty list');

// the page's own list: every feature file exists, self-tests are not imported by features
const fdir = path.join(process.argv[2], 'features');
const index = fs.readFileSync(path.join(fdir, 'index.js'), 'utf8');
const listed = [...index.matchAll(/(module|selftest): '\.\/([\w-]+\.js)'/g)].map((m) => m[2]);
ok(listed.length >= 2 && listed[0] === 'core.js', 'index.js lists core.js first');
ok(listed.every((f) => fs.existsSync(path.join(fdir, f))), `listed files exist: ${listed.filter((f) => !fs.existsSync(path.join(fdir, f)))}`);
const statics = fs.readdirSync(fdir).filter((f) => f.endsWith('.js') && f !== 'index.js' &&
  /^\s*import\s+['"]\.\/[\w-]+-selftest\.js['"]/m.test(fs.readFileSync(path.join(fdir, f), 'utf8')));
ok(statics.length === 0, `features importing their self-test statically: ${statics}`);
const selftests = fs.readdirSync(fdir).filter((f) => f.endsWith('-selftest.js'));
ok(selftests.every((f) => listed.includes(f)), `self-test modules not listed in index.js: ${selftests.filter((f) => !listed.includes(f))}`);

fs.rmSync(dir, { recursive: true, force: true });
console.log(JSON.stringify({ failures, checks }));
