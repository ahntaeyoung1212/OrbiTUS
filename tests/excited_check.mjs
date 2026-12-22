// Run by tests/test_excited.py under node: node excited_check.mjs <path of web/js>
// Checks web/js/excited-math.js; prints {"failures": [...], "checks": n, E, f, sigma, x, eps}.
import { pathToFileURL } from 'node:url';
import path from 'node:path';

const M = await import(pathToFileURL(path.join(process.argv[2], 'excited-math.js')).href);
const failures = [];
let checks = 0;
const ok = (c, m) => { checks++; if (!c) failures.push(m); };
const E = [4.0, 6.5, 6.5001];
const f = [0.02, 0.7, 0.0];
const sigma = 0.3;
const xs = [];
for (let i = 0; i <= 20000; i++) xs.push(1 + 9 * i / 20000);
const eps = M.epsilonCurve(E, f, sigma, xs);
const integral = M.trapz(xs.map((x) => x * M.EV_TO_CM1), eps) * M.F_INTEGRAL;
ok(Math.abs(integral - 0.72) < 1e-6, `integral ${integral}`);
const one = M.epsilonCurve([6.5], [0.7], sigma, xs);
ok(Math.abs(Math.max(...one) - M.peakEpsilon(0.7, sigma)) < 1e-3 * Math.max(...one), 'peak height');
ok(Math.abs(M.evNm(M.evNm(250)) - 250) < 1e-9, 'eV <-> nm');
ok(Math.abs(M.evNm(1.239841984) - 1000) < 1e-6, '1.24 eV = 1000 nm');
const g = M.energyGrid([4, 6], 0.3, 11);
ok(g.length === 11 && Math.abs(g[0] - 2.8) < 1e-12 && Math.abs(g[10] - 7.2) < 1e-12, 'grid');
const sub = [];
for (let i = 0; i < 50; i++) sub.push(xs[i * 400]);
console.log(JSON.stringify({ failures, checks, E, f, sigma, x: sub, eps: M.epsilonCurve(E, f, sigma, sub) }));
