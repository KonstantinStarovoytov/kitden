import assert from 'node:assert/strict';
import { test } from 'node:test';

// The Kits place: its address, and the stack that counts a Kit's items.
const motion = { matches: false, addEventListener() {} };
globalThis.matchMedia = () => motion;
globalThis.getComputedStyle = () => ({ getPropertyValue: () => '' });
globalThis.ResizeObserver = class { observe() {} };
// Just enough of a document for el() and icon().
function node(tag) {
  const made = {
    tag, children: [], dataset: {}, attributes: {}, textContent: '', className: '',
    append(...nodes) { made.children.push(...nodes); },
    prepend(...nodes) { made.children.unshift(...nodes); },
    replaceChildren(...nodes) { made.children = nodes; },
    setAttribute(name, value) { made.attributes[name] = String(value); },
    getAttribute: (name) => made.attributes[name] ?? null,
    removeAttribute(name) { delete made.attributes[name]; },
    classList: {
      add(name) { made.classList.toggle(name, true); }, remove(name) { made.classList.toggle(name, false); },
      toggle(name, on = !made.classList.contains(name)) {
        made.className = [...made.className.split(' ').filter((one) => one && one !== name), ...(on ? [name] : [])].join(' ');
      },
      contains: (name) => made.className.split(' ').includes(name),
    },
    style: { setProperty() {}, removeProperty() {} },
    listeners: {},
    addEventListener(type, listener) { made.listeners[type] = listener; },
    contains: () => false,
    focus() {},
    querySelector: () => null,
    querySelectorAll: () => [],
    get firstElementChild() { return made.children[0]; },
    get lastElementChild() { return made.children.at(-1); },
  };
  return made;
}
globalThis.document = {
  createElement: node, createElementNS: (_, tag) => node(tag), documentElement: node('html'), body: node('body'), activeElement: null,
  querySelector: () => null, querySelectorAll: () => [], getElementById: () => null, addEventListener() {}, removeEventListener() {},
};

const { data, hashFor, parseHash, readStarts, reload, setRenderer, state } = await import('../../src/kitden/web/static/js/store.js');
const { stackCue, stackMark } = await import('../../src/kitden/web/static/js/kit-stack.js');
const { renderKits } = await import('../../src/kitden/web/static/js/kits-page.js');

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

// The mark's top layer, with all its animations kept in `drops`. As in a browser, the layer itself
// gives only those that are not cancelled.
function layer(mark) {
  const top = mark.firstElementChild.children[0];
  const drops = [];
  top.getAnimations = () => drops.filter((drop) => !drop.cancelled);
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
  // The next add drops the layer again.
  stackCue(mark, 2, 3);
  assert.equal(drops.length, 2);
  assert.equal(drops[1].cancelled, false);
  assert.equal(mark.lastElementChild.textContent, '3');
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

// The browser's clock may give a read of the rows and a scan's start the same time: their order counts.
test('the cards wait after a scan starts right after their rows were asked, until they are read again', async (t) => {
  t.mock.method(performance, 'now', () => 10);
  const tools = { kind: 'plugin', id: 'tools', name: 'team-tools', by: { claude_code: 'on' }, items: { claude_code: ['p0000000000000a1'] } };
  const answers = {
    '/api/clients': [{ id: 'claude_code', status: 'ok' }], '/api/projects': [{ id: 'p1', path: '/work/p1' }], '/api/changes': [],
    '/api/library-list': { groups: [] }, '/api/library-map': { groups: [{ items: [tools] }] },
  };
  let reads = 0;
  t.mock.method(globalThis, 'fetch', async (url) => {
    const path = url.split('?')[0];
    if (path === '/api/library-map') reads += 1;
    return { ok: path in answers, status: path in answers ? 200 : 404, json: async () => answers[path] };
  });
  let main = null;
  const draw = () => renderKits(main = node('main'));
  setRenderer(draw);
  t.after(() => setRenderer(() => {}));
  Object.assign(state, { view: 'kits', project: 'p1' });
  const all = (part) => [part, ...part.children.flatMap((child) => (child.children ? all(child) : []))];
  const waits = () => {
    draw();
    return all(main).find((part) => part.dataset.focus === 'kits:new').attributes['aria-disabled'] === 'true';
  };
  const settle = () => new Promise((resolve) => { setTimeout(resolve, 0); });
  await reload();
  await settle();
  assert.deepEqual([data.projects.length, waits(), reads], [1, false, 1]);
  // A scan starts, in the same millisecond as all before it.
  readStarts();
  assert.deepEqual([waits(), reads], [true, 1]);
  // The read that follows it asks for the rows again.
  await reload();
  await settle();
  assert.deepEqual([waits(), reads], [false, 2]);
  // Rows asked before a read of the setup starts are of before it.
  const read = reload();
  assert.equal(waits(), true);
  await read;
  await settle();
  assert.deepEqual([waits(), reads], [false, 3]);
});

test("a group's button shows its tick once all its skills are in the Kit, and the plus again after", async (t) => {
  const mapped = (id) => ({ kind: 'skill', id, name: id, by: { claude_code: 'on' }, items: { claude_code: [`s-${id}`] }, kit: { claude_code: { id: `s-${id}` } } });
  const listed = (id) => ({ kind: 'skill', id, name: id, cells: { claude_code: { state: 'on' } } });
  const answers = {
    '/api/clients': [{ id: 'claude_code', status: 'ok' }], '/api/projects': [{ id: 'p1', path: '/work/p1' }], '/api/changes': [],
    '/api/library-list': { groups: [{ items: [listed('one'), listed('two')] }] }, '/api/library-map': { groups: [{ items: [mapped('one'), mapped('two')] }] },
  };
  t.mock.method(globalThis, 'fetch', async (url) => {
    const path = url.split('?')[0];
    return { ok: path in answers, status: path in answers ? 200 : 404, json: async () => answers[path] };
  });
  const all = (part) => [part, ...part.children.flatMap((child) => (child.children ? all(child) : []))];
  let main = null;
  const draw = () => {
    main = node('main');
    main.querySelectorAll = () => all(main).filter((part) => part.dataset.focus);
    renderKits(main);
  };
  // No frames here: the arrows show their end at once.
  motion.matches = true;
  const real = document.querySelector;
  document.querySelector = (selector) => (selector === '#main' ? main : null);
  setRenderer(draw);
  t.after(() => { motion.matches = false; document.querySelector = real; setRenderer(() => {}); });
  Object.assign(state, { view: 'kits', project: 'p1' });
  const settle = () => new Promise((resolve) => { setTimeout(resolve, 0); });
  const find = (key) => all(main).find((part) => part.dataset.focus === key);
  const press = async (key) => {
    find(key).listeners.click({ detail: 0 });
    await settle();
  };
  await reload();
  await settle();
  draw();
  await press('kits:new');
  const group = find('kits:group:other');
  const shows = () => [group.classList.contains('on'), group.attributes['aria-label']];
  assert.deepEqual(shows(), [false, 'Add Other to Kit']);
  await press('kits:group:other');
  assert.deepEqual(shows(), [true, 'Remove Other from Kit']);
  await press('kits:group:other');
  assert.deepEqual(shows(), [false, 'Add Other to Kit']);
});
