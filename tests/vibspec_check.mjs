// Checks of web/js/vibspec-math.js (pure helpers of the IR / Raman views).  Usage: node vibspec_check.mjs <path>
import { pathToFileURL } from 'node:url';

const mod = await import(pathToFileURL(process.argv[2]).href);
const { lorentzian, levelSticks, specGrid, quadText, forbiddenCheck, ABS_ZERO, parseThermoInputs, pgHtml } = mod;
let checks = 0;
const failures = [];
function ok(cond, what) { checks++; if (!cond) failures.push(what); }
const near = (a, b, tol) => Math.abs(a - b) <= tol;

// Lorentzian: peak height = stick height, half height at ± FWHM/2, sums add
let y = lorentzian([1000], [5], 20, [1000, 1010, 990, 1000 + 1e6]);
ok(near(y[0], 5, 1e-12), `peak ${y[0]}`);
ok(near(y[1], 2.5, 1e-12) && near(y[2], 2.5, 1e-12), `half width ${y[1]} ${y[2]}`);
ok(y[3] < 1e-8, 'tail');
y = lorentzian([1000, 1000], [1, 2], 10, [1000]);
ok(near(y[0], 3, 1e-12), 'superposition');
ok(lorentzian([], [], 10, [1, 2]).every((v) => v === 0), 'empty');
// same formula as engine/vibspec.lorentzian_curve: h g^2 / ((x-c)^2 + g^2)
y = lorentzian([1500], [2], 30, [1520]);
ok(near(y[0], 2 * 225 / (400 + 225), 1e-12), 'formula');

// grid: 0 .. ≥ 4000, ends at a multiple of 100, covers the highest peak + 5 FWHM
let g = specGrid([1000, 3000], 20);
ok(g[0] === 0 && g[g.length - 1] === 4000, `grid ends ${g[g.length - 1]}`);
g = specGrid([4390], 60);
ok(g[g.length - 1] === 4700, `grid high ${g[g.length - 1]}`);
ok(g.length <= 4001, 'grid size');

// level sticks: degenerate modes are summed, unknown values give null
const vib = { levels: [
  { label: 'ν1', irrep: 'a1', freq_cm: 1000, degeneracy: 1, modes: [0], imaginary: false },
  { label: 'ν2, ν3', irrep: 'e', freq_cm: 1500, degeneracy: 2, modes: [1, 2], imaginary: false },
  { label: 'ν4', irrep: 'a2', freq_cm: -300, degeneracy: 1, modes: [3], imaginary: true },
] };
const vals = [1.5, 2, 3, null];
const st = levelSticks(vib, (i) => vals[i]);
ok(st.length === 3 && st[1].value === 5 && st[1].mode === 1 && st[1].deg === 2, 'degenerate sum');
ok(st[2].value === null && st[2].imaginary, 'null and imaginary');

// quadratic names
ok(quadText('x2-y2') === 'x²−y²', quadText('x2-y2'));
ok(quadText('2z2-x2-y2') === '2z²−x²−y²', quadText('2z2-x2-y2'));
ok(quadText('xy') === 'xy', 'xy');

// forbidden levels against the numbers (finding 1 of SV_SA)
const lv = (ir, ra) => ({ ir_active: ir, raman_active: ra });
const levels = [lv(true, false), lv(false, true), lv(false, false), lv(null, null)];
// exactly symmetric: forbidden values at numerical noise
let c = forbiddenCheck(levels.slice(0, 3), 'ir_active', (k) => [50, 3e-9, 1e-10][k], ABS_ZERO.ir);
ok(c.exact && c.nForbidden === 2 && c.nonzero.length === 0, `exact ${JSON.stringify(c)}`);
// slightly distorted (benzene with 0.002 Å noise: 0.15 km/mol on a forbidden level)
c = forbiddenCheck(levels.slice(0, 3), 'ir_active', (k) => [50, 0.15, 1e-10][k], ABS_ZERO.ir);
ok(!c.exact && c.nonzero.length === 1 && c.nonzero[0] === 1 && near(c.maxForbidden, 0.15, 1e-12), 'distorted');
// relative threshold: 1e-3 is zero next to a largest value of 1000 (1e-5 × 1000 = 0.01), not next to 1
c = forbiddenCheck(levels.slice(0, 3), 'ir_active', (k) => [1000, 1e-3, 0][k], ABS_ZERO.ir);
ok(c.exact, 'relative tolerance large');
c = forbiddenCheck(levels.slice(0, 3), 'ir_active', (k) => [1, 1e-3, 0][k], ABS_ZERO.ir);
ok(!c.exact, 'relative tolerance small');
// a level without irrep makes it not exact; raman flag used for the Raman values
c = forbiddenCheck(levels, 'raman_active', (k) => [1e-9, 20, 1e-9, 5][k], ABS_ZERO.raman);
ok(!c.exact && c.unassigned.length === 1 && c.nonzero.length === 0 && c.nForbidden === 2, `unassigned ${JSON.stringify(c)}`);
// null values (not computed) are not counted as nonzero
c = forbiddenCheck(levels.slice(0, 3), 'ir_active', () => null, ABS_ZERO.ir);
ok(c.exact && c.nForbidden === 2, 'null values');

// thermo inputs (finding 3)
let q = parseThermoInputs('500', '1');
ok(q.T === 500 && q.P === 1 && !q.errT && !q.errP, 'valid');
for (const bad of ['0', '6000', '', 'abc', '-5']) {
  q = parseThermoInputs(bad, '1');
  ok(q.errT && q.T === null && !q.errP, `bad T ${bad}`);
}
q = parseThermoInputs('298.15', '0');
ok(q.errP && q.P === null && q.T === 298.15, 'bad P 0');
ok(parseThermoInputs('1', '1e-6').P === 1e-6 && parseThermoInputs('5000', '10000').T === 5000, 'range ends');
ok(parseThermoInputs('298，15', '1').T === 298.15, 'full-width comma');

// point-group names
ok(pgHtml('C2v') === 'C<sub>2v</sub>', pgHtml('C2v'));
ok(pgHtml('Dinfh') === 'D<sub>∞h</sub>', pgHtml('Dinfh'));
ok(pgHtml('Oh') === 'O<sub>h</sub>' && pgHtml('C1') === 'C<sub>1</sub>', 'Oh C1');

console.log(JSON.stringify({ checks, failures }));
