import assert from 'node:assert/strict';
import { test } from 'node:test';

// A search on a map page shows its first match when none is in view (map-page.js revealMatch).
let reduced = false;
globalThis.matchMedia = () => ({ get matches() { return reduced; }, addEventListener() {} });
delete globalThis.navigator;
globalThis.localStorage = { getItem: () => null, setItem() {} };
globalThis.getComputedStyle = (node) => ({ overflowX: node.scrolls ? 'auto' : 'visible', overflowY: node.scrolls ? 'auto' : 'visible' });
const bar = { getBoundingClientRect: () => ({ left: 0, right: 1000, top: 0, bottom: 66 }) };
const drawer = { offsetLeft: 741, looks: [], classList: { contains: (name) => drawer.looks.includes(name) } };
globalThis.document = { body: {}, querySelector: (selector) => ({ '.topbar': bar, '#drawer': drawer })[selector] || null };

const { bringInSight, cut, revealMatch } = await import('../../src/kitden/web/static/js/map-page.js');

// A found block at `top`, inside a scrolling column from y 0 to 600.
const column = { scrolls: true, parentElement: null, getBoundingClientRect: () => ({ left: 0, right: 1000, top: 0, bottom: 600 }) };
function block(top) {
  const node = { classList: { contains: () => false }, parentElement: column, scrolled: [], getBoundingClientRect: () => ({ left: 10, right: 200, top, bottom: top + 50 }), scrollIntoView(options) { node.scrolled.push(options); } };
  return node;
}
// A folded stack that holds matches is lit too.
const stack = (top) => ({ ...block(top), classList: { contains: (name) => name === 'stack' } });
const boxOf = (...blocks) => ({ isConnected: true, querySelectorAll: (selector) => (selector === '.block.found' ? blocks : []) });

test('cut keeps the part of a box inside another', () => {
  assert.deepEqual(cut({ left: 0, right: 10, top: 0, bottom: 10 }, { left: 5, right: 20, top: 5, bottom: 20 }), { left: 5, right: 10, top: 5, bottom: 10 });
  assert.equal(cut({ left: 0, right: 10, top: 0, bottom: 10 }, { left: 10, right: 20, top: 0, bottom: 10 }), null);
});

test('a match out of view scrolls into view, smoothly, once for one search', () => {
  reduced = false;
  const far = block(900);
  const box = boxOf(far, block(1200));
  revealMatch('library', box, 'docs');
  assert.deepEqual(far.scrolled, [{ behavior: 'smooth', block: 'center', inline: 'nearest' }]);
  // A redraw of the same search does not scroll again.
  revealMatch('library', box, 'docs');
  assert.equal(far.scrolled.length, 1);
  // A new search does.
  revealMatch('library', box, 'docs2');
  assert.equal(far.scrolled.length, 2);
  // So does the same text on the other page.
  revealMatch('gateway', box, 'docs2');
  assert.equal(far.scrolled.length, 3);
});

test('a match in view, or under the top bar only, is handled as seen or not', () => {
  reduced = false;
  revealMatch('library', boxOf(), '');
  const seen = block(200);
  revealMatch('library', boxOf(block(900), seen), 'one');
  assert.equal(seen.scrolled.length, 0, 'a lit block in view means no scroll');
  // A block hidden under the top bar is not in view.
  revealMatch('library', boxOf(), '');
  const hidden = block(-10);
  revealMatch('library', boxOf(hidden), 'two');
  assert.equal(hidden.scrolled.length, 1);
});

test('lit cards decide the scroll, and matched stacks only when no card is lit', () => {
  reduced = false;
  const scrolls = (place, ...blocks) => {
    const calls = [];
    for (const node of blocks) node.scrollIntoView = () => calls.push(node);
    revealMatch(place, boxOf(...blocks), 'stacked');
    return calls;
  };
  const card = block(900);
  assert.deepEqual(scrolls('a', stack(200), card), [card]);
  assert.deepEqual(scrolls('b', stack(900), block(200)), []);
  const far = stack(900);
  assert.deepEqual(scrolls('c', far), [far]);
  assert.deepEqual(scrolls('d', stack(200)), []);
});

test('reduced motion scrolls at once, and no search or no match scrolls nothing', () => {
  reduced = true;
  revealMatch('library', boxOf(), '');
  const far = block(900);
  revealMatch('library', boxOf(far), 'three');
  assert.deepEqual(far.scrolled, [{ behavior: 'auto', block: 'center', inline: 'nearest' }]);
  reduced = false;
  revealMatch('library', boxOf(), '');
  const none = block(900);
  revealMatch('library', boxOf(), 'four');
  revealMatch('library', { isConnected: false, querySelectorAll: () => [none] }, 'five');
  assert.equal(none.scrolled.length, 0);
});

test('a search that must not move the page is done all the same', () => {
  revealMatch('library', boxOf(), '');
  const far = block(900);
  revealMatch('library', boxOf(far), 'six', { scroll: false });
  revealMatch('library', boxOf(far), 'six');
  assert.equal(far.scrolled.length, 0);
});

test('a card half in sight scrolls, a whole one does not', () => {
  reduced = false;
  const scrolled = [];
  const box = { classList: { add() {} }, scrollBy: (options) => scrolled.push(options) };
  const card = (top, right = 200) => ({ ...block(top), closest: () => box, getBoundingClientRect: () => ({ left: 10, right, top, bottom: top + 50 }) });
  const whole = card(200);
  bringInSight(whole);
  assert.deepEqual(whole.scrolled, []);
  // Cut by the column's end, and by the top bar.
  for (const top of [580, 40]) {
    const half = card(top);
    bringInSight(half);
    assert.deepEqual(half.scrolled, [{ behavior: 'smooth', block: 'center', inline: 'nearest' }], String(top));
  }
  assert.deepEqual(scrolled, []);
  // Floating Details cover it: the map scrolls it beside them.
  drawer.looks = ['open', 'floating'];
  bringInSight(card(200, 900));
  assert.deepEqual(scrolled, [{ left: 175, behavior: 'smooth' }]);
  drawer.looks = [];
});
