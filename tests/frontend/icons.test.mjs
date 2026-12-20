import assert from 'node:assert/strict';
import { test } from 'node:test';

// A tiny fake element: it keeps attributes, dataset and children, which is all icon() uses.
// It has no innerHTML on purpose: icon() must build its children with the DOM calls.
globalThis.document = {
  createElementNS(namespace, tag) {
    const attrs = {};
    return {
      namespaceURI: namespace,
      tagName: tag,
      dataset: {},
      children: [],
      attrs,
      setAttribute(name, value) { attrs[name] = String(value); },
      getAttribute(name) { return name in attrs ? attrs[name] : null; },
      append(...nodes) { this.children.push(...nodes); },
      appendChild(node) { this.children.push(node); return node; },
    };
  },
};
const { icon } = await import('../../src/kitden/web/static/js/dom.js');
const { ICONS } = await import('../../src/kitden/web/static/js/icons.js');

const SVG_NS = 'http://www.w3.org/2000/svg';
const TAGS = ['path', 'circle', 'rect', 'line', 'polyline', 'polygon', 'ellipse'];
const ATTRS = ['d', 'cx', 'cy', 'r', 'rx', 'ry', 'x', 'y', 'x1', 'y1', 'x2', 'y2',
  'width', 'height', 'points', 'fill'];

test('icon draws the lucide shapes at the asked size', () => {
  const node = icon('house', 14);
  assert.equal(node.namespaceURI, SVG_NS);
  assert.equal(node.tagName, 'svg');
  assert.equal(node.getAttribute('width'), '14');
  assert.equal(node.getAttribute('height'), '14');
  assert.equal(node.getAttribute('viewBox'), '0 0 24 24');
  assert.equal(node.getAttribute('fill'), 'none');
  assert.equal(node.getAttribute('stroke'), 'currentColor');
  assert.equal(node.getAttribute('stroke-width'), '1.75');
  assert.equal(node.getAttribute('stroke-linecap'), 'round');
  assert.equal(node.getAttribute('stroke-linejoin'), 'round');
  assert.equal(node.getAttribute('aria-hidden'), 'true');
  assert.equal(node.getAttribute('class'), 'ic');
  assert.equal(node.dataset.icon, 'house');
  assert.equal(node.children.length, ICONS.house.length);
  assert.ok(node.children.length > 0);
  for (const child of node.children) {
    assert.equal(child.namespaceURI, SVG_NS);
    assert.equal(child.tagName, 'path');
    assert.match(child.getAttribute('d'), /^M/i);
  }
});

test('each shape keeps its own tag and attributes', () => {
  const dots = icon('grip-vertical').children;
  assert.equal(dots.length, 6);
  assert.deepEqual(dots.map((child) => child.tagName), Array(6).fill('circle'));
  assert.equal(dots[0].getAttribute('cx'), '9');
  assert.equal(dots[0].getAttribute('r'), '1');
});

test('size and class have defaults and can be set', () => {
  assert.equal(icon('plus').getAttribute('width'), '16');
  assert.equal(icon('plus', 20, 'ic big').getAttribute('class'), 'ic big');
});

test('an unknown icon is empty and does not throw', () => {
  const node = icon('nope');
  assert.equal(node.children.length, 0);
  assert.equal(node.getAttribute('width'), '16');
  assert.equal(node.dataset.icon, 'nope');
});

test('a name from Object.prototype is not an icon', () => {
  for (const name of ['constructor', 'toString', '__proto__']) {
    assert.equal(icon(name).children.length, 0);
  }
});

test('the module holds the 60 icons, sorted, as shape data', () => {
  const names = Object.keys(ICONS);
  assert.equal(names.length, 60);
  assert.deepEqual(names, [...names].sort());
  for (const shapes of Object.values(ICONS)) {
    assert.ok(Array.isArray(shapes) && shapes.length > 0);
    for (const [tag, attrs] of shapes) {
      assert.ok(TAGS.includes(tag), tag);
      for (const [key, value] of Object.entries(attrs)) {
        assert.ok(ATTRS.includes(key), key);
        assert.equal(typeof value, 'string');
      }
      if ('fill' in attrs) assert.equal(attrs.fill, 'currentColor');
    }
  }
});

test('cog-cycle is refresh-cw with a cog of eight teeth inside', () => {
  const shapes = ICONS['cog-cycle'];
  assert.equal(shapes.length, 13);
  assert.deepEqual(shapes.map(([tag]) => tag), [...Array(4).fill('path'), 'circle', ...Array(8).fill('path')]);
  assert.deepEqual(shapes.slice(0, 4).map(([, attrs]) => attrs.d), [
    'M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8', 'M21 3v5h-5',
    'M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16', 'M8 16H3v5',
  ]);
  assert.deepEqual(shapes[4][1], { cx: '12', cy: '12', r: '3.2' });
  // Each tooth runs out from radius 3.2 to 4.9 at 0°, 45°, … 315°.
  shapes.slice(5).forEach(([, { d }], n) => {
    const [x1, y1, x2, y2] = d.match(/-?\d+(\.\d+)?/g).map(Number);
    const angle = (n * Math.PI) / 4;
    const at = (r) => [12 + r * Math.cos(angle), 12 + r * Math.sin(angle)].map((v) => Math.round(v * 100) / 100);
    assert.deepEqual([x1, y1], at(3.2), d);
    assert.deepEqual([x2, y2], at(4.9), d);
  });
});
