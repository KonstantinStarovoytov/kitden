import assert from 'node:assert/strict';
import { test } from 'node:test';

// Picking several keys (pick.js), with a stand-in page: the window hears the pointer, the
// document hears the click that ends a drag, and each node has a fixed box.
globalThis.matchMedia = () => ({ matches: false });
const heard = {};
const listen = (type, fn) => { (heard[type] ||= []).push(fn); };
const unlisten = (type, fn) => { heard[type] = (heard[type] || []).filter((f) => f !== fn); };
globalThis.addEventListener = listen;
globalThis.removeEventListener = unlisten;
const classes = () => {
  const names = new Set();
  return { add: (n) => names.add(n), remove: (n) => names.delete(n), contains: (n) => names.has(n), toggle: (n, on) => (on ? names.add(n) : names.delete(n)) };
};
function fakeNode(tag) {
  const node = {
    tag, className: '', style: {}, children: [], classList: classes(), parent: null,
    append(...kids) { for (const kid of kids) { kid.parent = node; node.children.push(kid); } },
    remove() { if (node.parent) node.parent.children = node.parent.children.filter((k) => k !== node); node.parent = null; },
  };
  return node;
}
globalThis.document = { createElement: fakeNode, addEventListener: listen, removeEventListener: unlisten };

const { dragPick, pickKeys } = await import('../../src/kitden/web/static/js/pick.js');

test('pickKeys adds, removes and picks a run from the anchor', () => {
  const keys = ['a', 'b', 'c', 'd', 'e'];
  let now = pickKeys(new Set(), keys, 'b', { add: true });
  assert.deepEqual([[...now.picked], now.anchor], [['b'], 'b']);
  now = pickKeys(now.picked, keys, 'd', { add: true, anchor: now.anchor });
  assert.deepEqual([...now.picked], ['b', 'd']);
  // Cmd on a picked one lets it go.
  assert.deepEqual([...pickKeys(now.picked, keys, 'b', { add: true, anchor: 'd' }).picked], ['d']);
  // Shift: from the last one picked to this one, added to what is picked.
  now = pickKeys(new Set(['a']), keys, 'd', { range: true, anchor: 'b' });
  assert.deepEqual([...now.picked].sort(), ['a', 'b', 'c', 'd']);
  assert.equal(now.anchor, 'b');
  // Shift with nothing picked yet starts at the first key.
  assert.deepEqual([...pickKeys(new Set(), keys, 'c', { range: true }).picked], ['a', 'b', 'c']);
  // A plain press lets every key go.
  assert.deepEqual([...pickKeys(new Set(['a', 'b']), keys, 'c').picked], []);
});

// An area at (0, 0) with three rows at y 0, 40 and 80, 30 high and 300 wide.
function fakeArea() {
  const area = fakeNode('div');
  area.scrollTop = 0;
  area.getBoundingClientRect = () => ({ left: 0, top: 0, right: 300, bottom: 110 });
  area.addEventListener = listen;
  const nodes = new Map(['a', 'b', 'c'].map((key, i) => [key, { getBoundingClientRect: () => ({ left: 0, right: 300, top: i * 40, bottom: i * 40 + 30 }) }]));
  return { area, nodes };
}
const fire = (type, event) => { for (const fn of [...(heard[type] || [])]) fn(event); };
const press = (extra = {}) => ({ button: 0, clientX: 10, clientY: 5, target: { closest: () => null }, ...extra });
const reset = () => { for (const key of Object.keys(heard)) delete heard[key]; };

test('dragPick picks what the band crosses, only past 5 px, and eats the click that ends it', () => {
  reset();
  const { area, nodes } = fakeArea();
  const calls = [];
  dragPick(area, { nodes: () => nodes, skip: 'button', current: () => new Set(['c']), onHits: (hits, base) => calls.push([hits, base]) });
  fire('pointerdown', press());
  fire('pointermove', { clientX: 12, clientY: 8 });
  assert.deepEqual(calls, [], 'under 5 px nothing is picked');
  fire('pointermove', { clientX: 200, clientY: 50 });
  const [hits, base] = calls.at(-1);
  assert.deepEqual([[...hits].sort(), [...base]], [['a', 'b'], []]);
  assert.ok(area.children.some((kid) => kid.className === 'sw-marquee'));
  assert.ok(area.classList.contains('picking'));
  fire('pointerup', {});
  assert.equal(area.children.some((kid) => kid.className === 'sw-marquee'), false);
  assert.equal(area.classList.contains('picking'), false);
  let eaten = false;
  fire('click', { preventDefault: () => { eaten = true; }, stopPropagation() {} });
  assert.ok(eaten, 'the click that ends the drag is eaten');
  assert.deepEqual(heard.pointermove, []);
});

test('with Cmd held the band adds to the pick', () => {
  reset();
  const { area, nodes } = fakeArea();
  const calls = [];
  dragPick(area, { nodes: () => nodes, skip: 'button', current: () => new Set(['c']), onHits: (hits, base) => calls.push([hits, base]) });
  fire('pointerdown', press({ metaKey: true }));
  fire('pointermove', { clientX: 200, clientY: 50 });
  assert.deepEqual([...calls.at(-1)[1]], ['c']);
  fire('pointerup', {});
});

test('a press inside skip draws no band', () => {
  reset();
  const { area, nodes } = fakeArea();
  const calls = [];
  dragPick(area, { nodes: () => nodes, skip: 'button', current: () => new Set(), onHits: (hits, base) => calls.push([hits, base]) });
  fire('pointerdown', press({ target: { closest: () => ({}) } }));
  fire('pointermove', { clientX: 200, clientY: 50 });
  assert.deepEqual(calls, []);
  assert.equal(area.children.length, 0);
});
