// node tests/crystal_viewer_check.mjs: crystal display of the viewer (stage SF).
import assert from 'node:assert/strict';
import { crystalDisplay } from '../src/orbitus/web/js/crystal-viewer.js';

const diamond = {
  kind: 'crystal',
  lattice: [[0, 1.7835, 1.7835], [1.7835, 0, 1.7835], [1.7835, 1.7835, 0]],
  frac: [[0, 0, 0], [0.25, 0.25, 0.25]], symbols: ['C', 'C'], periodic: [true, true, true],
  conventional: {
    lattice: [[3.567, 0, 0], [0, 3.567, 0], [0, 0, 3.567]], symbols: Array(8).fill('C'),
    frac: [[0, 0, 0.5], [0.25, 0.75, 0.25], [0, 0.5, 0], [0.25, 0.25, 0.75], [0.5, 0, 0], [0.75, 0.75, 0.75], [0.5, 0.5, 0.5], [0.75, 0.25, 0.25]],
  },
  neighbors: [{ atom: 0, el: 'C', shells: [{ el: 'C', d: 1.545, n: 4 }] }],
};
let d = crystalDisplay(diamond, {});
assert.equal(d.atoms.length, 2);
assert.equal(d.bonds.length, 1);
assert.equal(d.edges.length, 12);
d = crystalDisplay(diamond, { cell: 'conventional' });
assert.equal(d.atoms.length, 8);
d = crystalDisplay(diamond, { cell: 'conventional', images: true });
const conv18 = d.atoms.length;
assert.equal(conv18, 17, `conventional with images: ${conv18}`); // 3 sites on 2 faces: 3 images each, no corner atom
// every image is a copy of a real atom translated by a lattice vector
for (const a of d.atoms.filter((x) => x.image)) assert.ok(Math.abs(a.x) < 3.6 + 1e-6 && Math.abs(a.y) < 3.6 + 1e-6);
d = crystalDisplay(diamond, { repeat: 2 });
assert.equal(d.atoms.length, 16);
// all C-C bonds 1.545 Å
for (const b of d.bonds) {
  const p = d.atoms[b.i]; const q = d.atoms[b.j];
  assert.ok(Math.abs(Math.hypot(p.x - q.x, p.y - q.y, p.z - q.z) - 1.5446) < 0.01);
}
// a chain: periodic only along c, repeat 2 gives 2 cells along c only
const chain = {
  kind: 'crystal', lattice: [[12, 0, 0], [0, 12, 0], [0, 0, 1.0]], frac: [[0.5, 0.5, 0]], symbols: ['H'],
  periodic: [false, false, true], neighbors: [{ atom: 0, el: 'H', shells: [{ el: 'H', d: 1.0, n: 2 }] }],
};
d = crystalDisplay(chain, { repeat: 2, images: true });
assert.equal(d.atoms.length, 3);
assert.equal(d.bonds.length, 2, 'H chain at 1.0 Å: bonds from the nearest-neighbour distance');
console.log('crystal_viewer_check: ok');
