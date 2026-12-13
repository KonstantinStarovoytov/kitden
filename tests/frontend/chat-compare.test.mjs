import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';

// Compare with… (chat-compare.js): the one request, what the panel shows for each answer, and the
// guard that drops an answer the page no longer waits for. The answers are shaped as
// GET /api/context/compare gives them (views/chat_compare.py Comparison), with made-up ids.

// A small element: text goes in only as textContent; there is no innerHTML here at all.
const walk = (root) => root.children.flatMap((n) => [n, ...walk(n)]);
const text = (root) => (root.children.length ? root.children.map(text).join('') : root.textContent);
function element(tagName) {
  const attributes = new Map();
  const node = {
    tagName, children: [], parentNode: null, textContent: '', hidden: false, dataset: {}, listeners: {}, className: '',
    setAttribute(name, value) { attributes.set(name, String(value)); },
    getAttribute: (name) => (attributes.has(name) ? attributes.get(name) : null),
    append(...nodes) {
      for (const n of nodes) {
        const child = typeof n === 'string' ? Object.assign(element('#text'), { textContent: n }) : n;
        child.parentNode = node;
        node.children.push(child);
      }
    },
    replaceChildren(...nodes) { node.children = []; node.append(...nodes); },
    addEventListener(type, fn) { (node.listeners[type] ||= []).push(fn); },
    click() { for (const fn of node.listeners.click || []) fn({ target: node }); },
  };
  return node;
}
globalThis.document = { createElement: (tag) => element(tag.toUpperCase()), createElementNS: (ns, tag) => element(tag) };

const cc = await import('../../src/kitden/web/static/js/chat-compare.js');
const { COMPARE, canCompare, compareAsker, compareCard, compareUrl, otherChats, sidesOf, unavailableCard } = cc;

const FULL = { word: 'Full description', reason: null };
const NAME = { word: 'Name only', reason: null };
const side = (chat, date, extra = {}) => ({ chat, date, started_by: null, model: 'Opus 5.5', window: null, ...extra });
const row = (name, left, right, result) => ({ name, left, right, result });

// examples/chat-cases.json, "Four changed descriptions": 20 skills in full, then 16 in full and
// four by name only.
function twenty() {
  const rows = [];
  for (let n = 0; n < 20; n += 1) {
    const name = `s${String(n).padStart(2, '0')}`;
    rows.push(n < 16 ? row(name, FULL, FULL, 'unchanged') : row(name, FULL, NAME, 'changed'));
  }
  return {
    client: 'claude_code', left: side('old', 'Nov 5, 10:00'), right: side('new', 'Nov 10, 10:00'), rows,
    changed: 4, unchanged: 16, unknown: 0, lost: false, model_differs: false, window_differs: false, earlier: 'left',
  };
}
function mixed() {
  return {
    ...twenty(),
    rows: [
      row('a', FULL, FULL, 'unchanged'),
      row('b', FULL, NAME, 'changed'),
      row('c', { word: 'Unknown', reason: 'File changed since' }, FULL, 'unknown'),
      row('d', FULL, { word: 'Unknown', reason: 'List may be incomplete' }, 'unknown'),
    ],
    changed: 1, unchanged: 1, unknown: 2,
  };
}
const byClass = (root, name) => walk(root).filter((n) => String(n.className).split(' ').includes(name));
const bodyRows = (card) => walk(card.list).filter((n) => n.getAttribute('role') === 'row' && !String(n.className).includes('cmp-head'));
const names = (card) => bodyRows(card).map((r) => text(r.children[0]));
const buttonNamed = (card, words) => walk(card.list).find((n) => n.tagName === 'BUTTON' && text(n) === words);

test('the one request asks for the client, the project and the two chats, nothing else', () => {
  assert.equal(
    compareUrl({ client: 'claude_code', project: 'p1a2', left: 'old', right: 'new' }),
    '/api/context/compare?client=claude_code&project=p1a2&left=old&right=new',
  );
  assert.equal(compareUrl({ client: 'codex', project: 'x y', left: 'rollout-a', right: 'rollout-b' }), '/api/context/compare?client=codex&project=x%20y&left=rollout-a&right=rollout-b');
});

test('the control shows only for a read client, a shown chat and the one project it belongs to', () => {
  const card = { client: 'claude_code', chat: { id: 'new' }, chat_project: 'p1' };
  assert.equal(canCompare(card), true);
  assert.equal(canCompare({ ...card, client: 'codex' }), true);
  assert.equal(canCompare({ client: 'cursor', chat: null, chat_project: 'p1' }), false);
  // No known project for the shown chat (another folder's chat for a picked project, or a folder
  // Kitden does not know): no control, also in All projects.
  assert.equal(canCompare({ ...card, chat_project: null }), false);
  assert.equal(canCompare({ client: 'claude_code', chat: { id: 'new' } }), false);
  assert.equal(canCompare({ ...card, chat: null }), false);
  assert.equal(canCompare({ ...card, elsewhere: 'Another folder’s chat.' }), false);
});

test('the chats to compare with are the menu rows less the chat shown', () => {
  const rows = [{ id: 'new', default: true }, { id: 'old' }, { id: 'older' }];
  assert.deepEqual(otherChats(rows, 'new').map((r) => r.id), ['old', 'older']);
  assert.deepEqual(otherChats([{ id: 'new' }], 'new'), []);
  assert.equal(cc.needsTwo('codex'), 'Needs two Codex chats in this project.');
});

test('twenty then sixteen: four changed rows, the other sixteen only with Show all', () => {
  const card = compareCard(twenty());
  assert.equal(card.kind, 'Compare');
  assert.equal(card.title, 'Claude Code');
  assert.deepEqual(names(card), ['s16', 's17', 's18', 's19']);
  assert.equal(text(byClass(card.list, 'cmp-counts')[0]), '4 changed');
  assert.deepEqual(bodyRows(card)[3].children.slice(1).map((c) => text(byClass(c, 'cmp-word')[0])), ['Full description', 'Name only']);
  const all = buttonNamed(card, 'Show all');
  assert.equal(all.getAttribute('aria-pressed'), 'false');
  all.click();
  assert.equal(all.getAttribute('aria-pressed'), 'true');
  assert.equal(bodyRows(card).length, 20);
  all.click();
  assert.equal(bodyRows(card).length, 4);
  // Something changed: no sentence over the rows.
  assert.equal(byClass(card.list, 'cmp-verdict').length, 0);
});

test('the two columns have names, and each cell says its side for a narrow screen', () => {
  const card = compareCard(twenty());
  const table = walk(card.list).find((n) => n.getAttribute('role') === 'table');
  assert.equal(table.getAttribute('aria-label'), 'Compare');
  const head = walk(table).find((n) => n.getAttribute('role') === 'row');
  assert.deepEqual(head.children.map((c) => [c.getAttribute('role'), text(c)]), [['columnheader', 'Skill'], ['columnheader', 'Earlier'], ['columnheader', 'Later']]);
  const cells = bodyRows(card)[0].children;
  assert.equal(cells[0].getAttribute('role'), 'rowheader');
  assert.deepEqual(cells.slice(1).map((c) => [c.getAttribute('role'), text(c)]), [['cell', 'Earlier: Full description'], ['cell', 'Later: Name only']]);
});

test('the unknown rows are behind their count, each with its own reason', () => {
  const card = compareCard(mixed());
  assert.deepEqual(names(card), ['b']);
  const count = buttonNamed(card, '2 unknown');
  assert.equal(text(byClass(card.list, 'cmp-counts')[0]), '1 changed · 2 unknown');
  assert.equal(count.getAttribute('aria-expanded'), 'false');
  // It names the rows it shows or hides.
  const table = walk(card.list).find((n) => n.getAttribute('role') === 'table');
  assert.ok(table.id);
  assert.equal(count.getAttribute('aria-controls'), table.id);
  count.click();
  assert.equal(count.getAttribute('aria-expanded'), 'true');
  assert.deepEqual(names(card), ['b', 'c', 'd']);
  assert.deepEqual(byClass(card.list, 'cmp-why').map(text), ['File changed since', 'List may be incomplete']);
  buttonNamed(card, 'Show all').click();
  assert.deepEqual(names(card), ['a', 'b', 'c', 'd']);
});

test('nothing changed and nothing unknown: the same form, and no rows until Show all', () => {
  const same = { ...twenty(), rows: twenty().rows.slice(0, 16), changed: 0, unchanged: 16 };
  const card = compareCard(same);
  assert.equal(text(byClass(card.list, 'cmp-verdict')[0]), 'The same skills appeared in the same form.');
  assert.equal(bodyRows(card).length, 0);
  assert.equal(walk(card.list).find((n) => n.getAttribute('role') === 'table').hidden, true);
  buttonNamed(card, 'Show all').click();
  assert.equal(bodyRows(card).length, 16);
});

test('a list that lost lines Kitden could not read: never the same form', () => {
  const same = { ...twenty(), rows: twenty().rows.slice(0, 16), changed: 0, unchanged: 16, lost: true };
  const card = compareCard(same);
  assert.equal(text(byClass(card.list, 'cmp-verdict')[0]), 'No confirmed changes');
});

test('unknowns and no confirmed change: say so, with the rows that could not be checked', () => {
  const answer = { ...mixed(), rows: mixed().rows.filter((r) => r.result !== 'changed'), changed: 0 };
  const card = compareCard(answer);
  assert.equal(text(byClass(card.list, 'cmp-verdict')[0]), 'No confirmed changes');
  assert.deepEqual(names(card), ['c', 'd']);
  assert.equal(text(byClass(card.list, 'cmp-counts')[0]), '0 changed · 2 unknown');
  assert.equal(buttonNamed(card, '2 unknown'), undefined);
});

test('order known: the earlier chat on the left as Earlier; not known: only the two dates', () => {
  // The chat shown (right) is the earlier one: it goes first.
  const swapped = { ...twenty(), earlier: 'right' };
  let sides = sidesOf(swapped);
  assert.deepEqual(sides.map((s) => [s.key, s.name]), [['right', 'Earlier'], ['left', 'Later']]);
  let card = compareCard(swapped);
  assert.deepEqual(card.facts, [{ label: 'Earlier', value: 'Nov 10, 10:00 · Opus 5.5' }, { label: 'Later', value: 'Nov 5, 10:00 · Opus 5.5' }]);
  assert.deepEqual(bodyRows(card)[0].children.slice(1).map((c) => text(byClass(c, 'cmp-word')[0])), ['Name only', 'Full description']);
  const unknown = { ...twenty(), earlier: null };
  sides = sidesOf(unknown);
  assert.deepEqual(sides.map((s) => s.name), ['Nov 5, 10:00', 'Nov 10, 10:00']);
  card = compareCard(unknown);
  const all = `${card.facts.map((f) => f.label + f.value).join(' ')} ${text(card.list)}`;
  assert.doesNotMatch(all, /Earlier|Later|before|after/i);
});

test('model and who started it are said when known, no window number, with a note when they differ', () => {
  const answer = {
    ...twenty(), client: 'codex',
    left: side('rollout-a', 'Nov 5, 10:00', { model: 'gpt-6-astra', window: 258400, started_by: 'script' }),
    right: side('rollout-b', 'Nov 10, 10:00', { model: 'gpt-6-luna', window: 1000000 }),
    model_differs: true, window_differs: true,
  };
  const card = compareCard(answer);
  assert.equal(card.title, 'Codex');
  assert.deepEqual(card.facts.map((f) => f.value), ['Nov 5, 10:00 · gpt-6-astra · run by a script', 'Nov 10, 10:00 · gpt-6-luna']);
  assert.equal(text(byClass(card.list, 'cmp-note')[0]), 'Models and windows differ.');
  assert.equal(text(byClass(compareCard({ ...answer, window_differs: false }).list, 'cmp-note')[0]), 'Models differ.');
  assert.equal(text(byClass(compareCard({ ...answer, model_differs: false }).list, 'cmp-note')[0]), 'Windows differ.');
  assert.equal(byClass(compareCard(twenty()).list, 'cmp-note').length, 0);
  // No model known: only the date.
  assert.equal(sidesOf({ ...twenty(), left: side('a', 'Nov 5, 10:00', { model: null }) })[0].line, 'Nov 5, 10:00');
});

test('a pair that cannot be compared: the server reason as the title, and Compare with… again', () => {
  let again = 0;
  const card = unavailableCard({ detail: 'Chat not found in this project' }, 'claude_code', () => { again += 1; });
  assert.equal(card.title, 'Chat not found in this project');
  assert.equal(card.kind, 'Compare');
  assert.deepEqual(card.actions.map((a) => a.label), ['Compare with…']);
  card.actions[0].run();
  assert.equal(again, 1);
});

test('every word from the server goes in as text', () => {
  const odd = '<img src=x onerror=alert(1)>';
  const answer = { ...twenty(), left: side('old', odd), rows: [row(odd, { word: 'Unknown', reason: odd }, NAME, 'unknown')], changed: 0, unchanged: 0, unknown: 1 };
  const card = compareCard(answer);
  assert.equal(names(card)[0], odd);
  assert.equal(text(byClass(card.list, 'cmp-why')[0]), odd);
  // The module never builds markup, keeps nothing and writes no address.
  for (const file of ['chat-compare.js', 'context.js']) {
    const source = readFileSync(new URL(`../../src/kitden/web/static/js/${file}`, import.meta.url), 'utf8');
    for (const banned of ['innerHTML', 'outerHTML', 'insertAdjacentHTML', 'localStorage', 'sessionStorage', 'history.', 'pushState', 'replaceState', 'document.cookie']) {
      assert.equal(source.includes(banned), false, `${file}: ${banned}`);
    }
  }
});

// The guard: an answer is drawn only while the page is where it was asked and no newer comparison
// was asked. `scene` stands for the client, project, chat, last reload and panel of context.js.
function held() {
  const waits = [];
  const read = (url) => new Promise((done) => waits.push({ url, done }));
  return { waits, read };
}

const tick = () => new Promise((done) => setTimeout(done, 0));
const PAIR = { client: 'claude_code', project: 'p1', left: 'old', right: 'new' };
const URL1 = '/api/context/compare?client=claude_code&project=p1&left=old&right=new';
function asking(now = ['claude_code', 'p1', '', ''], at = { reload: 1 }) {
  const { waits, read } = held();
  const shown = [];
  const asker = compareAsker({ read, place: () => [...now], reload: () => at.reload, show: (got) => shown.push(got) });
  return { waits, shown, asker, now, at };
}

test('one request per pick, drawn when the page is still where it was asked', async () => {
  const { waits, shown, asker } = asking();
  const going = asker.ask(PAIR);
  assert.deepEqual(waits.map((w) => w.url), [URL1]);
  waits[0].done({ ok: true, status: 200, data: twenty() });
  assert.equal(await going, true);
  assert.equal(shown.length, 1);
});

test('an answer after a client, project or chat change or a close is dropped, with no second ask', async () => {
  for (const change of [0, 1, 2, 3]) {
    const { waits, shown, asker, now, at } = asking();
    const going = asker.ask(PAIR);
    // 0 another client, 1 another project, 2 another chat, 3 the panel shows something else
    // (or closed). A rescan at the same time changes nothing: the place went first.
    now[change] = 'other';
    at.reload = 2;
    waits[0].done({ ok: true, status: 200, data: twenty() });
    assert.equal(await going, false, `change ${change}`);
    assert.equal(shown.length, 0);
    assert.equal(waits.length, 1, `change ${change}: no second request`);
  }
});

test('a rescan between the pick and its answer: the same pair is asked once more and shown', async () => {
  const { waits, shown, asker, at } = asking();
  const going = asker.ask(PAIR);
  at.reload = 2;
  waits[0].done({ ok: true, status: 200, data: { ...twenty(), right: side('stale', 'Nov 1') } });
  await tick();
  assert.deepEqual(waits.map((w) => w.url), [URL1, URL1]);
  waits[1].done({ ok: true, status: 200, data: twenty() });
  assert.equal(await going, true);
  assert.deepEqual(shown.map((got) => got.data.right.chat), ['new']);
});

test('a second rescan during the second wait drops the answer', async () => {
  const { waits, shown, asker, at } = asking();
  const going = asker.ask(PAIR);
  at.reload = 2;
  waits[0].done({ ok: true, status: 200, data: twenty() });
  await tick();
  at.reload = 3;
  waits[1].done({ ok: true, status: 200, data: twenty() });
  assert.equal(await going, false);
  assert.equal(shown.length, 0);
  assert.equal(waits.length, 2);
});

test('a rescan then a client, project or chat change during the second wait: dropped', async () => {
  const { waits, shown, asker, now, at } = asking();
  const going = asker.ask(PAIR);
  at.reload = 2;
  waits[0].done({ ok: true, status: 200, data: twenty() });
  await tick();
  now[0] = 'codex';
  waits[1].done({ ok: true, status: 200, data: twenty() });
  assert.equal(await going, false);
  assert.equal(shown.length, 0);
});

test('out of order: an older answer that comes last is dropped; drop() drops one on its way', async () => {
  const { waits, shown, asker } = asking();
  const first = asker.ask({ ...PAIR, right: 'one' });
  const second = asker.ask({ ...PAIR, right: 'two' });
  waits[1].done({ ok: true, status: 200, data: { ...twenty(), right: side('two', 'Nov 11') } });
  waits[0].done({ ok: true, status: 200, data: { ...twenty(), right: side('one', 'Nov 10') } });
  assert.deepEqual([await first, await second], [false, true]);
  assert.deepEqual(shown.map((got) => got.data.right.chat), ['two']);
  const third = asker.ask({ ...PAIR, right: 'three' });
  asker.drop();
  waits[2].done({ ok: true, status: 200, data: twenty() });
  assert.equal(await third, false);
  assert.equal(shown.length, 1);
});

test('the words fixed by the plan', () => {
  assert.equal(COMPARE.button, 'Compare with…');
  assert.equal(COMPARE.showAll, 'Show all');
  assert.equal(COMPARE.same, 'The same skills appeared in the same form.');
  assert.equal(COMPARE.none, 'No confirmed changes');
});
