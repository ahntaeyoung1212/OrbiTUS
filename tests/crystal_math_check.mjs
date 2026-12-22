// node tests/crystal_math_check.mjs: pure functions of the crystal tabs (web/js/crystal-math.js).
import assert from 'node:assert/strict';
import { bandNotes, pairKey, pathLines } from '../src/orbitus/web/js/crystal-math.js';

const diamond = [{ key: 'C-C@1.545' }, { key: 'C-C@2.522' }];
const chain = [{ key: 'H-H@1.000' }, { key: 'H-H@2.000' }];
assert.equal(pairKey(diamond, ''), 'C-C@1.545');
assert.equal(pairKey(diamond, 'C-C@2.522'), 'C-C@2.522', 'the chosen pair survives a new calculation');
// the DOS of a second crystal: the pair of the first one does not exist there
assert.equal(pairKey(chain, 'C-C@2.522'), 'H-H@1.000');
assert.equal(pairKey(diamond, 'H-H@1.000'), 'C-C@1.545');
assert.equal(pairKey([], 'C-C@1.545'), '');
assert.equal(pairKey(undefined, 'C-C@1.545'), '');

assert.deepEqual(bandNotes({ notes: ['a', 'b'] }), ['a', 'b']);
assert.deepEqual(bandNotes({ notes: ['no empty band', 'b'], no_empty_band: true }), ['b']);
assert.deepEqual(bandNotes({}), []);
// diamond: the last point of the path has a name too, left of its line (the right side is outside the diagram)
const lines = pathLines([{ x: 0, label: 'GAMMA' }, { x: 2, label: 'W' }, { x: 3, label: 'X' }], (s) => (s === 'GAMMA' ? 'Γ' : s));
assert.deepEqual(lines, [{ x: 0, label: 'Γ' }, { x: 2, label: 'W' }, { x: 3, label: 'X', anchor: 'end' }]);
// a short last section (fcc: L 186, W 227, X 255 px): W goes left of its line as well
const fcc = [0, 57, 77, 137, 186, 227, 255].map((x, i) => ({ x, label: 'ABCDEFG'[i] }));
assert.deepEqual(pathLines(fcc, (s) => s).map((q) => q.anchor || ''), ['', '', '', '', '', 'end', 'end']);
assert.deepEqual(pathLines([{ x: 0, label: 'X' }], (s) => s), [{ x: 0, label: 'X' }]);
assert.deepEqual(pathLines(undefined, (s) => s), []);
console.log('crystal_math_check: ok');
