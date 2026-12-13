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

const { CHOOSE_PROJECT, CONFLICT, FAILED, KIT_MAX, kitRow, kitSession, kitState, NOT_UTF8, PRESENT, readKitFile, rowsLook, TOO_LARGE, WARN } = await import('../../src/kitden/web/static/js/kits.js');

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
  // A byte order mark is kept, so the server's parser refuses the file as it would any other way.
  const marked = new Uint8Array([0xef, 0xbb, 0xbf, ...new TextEncoder().encode('{}')]);
  assert.deepEqual(await readKitFile(new Blob([marked])), { text: '\uFEFF{}' });
});

test('the limit, the words and the status keys are the server ones', () => {
  const kits = readFileSync(new URL('../../src/kitden/kits.py', import.meta.url), 'utf8');
  const words = readFileSync(new URL('../../src/kitden/views/words.py', import.meta.url), 'utf8');
  assert.match(kits, new RegExp(`^MAX_BYTES = ${KIT_MAX / 1024} \\* 1024$`, 'm'));
  for (const said of [TOO_LARGE, NOT_UTF8]) assert.ok(kits.includes(`KitError("${said}")`), said);
  const keys = words.slice(words.indexOf('KIT_STATUS'), words.indexOf('KIT_REASON'));
  for (const key of new Set([...PRESENT, ...CONFLICT, ...WARN])) assert.ok(keys.includes(`"${key}": `), key);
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

// Share setup… (kit-share.js): the sender's half. Items start unticked; the request holds ids
// only; what is shared and left out is drawn from text nodes; any change drops the document; the
// yes to contact GitHub is its own ask; the download is the server's text.
const SHARE_SOURCE = readFileSync(new URL('../../src/kitden/web/static/js/kit-share.js', import.meta.url), 'utf8');
const { GITHUB, githubNotice, kitBlob, kitFields, KIT_FILE, NO_ITEMS, NOT_LISTED, saveKit, shareItems, shareRow, shareSession, shareState } = await import('../../src/kitden/web/static/js/kit-share.js');

const KIT = '{\n  "version": 1,\n  "items": [\n    {\n      "kind": "skill",\n      "name": "review",\n      "repo": "demo-owner/review-skills",\n      "commit": "c0ffee0000000000000000000000000000000000",\n      "path": "skills/review"\n    }\n  ]\n}\n';
const MAP = {
  groups: [
    { items: [
      { kind: 'plugin', name: 'team-tools', by: { claude_code: 'on', codex: 'on' }, items: { claude_code: ['p0000000000000a1'], codex: ['p0000000000000b1'] } },
      { kind: 'hook', name: 'on-save', by: { claude_code: 'on' }, items: { claude_code: ['h0000000000000a1'] } },
    ] },
    { items: [
      { kind: 'skill', name: 'review', by: { claude_code: 'on' }, items: { claude_code: ['s0000000000000a1', 's0000000000000a2'] } },
      { kind: 'skill', name: 'lint', by: { claude_code: 'off' }, items: { claude_code: ['s0000000000000a3'] } },
      { kind: 'skill', name: 'private', by: { claude_code: 'on' }, items: { claude_code: ['s0000000000000a4'] } },
    ] },
  ],
};
const ids = { plugin: 'p0000000000000a1', review: 's0000000000000a1', private: 's0000000000000a4' };
const made = (data, status = 200) => ({ ok: status === 200, status, data });

// A session on a stand-in route and map read: each ask waits until the test answers it.
function sharing(map = MAP) {
  const views = [];
  const { asks, post } = route();
  const reads = [];
  const list = (project) => { reads.push(project); return Promise.resolve(map); };
  let clock = 10;
  const session = shareSession({ show: (view) => views.push(view), post, list, now: () => clock });
  return { views, asks, reads, session, at: (time) => { clock = time; } };
}

test('the items to share are what the client loads here, once each, plugins and skills only', () => {
  assert.deepEqual(shareItems(MAP, 'claude_code'), [
    { id: ids.plugin, kind: 'plugin', name: 'team-tools' },
    { id: ids.review, kind: 'skill', name: 'review' },
    { id: ids.private, kind: 'skill', name: 'private' },
  ]);
  assert.deepEqual(shareItems(MAP, 'codex').map((item) => item.id), ['p0000000000000b1']);
  assert.deepEqual(shareItems(null, 'codex'), []);
});

test('the selection starts empty, and nothing is asked until an item is ticked', async () => {
  const { views, asks, reads, session } = sharing();
  await session.target({ project: '', client: 'claude_code' });
  assert.deepEqual(views.at(-1), { state: 'choose', message: CHOOSE_PROJECT });
  assert.deepEqual(reads, []);
  await session.target({ project: 'p1' });
  assert.deepEqual(reads, ['p1']);
  assert.deepEqual(views.at(-1).picked, []);
  assert.equal(views.at(-1).state, 'pick');
  await session.ask();
  assert.equal(asks.length, 0);
  // No items here, or no map: said so.
  const empty = sharing({ groups: [] });
  await empty.session.target({ project: 'p1', client: 'claude_code' });
  assert.deepEqual(empty.views.at(-1), { state: 'empty', message: NO_ITEMS });
  const seen = [];
  await shareSession({ show: (v) => seen.push(v), list: () => Promise.reject(new Error('no')) }).target({ project: 'p1', client: 'codex' });
  assert.deepEqual(seen.at(-1), { state: 'unlisted', message: NOT_LISTED });
});

test('the request holds ids only: the items, the picked catalog results, and a yes to download', async () => {
  const { asks, session } = sharing();
  await session.target({ project: 'p1', client: 'claude_code' });
  session.toggle(ids.review);
  session.toggle(ids.plugin);
  session.toggle('not-an-item-here');
  session.ask();
  assert.deepEqual(asks.map((a) => [a.url, a.body]), [['/api/kits/export', { project: 'p1', client: 'claude_code', items: [ids.review, ids.plugin] }]]);
  session.choose(ids.plugin, 'c'.repeat(24));
  assert.deepEqual(asks[1].body, { project: 'p1', client: 'claude_code', items: [ids.review, ids.plugin], chosen: { [ids.plugin]: 'c'.repeat(24) } });
  // The yes after the GitHub notice is its own ask; the next ask has no yes.
  session.fetch();
  assert.equal(asks[2].body.download, true);
  session.ask();
  assert.equal('download' in asks[3].body, false);
  // An unticked item takes its picked result with it.
  session.toggle(ids.plugin);
  session.ask();
  assert.deepEqual(asks[4].body, { project: 'p1', client: 'claude_code', items: [ids.review] });
  for (const ask of asks) for (const value of Object.values(ask.body.chosen || {})) assert.match(value, /^[0-9a-f]{24}$/);
});

test('each answer of the export route is one state, in the server words', () => {
  const excluded = [{ item: ids.private, reason: 'No public reference', download: false, pick: true }];
  assert.deepEqual(shareState(made({ kit: KIT, shared: [{ item: ids.review, label: null }], excluded })), { state: 'doc', kit: KIT, shared: [{ item: ids.review, label: null }], excluded });
  assert.deepEqual(shareState(made({ detail: 'None of these items can be shared.', excluded }, 422)), { state: 'none', message: 'None of these items can be shared.', excluded });
  assert.deepEqual(shareState(made({ detail: 'Codex is turned off in Kitden.' }, 409)), { state: 'failed', message: 'Codex is turned off in Kitden.', again: false });
  assert.deepEqual(shareState(made({ detail: 'Choose 1 to 50 items to share.' }, 400)), { state: 'failed', message: 'Choose 1 to 50 items to share.' });
  assert.equal(shareState(null).state, 'failed');
});

test('a tick, Back, another project or client, or a newer ask drops the document; an older answer is dropped', async () => {
  const { views, asks, reads, session } = sharing();
  await session.target({ project: 'p1', client: 'claude_code' });
  session.toggle(ids.review);
  session.ask();
  asks[0].resolve(made({ kit: KIT, shared: [{ item: ids.review, label: null }], excluded: [] }));
  await settle();
  assert.equal(session.kit, KIT);
  // A tick: no document, and the answer to the old ask is not shown.
  session.ask();
  session.toggle(ids.private);
  assert.equal(session.kit, null);
  asks[1].resolve(made({ kit: 'old', shared: [], excluded: [] }));
  await settle();
  assert.equal(session.kit, null);
  assert.ok(!views.some((view) => view.kit === 'old'));
  // Back drops it too.
  session.ask();
  asks[2].resolve(made({ kit: KIT, shared: [], excluded: [] }));
  await settle();
  session.back();
  assert.equal(session.kit, null);
  // Another client reads the items again and unticks them all.
  await session.target({ client: 'codex' });
  assert.deepEqual(reads, ['p1', 'p1']);
  assert.deepEqual(views.at(-1).picked, []);
  assert.equal(session.kit, null);
});

test('a read of the setup after the ask makes the document stale: it is not downloaded', async () => {
  const { views, asks, session, at } = sharing();
  await session.target({ project: 'p1', client: 'claude_code' });
  session.toggle(ids.review);
  session.ask();
  asks[0].resolve(made({ kit: KIT, shared: [{ item: ids.review, label: null }], excluded: [] }));
  await settle();
  session.read(5);
  assert.equal(session.kit, KIT);
  session.read(20);
  assert.equal(views.at(-1).stale, true);
  assert.equal(session.kit, null);
  // One that began while it was asked: stale when it comes.
  at(30);
  session.ask();
  session.read(40);
  asks[1].resolve(made({ kit: KIT, shared: [], excluded: [] }));
  await settle();
  assert.equal(views.at(-1).stale, true);
  assert.equal(session.kit, null);
  // Asked again after it: fresh.
  at(50);
  session.ask();
  asks[2].resolve(made({ kit: KIT, shared: [], excluded: [] }));
  await settle();
  assert.equal(session.kit, KIT);
  // Closing drops everything: nothing answers after it.
  session.ask();
  session.drop();
  const before = views.length;
  asks[3].resolve(made({ kit: KIT, shared: [], excluded: [] }));
  await settle();
  assert.equal(views.length, before);
  assert.equal(session.kit, null);
});

test('what is shared and left out is drawn from text nodes, in the server words', () => {
  const name = '<img src=x onerror=alert(1)>';
  const row = shareRow({ id: ids.review, kind: 'skill', name }, 'Matches this public copy');
  assert.equal(row.attributes.role, 'listitem');
  const [tile, words] = row.children;
  assert.equal(tile.children[0].dataset.icon, 'sparkles');
  assert.deepEqual(words.children.map((n) => n.textContent), [name, 'Skill · Matches this public copy']);
  assert.equal(shareRow({ id: ids.plugin, kind: 'plugin', name: 'team-tools' }, null).children[1].children[1].textContent, 'Plugin');
  assert.equal(shareRow({ id: ids.private, kind: 'skill', name: 'private' }, 'No public reference').children[1].children[1].textContent, 'Skill · No public reference');
  // The fields the file holds, read from the server's text for showing.
  assert.deepEqual(kitFields(KIT), [{ title: 'review', path: 'demo-owner/review-skills', key: 'c0ffee0000000000000000000000000000000000', summary: 'skills/review' }]);
  assert.deepEqual(kitFields('not json'), []);
});

test('choosing again replaces the earlier pick for that item', async () => {
  const { asks, session } = sharing();
  await session.target({ project: 'p1', client: 'claude_code' });
  session.toggle(ids.review);
  session.choose(ids.review, 'a'.repeat(24));
  session.choose(ids.review, 'b'.repeat(24));
  assert.deepEqual(asks.map((a) => a.body.chosen), [{ [ids.review]: 'a'.repeat(24) }, { [ids.review]: 'b'.repeat(24) }]);
});

test('the page says Kitden will contact GitHub before the button that lets it, and never in the demo', () => {
  // The notice is drawn before its button, and only a row the server marks gets them; the same
  // for Choose a public copy…, whose rows the server marks `pick`.
  assert.ok(SHARE_SOURCE.includes('github, getCopy'));
  assert.ok(SHARE_SOURCE.includes('row.download'));
  assert.match(SHARE_SOURCE, /const offers = \(row\) => !data\.demo && row\.pick === true;/);
});

test('the GitHub notice is true for one copy and for several', () => {
  assert.equal(githubNotice(1), GITHUB);
  assert.equal(githubNotice(1), 'Kitden will contact GitHub to download the public copy.');
  assert.equal(githubNotice(3), 'Kitden will contact GitHub to download the public copies.');
});

test('the download is the server text, byte for byte, as kitden-kit.json', async () => {
  assert.equal(await kitBlob(KIT).text(), KIT);
  assert.deepEqual(new Uint8Array(await kitBlob(KIT).arrayBuffer()), new TextEncoder().encode(KIT));
  const saved = [];
  const realURL = globalThis.URL;
  globalThis.URL = { createObjectURL: (blob) => { saved.push(blob); return 'blob:kit'; }, revokeObjectURL: () => {} };
  const clicked = [];
  const body = [];
  const realCreate = document.createElement;
  document.createElement = (tag) => Object.assign(node(tag), { click() { clicked.push(this.download); }, remove() {} });
  document.body = { append: (n) => body.push(n) };
  try {
    saveKit(KIT);
  } finally {
    document.createElement = realCreate;
    globalThis.URL = realURL;
  }
  assert.deepEqual(clicked, [KIT_FILE]);
  assert.equal(KIT_FILE, 'kitden-kit.json');
  assert.equal(body[0].href, 'blob:kit');
  assert.equal(await saved[0].text(), KIT);
});

test('nothing about the share is kept: no storage, address or history, no markup', () => {
  for (const word of ['localStorage', 'sessionStorage', 'history', 'location', 'setState', 'innerHTML', 'insertAdjacentHTML', 'JSON.stringify']) {
    assert.ok(!SHARE_SOURCE.includes(word), word);
  }
  // The server's text is read only to show its fields; the file is the text itself.
  assert.equal(SHARE_SOURCE.match(/JSON\.parse/g).length, 1);
});
