import assert from 'node:assert/strict';
import { test } from 'node:test';

// The Kits place: its address, and the stack that counts a Kit's items.
globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });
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
globalThis.document = { createElement: node, createElementNS: (_, tag) => node(tag) };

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
