import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';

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
    // Each listener of a type is called, in order.
    addEventListener(type, listener) {
      const before = made.listeners[type];
      made.listeners[type] = before ? (event) => { before(event); return listener(event); } : listener;
    },
    contains: () => false,
    focus() {},
    matches: () => true,
    replaceWith() {},
    scrollIntoView() {},
    getAnimations: () => [],
    getBoundingClientRect: () => ({ top: 0, left: 0, right: 0, bottom: 0, width: 0, height: 0 }),
    querySelector: (selector) => (selector === ':scope > summary' ? made.children.find((child) => child.tag === 'summary') : null),
    querySelectorAll: (selector) => {
      const under = (part) => (part.children || []).flatMap((child) => [child, ...under(child)]);
      return selector === '.tech-row .mono' ? under(made).filter((part) => part.className === 'mono') : [];
    },
    get childNodes() { return made.children; },
    get firstElementChild() { return made.children[0]; },
    get lastElementChild() { return made.children.at(-1); },
  };
  return made;
}
globalThis.document = {
  createElement: node, createElementNS: (_, tag) => node(tag), documentElement: node('html'), body: node('body'), activeElement: null,
  querySelector: () => null, querySelectorAll: () => [], getElementById: () => null, addEventListener() {}, removeEventListener() {},
};

const { data, hashFor, parseHash, readStarts, reload, render, setRenderer, state } = await import('../../src/kitden/web/static/js/store.js');
const { stackCue, stackMark } = await import('../../src/kitden/web/static/js/kit-stack.js');
const { cardNote, renderKits } = await import('../../src/kitden/web/static/js/kits-page.js');
const { kitDate } = await import('../../src/kitden/web/static/js/kit-saved.js');
const { showView, updateBuilder } = await import('../../src/kitden/web/static/js/kits-builder.js');
const { startPresses } = await import('../../src/kitden/web/static/js/press.js');
// The page's own listeners for a press of the mouse (press.js), by event.
const heard = {};
startPresses({ addEventListener: (type, listener) => { heard[type] = listener; } });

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

// The build screen of a Kit of the skills lint and tidy, with the kept `rows` as its base. `kit` is
// the page's own: what makes a base is not on the page yet, so the test sets it through the session.
async function keptKit(t, rows, names = ['lint', 'tidy']) {
  const list = (made) => ({ groups: [{ items: made }] });
  const mapped = (id) => ({ kind: 'skill', id, name: id, by: { claude_code: 'on' }, items: { claude_code: [`s-${id}`] }, kit: { claude_code: { id: `s-${id}` } } });
  const listed = (id) => ({ kind: 'skill', id, name: id, cells: { claude_code: { state: 'on' } } });
  const assign = Object.assign;
  const answers = { '/api/clients': [{ id: 'claude_code', status: 'ok' }], '/api/projects': [{ id: 'p1', path: '/work/p1' }], '/api/changes': [] };
  const holds = (names) => assign(answers, { '/api/library-list': list(names.map(listed)), '/api/library-map': list(names.map(mapped)) });
  const it = { kit: null, sent: [], main: null, answers };
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    const path = url.split('?')[0];
    if (options?.method === 'POST') it.sent.push([path, JSON.parse(options.body)]);
    const got = await answers[path];
    // `refused`: the status of a refusal.
    const status = got?.refused || (path in answers ? 200 : 404);
    return { ok: status === 200, status, json: async () => got };
  });
  t.mock.method(Object, 'assign', (to, ...from) => {
    const made = assign(to, ...from);
    if (made.session?.adopt) it.kit = made;
    return made;
  });
  const all = (part) => [part, ...part.children.flatMap((child) => (child.children ? all(child) : []))];
  const draw = () => {
    it.main = node('main');
    it.main.querySelectorAll = () => all(it.main).filter((part) => part.dataset.focus);
    renderKits(it.main, { again: true });
  };
  motion.matches = true;
  const real = document.querySelector;
  document.querySelector = (selector) => (selector === '#main' ? it.main : null);
  setRenderer(draw);
  it.settle = () => new Promise((resolve) => { setTimeout(resolve, 0); });
  it.find = (key) => all(it.main).find((part) => part.dataset.focus === key);
  it.shown = (key) => Boolean(it.find(key)) && !it.find(key).hidden;
  // A click as a key or a screen reader gives it, or with `detail` 1 the mouse.
  it.press = async (key, detail = 0) => {
    it.find(key).listeners.click({ detail });
    await it.settle();
  };
  // The rows with a plus: key, whether it is in, its words.
  it.rows = () => all(it.main).filter((part) => part.dataset.focus?.startsWith('kits:row:')).map((part) => {
    const key = part.dataset.focus.slice('kits:row:'.length);
    return [key, part.attributes['aria-pressed'] === 'true', it.find(`kits:more:${key}`).children[0].textContent];
  });
  it.part = (test) => all(it.main).find(test);
  it.text = () => all(it.main).map((part) => part.textContent).filter(Boolean);
  // The skills on this computer, read again.
  it.read = async (names) => {
    holds(names);
    await reload();
    await it.settle();
  };
  Object.assign(state, { view: 'kits', project: 'p1' });
  await it.read(names);
  draw();
  t.after(() => {
    it.kit.saver.seen(); // else Clear Kit shows it first
    it.kit.clear();
    motion.matches = false;
    document.querySelector = real;
    setRenderer(() => {});
  });
  // The page keeps one Kit: an empty one of the test before goes on the way back.
  if (it.find('kits:back')) await it.press('kits:back');
  await it.press('kits:new');
  it.kit.session.adopt({ text: 'BASE', rows, name: 'Team Kit' });
  await it.settle();
  return it;
}
const packed = (row, name) => ({ row, kind: 'skill', name, files: [{ path: 'SKILL.md', size: 3, text: 'abc' }] });
const KEPT = 'Files included · 1 file';

test("a press on this computer's row swaps the shared item out, and one on its own row brings it back alone", async (t) => {
  const it = await keptKit(t, [packed(1, 'lint')]);
  const { session } = it.kit;
  const rows = (kept, lint) => [['kept:skill:lint', kept, kept ? KEPT : ''], ['other:lint', lint, ''], ['other:tidy', false, '']];
  assert.deepEqual([session.items, it.rows()], [['kept:skill:lint'], rows(true, false)]);
  assert.ok(it.text().includes('Shared copy'));
  await it.press('kits:row:kept:skill:lint');
  assert.deepEqual([session.items, it.rows()], [[], rows(false, false)]);
  await it.press('kits:row:other:lint');
  assert.deepEqual([session.items, it.rows()], [['s-lint'], rows(false, true)]);
  // One of the two: this computer's copy goes out.
  await it.press('kits:row:kept:skill:lint');
  assert.deepEqual([session.items, it.rows()], [['kept:skill:lint'], rows(true, false)]);
  await it.press('kits:row:other:lint');
  assert.deepEqual([session.items, it.rows()], [['s-lint'], rows(false, true)]);
});

test('Clear local picks while there are kept items', async (t) => {
  const it = await keptKit(t, [packed(1, 'lint'), packed(2, 'elsewhere')]);
  const { session } = it.kit;
  const kept = session.items;
  assert.equal(it.find('kits:all').textContent, 'Select all');
  await it.press('kits:all');
  assert.deepEqual([session.items, it.find('kits:all').textContent], [[...kept, 's-tidy'], 'Clear local picks']);
  await it.press('kits:all');
  assert.deepEqual([session.items, it.find('kits:all').textContent], [kept, 'Select all']);
  // With no kept item in, the usual words.
  for (const item of kept) session.remove(item);
  await it.press('kits:all');
  assert.deepEqual([session.items, it.find('kits:all').textContent], [['s-lint', 's-tidy'], 'Clear selection']);
});

// Another skill of this computer named lint.
async function secondLint(it) {
  for (const path of ['/api/library-list', '/api/library-map']) {
    const { items } = it.answers[path].groups[0];
    items.push({ ...items[0], id: 'lint-2', items: { claude_code: ['s-lint-2'] }, kit: { claude_code: { id: 's-lint-2' } } });
  }
  await reload();
  await it.settle();
}

test('Select all passes by two local skills with the name of a kept item', async (t) => {
  const it = await keptKit(t, [packed(1, 'lint')]);
  const { session } = it.kit;
  const [item] = session.items;
  await secondLint(it);
  assert.deepEqual(it.rows().map(([key]) => key), ['kept:skill:lint', 'other:lint', 'other:tidy', 'other:lint-2']);
  await it.press('kits:all');
  assert.deepEqual([session.items, it.find('kits:all').textContent], [[item, 's-tidy'], 'Clear local picks']);
  // A press on one row swaps.
  await it.press('kits:row:other:lint-2');
  assert.deepEqual(session.items, ['s-tidy', 's-lint-2']);
});

test('a press on a second local skill of one name leaves the first in', async (t) => {
  for (const rows of [[], [packed(1, 'elsewhere')]]) {
    await t.test(rows.length ? 'beside a shared item of another name' : 'with nothing shared', async (t) => {
      const it = await keptKit(t, rows);
      const { session } = it.kit;
      const shared = session.items;
      await secondLint(it);
      await it.press('kits:row:other:lint');
      await it.press('kits:row:other:lint-2');
      assert.deepEqual(session.items, [...shared, 's-lint', 's-lint-2']);
    });
  }
});

test('the plus on a shared item takes out each local pick of its name', async (t) => {
  const it = await keptKit(t, [packed(1, 'lint')]);
  const { session } = it.kit;
  await secondLint(it);
  await it.press('kits:row:other:lint');
  await it.press('kits:row:other:lint-2');
  assert.deepEqual(session.items, ['s-lint', 's-lint-2']);
  await it.press('kits:row:kept:skill:lint');
  assert.deepEqual(session.items, ['kept:skill:lint']);
});

test('a group with kept items alone has no button, nor has the foot Select all', async (t) => {
  const it = await keptKit(t, [packed(1, 'lint')], ['lint']);
  assert.deepEqual([it.shown('kits:group:other'), it.shown('kits:all'), it.shown('kits:download')], [false, false, true]);
  await it.press('kits:row:kept:skill:lint');
  assert.deepEqual([it.shown('kits:group:other'), it.shown('kits:all')], [true, true]);
});

test('a Kit of kept items alone asks for its file through the page\'s wait', async (t) => {
  const it = await keptKit(t, [packed(1, 'elsewhere')], ['lint']);
  await it.read([]);
  // Nothing on this computer: the grid and the foot are there all the same.
  assert.deepEqual([it.rows(), it.shown('kits:download')], [[['kept:skill:elsewhere', true, KEPT]], true]);
  it.answers['/api/kits/export'] = { kit: 'FILE', shared: [], packed: [], excluded: [], kept: [{ ...packed(1, 'elsewhere'), at: 1 }], package: true };
  it.sent.length = 0;
  it.kit.quiet.touch();
  assert.deepEqual(it.sent, []);
  await new Promise((resolve) => { setTimeout(resolve, 350); });
  assert.deepEqual(it.sent.map(([path, body]) => [path, body.items, body.base, body.keep]), [['/api/kits/export', [], 'BASE', [1]]]);
  assert.ok(it.text().includes('1 of 1 included · 1 as files'));
});

test('the switch is for new picks only while a kept item with files is in', async (t) => {
  const it = await keptKit(t, [packed(1, 'lint')]);
  const label = () => [it.find('kits:files').attributes['aria-label'], it.text().filter((words) => words.startsWith('Include files'))];
  assert.deepEqual(label(), ['Include files for new picks', ['Include files for new picks']]);
  await it.press('kits:row:kept:skill:lint');
  assert.deepEqual(label(), ['Include files', ['Include files']]);
});

test('the switch keeps its plain name after a share of a picked skill with files', async (t) => {
  const it = await lintShared(t);
  assert.equal(it.find('kits:files').attributes['aria-label'], 'Include files');
});

test("a kept item's Details show its own files or fields, also with no answer, and no public copy to choose", async (t) => {
  const fields = { kind: 'skill', name: 'Tidy', repo: 'o/skills', commit: 'c1', path: 'skills/tidy' };
  const it = await keptKit(t, [packed(1, 'lint'), { row: 2, kind: 'skill', name: 'Tidy', fields }]);
  const [lint, tidy] = it.kit.session.items;
  const [drawer, scrim, topbar] = ['aside', 'div', 'header'].map(node);
  const page = document.querySelector;
  document.querySelector = (selector) => ({ '#drawer': drawer, '#scrim': scrim, '#topbar': topbar })[selector] || page(selector);
  const text = () => {
    const all = (part) => [part, ...(part.children || []).flatMap(all)];
    return all(drawer).filter((part) => !part.hidden).map((part) => part.textContent).filter(Boolean);
  };
  await it.press('kits:more:kept:skill:lint');
  assert.equal(it.kit.shown.id, lint);
  for (const words of [KEPT, 'SKILL.md · 3 B', 'abc']) assert.ok(text().includes(words), words);
  await it.press('kits:more:kept:skill:tidy');
  assert.deepEqual([it.kit.shown.id, it.kit.shown.name], [tidy, 'Tidy']);
  // Another item out: they stay.
  await it.press('kits:row:kept:skill:lint');
  assert.equal(it.kit.shown?.id, tidy);
  for (const words of ['o/skills', 'c1', 'skills/tidy']) assert.ok(text().includes(words), words);
  // The file's name only while there is a file.
  const file = 'kitden-kit-team-kit.json';
  assert.ok(!text().includes(file));
  it.kit.quiet.cancel();
  const doc = { state: 'doc', kit: 'FILE', shared: [], packed: [], excluded: [], kept: [] };
  const none = { state: 'none', message: 'Too large for one Kit', excluded: [], kept: [] };
  for (const [view, there] of [[doc, true], [{ ...doc, stale: true }, false], [doc, true], [none, false], [{ state: 'loading' }, false], [doc, true], [{ state: 'failed', message: 'x' }, false]]) {
    showView(it.kit, view);
    assert.equal(text().includes(file), there, view.state);
    assert.ok(text().includes('o/skills'));
  }
  assert.ok(!text().includes('Choose a public copy…'));
  // Out of the Kit: they close.
  await it.press('kits:row:kept:skill:tidy');
  assert.equal(it.kit.shown, null);
});

test("a kept item's row says how this computer's copy differs, and why it may not be sent", async (t) => {
  const it = await keptKit(t, [packed(1, 'lint'), { ...packed(2, 'tidy'), blocked: 'May hold a secret' }, packed(3, 'elsewhere')]);
  const { kit } = it;
  const [, , elsewhere] = kit.session.items;
  const words = () => it.rows().map(([, , said]) => said);
  assert.deepEqual(words(), [KEPT, 'May hold a secret', KEPT, '', '']);
  kit.differs.add('kept:skill:lint');
  // What a write refused.
  kit.session.block(elsewhere, 'Uses files outside its folder');
  updateBuilder(kit);
  assert.deepEqual(words(), ['Local copy differs', 'May hold a secret', 'Uses files outside its folder', '', '']);
});

test('Use local puts this computer\'s copy in, and the plus on the shared row is the way back', async (t) => {
  const it = await keptKit(t, [packed(1, 'lint'), packed(2, 'tidy')]);
  const { session } = it.kit;
  const use = 'kits:choose:kept:skill:lint';
  assert.equal(it.shown(use), false);
  it.kit.differs.add('kept:skill:lint');
  updateBuilder(it.kit);
  assert.deepEqual([it.find(use).textContent, it.find(use).attributes['aria-label'], it.shown('kits:choose:kept:skill:tidy')], ['Use local', 'Use local for lint', false]);
  await it.press(use);
  assert.deepEqual([session.items, it.shown(use), it.rows()[0]], [['kept:skill:tidy', 's-lint'], false, ['kept:skill:lint', false, '']]);
  await it.press('kits:row:kept:skill:lint');
  assert.deepEqual([session.items, it.shown(use)], [['kept:skill:lint', 'kept:skill:tidy'], true]);
});

test('new marks replace the old ones when the Kit is read again', async (t) => {
  const it = await keptKit(t, [packed(1, 'lint')]);
  it.kit.differs.add('kept:skill:lint');
  updateBuilder(it.kit);
  assert.equal(it.rows()[0][2], 'Local copy differs');
  it.kit.session.adopt({ text: 'NEXT', rows: [packed(1, 'lint')], name: 'Team Kit' });
  await it.settle();
  assert.deepEqual([it.kit.differs.size, it.rows()[0]], [0, ['kept:skill:lint', true, KEPT]]);
});

test('the heading is read with a kept row, and with no other', async (t) => {
  const it = await keptKit(t, [packed(1, 'elsewhere')]);
  const heading = it.part((part) => part.tag === 'h2' && part.textContent === 'Shared copy');
  const read = (row) => it.find(`kits:row:${row}`).attributes['aria-describedby'].split(' ');
  assert.ok(heading.id);
  assert.equal(read('kept:skill:elsewhere')[0], heading.id);
  assert.equal(read('other:lint').length, 1);
});

test('a date of this year and of another', () => {
  const now = new Date(2026, 11, 25);
  const words = (parts) => new Date(2026, 11, 22, 12).toLocaleDateString(undefined, parts);
  assert.equal(kitDate('2026-12-22T12:00:00Z', now), words({ month: 'short', day: 'numeric' }));
  const other = kitDate('2025-12-22T12:00:00Z', now);
  assert.equal(other, new Date(2025, 11, 22, 12).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' }));
  assert.ok(other.includes('2025') && !kitDate('2026-12-22T12:00:00Z', now).includes('2026'));
  assert.equal(kitDate(null, now), '');
});

test("the card's note: items, a date, changes not sent, nothing", () => {
  const session = { items: ['a', 'b'], kit: 'FILE', named: '', attempt: () => ({ at: new Map([['a', {}], ['b', {}]]) }) };
  const saver = (saved, more = {}) => ({ saved, unsure: false, ...more });
  const saved = { text: 'FILE', description: 'Kitden Kit', updated: '2020-12-22T12:00:00Z' };
  assert.equal(cardNote({ session, saver: saver(null) }), '2 items');
  assert.equal(cardNote({ session, saver: saver(saved) }), kitDate(saved.updated));
  assert.equal(cardNote({ session, saver: saver({ ...saved, text: 'OLD' }) }), 'Changes not sent');
  assert.equal(cardNote({ session, saver: saver(saved, { unsure: true }) }), 'Changes not sent');
  assert.equal(cardNote({ session: { ...session, items: [] }, saver: saver({ ...saved, text: 'OLD' }) }), 'Changes not sent');
  assert.equal(cardNote({ session, saver: saver({ ...saved, updated: null }) }), '');
});

test('a pick that a write refused has the warning and the reason on its row', async (t) => {
  const it = await keptKit(t, []);
  await it.press('kits:row:other:lint');
  showView(it.kit, { state: 'doc', kit: 'FILE', shared: [{ item: 's-lint', label: null, at: 1 }], packed: [], excluded: [], kept: [] });
  assert.equal(it.rows()[0][2], 'Public source');
  it.kit.session.block('s-lint', 'May hold a secret');
  updateBuilder(it.kit);
  assert.deepEqual([it.rows()[0], it.find('kits:more:other:lint').dataset.state, it.kit.marks.get('s-lint')], [['other:lint', true, 'May hold a secret'], 'left', 'left']);
  assert.ok(it.text().some((words) => words.endsWith('One item cannot be sent. Take it out.')));
  // Left out since: the answer's own reason.
  showView(it.kit, { state: 'none', excluded: [{ item: 's-lint', reason: 'Source unknown' }], kept: [] });
  assert.equal(it.rows()[0][2], 'Left out · Source unknown');
});

test('Load from GitHub asks only when there is unsent work', async (t) => {
  const it = await keptKit(t, []);
  const wait = () => new Promise((resolve) => { setTimeout(resolve, 350); });
  const file = { path: 'SKILL.md', size: 3, text: 'abc' };
  const row = { row: 1, kind: 'skill', name: 'lint', files: [file] };
  const saved = { id: '0123456789abcdef0123', link: 'https://gist.github.com/someone/0123456789abcdef0123', account: 1, name: 'Team Kit', description: 'Kitden Kit: Team Kit', updated: '2026-12-25T10:00:00Z', revision: '1'.repeat(40), rows: [row] };
  const doc = { kit: 'FILE', shared: [], packed: [{ item: 's-lint', files: [file], at: 1 }], excluded: [], kept: [], package: true };
  Object.assign(it.answers, { '/api/kits/export': doc, '/api/kits/link': saved, '/api/kits/mine/open': { ...saved, text: 'FILE' } });
  await it.press('kits:row:other:lint');
  await wait();
  await it.press('kits:link');
  await it.settle();
  assert.equal(it.kit.saver.saved?.id, saved.id);
  await wait();
  const reads = () => it.sent.filter(([path]) => path === '/api/kits/mine/open').length;
  const asks = () => it.text().includes('Your changes here will be lost.');
  // Nothing unsent: it reads at once.
  it.answers['/api/kits/export'] = { ...doc, packed: [], kept: [{ ...row, at: 1 }] };
  it.kit.load();
  await it.settle();
  await it.settle();
  assert.deepEqual([reads(), asks(), it.rows()[0]], [1, false, ['kept:skill:lint', true, KEPT]]);
  await wait();
  // Another name: the question first, and nothing is read before its yes.
  it.kit.session.setName('Other');
  it.kit.load();
  await it.settle();
  assert.deepEqual([reads(), asks(), Boolean(it.find('kits:row:other:lint'))], [1, true, false]);
  await it.press('kit:cancel');
  assert.deepEqual([reads(), asks(), it.kit.session.name], [1, false, 'Other']);
  it.kit.load();
  it.find('kit:load').listeners.click({ detail: 2 }); // the second click of a double click
  await it.settle();
  assert.deepEqual([reads(), asks()], [1, true]);
  await it.press('kit:load');
  await it.settle();
  assert.deepEqual([reads(), asks(), it.kit.session.name], [2, false, 'Team Kit']);
  await wait();
});

// The Kit's file of now is there. The test's own time limit is far away.
async function fileThere(it) {
  for (let n = 0; n < 2000 && (it.kit.quiet.waiting || it.kit.session.kit === null); n += 1) await it.settle();
  assert.notEqual(it.kit.session.kit, null);
}

// lint as a file in a Kit that is shared; `left(reason)`: it cannot go from here now, and why.
async function lintShared(t) {
  const it = await keptKit(t, []);
  const file = { path: 'SKILL.md', size: 3, text: 'abc' };
  const row = { row: 1, kind: 'skill', name: 'lint', files: [file] };
  const saved = { id: '0123456789abcdef0123', link: 'https://gist.github.com/someone/0123456789abcdef0123', account: 1, name: 'Team Kit', description: 'Kitden Kit: Team Kit', updated: '2026-12-25T10:00:00Z', revision: '1'.repeat(40), rows: [row] };
  const doc = { kit: 'FILE', shared: [], packed: [], excluded: [], kept: [], package: true };
  Object.assign(it.answers, { '/api/kits/export': { ...doc, packed: [{ item: 's-lint', files: [file], at: 1 }] }, '/api/kits/link': saved });
  await it.press('kits:row:other:lint');
  await fileThere(it);
  await it.press('kits:link');
  await it.settle();
  await fileThere(it);
  // The answer for a Kit with the kept item, once lint went back.
  it.left = (reason) => {
    const { items } = it.kit.session;
    it.answers['/api/kits/export'] = items[0] === 's-lint'
      ? { refused: 422, detail: 'None of these items can be shared.', excluded: [{ item: 's-lint', reason, pick: false, download: false, unknown: false }] }
      : { ...doc, kept: [{ ...row, at: 1 }] };
  };
  return it;
}
test('a group press and Select all over rows of before leave the shared item in', async (t) => {
  for (const key of ['kits:group:other', 'kits:all']) {
    await t.test(key, async (t) => {
      const it = await lintShared(t);
      const { session } = it.kit;
      it.left('May hold a secret');
      heard.pointerdown({ button: 0 }); // no draw until the release
      await session.ask();
      it.left('');
      const [item] = session.items;
      assert.deepEqual([session.kept.get(item).in, it.find('kits:row:kept:skill:lint')], [true, undefined]);
      await it.press(key);
      assert.deepEqual(session.items, [item, 's-tidy']);
      heard.pointerup({});
      await it.settle();
      await session.ask();
      const [, body] = it.sent.findLast(([path]) => path === '/api/kits/export');
      assert.deepEqual([body.keep, body.items], [[1], ['s-tidy']]);
    });
  }
});

// The mouse goes down on `key`, and what holds it hears that too: no draw until the release.
function mouseDown(it, key) {
  heard.pointerdown({ button: 0 });
  const node = it.find(key);
  for (const part of [node, it.part((one) => one.children.includes(node))]) part.listeners.pointerdown?.({ button: 0 });
}

const lintRow = { row: 1, kind: 'skill', name: 'lint', files: [{ path: 'SKILL.md', size: 3, text: 'abc' }] };

// Load from GitHub reads the Kit `rows`; its answer comes while the mouse is down on `key`.
async function loadUnder(it, rows, key) {
  const got = { ...it.answers['/api/kits/link'], rows, text: 'FILE' };
  let answer = null;
  it.answers['/api/kits/mine/open'] = new Promise((resolve) => { answer = resolve; });
  it.answers['/api/kits/export'] = { kit: 'FILE', shared: [], packed: [], excluded: [], kept: rows.map((row) => ({ ...row, at: row.row })), package: true };
  it.kit.load();
  await it.settle();
  if (it.find('kit:load')) await it.press('kit:load'); // something here is not sent
  assert.equal(it.kit.saver.busy, 'load');
  if (key) mouseDown(it, key);
  answer(got);
  await it.settle();
  await it.settle();
  assert.equal(it.kit.saver.busy, null);
}
// The mouse goes up on `key`, where it went down.
async function release(it, key) {
  await it.press(key, 1);
  heard.pointerup({});
  await it.settle();
}

test('a press on a row that is in, held while the Kit is loaded, changes nothing', async (t) => {
  for (const [before, key, next] of [['kept', 'kits:row:kept:skill:lint', []], ['picked', 'kits:row:other:lint', ['s-lint']]]) {
    await t.test(before, async (t) => {
      const it = await lintShared(t);
      const { session } = it.kit;
      if (before === 'kept') {
        await loadUnder(it, [lintRow]);
        await fileThere(it);
      }
      assert.deepEqual(session.items, [before === 'kept' ? 'kept:skill:lint' : 's-lint']);
      await loadUnder(it, [lintRow], key);
      await release(it, key);
      assert.deepEqual([session.items, session.kept.get('kept:skill:lint').in], [['kept:skill:lint'], true]);
      // A press of now counts.
      await it.press(key);
      assert.deepEqual(session.items, next);
    });
  }
});

test('a press on a skill that is not in, held while a Kit that shares it is loaded, does not swap it', async (t) => {
  const it = await lintShared(t);
  const { session } = it.kit;
  const key = 'kits:row:other:tidy';
  await loadUnder(it, [lintRow, packed(2, 'tidy')], key);
  await release(it, key);
  assert.deepEqual(session.items, ['kept:skill:lint', 'kept:skill:tidy']);
  await it.press(key);
  assert.deepEqual(session.items, ['kept:skill:lint', 's-tidy']);
});

test('a press on many rows, held while the Kit is loaded, adds and takes out nothing', async (t) => {
  // Its words as the mouse goes down, and whether tidy is in then.
  for (const [key, words, tidy] of [['kits:group:other', 'Remove Other from Kit', true], ['kits:group:other', 'Add Other to Kit', false], ['kits:all', 'Clear selection', true], ['kits:all', 'Select all', false]]) {
    await t.test(words, async (t) => {
      const it = await lintShared(t);
      const { session } = it.kit;
      if (tidy) await it.press('kits:row:other:tidy');
      assert.equal(it.find(key).attributes['aria-label'] || it.find(key).textContent, words);
      await loadUnder(it, [lintRow], key);
      await release(it, key);
      assert.deepEqual(session.items, ['kept:skill:lint']);
      await it.press(key);
      assert.deepEqual(session.items, ['kept:skill:lint', 's-tidy']);
    });
  }
});

test('a press on Include files, held while the Kit is loaded, leaves the switch as the load set it', async (t) => {
  for (const on of [true, false]) {
    await t.test(on ? 'on' : 'off', async (t) => {
      const it = await lintShared(t);
      const { session } = it.kit;
      const key = 'kits:files';
      if (on) await it.press(key);
      assert.equal(session.files, on);
      await loadUnder(it, [lintRow], key);
      await release(it, key);
      assert.equal(session.files, false);
      await it.press(key);
      assert.equal(session.files, true);
    });
  }
});

test('a press on Use local, held while the items change, changes nothing', async (t) => {
  const use = 'kits:choose:kept:skill:lint';
  const under = {
    'the Kit is loaded': (it) => loadUnder(it, [lintRow], use),
    'another item goes in': async (it) => {
      mouseDown(it, use);
      it.kit.session.addMany([{ id: 's-tidy', kind: 'skill', name: 'tidy' }]);
    },
  };
  for (const [what, change] of Object.entries(under)) {
    await t.test(what, async (t) => {
      const it = await lintShared(t);
      const { session } = it.kit;
      await loadUnder(it, [lintRow]);
      await fileThere(it);
      const differs = () => {
        it.kit.differs.add('kept:skill:lint');
        updateBuilder(it.kit);
        assert.equal(it.shown(use), true);
      };
      differs();
      await change(it);
      differs(); // offered again before the release
      const { items } = session;
      await release(it, use);
      assert.deepEqual([session.items, items[0]], [items, 'kept:skill:lint']);
      differs();
      await it.press(use);
      assert.deepEqual(['s-lint', 'kept:skill:lint'].map((id) => session.items.includes(id)), [true, false]);
    });
  }
});

// The key goes down on `key`, or repeats there: what holds it hears that too. True when nothing
// stopped it.
function keyDown(it, key, name, repeat = false) {
  const node = it.find(key);
  let stopped = false;
  const event = { key: name, repeat, preventDefault() { stopped = true; } };
  for (const part of [node, it.part((one) => one.children.includes(node))]) part.listeners.keydown?.(event);
  return !stopped;
}
// As in a browser, Enter that nothing stopped is a click, also on a control that is only aria-disabled.
async function enterDown(it, key, repeat = false) {
  if (keyDown(it, key, 'Enter', repeat)) await it.press(key);
}

// Each control that changes the Kit, and what the next request holds after one press on it, in a Kit
// with lint as it was shared. Null: the Kit is empty, no request.
const PRESSES = {
  'kits:choose:kept:skill:lint': { items: ['s-lint'], as_files: ['s-lint'] },
  'kits:row:other:lint': { items: ['s-lint'] },
  'kits:row:kept:skill:lint': null,
  'kits:row:other:tidy': { items: ['s-tidy'], keep: [1] },
  'kits:group:other': { items: ['s-tidy'], keep: [1] },
  'kits:all': { items: ['s-tidy'], keep: [1] },
  'kits:files': { items: [], keep: [1], with_files: true },
};
const UNTOUCHED = { items: [], keep: [1] };
async function asked(it) {
  const before = it.sent.length;
  it.kit.session.ask();
  await it.settle();
  const body = it.sent.slice(before).find(([path]) => path === '/api/kits/export')?.[1];
  return body ? Object.fromEntries(['items', 'keep', 'as_files', 'with_files'].filter((name) => name in body).map((name) => [name, body[name]])) : null;
}
const lintDiffers = (it) => {
  it.kit.differs.add('kept:skill:lint');
  updateBuilder(it.kit);
};

test('a press that began while the Kit was busy changes nothing when the read fails', async (t) => {
  // What else is pressed on the control, the mouse still down: while busy, and after the release.
  const ways = {
    'the mouse alone': {},
    'Enter tapped meanwhile': { meanwhile: enterDown },
    'Space let go after the mouse': { meanwhile: (it, key) => keyDown(it, key, ' '), then: (it, key) => it.press(key) },
  };
  for (const [way, { meanwhile, then }] of Object.entries(ways)) {
    for (const [key, after] of Object.entries(PRESSES)) {
      await t.test(`${way}: ${key}`, async (t) => {
        const it = await lintShared(t);
        const { session, saver } = it.kit;
        await loadUnder(it, [lintRow]);
        await fileThere(it);
        lintDiffers(it);
        let answer = null;
        it.answers['/api/kits/mine/open'] = new Promise((resolve) => { answer = resolve; });
        it.kit.load();
        await it.settle();
        assert.deepEqual([saver.busy, it.find(key).attributes['aria-disabled']], ['load', 'true']);
        const { version } = session;
        mouseDown(it, key);
        await meanwhile?.(it, key);
        answer({ refused: 502, state: 'no_answer', detail: 'GitHub did not answer.' });
        await it.settle();
        await it.settle();
        // The pause is over, with the items of before: only the start of the press can stop it.
        assert.deepEqual([saver.busy, session.version, it.find(key).attributes['aria-disabled'], it.shown(key)], [null, version, undefined, true]);
        await release(it, key);
        await then?.(it, key);
        assert.deepEqual([session.items, session.files, await asked(it)], [['kept:skill:lint'], false, UNTOUCHED]);
        // A press of now counts.
        mouseDown(it, key);
        await release(it, key);
        assert.deepEqual(await asked(it), after);
      });
    }
  }
});

test('one press with the mouse, one with a key and a click with no start each count once', async (t) => {
  const ways = {
    mouse: async (it, key) => { mouseDown(it, key); await release(it, key); },
    Enter: enterDown,
    Space: async (it, key) => { if (keyDown(it, key, ' ')) await it.press(key); },
    'a screen reader': (it, key) => it.press(key),
  };
  for (const [way, press] of Object.entries(ways)) {
    for (const [key, after] of Object.entries(PRESSES)) {
      await t.test(`${way}: ${key}`, async (t) => {
        const it = await keptKit(t, [packed(1, 'lint')]);
        lintDiffers(it);
        await press(it, key);
        assert.deepEqual(await asked(it), after);
      });
    }
  }
});

test('of the mouse and a key pressed together on one control, only the first click counts', async (t) => {
  const ways = {
    'Enter while the mouse is down': async (it, key) => {
      mouseDown(it, key);
      await enterDown(it, key);
      await release(it, key);
    },
    'Space let go after the mouse': async (it, key) => {
      mouseDown(it, key);
      keyDown(it, key, ' ');
      await release(it, key);
      await it.press(key);
    },
  };
  for (const [way, press] of Object.entries(ways)) {
    for (const [key, after] of Object.entries(PRESSES)) {
      await t.test(`${way}: ${key}`, async (t) => {
        const it = await keptKit(t, [packed(1, 'lint')]);
        lintDiffers(it);
        await press(it, key);
        assert.deepEqual(await asked(it), after);
        // The next click of a screen reader counts. Use local is gone: the shared row's plus.
        await it.press(it.shown(key) ? key : 'kits:row:kept:skill:lint');
        assert.notDeepEqual(await asked(it), after);
      });
    }
  }
});

test('a mouse press whose start a key used up changes nothing in a Kit loaded since', async (t) => {
  for (const key of Object.keys(PRESSES)) {
    await t.test(key, async (t) => {
      const it = await lintShared(t);
      const { session, saver } = it.kit;
      await loadUnder(it, [lintRow]);
      await fileThere(it);
      lintDiffers(it);
      mouseDown(it, key);
      await enterDown(it, key);
      await saver.load();
      await it.settle();
      assert.deepEqual([saver.busy, session.items, session.files], [null, ['kept:skill:lint'], false]);
      lintDiffers(it);
      await release(it, key);
      assert.deepEqual([session.items, session.files, await asked(it)], [['kept:skill:lint'], false, UNTOUCHED]);
    });
  }
});

test('Use local pressed while a run is out changes nothing, also with the key held until it ends', async (t) => {
  const it = await lintShared(t);
  const { session } = it.kit;
  const use = 'kits:choose:kept:skill:lint';
  await loadUnder(it, [lintRow]);
  await fileThere(it);
  const differs = () => {
    it.kit.differs.add('kept:skill:lint');
    updateBuilder(it.kit);
    assert.equal(it.shown(use), true);
  };
  differs();
  let answer = null;
  it.answers['/api/kits/mine/open'] = new Promise((resolve) => { answer = resolve; });
  it.kit.load();
  await it.settle();
  assert.deepEqual([it.kit.saver.busy, it.find(use).attributes['aria-disabled']], ['load', 'true']);
  await enterDown(it, use);
  await enterDown(it, use, true);
  assert.deepEqual(session.items, ['kept:skill:lint']);
  answer({ ...it.answers['/api/kits/link'], rows: [lintRow], text: 'FILE' });
  await it.settle();
  await it.settle();
  assert.equal(it.kit.saver.busy, null);
  differs();
  await enterDown(it, use, true);
  assert.deepEqual(session.items, ['kept:skill:lint']);
  // The key let go and pressed again counts.
  await enterDown(it, use);
  assert.deepEqual(session.items, ['s-lint']);
});

test('a held Enter turns a row, a group, all rows and Include files once', async (t) => {
  for (const key of ['kits:row:other:lint', 'kits:group:other', 'kits:all', 'kits:files']) {
    await t.test(key, async (t) => {
      const it = await keptKit(t, []);
      const { session } = it.kit;
      const on = () => (key === 'kits:files' ? session.files : session.items.length > 0);
      await enterDown(it, key);
      assert.equal(on(), true);
      await enterDown(it, key, true);
      assert.equal(on(), true);
      await enterDown(it, key);
      assert.equal(on(), false);
    });
  }
});

test('a press on another copy of a pick that went back meanwhile changes nothing', async (t) => {
  const it = await lintShared(t);
  const { session } = it.kit;
  await secondLint(it);
  await it.press('kits:row:other:tidy');
  await it.press('kits:group:other');
  assert.deepEqual(session.items, ['s-lint', 's-tidy', 's-lint-2']);
  it.left('May hold a secret');
  mouseDown(it, 'kits:row:other:lint-2');
  await session.ask();
  const [item] = session.items;
  assert.deepEqual([session.kept.get(item).in, session.items.slice(1)], [true, ['s-tidy']]);
  await it.press('kits:row:other:lint-2');
  heard.pointerup({});
  await it.settle();
  assert.deepEqual(session.items, [item, 's-tidy']);
});

const UNSURE = 'Could not tell whether the link was made. Check your GitHub gists before sharing again.';

// lint in a new Kit, its file there; `answer(data)` answers the next Share link.
async function readyToShare(t) {
  const it = await keptKit(t, []);
  it.answers['/api/kits/export'] = { kit: 'FILE', shared: [{ item: 's-lint', label: null, at: 1 }], packed: [], excluded: [], kept: [], package: false };
  await it.press('kits:row:other:lint');
  await fileThere(it);
  it.answers['/api/kits/link'] = new Promise((resolve) => {
    it.answer = async (data) => {
      resolve(data);
      await it.settle();
      await it.settle();
    };
  });
  return it;
}

test('what a share left to say is said once over Clear this Kit and switch?, also when the answer comes late', async (t) => {
  const it = await readyToShare(t);
  const said = 'This gist is public or in another account.';
  const link = 'https://gist.github.com/someone/fedcba9876543210fedc';
  const question = () => ['Clear this Kit and switch?', said].map((words) => it.text().includes(words));
  await it.press('kits:link');
  await it.press('kits:back');
  await it.press('kits:new');
  assert.deepEqual(question(), [true, false]);
  await it.answer({ refused: 502, detail: said, state: 'race', link });
  assert.deepEqual([question(), it.find('kit:open-gist').href], [[true, true], link]);
  await it.press('kit:cancel');
  // The Kit's own screen offers the gist too.
  await it.press('kits:resume');
  assert.deepEqual([it.shown('kits:open-gist'), it.find('kits:open-gist').href], [true, link]);
  await it.press('kits:back');
  await it.press('kits:new');
  assert.deepEqual(question(), [true, false]);
  it.find('kit:switch').listeners.click({ detail: 2 }); // the second click of a double click
  await it.settle();
  assert.deepEqual(question(), [true, false]);
  await it.press('kit:switch');
  assert.equal(it.find('kits:resume'), undefined);
});

test('Enter held on New Kit does not clear the Kit, nor what a share left to say', async (t) => {
  const it = await readyToShare(t);
  await it.press('kits:link');
  await it.press('kits:back');
  await it.answer({ refused: 502, detail: UNSURE, state: 'unsure' });
  await it.press('kits:new');
  // The focus is on Clear and switch now: a repeat of the key presses it, unless it is stopped.
  let stopped = false;
  it.find('kit:switch').listeners.keydown?.({ key: 'Enter', repeat: true, preventDefault() { stopped = true; } });
  if (!stopped) await it.press('kit:switch');
  assert.deepEqual([it.text().includes(UNSURE), it.kit.session.items], [true, ['s-lint']]);
  await it.press('kit:cancel');
});

test('Delete asks first, names the saved Kit, and sends one request for one press', async (t) => {
  const it = await lintShared(t);
  const unsure = 'Could not tell whether the Kit was deleted.';
  const question = 'Delete “Team Kit” from GitHub? This cannot be undone.';
  const asks = () => it.text().find((words) => words.startsWith('Delete “'));
  const sent = () => it.sent.filter(([path]) => path === '/api/kits/mine/delete').length;
  it.kit.remove();
  assert.equal(asks(), question);
  assert.equal(it.find('kits:name').readOnly, true);
  await it.press('kit:cancel');
  assert.deepEqual([asks(), sent()], [undefined, 0]);
  assert.equal(it.find('kits:name').readOnly, false);
  it.kit.session.setName('Other');
  it.kit.remove();
  assert.equal(asks(), `${question} Your changes here will be lost.`);
  it.find('kit:delete').listeners.click({ detail: 2 }); // the second click of a double click
  await it.settle();
  assert.deepEqual([Boolean(asks()), sent()], [true, 0]);
  it.answers['/api/kits/mine/delete'] = { refused: 502, detail: unsure, state: 'unsure' };
  await it.press('kit:delete');
  await it.settle();
  assert.deepEqual([asks(), sent(), it.text().includes(unsure), it.kit.session.name], [undefined, 1, true, 'Other']);
  // What was saved changes under the question: it was about another state.
  it.kit.remove();
  it.answers['/api/kits/mine/open'] = { ...it.answers['/api/kits/link'], text: 'FILE' };
  await it.kit.saver.load();
  await it.settle();
  assert.deepEqual([asks(), sent()], [undefined, 1]);
  await fileThere(it);
});

test('a delete that failed after the person went back is said before the Kit goes', async (t) => {
  for (const [state, detail] of [['unsure', 'Could not tell whether the Kit was deleted.'], ['changed', 'Changed on GitHub. Not updated.']]) {
    await t.test(state, async (t) => {
      const it = await lintShared(t);
      let end;
      it.answers['/api/kits/mine/delete'] = new Promise((resolve) => { end = resolve; });
      it.kit.remove();
      await it.press('kit:delete');
      await it.press('kits:back');
      end({ refused: 409, detail, state });
      await it.settle();
      await it.settle();
      await it.press('kits:new');
      assert.deepEqual([it.text().includes(detail), it.shown('kit:switch')], [true, true]);
      await it.press('kit:switch');
      assert.equal(it.find('kits:resume'), undefined);
    });
  }
});

test('what a share left to say stands over Clear Kit alone too', async (t) => {
  const it = await readyToShare(t);
  await it.press('kits:link');
  await it.press('kits:back');
  await it.answer({ refused: 502, detail: UNSURE, state: 'unsure' });
  it.answers['/api/clients'] = [{ id: 'claude_code', status: 'not_found' }];
  await it.read(['lint', 'tidy']);
  render(); // as app.js does after a read
  assert.deepEqual([it.text().includes(UNSURE), it.shown('kits:clear'), it.shown('kit:switch')], [true, true, false]);
  // Back, for the tests after this one.
  it.answers['/api/clients'] = [{ id: 'claude_code', status: 'ok' }];
  await it.read(['lint', 'tidy']);
});

test('a warning that comes while the mouse is down on Clear and switch or Clear Kit is shown first, and a fresh press clears', async (t) => {
  const link = 'https://gist.github.com/someone/fedcba9876543210fedc';
  const warnings = [{ refused: 502, detail: UNSURE, state: 'unsure' }, { refused: 502, detail: 'This gist is public or in another account.', state: 'race', link }];
  for (const key of ['kit:switch', 'kits:clear']) {
    for (const warning of warnings) {
      await t.test(`${key}, ${warning.state}`, async (t) => {
        const it = await readyToShare(t);
        await it.press('kits:link');
        await it.press('kits:back');
        if (key === 'kit:switch') await it.press('kits:new');
        else {
          // No client at all, so the page takes up none after the clear.
          it.answers['/api/clients'] = ['claude_code', 'codex', 'cursor'].map((id) => ({ id, status: 'not_found' }));
          await it.read(['lint', 'tidy']);
          render(); // as app.js does after a read
        }
        const { session } = it.kit;
        const told = () => [it.text().includes(warning.detail), it.find('kit:open-gist')?.href, it.shown(key), session.items];
        assert.deepEqual(told(), [false, undefined, true, ['s-lint']]);
        heard.pointerdown({ button: 0 });
        await it.answer(warning);
        heard.pointerup({});
        await it.press(key);
        await it.settle();
        assert.deepEqual(told(), [true, warning.link, true, ['s-lint']]);
        await it.press(key);
        assert.deepEqual([session.items, it.text().includes(warning.detail), it.find('kits:resume')], [[], false, undefined]);
        // Back, for the tests after this one.
        it.answers['/api/clients'] = [{ id: 'claude_code', status: 'ok' }];
        await it.read(['lint', 'tidy']);
      });
    }
  }
});

test('Delete… is not in the menu while the revision of the gist is not known', async (t) => {
  const it = await lintShared(t);
  const rows = async () => {
    const trigger = it.find('kits:more');
    trigger.listeners.click({ detail: 0 });
    await it.settle();
    const names = it.text().filter((words) => ['Open on GitHub', 'Load from GitHub', 'Delete…'].includes(words));
    trigger.listeners.click({ detail: 0 });
    return names;
  };
  assert.equal((await rows()).includes('Delete…'), true);
  it.answers['/api/kits/link'] = { ...it.answers['/api/kits/link'], updated: null, revision: null };
  await it.kit.saver.shareAsNew();
  await it.settle();
  await fileThere(it);
  assert.equal(it.kit.saver.saved.revision, null);
  assert.equal((await rows()).includes('Delete…'), false);
});

test('a lost Share as new keeps a shared Kit with no changes until its line was seen', async (t) => {
  const it = await lintShared(t);
  it.answers['/api/kits/mine/open'] = { refused: 409, detail: 'Kitden cannot update this gist.', state: 'not_ours' };
  it.kit.load();
  await it.settle();
  await fileThere(it);
  assert.equal(it.shown('kits:share-new'), true);
  let lose;
  it.answers['/api/kits/link'] = new Promise((resolve) => { lose = resolve; });
  await it.press('kits:share-new');
  await it.press('kits:back');
  lose({ refused: 502, detail: UNSURE, state: 'unsure' });
  await it.settle();
  await it.settle();
  await fileThere(it);
  assert.equal(cardNote(it.kit), kitDate(it.kit.saver.saved.updated));
  await it.press('kits:new');
  assert.equal(it.text().includes(UNSURE), true);
  await it.press('kit:cancel');
  // Seen: it goes with no question.
  await it.press('kits:new');
  assert.deepEqual([it.text().includes(UNSURE), it.find('kit:switch'), it.kit.session.items], [false, undefined, []]);
});

test('a press that began while its button was off, and the second click of a double click, send nothing', async (t) => {
  const it = await readyToShare(t);
  const sent = () => it.sent.filter(([path]) => path === '/api/kits/link').length;
  const click = async (detail) => {
    it.find('kits:link').listeners.click({ detail });
    await it.settle();
  };
  const down = () => it.find('kits:link').listeners.pointerdown();
  // The file is still being made as the mouse goes down.
  it.kit.session.read();
  updateBuilder(it.kit);
  assert.equal(it.find('kits:link').attributes['aria-disabled'], 'true');
  down();
  await it.kit.session.ask();
  assert.equal(it.find('kits:link').attributes['aria-disabled'], undefined);
  await click(1);
  assert.equal(sent(), 0);
  // A share that ended at once, with no clear end, under a double click.
  down();
  await click(1);
  await it.answer({ refused: 502, detail: UNSURE, state: 'unsure' });
  assert.equal(it.find('kits:link').attributes['aria-disabled'], undefined);
  down();
  await click(2);
  assert.equal(sent(), 1);
  // A click with no start of its own, as a screen reader's.
  await click(0);
  assert.equal(sent(), 2);
  await it.settle();
});

test('only the pressed button is busy', async (t) => {
  const it = await readyToShare(t);
  const busy = () => ['kits:link', 'kits:share-new', 'kits:load'].filter((key) => it.find(key).classList.contains('busy'));
  await it.press('kits:link');
  assert.deepEqual(busy(), ['kits:link']);
  await it.answer({ refused: 409, detail: 'Another GitHub account is signed in. A new Kit will use it.', state: 'account', now: 2 });
  assert.deepEqual([busy(), it.shown('kits:share-new')], [[], true]);
  let end;
  it.answers['/api/kits/link'] = new Promise((resolve) => { end = resolve; });
  await it.press('kits:share-new');
  assert.deepEqual(busy(), ['kits:share-new']);
  end({ refused: 502, detail: 'GitHub did not answer.', state: 'no_answer' });
  await it.settle();
  await it.settle();
  assert.deepEqual(busy(), []);
});

test('the page puts a gist in as text and an address only, and offers no link in the demo', () => {
  const builder = readFileSync(new URL('../../src/kitden/web/static/js/kits-builder.js', import.meta.url), 'utf8');
  assert.ok(!/innerHTML|insertAdjacentHTML|outerHTML/.test(builder));
  assert.match(builder, /link\.hidden = [^;]*data\.demo/);
  assert.match(builder, /open\.href = gistLink\(/);
});
