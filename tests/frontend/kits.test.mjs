import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';

// kits.js: the Kit panel's logic, without a page. The file is read and decoded strictly; each
// change of file, project or client asks the compare route again and an older answer is dropped;
// the route's answers map to the panel's states; a row is drawn from text nodes only; and nothing
// is held once the panel closes.
globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });
delete globalThis.navigator;

// Just enough of a document for el() and icon(): nodes that keep their text and children.
function node(tag) {
  const made = {
    tag, children: [], dataset: {}, attributes: {}, textContent: '', className: '', tabIndex: 0,
    classList: { add(name) { made.className = `${made.className} ${name}`.trim(); } },
    append(...nodes) { made.children.push(...nodes); },
    setAttribute(name, value) { made.attributes[name] = String(value); },
  };
  // Markup would be read as HTML: the module never uses it.
  Object.defineProperty(made, 'innerHTML', { set() { throw new Error('innerHTML was set'); } });
  return made;
}
globalThis.document = { createElement: node, createElementNS: (_, tag) => node(tag) };

const { CHOOSE_PROJECT, FAILED, kitRow, kitSession, kitState, NOT_UTF8, readKitFile, rowsLook, TOO_LARGE } = await import('../../src/kitden/web/static/js/kits.js');

const SOURCE = readFileSync(new URL('../../src/kitden/web/static/js/kits.js', import.meta.url), 'utf8');
const row = (key, name = key) => ({ ordinal: 1, name, kind: 'skill', key, status: `S-${key}`, reason: `R-${key}.` });
const answer = (rows) => ({ ok: true, status: 200, data: { rows } });

// A stand-in route: each ask waits until the test answers it.
function route() {
  const asks = [];
  const post = (url, body) => new Promise((resolve) => asks.push({ url, body, resolve }));
  return { asks, post };
}
const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

test('the file is read as bytes and decoded strictly, its text untouched', async () => {
  const text = '{ "version": 1,\n  "items": [], "items": [] }\n';
  const bytes = new TextEncoder().encode(text);
  assert.deepEqual(await readKitFile(new Blob([bytes])), { text });
  // Bad bytes say so, before anything is sent.
  assert.deepEqual(await readKitFile(new Blob([new Uint8Array([0x7b, 0xff, 0x7d])])), { error: NOT_UTF8 });
  // Over 64 KiB is refused before it is read.
  let read = false;
  const big = { size: 64 * 1024 + 1, arrayBuffer: async () => { read = true; return new ArrayBuffer(0); } };
  assert.deepEqual(await readKitFile(big), { error: TOO_LARGE });
  assert.equal(read, false);
  assert.deepEqual(await readKitFile(new Blob([new Uint8Array(64 * 1024).fill(32)])), { text: ' '.repeat(64 * 1024) });
  assert.equal(await readKitFile(null), null);
});

test('the rows say all here, partial or conflict by their keys', () => {
  assert.equal(rowsLook([row('here'), row('same')]), 'all');
  assert.equal(rowsLook([row('here'), row('missing'), row('review'), row('off'), row('unsure')]), 'partial');
  for (const key of ['source', 'edits', 'copies']) assert.equal(rowsLook([row('here'), row(key)]), 'conflict');
});

test('each answer of the route is one state, in the server words', () => {
  const rows = [row('here'), row('missing')];
  assert.deepEqual(kitState(answer(rows)), { state: 'rows', rows, look: 'partial' });
  // One user error, one message: the page, a 413 and a 422 say the same of a large file.
  assert.deepEqual(kitState({ ok: false, status: 413, data: { detail: 'The request is too large.' } }), { state: 'invalid', message: TOO_LARGE });
  assert.deepEqual(kitState({ ok: false, status: 422, data: { detail: TOO_LARGE } }), { state: 'invalid', message: TOO_LARGE });
  assert.deepEqual(kitState({ ok: false, status: 422, data: { detail: 'The top level repeats a field.' } }), { state: 'invalid', message: 'The top level repeats a field.' });
  // A place the route cannot use says why, as given; trying again cannot help there.
  assert.deepEqual(kitState({ ok: false, status: 409, data: { detail: 'Codex is turned off in Kitden.' } }), { state: 'failed', message: 'Codex is turned off in Kitden.', again: false });
  assert.deepEqual(kitState({ ok: false, status: 500, data: null }), { state: 'failed', message: FAILED });
  assert.equal(kitState(null).state, 'failed');
  assert.match(kitState({ ok: false, status: 0, data: null }).message, /not running/);
});

test('no request goes before a project is picked, and the body is the text as read', async () => {
  const views = [];
  const { asks, post } = route();
  const session = kitSession({ show: (view) => views.push(view), post });
  await session.target({ project: '', client: 'codex' });
  await session.file({ text: ' {"version":1} ' });
  assert.deepEqual(views, [{ state: 'choose', message: CHOOSE_PROJECT }]);
  assert.equal(asks.length, 0);
  session.target({ project: 'p1' });
  assert.deepEqual(asks.map((a) => [a.url, a.body]), [['/api/kits/compare', { project: 'p1', client: 'codex', text: ' {"version":1} ' }]]);
  assert.deepEqual(views.at(-1), { state: 'loading' });
  asks[0].resolve(answer([row('here')]));
  await settle();
  assert.deepEqual(views.at(-1), { state: 'rows', rows: [row('here')], look: 'all' });
});

test('an answer for a file, project or client that was replaced is dropped', async () => {
  const views = [];
  const { asks, post } = route();
  const session = kitSession({ show: (view) => views.push(view), post });
  session.target({ project: 'p1', client: 'codex' });
  session.file({ text: 'one' });
  session.target({ client: 'claude_code' });
  session.target({ project: 'p2' });
  session.file({ text: 'two' });
  assert.deepEqual(asks.map((a) => a.body), [
    { project: 'p1', client: 'codex', text: 'one' },
    { project: 'p1', client: 'claude_code', text: 'one' },
    { project: 'p2', client: 'claude_code', text: 'one' },
    { project: 'p2', client: 'claude_code', text: 'two' },
  ]);
  // The newest answers first, then the older ones late: only the newest is shown.
  asks[3].resolve(answer([row('missing', 'newest')]));
  await settle();
  for (const ask of asks.slice(0, 3)) ask.resolve(answer([row('here', 'old')]));
  await settle();
  const shown = views.filter((v) => v.state === 'rows');
  assert.deepEqual(shown.map((v) => v.rows[0].name), ['newest']);
});

test('an invalid file replaces the rows and asks nothing until another file comes', async () => {
  const views = [];
  const { asks, post } = route();
  const session = kitSession({ show: (view) => views.push(view), post });
  session.target({ project: 'p1', client: 'codex' });
  session.file({ text: 'one' });
  await session.file({ error: TOO_LARGE });
  asks[0].resolve(answer([row('here')]));
  await settle();
  assert.deepEqual(views.at(-1), { state: 'invalid', message: TOO_LARGE });
  await session.target({ client: 'cursor' });
  assert.equal(asks.length, 1);
});

test('a read of the setup after the rows were asked marks them stale; Compare again asks', async () => {
  const views = [];
  const { asks, post } = route();
  let clock = 10;
  const session = kitSession({ show: (view) => views.push(view), post, now: () => clock });
  session.target({ project: 'p1', client: 'codex' });
  session.file({ text: 'one' });
  asks[0].resolve(answer([row('here')]));
  await settle();
  // A read that began before the ask changes nothing.
  session.read(5);
  assert.equal(views.at(-1).stale, undefined);
  session.read(20);
  assert.deepEqual(views.at(-1), { state: 'rows', rows: [row('here')], look: 'all', stale: true });
  clock = 30;
  session.ask();
  assert.equal(asks.length, 2);
  assert.deepEqual(asks[1].body, asks[0].body);
});

test('a read of the setup that began while the rows were asked marks them stale when they come', async () => {
  const views = [];
  const { asks, post } = route();
  let clock = 10;
  const session = kitSession({ show: (view) => views.push(view), post, now: () => clock });
  session.target({ project: 'p1', client: 'codex' });
  session.file({ text: 'one' });
  assert.deepEqual(views.at(-1), { state: 'loading' });
  // One that began before the ask changes nothing; one that began after it does.
  session.read(5);
  asks[0].resolve(answer([row('here')]));
  await settle();
  assert.equal(views.at(-1).stale, undefined);
  clock = 30;
  session.ask();
  session.read(40);
  asks[1].resolve(answer([row('here')]));
  await settle();
  assert.deepEqual(views.at(-1), { state: 'rows', rows: [row('here')], look: 'all', stale: true });
  // Compare again: a fresh answer, not stale.
  clock = 50;
  session.ask();
  asks[2].resolve(answer([row('here')]));
  await settle();
  assert.equal(views.at(-1).stale, undefined);
});

test('closing drops the text: nothing answers after it', async () => {
  const views = [];
  const { asks, post } = route();
  const session = kitSession({ show: (view) => views.push(view), post });
  session.target({ project: 'p1', client: 'codex' });
  session.file({ text: 'secret-kit-text' });
  assert.equal(session.held, true);
  session.drop();
  assert.equal(session.held, false);
  const before = views.length;
  asks[0].resolve(answer([row('here')]));
  await settle();
  session.read(1e9);
  await session.ask();
  assert.equal(views.length, before);
  assert.equal(asks.length, 1);
});

test('a row is drawn from text nodes only, in the server words', () => {
  const name = '<img src=x onerror=alert(1)>';
  const node = kitRow({ ordinal: 1, name, kind: 'plugin', key: 'copies', status: 'Multiple copies', reason: 'More than one skill here has this name.' });
  assert.equal(node.attributes.role, 'listitem');
  const [tile, words, status] = node.children;
  assert.equal(tile.children[0].dataset.icon, 'puzzle');
  assert.deepEqual(words.children.map((n) => n.textContent), [name, 'Plugin · More than one skill here has this name.']);
  assert.deepEqual([status.textContent, status.className], ['Multiple copies', 'st warn']);
  assert.ok(kitRow(row('here')).className.includes('done'));
  assert.equal(kitRow(row('missing')).children[2].className, 'st');
  assert.equal(kitRow({ ...row('access'), kind: 'mcp' }).children[1].children[1].textContent, 'MCP server · R-access.');
});

test('nothing about the Kit is kept: no storage, address or history, no markup, no file name', () => {
  for (const word of ['localStorage', 'sessionStorage', 'history', 'location', 'setState', 'innerHTML', 'insertAdjacentHTML', 'file.name', 'JSON.parse', 'JSON.stringify']) {
    assert.ok(!SOURCE.includes(word), word);
  }
});
