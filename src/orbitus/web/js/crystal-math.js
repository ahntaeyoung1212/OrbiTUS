// Small pure functions of the crystal tabs (no page needed; tests/crystal_math_check.mjs).

/** Key of the atom pair to show for ``bonds`` ([{key, …}]): ``current`` when this crystal has it (the
 *  choice survives a new calculation), else the first pair, '' without pairs. */
export function pairKey(bonds, current) {
  const list = bonds || [];
  if (list.some((b) => b.key === current)) return current;
  return list.length ? list[0].key : '';
}

/** Vertical lines of the band diagram, one for each point of the path ([{x, label}]).  The name of the
 *  last point stands left of its line: on the right it would be outside the diagram.  When the last
 *  section is short, the name before it goes to the left too, if there is room: "W X", not "WX". */
export function pathLines(ticks, name) {
  const list = ticks || [];
  const last = list.length - 1;
  const gap = (i) => (list[i].x - list[i - 1].x) / (list[last].x - list[0].x);
  const left = (i) => i > 0 && (i === last || (i === last - 1 && gap(last) < 0.14 && gap(i) >= 0.14));
  return list.map((t, i) => Object.assign({ x: t.x, label: name(t.label) }, left(i) ? { anchor: 'end' } : {}));
}

/** Notes of a band result for the page.  The first note of a basis set without empty bands is the
 *  sentence that the page already shows above the diagram. */
export function bandNotes(b) {
  const notes = (b && b.notes) || [];
  return b && b.no_empty_band ? notes.slice(1) : notes;
}
