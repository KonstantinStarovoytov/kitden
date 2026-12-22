import assert from 'node:assert/strict';
import { test } from 'node:test';

// The Kits place: its address, and the stack that counts a Kit's items.
const motion = { matches: false, addEventListener() {} };
globalThis.matchMedia = () => motion;
globalThis.getComputedStyle = () => ({ getPropertyValue: () => '' });
// Just enough of a document for el() and icon().
function node(tag) {
  const made = {
    tag, children: [], dataset: {}, attributes: {}, textContent: '', className: '',
    append(...nodes) { made.children.push(...nodes); },
    setAttribute(name, value) { made.attributes[name] = String(value); },
    get firstElementChild() { return made.children[0]; },
    get lastElementChild() { return made.children.at(-1); },
  };
  return made;
}
globalThis.document = { createElement: node, createElementNS: (_, tag) => node(tag), documentElement: node('html') };

const { hashFor, parseHash, state } = await import('../../src/kitden/web/static/js/store.js');
const { stackCue, stackMark } = await import('../../src/kitden/web/static/js/kit-stack.js');

test('the address names the Kits page', () => {
  assert.equal(parseHash('#kits').view, 'kits');
  assert.ok(hashFor({ ...state, view: 'kits' }).startsWith('#kits'));
});

test('the stack mark holds the count, and a change shows at once', () => {
  const mark = stackMark(3);
  assert.equal(mark.firstElementChild.dataset.icon, 'layers');
  assert.equal(mark.lastElementChild.textContent, '3');
  stackCue(mark, 3, 2);
  assert.equal(mark.lastElementChild.textContent, '2');
});

// The mark's top layer, with its animations kept in `drops`.
function layer(mark) {
  const top = mark.firstElementChild.children[0];
  const drops = [];
  top.getAnimations = () => drops;
  top.animate = (frames, times) => {
    const drop = { frames, times, finished: Promise.resolve(), cancelled: false, cancel() { drop.cancelled = true; } };
    drops.push(drop);
    return drop;
  };
  return drops;
}

test('an add drops the top layer once, and a removal ends the drop', () => {
  const mark = stackMark(1);
  const drops = layer(mark);
  stackCue(mark, 1, 2);
  assert.equal(mark.lastElementChild.textContent, '2');
  assert.equal(drops.length, 1);
  assert.match(drops[0].frames[0].transform, /^translateY\(-/);
  assert.equal(drops[0].frames.at(-1).transform, 'none');
  assert.ok(drops[0].times.duration > 0);
  // One more add while the layer is still on its way: it lands first.
  stackCue(mark, 2, 3);
  assert.equal(drops.length, 1);
  assert.equal(mark.lastElementChild.textContent, '3');
  stackCue(mark, 3, 2);
  assert.equal(drops[0].cancelled, true);
  assert.equal(drops.length, 1);
});

test('under reduced motion an add changes only the count', () => {
  motion.matches = true;
  try {
    const mark = stackMark(1);
    const drops = layer(mark);
    stackCue(mark, 1, 2);
    assert.equal(mark.lastElementChild.textContent, '2');
    assert.equal(drops.length, 0);
  } finally {
    motion.matches = false;
  }
});
