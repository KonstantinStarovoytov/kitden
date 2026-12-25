import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';

// kits.js: the logic of a Kit that is opened, without a page. The file is read and decoded
// strictly; each change of file, project or client asks the compare route again and an older answer
// is dropped; the route's answers map to the page's states; a result is drawn from text nodes only;
// and nothing is held once the Kit is left.
globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });
delete globalThis.navigator;

// Just enough of a document for el() and icon(): nodes that keep their text and children.
function node(tag) {
  const made = {
    tag, children: [], dataset: {}, attributes: {}, textContent: '', className: '', tabIndex: 0,
    classList: { add(name) { made.className = `${made.className} ${name}`.trim(); }, toggle() {} },
    append(...nodes) { made.children.push(...nodes); },
    setAttribute(name, value) { made.attributes[name] = String(value); },
    removeAttribute(name) { delete made[name]; },
    addEventListener() {},
  };
  // Markup would be read as HTML: the module never uses it.
  Object.defineProperty(made, 'innerHTML', { set() { throw new Error('innerHTML was set'); } });
  return made;
}
globalThis.document = { createElement: node, createElementNS: (_, tag) => node(tag) };

const { canTick, CHOOSE_PROJECT, FAILED, PACKAGE_MAX, kitSession, kitState, NOT_UTF8, readKitFile, TOO_LARGE_FILE: TOO_LARGE } = await import('../../src/kitden/web/static/js/kits.js');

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
  // Over 2 MiB is refused before it is read; a Kit with files of 100 KB is read.
  let read = false;
  const big = { size: 2 * 1024 * 1024 + 1, arrayBuffer: async () => { read = true; return new ArrayBuffer(0); } };
  assert.deepEqual(await readKitFile(big), { error: TOO_LARGE });
  assert.equal(TOO_LARGE, 'The file is larger than 2 MiB.');
  assert.equal(read, false);
  assert.deepEqual(await readKitFile(new Blob([new Uint8Array(100 * 1024).fill(32)])), { text: ' '.repeat(100 * 1024) });
  assert.deepEqual(await readKitFile(new Blob([new Uint8Array(PACKAGE_MAX).fill(32)])), { text: ' '.repeat(PACKAGE_MAX) });
  assert.equal(await readKitFile(null), null);
  // A byte order mark is kept, so the server's parser refuses the file as it would any other way.
  const marked = new Uint8Array([0xef, 0xbb, 0xbf, ...new TextEncoder().encode('{}')]);
  assert.deepEqual(await readKitFile(new Blob([marked])), { text: '\uFEFF{}' });
});

test('the limit and the words are the server ones', () => {
  const kits = readFileSync(new URL('../../src/kitden/kit_files.py', import.meta.url), 'utf8');
  assert.match(kits, new RegExp(`^MAX_BYTES = ${PACKAGE_MAX / 1024 / 1024} \\* 1024 \\* 1024$`, 'm'));
  for (const said of [TOO_LARGE, NOT_UTF8]) assert.ok(kits.includes(`KitError("${said}")`), said);
});

test('each answer of the route is one state, in the server words', () => {
  const rows = [row('here'), row('missing')];
  assert.deepEqual(kitState(answer(rows)), { state: 'rows', rows });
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
  assert.deepEqual(views.at(-1), { state: 'rows', rows: [row('here')] });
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
  const session = kitSession({ show: (view) => views.push(view), post });
  session.target({ project: 'p1', client: 'codex' });
  session.file({ text: 'one' });
  asks[0].resolve(answer([row('here')]));
  await settle();
  assert.equal(views.at(-1).stale, undefined);
  session.read();
  assert.deepEqual(views.at(-1), { state: 'rows', rows: [row('here')], stale: true });
  session.ask();
  assert.equal(asks.length, 2);
  assert.deepEqual(asks[1].body, asks[0].body);
});

test('a read of the setup that began while the rows were asked marks them stale when they come', async () => {
  const views = [];
  const { asks, post } = route();
  const session = kitSession({ show: (view) => views.push(view), post });
  session.target({ project: 'p1', client: 'codex' });
  // One before the ask changes nothing; one after it does.
  session.read();
  session.file({ text: 'one' });
  assert.deepEqual(views.at(-1), { state: 'loading' });
  asks[0].resolve(answer([row('here')]));
  await settle();
  assert.equal(views.at(-1).stale, undefined);
  session.ask();
  session.read();
  asks[1].resolve(answer([row('here')]));
  await settle();
  assert.deepEqual(views.at(-1), { state: 'rows', rows: [row('here')], stale: true });
  // Compare again: a fresh answer, not stale.
  session.ask();
  asks[2].resolve(answer([row('here')]));
  await settle();
  assert.equal(views.at(-1).stale, undefined);
});

// The browser's clock may give the ask and the read the same time: their order counts.
test('a read of the setup heard right after the ask marks the rows stale: no check goes out', async () => {
  const p = await picking();
  p.session.ask();
  p.session.read();
  p.asks.at(-1).resolve(answer(MIXED));
  await settle();
  assert.deepEqual([p.views.at(-1).stale, p.last().open], [true, false]);
  p.session.toggle(1);
  p.session.confirm();
  await p.session.check();
  assert.equal(resolves(p.asks).length, 0);
  // The same for a check on its way.
  const q = await picking();
  q.session.toggle(1);
  q.session.confirm();
  q.session.check();
  q.session.read();
  resolves(q.asks).at(-1).resolve(answer([passed(1, 'tidy')]));
  await settle();
  assert.deepEqual([q.last().step, q.last().results, q.last().open], ['idle', null, false]);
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
  session.read();
  await session.ask();
  assert.equal(views.length, before);
  assert.equal(asks.length, 1);
});

test('nothing about the Kit is kept: no storage, address or history, no markup, no file name', () => {
  for (const word of ['localStorage', 'sessionStorage', 'history', 'location', 'setState', 'innerHTML', 'insertAdjacentHTML', 'file.name', 'JSON.parse', 'JSON.stringify']) {
    assert.ok(!SOURCE.includes(word), word);
  }
});

// A Kit's file (kit-share.js): the sender's half. Items start unpicked; the request holds ids
// only; any change drops the document; the yes to contact GitHub is its own ask; the download is
// the server's text.
const SHARE_SOURCE = readFileSync(new URL('../../src/kitden/web/static/js/kit-share.js', import.meta.url), 'utf8');
const BUILDER_SOURCE = readFileSync(new URL('../../src/kitden/web/static/js/kits-builder.js', import.meta.url), 'utf8');
const { GITHUB, githubNotice, kitBlob, kitFields, KIT_FILE, saveKit, shareItems, shareSession, shareState } = await import('../../src/kitden/web/static/js/kit-share.js');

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
const item = { plugin: { id: ids.plugin, kind: 'plugin', name: 'team-tools' }, review: { id: ids.review, kind: 'skill', name: 'review' }, private: { id: ids.private, kind: 'skill', name: 'private' } };
const made = (data, status = 200) => ({ ok: status === 200, status, data });

// A session on a stand-in route: each ask waits until the test answers it.
function sharing() {
  const views = [];
  const { asks, post } = route();
  const session = shareSession({ show: (view) => views.push(view), post });
  return { views, asks, session };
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

test('the selection starts empty, and nothing is asked with no item or no project', async () => {
  const { asks, session } = sharing();
  session.hold({ project: 'p1', client: 'claude_code' });
  assert.deepEqual(session.picked, []);
  await session.ask();
  assert.equal(asks.length, 0);
  session.hold({ project: '', client: 'claude_code' });
  session.addMany([item.review]);
  await session.ask();
  assert.equal(asks.length, 0);
});

test('the request holds ids only, beside the name: the items, the picked catalog results, and a yes to download', async () => {
  const { asks, session } = sharing();
  session.hold({ project: 'p1', client: 'claude_code' });
  session.addMany([item.review]);
  session.addMany([item.plugin]);
  session.ask();
  assert.deepEqual(asks.map((a) => [a.url, a.body]), [['/api/kits/export', { project: 'p1', client: 'claude_code', items: [ids.review, ids.plugin], name: '' }]]);
  session.take(ids.plugin, 'c'.repeat(24));
  session.ask();
  assert.deepEqual(asks[1].body, { project: 'p1', client: 'claude_code', items: [ids.review, ids.plugin], name: '', chosen: { [ids.plugin]: 'c'.repeat(24) } });
  // The yes after the GitHub notice is its own ask; the next ask has no yes.
  session.fetch();
  assert.equal(asks[2].body.download, true);
  session.ask();
  assert.equal('download' in asks[3].body, false);
  // An item taken out takes its picked result with it.
  session.remove(ids.plugin);
  session.ask();
  assert.deepEqual(asks[4].body, { project: 'p1', client: 'claude_code', items: [ids.review], name: '' });
  for (const ask of asks) for (const value of Object.values(ask.body.chosen || {})) assert.match(value, /^[0-9a-f]{24}$/);
});

test('each answer of the export route is one state, in the server words', () => {
  const excluded = [{ item: ids.private, reason: 'Source unknown', download: false, pick: true, unknown: true }];
  assert.deepEqual(shareState(made({ kit: KIT, shared: [{ item: ids.review, label: null }], excluded })), { state: 'doc', kit: KIT, shared: [{ item: ids.review, label: null }], excluded, packed: [], kept: [], package: false });
  assert.deepEqual(shareState(made({ detail: 'None of these items can be shared.', excluded }, 422)), { state: 'none', message: 'None of these items can be shared.', excluded, kept: [] });
  assert.deepEqual(shareState(made({ detail: 'Codex is turned off in Kitden.' }, 409)), { state: 'failed', message: 'Codex is turned off in Kitden.', again: false });
  assert.deepEqual(shareState(made({ detail: 'Choose 1 to 50 items to share.' }, 400)), { state: 'failed', message: 'Choose 1 to 50 items to share.' });
  assert.equal(shareState(null).state, 'failed');
});

test('an answer made in a scan or after a failed one gives no document', async () => {
  const doc = { kit: KIT, shared: [{ item: ids.review, label: null }], excluded: [] };
  const none = { detail: 'None of these items can be shared.', excluded: [] };
  for (const [fact, view] of [['rescanning', { stale: true }], ['scan_failed', { stale: true, scanFailed: true }]]) {
    for (const [data, status] of [[doc, 200], [none, 422]]) {
      const { views, asks, session } = sharing();
      session.hold({ project: 'p1', client: 'claude_code' });
      session.addMany([item.review]);
      session.ask();
      asks[0].resolve(made({ ...data, [fact]: true }, status));
      await settle();
      assert.equal(session.kit, null);
      assert.deepEqual(views.at(-1), { ...shareState(made(data, status)), ...view });
      // A read that began before the ask changes nothing.
      session.read();
      session.ask();
      asks[1].resolve(made({ ...data, [fact]: true }, status));
      await settle();
      assert.equal(session.kit, null);
      session.ask();
      asks[2].resolve(made(doc));
      await settle();
      assert.equal(session.kit, KIT);
    }
  }
});

test('a pick, a removal, another project or client, or a newer ask drops the document; an older answer is dropped', async () => {
  const { views, asks, session } = sharing();
  session.hold({ project: 'p1', client: 'claude_code' });
  session.addMany([item.review]);
  session.ask();
  asks[0].resolve(made({ kit: KIT, shared: [{ item: ids.review, label: null }], excluded: [] }));
  await settle();
  assert.equal(session.kit, KIT);
  // A pick: no document, and the answer to the old ask is not shown.
  session.ask();
  session.addMany([item.private]);
  assert.equal(session.kit, null);
  asks[1].resolve(made({ kit: 'old', shared: [], excluded: [] }));
  await settle();
  assert.equal(session.kit, null);
  assert.ok(!views.some((view) => view.kit === 'old'));
  // A removal drops it too.
  session.ask();
  asks[2].resolve(made({ kit: KIT, shared: [], excluded: [] }));
  await settle();
  assert.equal(session.kit, KIT);
  session.remove(ids.private);
  assert.equal(session.kit, null);
  // So does another client, with every pick; the answer to an ask still out is not shown.
  session.ask();
  asks[3].resolve(made({ kit: KIT, shared: [], excluded: [] }));
  await settle();
  assert.equal(session.kit, KIT);
  session.ask();
  session.hold({ project: 'p1', client: 'codex' });
  assert.equal(session.kit, null);
  assert.deepEqual(session.picked, []);
  asks[4].resolve(made({ kit: 'old', shared: [], excluded: [] }));
  await settle();
  assert.equal(session.kit, null);
  assert.ok(!views.some((view) => view.kit === 'old'));
});

test('a read of the setup after the ask makes the document stale: it is not downloaded', async () => {
  const { views, asks, session } = sharing();
  session.hold({ project: 'p1', client: 'claude_code' });
  session.addMany([item.review]);
  // One before the ask changes nothing; one after it does.
  session.read();
  session.ask();
  asks[0].resolve(made({ kit: KIT, shared: [{ item: ids.review, label: null }], excluded: [] }));
  await settle();
  assert.equal(session.kit, KIT);
  session.read();
  assert.equal(views.at(-1).stale, true);
  assert.equal(session.kit, null);
  // One that began while it was asked: stale when it comes.
  session.ask();
  session.read();
  asks[1].resolve(made({ kit: KIT, shared: [], excluded: [] }));
  await settle();
  assert.equal(views.at(-1).stale, true);
  assert.equal(session.kit, null);
  // Asked again after it: fresh.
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

// The browser's clock may give the ask and the read the same time: their order counts.
test('a read of the setup heard right after the ask makes the document stale', async (t) => {
  t.mock.method(performance, 'now', () => 10);
  const { views, asks, session } = sharing();
  session.hold({ project: 'p1', client: 'claude_code' });
  session.addMany([item.review]);
  session.ask();
  session.read();
  asks[0].resolve(made({ kit: KIT, shared: [], excluded: [] }));
  await settle();
  assert.deepEqual([views.at(-1).stale, session.kit], [true, null]);
  // The same for a document already shown.
  session.ask();
  asks[1].resolve(made({ kit: KIT, shared: [], excluded: [] }));
  await settle();
  assert.equal(session.kit, KIT);
  session.read();
  assert.deepEqual([views.at(-1).stale, session.kit], [true, null]);
});

test('the fields the file holds are read from the server text, for showing', () => {
  assert.deepEqual(kitFields(KIT), [{ title: 'review', path: 'demo-owner/review-skills', key: 'c0ffee0000000000000000000000000000000000', summary: 'skills/review' }]);
  assert.deepEqual(kitFields('not json'), []);
});

test('choosing again replaces the earlier pick for that item', async () => {
  const { asks, session } = sharing();
  session.hold({ project: 'p1', client: 'claude_code' });
  session.addMany([item.review]);
  session.take(ids.review, 'a'.repeat(24));
  session.ask();
  session.take(ids.review, 'b'.repeat(24));
  session.ask();
  assert.deepEqual(asks.map((a) => a.body.chosen), [{ [ids.review]: 'a'.repeat(24) }, { [ids.review]: 'b'.repeat(24) }]);
});

test('the page says Kitden will contact GitHub before the button that lets it', () => {
  // The notice is drawn before its button, and only a row the server marks gets them; the same
  // for Choose a public copy…, whose rows the server marks `pick`. In the demo it
  // marks none (test_api_kits.py).
  assert.ok(BUILDER_SOURCE.includes('github, getCopy'));
  assert.ok(BUILDER_SOURCE.includes('left.download'));
  const details = readFileSync(new URL('../../src/kitden/web/static/js/kits-details.js', import.meta.url), 'utf8');
  assert.ok(details.includes('...(now.pick ? [button(CHOOSE_COPY'));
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

// The Kit's place is held with no read, then atomic add-many, remove and clear. One call is one
// update and no request.
const { KIT_ITEMS } = await import('../../src/kitden/web/static/js/kit-share.js');
const pick = (n) => ({ id: `s${String(n).padStart(15, '0')}`, kind: 'skill', name: `skill-${n}` });

test('the Kit holds its place with no read; add-many is one update and no request, in order', async () => {
  const { views, asks, session } = sharing();
  session.hold({ project: 'p1', client: 'codex' });
  assert.deepEqual([views.length, asks.length], [0, 0]);
  assert.equal(session.addMany([pick(1), pick(2), pick(1), pick(3)]), true);
  assert.equal(views.length, 1);
  assert.deepEqual(session.picked, [pick(1).id, pick(2).id, pick(3).id]);
  assert.deepEqual(views[0].picked, session.picked);
  // Again, with one new: one more update; with none new: none, and no change.
  assert.equal(session.addMany([pick(2), pick(4)]), true);
  assert.equal(session.addMany([pick(4), pick(1)]), false);
  assert.equal(views.length, 2);
  assert.deepEqual(session.picked, [1, 2, 3, 4].map((n) => pick(n).id));
  assert.equal(asks.length, 0);
  // The ask carries the picks in order.
  session.ask();
  assert.deepEqual(asks[0].body, { project: 'p1', client: 'codex', items: session.picked, name: '' });
});

test('remove takes the pick and its public-copy choice; clear takes all; neither asks', async () => {
  const { views, asks, session } = sharing();
  session.hold({ project: 'p1', client: 'codex' });
  session.addMany([pick(1), pick(2), pick(3)]);
  session.take(pick(2).id, 'c'.repeat(24));
  asks.length = 0;
  views.length = 0;
  session.remove(pick(2).id);
  session.remove('not-picked');
  assert.equal(views.length, 1);
  assert.deepEqual(session.picked, [pick(1).id, pick(3).id]);
  session.ask();
  assert.equal('chosen' in asks[0].body, false);
  views.length = 0;
  session.clear();
  session.clear();
  assert.equal(views.length, 1);
  assert.deepEqual(session.picked, []);
  assert.equal(asks.length, 1);
});

test('the 50 limit: a union over it adds nothing; exactly 50 is taken; one more is not', () => {
  assert.equal(KIT_ITEMS, 50);
  const { session } = sharing();
  session.hold({ project: 'p1', client: 'codex' });
  session.addMany(Array.from({ length: 49 }, (_, n) => pick(n)));
  assert.equal(session.addMany([pick(100), pick(101)]), false);
  assert.equal(session.picked.length, 49);
  assert.equal(session.addMany([pick(100), pick(0)]), true);
  assert.equal(session.picked.length, 50);
  assert.equal(session.addMany([pick(102)]), false);
  // Removal works at the limit, and then one add fits.
  session.remove(pick(0).id);
  assert.equal(session.addMany([pick(102)]), true);
  assert.equal(session.picked.length, 50);
});

test('a new place drops every pick: ids never go to another target', () => {
  const { session } = sharing();
  session.hold({ project: 'p1', client: 'codex' });
  session.addMany([pick(1)]);
  session.hold({ project: 'p2', client: 'codex' });
  assert.deepEqual(session.picked, []);
});

test('the Kit limit is the server one', () => {
  const kits = readFileSync(new URL('../../src/kitden/kits.py', import.meta.url), 'utf8');
  assert.match(kits, new RegExp(`^MAX_ITEMS = ${KIT_ITEMS}$`, 'm'));
});

// A Kit that holds items as they were shared: `kept` rows of a base (a text read from GitHub, or one
// that a write put there), beside the picks. A pick that was shared has its row there to go back to.
const fields = (name) => ({ kind: 'skill', name, repo: 'acme/kit-skills', commit: 'a'.repeat(40), path: `skills/${name}` });
const refRow = (n, name, more = {}) => ({ row: n, kind: 'skill', name, fields: fields(name), ...more });
const packRow = (n, name, more = {}) => ({ row: n, kind: 'skill', name, files: [{ path: 'SKILL.md', size: 7, text: `${name}\n` }], ...more });
const [A, B, C] = [1, 2, 3].map(pick);
const left = (one, reason = 'Too large for one Kit') => ({ item: one.id, reason, download: false, pick: false, unknown: false });
const asRef = (one, at) => ({ item: one.id, label: null, at });
const asFiles = (one, at) => ({ item: one.id, files: [{ path: 'SKILL.md', size: 7, text: 'local\n' }], at });
const docAnswer = (kit, more = {}) => made({ kit, shared: [], excluded: [], packed: [], kept: [], package: false, ...more });
const nothing = (excluded, kept = []) => made({ detail: 'None of these items can be shared.', excluded, kept }, 422);

// A session on a stand-in route that counts the calls of `rows`; `answer(data)` answers the newest ask.
function keeping() {
  const views = [];
  const { asks, post } = route();
  const it = { views, asks, moved: 0 };
  it.session = shareSession({ show: (view) => views.push(view), rows: () => { it.moved += 1; }, post });
  it.session.hold({ project: 'p1', client: 'codex' });
  it.answer = async (data) => {
    asks.at(-1).resolve(data);
    await settle();
  };
  // Ask, answer with `kit`, and take it as what is on GitHub now, with `rows`.
  it.share = async (kit, more, rows) => {
    it.session.ask();
    await it.answer(docAnswer(kit, more));
    const attempt = it.session.attempt();
    it.session.settle(attempt, rows);
    return attempt;
  };
  return it;
}
// A and B picked and shared: A as a reference (row 1), B as files (row 2).
async function sharedPair() {
  const it = keeping();
  it.session.addMany([A, B]);
  it.session.setFiles(true);
  await it.share('AB', { shared: [asRef(A, 1)], packed: [asFiles(B, 2)], package: true }, [refRow(1, A.name), packRow(2, B.name)]);
  it.views.length = 0;
  it.asks.length = 0;
  it.moved = 0;
  return it;
}
// A Kit read from GitHub: `rows`, all kept.
function opened(...rows) {
  const it = keeping();
  it.session.adopt({ text: 'BASE', rows, name: 'Team Kit' });
  it.moved = 0;
  return it;
}
const names = (session) => session.items.map((id) => (session.kept.get(id) || { name: id }).name);

test('a shared pick that can no longer go returns to its shared row, and no file without it is offered', async () => {
  const { session, asks, views, answer } = await sharedPair();
  session.ask();
  assert.deepEqual([asks[0].body.items, 'base' in asks[0].body, 'keep' in asks[0].body], [[A.id, B.id], false, false]);
  await answer(docAnswer('A alone', { shared: [asRef(A, 1)], excluded: [left(B, 'Not in this project and client')] }));
  assert.equal(session.kit, null);
  assert.deepEqual(views.map((view) => view.state), ['loading', 'loading']);
  assert.equal(asks.length, 2);
  assert.deepEqual([asks[1].body.items, asks[1].body.base, asks[1].body.keep], [[A.id], 'AB', [2]]);
  const [item] = session.items;
  assert.deepEqual([session.picked, session.items], [[A.id], [item, A.id]]);
  assert.deepEqual(session.kept.get(item), { ...packRow(2, B.name), why: 'Not in this project and client', in: true });
  await answer(docAnswer('AB again', { shared: [asRef(A, 1)], kept: [{ ...packRow(2, B.name), at: 2 }], package: true }));
  assert.equal(session.kit, 'AB again');
  assert.deepEqual(views.at(-1).kept, [{ ...packRow(2, B.name), at: 2, item }]);
});

test('the places of the items are said again when a shared pick goes back', async () => {
  const it = await sharedPair();
  it.session.ask();
  assert.equal(it.moved, 0);
  await it.answer(docAnswer('A alone', { shared: [asRef(A, 1)], excluded: [left(B)] }));
  assert.equal(it.moved, 1);
});

test('the places are not said with no base', async () => {
  const it = keeping();
  it.session.addMany([A, B]);
  it.session.remove(A.id);
  it.session.setFiles(true);
  it.session.setFiles(false);
  it.session.ask();
  await it.answer(docAnswer('B alone', { excluded: [left(B)] }));
  it.session.clear();
  assert.equal(it.moved, 0);
});

test('the same when nothing at all can be shared (422)', async () => {
  const { session, asks, views, answer } = await sharedPair();
  session.ask();
  await answer(nothing([left(A), left(B)]));
  assert.deepEqual(views.map((view) => view.state), ['loading', 'loading']);
  assert.deepEqual([asks.length, asks[1].body.items, asks[1].body.base, asks[1].body.keep], [2, [], 'AB', [1, 2]]);
  assert.deepEqual([session.picked, names(session)], [[], [A.name, B.name]]);
});

test('a whole-file refusal turns nothing back and asks nothing', async () => {
  const { session, asks, views, answer } = await sharedPair();
  session.ask();
  await answer(nothing([]));
  assert.deepEqual([asks.length, session.picked, session.kept.size], [1, [A.id, B.id], 0]);
  assert.deepEqual([views.at(-1).state, session.kit], ['none', null]);
});

test('a failed, stale or older answer turns nothing back', async () => {
  const lost = { shared: [asRef(A, 1)], excluded: [left(B)] };
  const unchanged = (session) => assert.deepEqual([session.picked, session.kept.size, session.kit], [[A.id, B.id], 0, null]);
  for (const bad of [made({ detail: 'Kitden is busy.', excluded: [left(B)] }, 500), null, docAnswer('x', { ...lost, rescanning: true }), docAnswer('x', { ...lost, scan_failed: true })]) {
    const { session, asks, answer } = await sharedPair();
    session.ask();
    await answer(bad);
    unchanged(session);
    assert.equal(asks.length, 1);
  }
  // A read of the setup that began after the ask.
  const late = await sharedPair();
  late.session.ask();
  late.session.read();
  await late.answer(docAnswer('x', lost));
  unchanged(late.session);
  assert.equal(late.asks.length, 1);
  // A newer ask.
  const older = await sharedPair();
  older.session.ask();
  older.session.ask();
  older.asks[0].resolve(docAnswer('x', lost));
  await settle();
  unchanged(older.session);
  assert.equal(older.asks.length, 2);
});

test('its files can be read while the next file is being made', async () => {
  const { session, asks, views, answer } = await sharedPair();
  session.ask();
  await answer(docAnswer('A alone', { shared: [asRef(A, 1)], excluded: [left(B)] }));
  assert.deepEqual([asks.length, views.at(-1).state], [2, 'loading']);
  const row = session.kept.get(session.items[0]);
  assert.deepEqual([row.kind, row.name, row.files], ['skill', B.name, packRow(2, B.name).files]);
});

test('a skill shared as a reference is never packed later; taken out and added again it may be', async () => {
  const { session, asks, answer } = await sharedPair();
  session.ask();
  await answer(docAnswer('x', { packed: [asFiles(A, 1), asFiles(B, 2)], package: true }));
  assert.equal(session.kit, null);
  assert.deepEqual([asks.length, asks[1].body.items, asks[1].body.keep], [2, [B.id], [1]]);
  const [item] = session.items;
  assert.deepEqual(session.kept.get(item), { ...refRow(1, A.name), in: true });
  session.remove(item);
  session.addMany([A]);
  session.ask();
  assert.deepEqual([asks[2].body.items, 'keep' in asks[2].body], [[B.id, A.id], false]);
  await answer(docAnswer('files', { packed: [asFiles(A, 1), asFiles(B, 2)], package: true }));
  assert.deepEqual([session.kit, asks.length], ['files', 3]);
});

test('a skill shared as files never becomes a reference later; taken out and added again it may, with a public copy chosen then', async () => {
  const { session, asks, answer } = await sharedPair();
  // No public copy is chosen for it while it is the shared pick.
  assert.equal(session.take(B.id, 'c'.repeat(24)), false);
  session.ask();
  assert.equal('chosen' in asks[0].body, false);
  await answer(docAnswer('x', { shared: [asRef(A, 1), asRef(B, 2)] }));
  assert.equal(session.kit, null);
  assert.deepEqual([asks.length, asks[1].body.items, asks[1].body.keep], [2, [A.id], [2]]);
  const [item] = session.items;
  assert.deepEqual(session.kept.get(item), { ...packRow(2, B.name), in: true });
  session.remove(item);
  session.addMany([B]);
  assert.equal(session.take(B.id, 'c'.repeat(24)), true);
  session.ask();
  assert.deepEqual([asks[2].body.items, asks[2].body.chosen, 'keep' in asks[2].body], [[A.id, B.id], { [B.id]: 'c'.repeat(24) }, false]);
  await answer(docAnswer('references', { shared: [asRef(A, 1), asRef(B, 2)] }));
  assert.deepEqual([session.kit, asks.length], ['references', 3]);
});

test('a public copy chosen for a pick goes with it when it goes back', async () => {
  const it = keeping();
  it.session.addMany([A, B]);
  it.session.take(A.id, 'c'.repeat(24));
  await it.share('AB', { shared: [asRef(A, 1), asRef(B, 2)] }, [refRow(1, A.name), refRow(2, B.name)]);
  it.session.ask();
  assert.deepEqual(it.asks.at(-1).body.chosen, { [A.id]: 'c'.repeat(24) });
  await it.answer(docAnswer('x', { shared: [asRef(B, 1)], excluded: [left(A)] }));
  assert.deepEqual([it.asks.at(-1).body.keep, 'chosen' in it.asks.at(-1).body], [[1], false]);
});

test('the ask after a pick went back never downloads', async () => {
  const { session, asks, answer } = await sharedPair();
  session.fetch();
  assert.equal(asks[0].body.download, true);
  await answer(docAnswer('x', { shared: [asRef(A, 1)], excluded: [left(B)] }));
  assert.deepEqual([asks.length, 'download' in asks[1].body], [2, false]);
});

test('Include files off sends the shared row in its first request, also when a public reference is there now', async () => {
  const it = await sharedPair();
  const { session, asks } = it;
  assert.equal(session.sharesFiles, true);
  session.setFiles(false);
  assert.equal(it.moved, 1);
  session.ask();
  assert.deepEqual([asks.length, asks[0].body.items, asks[0].body.base, asks[0].body.keep, 'with_files' in asks[0].body], [1, [A.id], 'AB', [2], false]);
  const [item] = session.items;
  assert.deepEqual(session.kept.get(item), { ...packRow(2, B.name), in: true });
  assert.equal(session.sharesFiles, true);
  // On again: it stays as it was shared.
  session.setFiles(true);
  assert.deepEqual([session.items, session.picked], [[item, A.id], [A.id]]);
  session.remove(item);
  assert.equal(session.sharesFiles, false);
});

test('an item taken out and added again has no stored row', async () => {
  const { session, asks, views, answer } = await sharedPair();
  session.remove(B.id);
  session.addMany([B]);
  session.ask();
  await answer(docAnswer('A alone', { shared: [asRef(A, 1)], excluded: [left(B)] }));
  assert.deepEqual([asks.length, session.kit, session.picked, session.kept.size], [1, 'A alone', [A.id, B.id], 0]);
  assert.equal(views.at(-1).excluded[0].item, B.id);
});

test('an item taken out and added again while a write runs has no stored row after it', async () => {
  const it = keeping();
  it.session.addMany([A, B]);
  it.session.ask();
  await it.answer(docAnswer('AB', { shared: [asRef(A, 1), asRef(B, 2)] }));
  const attempt = it.session.attempt();
  it.session.remove(B.id);
  it.session.addMany([B]);
  it.session.settle(attempt, [refRow(1, A.name), refRow(2, B.name)]);
  it.session.ask();
  await it.answer(docAnswer('A alone', { shared: [asRef(A, 1)], excluded: [left(B)] }));
  assert.deepEqual([it.asks.length, it.session.kit], [2, 'A alone']);
});

test("a pick with a kept item's name is left out, never swapped", async () => {
  const it = opened(refRow(1, A.name));
  const { session, asks, answer } = it;
  const [item] = session.items;
  const both = () => docAnswer('kept', { kept: [{ ...refRow(1, A.name), at: 1 }], excluded: [left(A, 'Another item here has this name')] });
  // Added over it, taken out, added again: the shared item is as it was each time.
  for (let round = 0; round < 2; round++) {
    assert.equal(session.addMany([A]), true);
    session.ask();
    assert.deepEqual([asks.at(-1).body.items, asks.at(-1).body.base, asks.at(-1).body.keep], [[A.id], 'BASE', [1]]);
    await answer(both());
    assert.deepEqual([session.kit, session.items], ['kept', [item, A.id]]);
    assert.deepEqual(session.kept.get(item), { ...refRow(1, A.name), in: true });
    it.moved = 0;
    session.remove(A.id);
    assert.equal(it.moved, 1);
    assert.deepEqual(session.items, [item]);
  }
  assert.equal(asks.length, 2);
  // Only the person's own press puts this computer's copy in its place, and another gives it back.
  session.remove(item);
  session.addMany([A]);
  session.ask();
  assert.deepEqual([asks.at(-1).body.items, 'keep' in asks.at(-1).body], [[A.id], false]);
  session.remove(A.id);
  assert.deepEqual([session.items, session.kept.get(item).in], [[], false]);
  assert.equal(session.addMany([{ id: item }]), true);
  session.ask();
  assert.deepEqual([asks.at(-1).body.items, asks.at(-1).body.keep], [[], [1]]);
});

test('after settle each item has the row of the new text', async () => {
  const it = opened(refRow(1, B.name));
  const { session, asks } = it;
  const [old] = session.items;
  session.addMany([A]);
  const before = session.kept;
  const attempt = await it.share('AB', { shared: [asRef(A, 1)], kept: [{ ...refRow(1, B.name), at: 2 }] }, [refRow(1, A.name), refRow(2, B.name)]);
  assert.deepEqual(attempt, { text: 'AB', name: 'Team Kit', at: new Map([[old, { row: 2, serial: null }], [A.id, { row: 1, serial: attempt.at.get(A.id).serial }]]) });
  assert.equal(typeof attempt.at.get(A.id).serial, 'number');
  assert.deepEqual([session.kit, it.moved > 0, session.name], [null, true, 'Team Kit']);
  const [item] = session.items;
  assert.notEqual(item, old);
  assert.deepEqual(session.kept.get(item), { ...refRow(2, B.name), in: true });
  // The map of before is as it was.
  assert.deepEqual([...before], [[old, { ...refRow(1, B.name), in: true }]]);
  session.ask();
  assert.deepEqual([asks.at(-1).body.base, asks.at(-1).body.keep, asks.at(-1).body.items], ['AB', [2], [A.id]]);
  // A goes back to its own new row.
  await it.answer(docAnswer('x', { kept: [{ ...refRow(2, B.name), at: 1 }], excluded: [left(A)] }));
  assert.deepEqual([asks.at(-1).body.keep, names(session)], [[1, 2], [A.name, B.name]]);
});

test('settle leaves a name typed since the press', async () => {
  const it = opened(refRow(1, A.name));
  it.session.ask();
  await it.answer(docAnswer('A', { kept: [{ ...refRow(1, A.name), at: 1 }] }));
  const attempt = it.session.attempt();
  it.session.setName('Later');
  it.session.settle(attempt, [refRow(1, A.name)]);
  assert.deepEqual([attempt.name, it.session.name], ['Team Kit', 'Later']);
});

test('a kept row taken out before the press is gone after settle, and its old id does nothing', async () => {
  const it = opened(refRow(1, A.name), refRow(2, B.name));
  const { session } = it;
  const [a, b] = session.items;
  session.remove(b);
  await it.share('A', { kept: [{ ...refRow(1, A.name), at: 1 }] }, [refRow(1, A.name)]);
  assert.deepEqual([names(session), session.kept.size], [[A.name], 1]);
  const items = session.items;
  it.views.length = 0;
  for (const old of [a, b]) {
    assert.equal(session.addMany([{ id: old }]), false);
    assert.equal(session.remove(old), false);
    session.block(old, 'x');
  }
  assert.deepEqual([session.items, session.picked, session.blocked.size, it.views.length], [items, [], 0, 0]);
});

test('a kept item taken out can be put back before a share; clear leaves kept items', () => {
  const { session, asks } = opened(refRow(1, A.name), packRow(2, B.name));
  const [a, b] = session.items;
  session.addMany([C]);
  assert.equal(session.remove(a), true);
  assert.deepEqual([session.items, session.kept.get(a).in], [[b, C.id], false]);
  assert.equal(session.clear(), true);
  assert.equal(session.clear(), false);
  assert.deepEqual([session.items, session.picked], [[b], []]);
  session.ask();
  assert.deepEqual(asks[0].body.keep, [2]);
  assert.equal(session.addMany([{ id: a }]), true);
  assert.equal(session.addMany([{ id: a }]), false);
  assert.deepEqual([session.items, session.kept.get(a)], [[a, b], { ...refRow(1, A.name), in: true }]);
});

test('frozen, nothing but the name changes and nothing is asked', async () => {
  const it = opened(refRow(1, A.name));
  const { session, asks } = it;
  const [item] = session.items;
  session.addMany([B]);
  session.freeze(true);
  const before = [session.items, session.files];
  const views = it.views.length;
  const tries = [() => session.addMany([C]), () => session.remove(B.id), () => session.remove(item), () => session.clear(), () => session.take(B.id, 'c'.repeat(24)), () => session.setFiles(true), () => session.ask(), () => session.fetch()];
  for (const act of tries) assert.equal(act(), false, String(act));
  assert.deepEqual([[session.items, session.files], asks.length, it.views.length], [before, 0, views]);
  session.setName('Other');
  assert.equal(session.name, 'Other');
  session.freeze(false);
  session.ask();
  assert.deepEqual([asks.length, asks[0].body.name, 'chosen' in asks[0].body], [1, 'Other', false]);
});

test('frozen, a shared pick stays, and the file without it is not offered', async () => {
  const { session, asks, answer } = await sharedPair();
  session.ask();
  session.freeze(true);
  await answer(docAnswer('A alone', { shared: [asRef(A, 1)], excluded: [left(B)] }));
  assert.deepEqual([asks.length, session.picked, session.kept.size, session.kit, session.attempt()], [1, [A.id, B.id], 0, null, null]);
  assert.equal(session.setFiles(false), false);
  assert.deepEqual(session.picked, [A.id, B.id]);
  session.freeze(false);
  session.ask();
  await answer(docAnswer('A alone', { shared: [asRef(A, 1)], excluded: [left(B)] }));
  assert.deepEqual([asks.length, asks[2].body.keep], [3, [2]]);
});

test('a reason goes with the next base or the next read of the setup', async () => {
  const gone = async () => {
    const it = await sharedPair();
    it.session.ask();
    await it.answer(docAnswer('x', { shared: [asRef(A, 1)], excluded: [left(B)] }));
    await it.answer(docAnswer('AB', { shared: [asRef(A, 1)], kept: [{ ...packRow(2, B.name), at: 2 }], package: true }));
    assert.equal(it.session.kept.get(it.session.items[0]).why, 'Too large for one Kit');
    return it.session;
  };
  const read = await gone();
  read.read();
  assert.deepEqual(read.kept.get(read.items[0]), { ...packRow(2, B.name), in: true });
  const based = await gone();
  based.settle(based.attempt(), [refRow(1, A.name), packRow(2, B.name)]);
  assert.deepEqual(based.kept.get(based.items[0]), { ...packRow(2, B.name), in: true });
});

test('picks that were shared are sent before new ones', async () => {
  const it = keeping();
  const { session, asks } = it;
  session.addMany([C, B, A]);
  await it.share('AB', { shared: [asRef(A, 1), asRef(B, 2)], excluded: [left(C)] }, [refRow(1, A.name), refRow(2, B.name)]);
  session.addMany([pick(4)]);
  assert.deepEqual(session.picked, [A.id, B.id, C.id, pick(4).id]);
  session.ask();
  assert.deepEqual(asks.at(-1).body.items, session.picked);
});

test('50 counts kept items', () => {
  const { session } = opened(refRow(1, 'one'), refRow(2, 'two'));
  const [one] = session.items;
  const many = Array.from({ length: 48 }, (_, n) => pick(n));
  assert.equal(session.addMany([...many, pick(100)]), false);
  assert.equal(session.addMany(many), true);
  assert.equal(session.addMany([pick(100)]), false);
  // One taken out makes room for one, and has none itself then.
  session.remove(one);
  assert.equal(session.addMany([pick(100)]), true);
  assert.equal(session.addMany([{ id: one }]), false);
  assert.equal(session.items.length, 50);
});

test('a Kit of kept items alone asks for its file', async () => {
  const { session, asks, views, answer } = opened(refRow(1, A.name), packRow(2, B.name));
  session.ask();
  assert.deepEqual(asks.map((ask) => ask.body), [{ project: 'p1', client: 'codex', items: [], name: 'Team Kit', base: 'BASE', keep: [1, 2] }]);
  await answer(docAnswer('AB', { kept: [{ ...refRow(1, A.name), at: 1 }, { ...packRow(2, B.name), at: 2 }], package: true }));
  assert.deepEqual([session.kit, views.at(-1).kept.map((row) => row.item)], ['AB', session.items]);
  // With every one out there is nothing to ask for.
  for (const item of session.items) session.remove(item);
  session.ask();
  assert.equal(asks.length, 1);
});

test('adopt drops picks, choices and the switch', async () => {
  const it = await sharedPair();
  const { session, asks } = it;
  session.addMany([C]);
  session.take(C.id, 'c'.repeat(24));
  session.block(A.id, 'It may hold a secret.');
  session.setName('Mine');
  session.ask();
  session.adopt({ text: 'NEW', rows: [refRow(1, 'other')], name: 'Saved' });
  assert.deepEqual([session.picked, names(session), session.files, session.name, session.blocked.size, session.sharesFiles], [[], ['other'], false, 'Saved', 0, false]);
  assert.equal(it.moved > 0, true);
  // An answer to an ask from before it is dropped, and the kind of work does not rename it.
  await it.answer(docAnswer('old', {}));
  session.seedName('Testing');
  assert.deepEqual([session.kit, session.name], [null, 'Saved']);
  session.addMany([C]);
  session.ask();
  assert.deepEqual(asks.at(-1).body, { project: 'p1', client: 'codex', items: [C.id], name: 'Saved', base: 'NEW', keep: [1] });
});

test('a blocked item is named while it is in', () => {
  const { session } = opened(refRow(1, A.name, { blocked: 'It may hold a secret.' }), refRow(2, B.name));
  const [a, b] = session.items;
  session.addMany([C]);
  session.block(b, 'No.');
  session.block(C.id, 'Not this.');
  session.block('not-here', 'x');
  assert.deepEqual([...session.blocked], [[a, 'It may hold a secret.'], [b, 'No.'], [C.id, 'Not this.']]);
  for (const item of [a, b, C.id]) session.remove(item);
  assert.equal(session.blocked.size, 0);
  // The write's word went with the item; the row's own is still true of it.
  session.addMany([{ id: a }, { id: b }, C]);
  assert.deepEqual([...session.blocked], [[a, 'It may hold a secret.']]);
});

test('the ask after a pick went back: a failed, stale or overtaken answer drops nothing', async () => {
  const back = async () => {
    const it = await sharedPair();
    it.session.ask();
    await it.answer(docAnswer('A alone', { shared: [asRef(A, 1)], excluded: [left(B)] }));
    assert.deepEqual([it.asks.length, it.asks[1].body.keep], [2, [2]]);
    return it;
  };
  const whole = () => docAnswer('AB', { shared: [asRef(A, 1)], kept: [{ ...packRow(2, B.name), at: 2 }], package: true });
  for (const bad of [null, made({ detail: 'Kitden is busy.' }, 500), docAnswer('x', { shared: [asRef(A, 1)], rescanning: true })]) {
    const it = await back();
    await it.answer(bad);
    assert.deepEqual([it.session.kit, names(it.session), it.asks.length], [null, [B.name, A.id], 2]);
    it.session.ask();
    assert.deepEqual([it.asks[2].body.items, it.asks[2].body.base, it.asks[2].body.keep], [[A.id], 'AB', [2]]);
    await it.answer(whole());
    assert.equal(it.session.kit, 'AB');
  }
  // Overtaken by a newer ask: only the newest answer counts.
  const it = await back();
  it.session.ask();
  it.asks[1].resolve(docAnswer('older', { shared: [asRef(A, 1)] }));
  await settle();
  assert.deepEqual([it.session.kit, names(it.session)], [null, [B.name, A.id]]);
  await it.answer(whole());
  assert.equal(it.session.kit, 'AB');
});

test('settle with a row missing changes nothing', async () => {
  const it = opened(refRow(1, B.name));
  const { session, asks } = it;
  const [old] = session.items;
  session.addMany([A]);
  session.ask();
  await it.answer(docAnswer('AB', { shared: [asRef(A, 1)], kept: [{ ...refRow(1, B.name), at: 2 }] }));
  const attempt = session.attempt();
  it.moved = 0;
  for (const rows of [[], [refRow(1, A.name)], [refRow(2, B.name)]]) assert.equal(session.settle(attempt, rows), false);
  assert.deepEqual([session.items, session.kit, it.moved], [[old, A.id], 'AB', 0]);
  session.ask();
  assert.deepEqual([asks.at(-1).body.base, asks.at(-1).body.keep], ['BASE', [1]]);
  assert.equal(session.settle(attempt, [refRow(1, A.name), refRow(2, B.name)]), true);
  assert.deepEqual([names(session), it.moved], [[B.name, A.id], 1]);
});

test('frozen with the name too, the name stays as it is', () => {
  const { session } = opened(refRow(1, A.name));
  session.freeze(true, true);
  assert.equal(session.setName('Other'), false);
  assert.equal(session.name, 'Team Kit');
  session.freeze(false);
  session.setName('Other');
  assert.equal(session.name, 'Other');
});

test('each item that is in has a name', () => {
  const { session } = opened(refRow(1, 'one'));
  const [one] = session.items;
  session.addMany([A]);
  assert.deepEqual([session.nameOf(one), session.nameOf(A.id), session.nameOf('not-here')], ['one', A.name, '']);
});

test('as shared: every row of the base is in as it was, and no pick', async () => {
  const it = await sharedPair();
  const { session } = it;
  assert.equal(session.asShared, false);
  // Both go back; then all is as it was shared.
  session.ask();
  await it.answer(nothing([left(A), left(B)]));
  assert.equal(session.asShared, true);
  const [a] = session.items;
  session.remove(a);
  assert.equal(session.asShared, false);
  session.addMany([{ id: a }]);
  assert.equal(session.asShared, true);
  session.addMany([C]);
  assert.equal(session.asShared, false);
  // A shared pick taken out is no kept row: the rest is not all that was shared.
  const other = await sharedPair();
  other.session.setFiles(false);
  other.session.remove(A.id);
  assert.deepEqual([names(other.session), other.session.asShared], [[B.name], false]);
  assert.equal(keeping().session.asShared, false);
});

test('a new place drops kept items too', () => {
  const { session } = opened(refRow(1, A.name));
  session.hold({ project: 'p2', client: 'codex' });
  assert.deepEqual([session.items, session.kept.size], [[], 0]);
});

// Pick a Kit's missing skills, check their sources, preview them in the tray (kits.js). Only a
// missing skill row is ticked, none at first; the GitHub notice and the count come before the one
// resolve request; each result shows as the server gives it; a preview adds the server's ids
// to the tray only when every ticked row passed and the tray holds nothing else; any change of the
// document, ticks, place or setup drops the results.
const { CHECK, CHECK_FAILED, checkCount, CHECKED, CUT, GITHUB_CHECK, kitBody, NOT_SAFETY, OCCUPIED, resultBlock, sourceUrl } = await import('../../src/kitden/web/static/js/kits.js');

const SHA = 'a'.repeat(40);
const skill = (ordinal, name, key = 'missing') => ({ ordinal, name, kind: 'skill', key, status: `S-${key}`, reason: `R-${key}.`, repo: 'acme/kit-skills', commit: SHA, path: `skills/${name}` });
const MIXED = [
  skill(1, 'tidy'), skill(2, 'fmt'), skill(3, 'same', 'here'), skill(4, 'clash', 'source'),
  { ordinal: 5, name: 'team-tools', kind: 'plugin', key: 'review', status: 'Review separately', reason: 'R.' },
  { ordinal: 6, name: 'linear', kind: 'mcp', key: 'access', status: 'Check access', reason: 'R.' },
];
const passed = (ordinal, name, more = {}) => ({
  ordinal, name, id: `kit-${String(ordinal).repeat(24)}`, repo: 'acme/kit-skills', commit: SHA, path: `skills/${name}`,
  description: `About ${name}.`, content: `---\nname: ${name}\n---\n`, content_cut: false,
  files: [{ path: 'SKILL.md', script: false }, { path: 'run.sh', script: true }],
  target: `/p1/.agents/skills/${name}`, readers: ['codex', 'cursor'], readers_known: true, ...more,
});
const failedRow = (ordinal, name, reason) => ({ ordinal, name, reason });

// A session on stand-ins: the compare and resolve routes, the tray and the demo flag.
async function picking({ rows = MIXED, demo = false } = {}) {
  const views = [];
  const checks = [];
  const { asks, post } = route();
  const added = [];
  const trayKeys = { list: [] };
  let refused = null;
  let adds = true;
  let hold = null;
  let next = null;
  const session = kitSession({
    show: (view) => views.push(view), check: (view) => checks.push(view), post,
    occupied: (mine) => trayKeys.list.some((key) => !mine.has(key)),
    add: async (bodies, opts) => {
      added.push({ bodies, opts });
      if (hold) await hold;
      if (next) [refused, next] = [next, null];
      return adds;
    },
    refusal: () => refused, demo: () => demo,
  });
  session.target({ project: 'p1', client: 'codex' });
  session.file({ text: 'KIT TEXT' });
  asks[0].resolve(answer(rows));
  await settle();
  return {
    views, checks, asks, added, trayKeys, session, last: () => checks.at(-1),
    // The tray refuses the next ask (a new notice, naming a row's key or none).
    refuse: (reason, key) => { next = key ? { reason, key } : { reason }; adds = false; },
    // A notice left from an earlier refusal.
    oldNotice: (reason) => { refused = { reason }; },
    // The tray did not take the rows for another cause (a change is being written): its notice
    // stays what it was.
    busyTray: () => { adds = false; },
    holdAdds: () => { let let_go; hold = new Promise((resolve) => { let_go = resolve; }); return () => { hold = null; let_go(); }; },
  };
}
const { keyFor } = await import('../../src/kitden/web/static/js/tray.js');
const resolves = (asks) => asks.filter((a) => a.url === '/api/kits/resolve');

test('only missing skill rows can be ticked, none at first, and a tick asks nothing', async () => {
  const p = await picking();
  assert.deepEqual([p.last().open, p.last().tickable, p.last().picked, p.last().step], [true, [1, 2], [], 'idle']);
  for (const ordinal of [3, 4, 5, 6, 99]) p.session.toggle(ordinal);
  assert.deepEqual(p.last().picked, []);
  p.session.toggle(2);
  p.session.toggle(1);
  p.session.toggle(2);
  p.session.toggle(2);
  assert.deepEqual(p.last().picked, [1, 2]);
  assert.equal(p.asks.length, 1);
});

test('the notice and the count come before the request; Cancel sends none', async () => {
  const p = await picking();
  p.session.confirm();
  assert.equal(p.last().step, 'idle');
  p.session.toggle(1);
  p.session.toggle(2);
  p.session.confirm();
  assert.deepEqual([p.last().step, p.last().count], ['confirm', 2]);
  assert.deepEqual([checkCount(1), checkCount(2)], ['1 source to check.', '2 sources to check.']);
  assert.equal(GITHUB_CHECK, 'Kitden will contact GitHub to check the selected public revisions.');
  p.session.cancel();
  assert.equal(p.last().step, 'idle');
  await p.session.check();
  assert.equal(resolves(p.asks).length, 0);
  // Only the press after the notice asks, once: the text as held, the ticked rows, the place.
  p.session.confirm();
  p.session.check();
  p.session.check();
  assert.equal(p.last().step, 'busy');
  assert.deepEqual(resolves(p.asks).map((a) => a.body), [{ project: 'p1', client: 'codex', text: 'KIT TEXT', rows: [1, 2] }]);
  assert.deepEqual(Object.keys(resolves(p.asks)[0].body), ['project', 'client', 'text', 'rows']);
});

test('the check is never offered in the demo', async () => {
  const p = await picking({ demo: true });
  assert.equal(p.last().open, false);
  p.session.toggle(1);
  p.session.confirm();
  await p.session.check();
  assert.deepEqual([p.last().picked, p.last().step, resolves(p.asks).length], [[], 'idle', 0]);
});

async function checked(p, ordinals, answerRows, status = 200) {
  for (const ordinal of ordinals) p.session.toggle(ordinal);
  p.session.confirm();
  p.session.check();
  resolves(p.asks).at(-1).resolve(status === 200 ? answer(answerRows) : { ok: false, status, data: answerRows });
  await settle();
}

test('each result is shown as the server gives it; a preview waits for every tick to pass', async () => {
  const p = await picking();
  const why = 'GitHub has no public copy of this skill at this commit.';
  await checked(p, [1, 2], [passed(1, 'tidy'), failedRow(2, 'fmt', why)]);
  assert.deepEqual([p.last().step, p.last().ready], ['done', false]);
  assert.deepEqual(p.last().results, [passed(1, 'tidy'), failedRow(2, 'fmt', why)]);
  await p.session.preview();
  assert.equal(p.added.length, 0);
  // Unticking the failed row drops every result: the rest is checked again before a preview.
  p.session.toggle(2);
  assert.deepEqual([p.last().step, p.last().results, p.last().ready], ['idle', null, false]);
  p.session.confirm();
  p.session.check();
  resolves(p.asks).at(-1).resolve(answer([passed(1, 'tidy')]));
  await settle();
  assert.equal(p.last().ready, true);
  assert.deepEqual(resolves(p.asks).at(-1).body.rows, [1]);
});

test('a preview adds one ordinary skill add per row, with the id and the project', async () => {
  const p = await picking();
  await checked(p, [1, 2], [passed(1, 'tidy'), passed(2, 'fmt')]);
  assert.equal(await p.session.preview(), true);
  assert.deepEqual(p.added, [{
    bodies: [
      { action: 'skill.install', targets: [{ client: 'codex' }], params: { discovery: 'kit-111111111111111111111111', project: 'p1' } },
      { action: 'skill.install', targets: [{ client: 'codex' }], params: { discovery: 'kit-222222222222222222222222', project: 'p1' } },
    ],
    opts: { picked: 'p1' },
  }]);
  assert.deepEqual(kitBody(passed(1, 'tidy'), 'codex', 'p1'), p.added[0].bodies[0]);
});

test('a tray that holds other rows blocks the Kit batch before and after the check, untouched', async () => {
  const p = await picking();
  p.trayKeys.list = ['other'];
  p.session.toggle(1);
  p.session.confirm();
  assert.deepEqual([p.last().step, p.last().blocked], ['idle', true]);
  assert.equal(OCCUPIED, 'Apply or cancel the changes in preview first.');
  // Cleared: the check goes; the tray fills again while it is out.
  p.trayKeys.list = [];
  p.session.refresh();
  assert.equal(p.last().blocked, false);
  p.session.confirm();
  p.session.check();
  p.trayKeys.list = ['other'];
  resolves(p.asks).at(-1).resolve(answer([passed(1, 'tidy')]));
  await settle();
  assert.deepEqual([p.last().step, p.last().blocked], ['done', true]);
  assert.equal(await p.session.preview(), false);
  assert.equal(p.added.length, 0);
  // The Kit's own rows in the tray do not block it.
  const p2 = await picking();
  await checked(p2, [1], [passed(1, 'tidy')]);
  p2.trayKeys.list = [keyFor(kitBody(passed(1, 'tidy'), 'codex', 'p1'))];
  p2.session.refresh();
  assert.equal(p2.last().blocked, false);
  assert.equal(await p2.session.preview(), true);
});

test('a refused preview with no row named says the server words and asks for a fresh check', async () => {
  const p = await picking();
  await checked(p, [1], [passed(1, 'tidy')]);
  p.refuse("Check this skill's source again.");
  assert.equal(await p.session.preview(), false);
  assert.deepEqual([p.last().step, p.last().results, p.last().message, p.last().picked], ['idle', null, "Check this skill's source again.", [1]]);
});

test('a refused preview puts the server words on the row it names and keeps the others', async () => {
  const p = await picking();
  await checked(p, [1, 2], [passed(1, 'tidy'), passed(2, 'fmt')]);
  const why = "Check this skill's source again.";
  p.refuse(why, keyFor(kitBody(passed(2, 'fmt'), 'codex', 'p1')));
  assert.equal(await p.session.preview(), false);
  assert.deepEqual([p.last().step, p.last().message, p.last().ready, p.last().picked], ['done', '', false, [1, 2]]);
  assert.deepEqual(p.last().results, [passed(1, 'tidy'), failedRow(2, 'fmt', why)]);
  // No silent partial batch: nothing more goes to the tray until fmt is unticked or checked again.
  await p.session.preview();
  assert.equal(p.added.length, 1);
  p.session.confirm();
  p.session.check();
  assert.deepEqual(resolves(p.asks).at(-1).body.rows, [1, 2]);
});

test('rows the tray did not take for another cause keep their results, with no words', async () => {
  for (const before of [null, 'old']) {
    const p = await picking();
    if (before) p.oldNotice('An older refusal.');
    await checked(p, [1], [passed(1, 'tidy')]);
    p.busyTray();
    assert.equal(await p.session.preview(), false);
    assert.deepEqual([p.last().step, p.last().message, p.last().ready], ['done', '', true]);
    assert.deepEqual(p.last().results, [passed(1, 'tidy')]);
  }
});

test('a second preview while the first is out asks nothing', async () => {
  const p = await picking();
  await checked(p, [1], [passed(1, 'tidy')]);
  const letGo = p.holdAdds();
  const first = p.session.preview();
  assert.deepEqual([p.last().previewing, p.last().ready], [true, false]);
  assert.equal(await p.session.preview(), false);
  letGo();
  assert.equal(await first, true);
  assert.equal(p.added.length, 1);
  assert.equal(p.last().previewing, false);
});

test('a failed check says the server words, and the rows can be checked again', async () => {
  const p = await picking();
  await checked(p, [1], { detail: 'Codex is turned off in Kitden.' }, 409);
  assert.deepEqual([p.last().step, p.last().message, p.last().picked], ['idle', 'Codex is turned off in Kitden.', [1]]);
  p.session.confirm();
  p.session.check();
  resolves(p.asks).at(-1).resolve({ ok: false, status: 500, data: null });
  await settle();
  assert.equal(p.last().message, CHECK_FAILED);
});

test('a new file, place, tick, compare, read of the setup or check drops the results', async () => {
  const drops = {
    file: (p) => p.session.file({ text: 'OTHER' }),
    project: (p) => p.session.target({ project: 'p2' }),
    client: (p) => p.session.target({ client: 'cursor' }),
    tick: (p) => p.session.toggle(2),
    compare: (p) => p.session.ask(),
    read: (p) => p.session.read(),
  };
  for (const [what, drop] of Object.entries(drops)) {
    const p = await picking();
    await checked(p, [1], [passed(1, 'tidy')]);
    assert.equal(p.last().ready, true, what);
    drop(p);
    assert.deepEqual([p.last().step, p.last().results, p.last().ready], ['idle', null, false], what);
    assert.equal(await p.session.preview(), false, what);
  }
  // Ticks stay, except with a new file; a stale row can be ticked, and nothing is checked.
  const p = await picking();
  p.session.toggle(1);
  p.session.read();
  assert.deepEqual([p.last().open, p.last().picked], [false, [1]]);
  p.session.toggle(2);
  p.session.confirm();
  assert.deepEqual([p.last().picked, p.last().step], [[1, 2], 'idle']);
  p.session.file({ text: 'OTHER' });
  assert.deepEqual(p.last().picked, []);
});

const facts = (rows, more) => ({ ok: true, status: 200, data: { rows, ...more } });
const compareAsks = (asks) => asks.filter((a) => a.url === '/api/kits/compare');

test('an answer made in a scan or after a failed one is stale', async () => {
  for (const [said, scanFailed] of [[{ rescanning: true }, undefined], [{ scan_failed: true }, true], [{ rescanning: true, scan_failed: true }, true]]) {
    const p = await picking();
    p.session.toggle(1);
    p.session.ask();
    compareAsks(p.asks).at(-1).resolve(facts(MIXED, said));
    await settle();
    const view = p.views.at(-1);
    assert.deepEqual([view.state, view.stale, view.scanFailed, view.rows], ['rows', true, scanFailed, MIXED]);
    assert.deepEqual([p.last().open, p.last().can, p.last().picked], [false, true, [1]]);
    await p.session.confirm();
    await p.session.check();
    assert.equal(p.last().step, 'idle');
    assert.equal(resolves(p.asks).length, 0);
  }
});

test('asking again keeps the rows on screen and the picks', async () => {
  const p = await picking();
  p.session.toggle(1);
  p.session.ask();
  assert.deepEqual(p.views.at(-1), { state: 'loading', rows: MIXED });
  assert.deepEqual([p.last().open, p.last().can], [false, true]);
  p.session.toggle(2);
  // A second ask before the first answer still has them, and so has a pick of the same place.
  p.session.target({ project: 'p1', client: 'codex' });
  assert.deepEqual(p.views.at(-1), { state: 'loading', rows: MIXED });
  const now = [skill(1, 'tidy', 'here'), ...MIXED.slice(1)];
  compareAsks(p.asks).at(-1).resolve(facts(now, { name: 'website' }));
  await settle();
  assert.deepEqual(p.last().picked, [2]);
  p.session.ask();
  assert.deepEqual(p.views.at(-1), { state: 'loading', rows: now, name: 'website' });
  // A stale answer drops the picks that are not Missing any more too.
  compareAsks(p.asks).at(-1).resolve(facts([now[0], skill(2, 'fmt', 'here')], { rescanning: true }));
  await settle();
  assert.deepEqual(p.last().picked, []);
});

test('another file, project or client carries no rows over', async () => {
  const changes = {
    file: (p) => p.session.file({ text: 'OTHER' }),
    'the same file again': (p) => p.session.file({ text: 'KIT TEXT' }),
    link: (p) => p.session.link('https://gist.github.com/someone/0123456789abcdef0123'),
    project: (p) => p.session.target({ project: 'p2' }),
    client: (p) => p.session.target({ client: 'cursor' }),
  };
  for (const [what, change] of Object.entries(changes)) {
    const p = await picking();
    change(p);
    assert.deepEqual(p.views.at(-1), { state: 'loading' }, what);
    assert.equal(p.last().can, false, what);
    p.session.toggle(1);
    assert.deepEqual(p.last().picked, [], what);
    p.asks.at(-1).resolve({ ok: false, status: 500, data: null });
    await settle();
  }
  const p = await picking();
  p.session.edit();
  assert.deepEqual([p.views.at(-1), p.last().can], [{ state: 'idle' }, false]);
});

test('toggleAll picks every missing skill once, then clears', async () => {
  const p = await picking();
  p.session.toggle(2);
  const before = p.checks.length;
  p.session.toggleAll();
  assert.deepEqual([p.last().picked, p.checks.length], [[1, 2], before + 1]);
  p.session.toggleAll();
  assert.deepEqual([p.last().picked, p.checks.length], [[], before + 2]);
  assert.notEqual(p.checks.at(-1), p.checks.at(-2));
  // While the rows are asked again too; never in the demo.
  p.session.ask();
  p.session.toggleAll();
  assert.deepEqual(p.last().picked, [1, 2]);
  const demo = await picking({ demo: true });
  demo.session.toggleAll();
  assert.deepEqual([demo.last().picked, demo.last().can], [[], false]);
});

test('a check answered with a scan fact gives no results', async () => {
  for (const [rows, said, scanFailed] of [
    [[], { rescanning: true }, undefined], [[passed(1, 'tidy')], { rescanning: true }, undefined],
    [[], { scan_failed: true }, true], [[passed(1, 'tidy')], { scan_failed: true }, true],
  ]) {
    const p = await picking();
    p.session.toggle(1);
    p.session.confirm();
    p.session.check();
    resolves(p.asks).at(-1).resolve(facts(rows, said));
    await settle();
    assert.deepEqual([p.last().step, p.last().results, p.last().open, p.last().picked], ['idle', null, false, [1]]);
    const view = p.views.at(-1);
    assert.deepEqual([view.state, view.stale, view.scanFailed, view.rows], ['rows', true, scanFailed, MIXED]);
    assert.equal(await p.session.preview(), false);
  }
});

test('a tray filled while the notice shows stops the check', async () => {
  const p = await picking();
  p.session.toggle(1);
  p.session.confirm();
  assert.equal(p.last().step, 'confirm');
  p.trayKeys.list = ['other'];
  p.session.check();
  await settle();
  assert.equal(resolves(p.asks).length, 0);
  assert.deepEqual([p.last().step, p.last().blocked, p.last().picked], ['idle', true, [1]]);
});

test('a preview whose check is gone answers false', async () => {
  const gone = {
    tick: (p) => p.session.toggle(2),
    read: (p) => p.session.read(),
    close: (p) => p.session.drop(),
  };
  for (const [what, go] of Object.entries(gone)) {
    const p = await picking();
    await checked(p, [1], [passed(1, 'tidy')]);
    const letGo = p.holdAdds();
    const out = p.session.preview();
    go(p);
    letGo();
    assert.equal(await out, false, what);
    // The tray keeps the rows.
    assert.deepEqual(p.added.map((a) => a.bodies.length), [1], what);
  }
});

test('an older check answer, or one a read began under, is dropped', async () => {
  const p = await picking();
  p.session.toggle(1);
  p.session.confirm();
  p.session.check();
  // A tick and another check: the first answer is old.
  p.session.toggle(2);
  p.session.confirm();
  p.session.check();
  const [first, second] = resolves(p.asks);
  first.resolve(answer([passed(1, 'tidy')]));
  await settle();
  assert.equal(p.last().step, 'busy');
  second.resolve(answer([passed(1, 'tidy'), passed(2, 'fmt')]));
  await settle();
  assert.deepEqual(p.last().results.map((r) => r.ordinal), [1, 2]);
  // A read that began while it was out: not shown as current.
  p.session.toggle(2);
  p.session.confirm();
  p.session.check();
  p.session.read();
  resolves(p.asks).at(-1).resolve(answer([passed(1, 'tidy')]));
  await settle();
  assert.deepEqual([p.last().step, p.last().results], ['idle', null]);
  // After close nothing answers.
  const q = await picking();
  q.session.toggle(1);
  q.session.confirm();
  q.session.check();
  const before = q.checks.length;
  q.session.drop();
  resolves(q.asks).at(-1).resolve(answer([passed(1, 'tidy')]));
  await settle();
  assert.equal(q.checks.length, before);
});

test('a result is drawn from text nodes, in the server words', () => {
  const texts = (node) => [node.textContent, ...node.children.flatMap((child) => (typeof child === 'string' ? [child] : texts(child)))].filter(Boolean);
  const name = '<img src=x onerror=alert(1)>';
  const bad = resultBlock(failedRow(2, name, 'This skill has an unsafe path.'), 'codex');
  assert.ok(texts(bad).includes('This skill has an unsafe path.'));
  const good = resultBlock(passed(1, 'tidy', { content: name, content_cut: false }), 'codex');
  const all = texts(good);
  assert.equal(CHECKED, 'Checked');
  // Under Details the whole name comes first.
  const details = good.children[0];
  assert.deepEqual([details.children[0].textContent, details.children[1].textContent], ['Details', 'tidy']);
  assert.equal(resultBlock(passed(1, name), 'codex').children[0].children[1].textContent, name);
  for (const word of ['acme/kit-skills', SHA, 'skills/tidy', 'SKILL.md', 'run.sh', name, '/p1/.agents/skills/tidy', 'Cursor']) {
    assert.ok(all.some((text) => text.includes(word)), word);
  }
  assert.ok(!all.includes(CUT));
  assert.ok(texts(resultBlock(passed(1, 'tidy', { content_cut: true }), 'codex')).includes(CUT));
  const link = (function find(node) { return node.tag === 'a' ? node : node.children.map(find).find(Boolean); })(good);
  assert.equal(link.href, `https://github.com/acme/kit-skills/tree/${SHA}/skills/tidy`);
  // A skill at the repository's root: the tree at the commit, with no "/." after it.
  assert.equal(sourceUrl({ repo: 'acme/kit-skills', commit: SHA, path: '.' }), `https://github.com/acme/kit-skills/tree/${SHA}`);
  // Where it is added: the short path, the whole one in the title.
  const home = resultBlock(passed(1, 'tidy', { target: '/Users/me/work/p1/.agents/skills/tidy' }), 'codex');
  const short = (function find(node) { return node.textContent === '~/work/p1/.agents/skills/tidy' ? node : node.children.map((c) => (typeof c === 'string' ? null : find(c))).find(Boolean); })(home);
  assert.ok(short, 'short path shown');
  assert.equal(short.title, '/Users/me/work/p1/.agents/skills/tidy');
  assert.equal(link.rel, 'noopener noreferrer');
  assert.equal(typeof NOT_SAFETY, 'string');
  assert.equal(CHECK, 'Check selected sources');
});

test('Check selected sources is offered before a check and again after a refused one', async () => {
  const { offersCheck } = await import('../../src/kitden/web/static/js/kits.js');
  assert.equal(offersCheck({ step: 'idle', ready: false, previewing: false }), true);
  for (const step of ['confirm', 'busy']) assert.equal(offersCheck({ step, ready: false, previewing: false }), false, step);
  // Every ticked row passed: a preview is the step, not another check.
  assert.equal(offersCheck({ step: 'done', ready: true, previewing: false }), false);
  // A row the check or the tray refused ("Check this skill's source again."): no dead end.
  assert.equal(offersCheck({ step: 'done', ready: false, previewing: false }), true);
  assert.equal(offersCheck({ step: 'done', ready: false, previewing: true }), false);
});

test('a missing skill a Kit file carries can be ticked; one that differs cannot', () => {
  assert.equal(canTick(row('missing')), true);
  assert.equal(canTick({ ...row('missing'), has_files: true, files: [] }), true);
  assert.equal(canTick({ ...row('yours'), has_files: true, files: [] }), false);
});

// A Kit with files. The sender: a Name and an Include files switch on the Kits page; the receiver:
// file rows that can be ticked, checked at once with no GitHub words, and read before adding.
const { checkWords, FROM_FILE, refCount, RUNS } = await import('../../src/kitden/web/static/js/kits.js');
const { data } = await import('../../src/kitden/web/static/js/store.js');
const { FILE_NAME, fileCount, FILES_IN, INCLUDE_FILES, kitFileName, NAME_LABEL, nameProblem, nameSeed, NO_NAME, sizeWords, usableName } = await import('../../src/kitden/web/static/js/kit-share.js');

test('the file name is the Kit name in lower case letters and digits', () => {
  assert.equal(kitFileName('Code review'), 'kitden-kit-code-review.json');
  assert.equal(kitFileName('Фронтенд'), 'kitden-kit-фронтенд.json');
  assert.equal(kitFileName('Бэкенд'), 'kitden-kit-бэкенд.json');
  assert.equal(kitFileName('  UI & design!! '), 'kitden-kit-ui-design.json');
  assert.equal(kitFileName(`${'a'.repeat(39)} b`), `kitden-kit-${'a'.repeat(39)}.json`);
  // Combining marks stay in the word.
  assert.equal(kitFileName('हिन्दी'), 'kitden-kit-हिन्दी.json');
  assert.equal(kitFileName('!!!'), 'kitden-kit.json');
  assert.equal(kitFileName(''), 'kitden-kit.json');
  assert.deepEqual([INCLUDE_FILES, FILES_IN, NAME_LABEL, FILE_NAME], ['Include files', 'Files included', 'Name', 'File name']);
  assert.deepEqual([fileCount(1), fileCount(3), sizeWords(512), sizeWords(2048)], ['1 file', '3 files', '512 B', '2.0 KB']);
});

test('the name rule is the server one', () => {
  // The length is in code points: 60 fit, 61 do not. A name needs a letter or digit, as on the
  // server, so the emoji come after one.
  assert.equal(nameProblem(`a${'😀'.repeat(59)}`), null);
  assert.equal(nameProblem(`a${'😀'.repeat(60)}`), 'length');
  assert.equal(nameProblem('😀'.repeat(61)), 'length');
  assert.equal(nameProblem('😀'.repeat(60)), 'length');
  assert.equal(nameProblem('  Code review  '), null);
  for (const bad of ['a\nb', 'a b', 'a‮b', 'a⁦b', '﻿a', 'a\u0000', 'a', 'a\uD800']) assert.equal(nameProblem(bad), 'control', JSON.stringify(bad));
  // Direction marks are hidden too.
  for (const bad of ['a‎b', 'a‏b', 'a؜b']) assert.equal(nameProblem(bad), 'control', JSON.stringify(bad));
  // A letter or a decimal digit: "²" alone is not one.
  for (const short of ['', '   ', '!!!', 'a'.repeat(61), '²']) assert.equal(nameProblem(short), 'length', short);
  assert.equal(nameProblem('v2'), null);
  for (const secret of ['ghp_' + 'c'.repeat(36), 'token: abc12345xyz', 'https://me:pw@example.com', 'AIza' + 'b'.repeat(35)]) assert.equal(nameProblem(secret), 'secret', secret);
  // A word with a secret's name but no value, and a reference, are not secrets.
  for (const fine of ['token', 'password: $PASS', 'Secret santa 2026', 'Бэкенд']) assert.equal(nameProblem(fine), null, fine);
  // The server's own rule names the same characters.
  const files = readFileSync(new URL('../../src/kitden/kit_files.py', import.meta.url), 'utf8');
  assert.match(files, /^MAX_NAME = 60$/m);
  assert.match(files, /^NOT_IN_NAME = \("Cc", "Zl", "Zp", "Cs", "Co", "Cn"\)$/m);
});

test('the name rule answers as the server for each name in the shared table', () => {
  // tests/fixtures/kits/name-rule.json: the server's answers (test_kit_files.py reads it too).
  const table = JSON.parse(readFileSync(new URL('../fixtures/kits/name-rule.json', import.meta.url), 'utf8'));
  assert.ok(table.length > 50);
  for (const [name, problem] of table) assert.equal(nameProblem(name), problem, JSON.stringify(name));
});

test('the name starts as the kind of work, never as the project\'s folder', () => {
  const real = data.projects;
  data.projects = [{ id: 'p1', path: '/home/me/work/acme-merger' }];
  try {
    assert.equal(nameSeed('UI & design'), 'UI & design');
    // An empty Kit, also where a caller still names the project.
    assert.equal(nameSeed(''), '');
    assert.equal(nameSeed('', 'p1'), '');
    assert.equal(nameSeed('ghp_' + 'c'.repeat(36)), '');
  } finally {
    data.projects = real;
  }
});

test('the usable name is trimmed and composed, or empty', () => {
  assert.equal(usableName('  Code review '), 'Code review');
  assert.equal(usableName('Cafe\u0301'), 'Caf\u00e9');
  for (const none of ['', '   ', '!!!', 'a'.repeat(61), 'mode=dev token=sample1234']) assert.equal(usableName(none), '', none);
});

const PACKAGE = '{\n  "format": "kitden-kit-with-files",\n  "version": 1,\n  "name": "website",\n  "kit": {"version": 1, "items": [{"kind": "skill", "name": "review", "repo": "demo-owner/review-skills", "commit": "c0ffee0000000000000000000000000000000000", "path": "skills/review"}]},\n  "skills": []\n}\n';
const PACKED = [{ item: ids.private, files: [{ path: 'SKILL.md', size: 12, text: '<b>hi</b>\n' }] }];
const packAnswer = (more = {}) => made({ kit: PACKAGE, shared: [{ item: ids.review, label: null }], excluded: [], packed: PACKED, package: true, ...more });

// A session with a Kit of one skill, and `answered(answer)`: asked once more, with that answer in.
function naming() {
  const it = sharing();
  it.session.hold({ project: 'p1', client: 'claude_code' });
  it.session.addMany([item.review]);
  it.answered = async (answer) => {
    it.session.ask();
    it.asks.at(-1).resolve(answer);
    await settle();
  };
  return it;
}
const plainAnswer = () => made({ kit: KIT, shared: [{ item: ids.review, label: null }], excluded: [], packed: [], package: false });

test('shareSession sends with_files only when on', async () => {
  const { asks, session } = naming();
  assert.equal(session.files, false);
  session.seedName('Testing');
  session.ask();
  assert.deepEqual(asks[0].body, { project: 'p1', client: 'claude_code', items: [ids.review], name: 'Testing' });
  session.setFiles(true);
  session.ask();
  assert.deepEqual(asks[1].body, { project: 'p1', client: 'claude_code', items: [ids.review], with_files: true, name: 'Testing' });
  session.fetch();
  assert.deepEqual([asks[2].body.with_files, asks[2].body.download], [true, true]);
  session.setFiles(false);
  session.ask();
  assert.deepEqual(Object.keys(asks[3].body).sort(), ['client', 'items', 'name', 'project']);
});

test('every request holds the name', () => {
  const { asks, session } = naming();
  session.ask();
  session.setName('Docs');
  session.ask();
  session.fetch();
  session.setFiles(true);
  session.ask();
  session.setFiles(false);
  session.ask();
  session.setName('');
  session.ask();
  assert.deepEqual(asks.map((ask) => ask.body.name), ['', 'Docs', 'Docs', 'Docs', 'Docs', '']);
});

test('a decomposed name and one with spaces are sent trimmed and composed', () => {
  const { asks, session } = naming();
  session.setName('  Cafe\u0301 kit ');
  session.ask();
  assert.equal(asks[0].body.name, 'Caf\u00e9 kit');
  // What the person typed stays as typed.
  assert.equal(session.name, '  Cafe\u0301 kit ');
});

test('the placeholder is never sent', () => {
  assert.equal(NO_NAME, 'Kitden Kit');
  assert.match(BUILDER_SOURCE, /name\.placeholder = NO_NAME;/);
  const { asks, session } = naming();
  session.seedName(nameSeed(''));
  session.ask();
  session.setFiles(true);
  session.ask();
  assert.equal(session.name, '');
  assert.ok(!JSON.stringify(asks.map((ask) => ask.body)).includes(NO_NAME));
});

test('a rename of a Kit with files asks again with the switch off', async () => {
  const { asks, session, answered } = naming();
  await answered(packAnswer());
  assert.equal(session.files, false);
  assert.equal(session.setName('Docs'), true);
  assert.equal(session.kit, null);
  session.ask();
  assert.equal(asks[1].body.name, 'Docs');
  // One still being made, or one that failed, too.
  assert.equal(session.setName('Docs 2'), true);
  await answered(made({ detail: 'Kitden is busy.' }, 500));
  assert.equal(session.setName('Docs 3'), true);
});

test('a rename of a Kit with references only asks nothing', async () => {
  const { session, answered } = naming();
  for (const files of [false, true]) {
    session.setFiles(files);
    await answered(plainAnswer());
    assert.equal(session.setName(`Docs ${files}`), false);
    assert.equal(session.kit, KIT);
  }
});

test('a change that leaves the usable name as it was asks nothing', async () => {
  const { session, answered } = naming();
  session.setName('Docs');
  await answered(packAnswer());
  assert.equal(session.setName(' Docs '), false);
  assert.equal(session.kit, PACKAGE);
  assert.equal(session.name, ' Docs ');
  // Refused and empty are the same to the file: no name.
  session.setName('!!!');
  await answered(packAnswer());
  assert.equal(session.setName(''), false);
});

test('a shorter name asks again after the whole file was refused', async () => {
  const { session, answered } = naming();
  session.setName('A long name');
  await answered(made({ detail: 'The Kit is too large.', excluded: [] }, 422));
  assert.equal(session.setName('A'), true);
});

test('a refused name blocks Share link, an empty one does not', () => {
  const { session } = naming();
  for (const [name, ok] of [['', true], ['  ', true], ['Docs', true], ['a'.repeat(61), false], ['!!!', false], ['token: abc12345xyz', false]]) {
    session.setName(name);
    assert.equal(session.nameOk, ok, name);
  }
});

test('toggling Include files drops the document until the new answer', async () => {
  const { asks, session } = sharing();
  session.hold({ project: 'p1', client: 'claude_code' });
  session.addMany([item.review]);
  session.ask();
  asks[0].resolve(made({ kit: KIT, shared: [{ item: ids.review, label: null }], excluded: [] }));
  await settle();
  assert.equal(session.kit, KIT);
  session.ask();
  session.setFiles(true);
  assert.equal(session.kit, null);
  // The answer asked before the switch is dropped; the new one is shown.
  asks[1].resolve(made({ kit: KIT, shared: [], excluded: [] }));
  await settle();
  assert.equal(session.kit, null);
  session.ask();
  asks[2].resolve(packAnswer());
  await settle();
  assert.equal(session.kit, PACKAGE);
});

test('an older answer is dropped after a rename', async () => {
  const { views, asks, session } = sharing();
  session.hold({ project: 'p1', client: 'claude_code' });
  session.addMany([item.review]);
  session.setFiles(true);
  session.ask();
  asks[0].resolve(packAnswer());
  await settle();
  session.ask();
  assert.equal(session.setName('Other'), true);
  asks[1].resolve(packAnswer({ kit: 'old' }));
  await settle();
  assert.ok(!views.some((view) => view.kit === 'old'));
  assert.equal(session.kit, null);
  session.ask();
  assert.equal(asks[2].body.name, 'Other');
});

test('a rename of a package drops it and asks again; of a plain Kit it only names the file', async () => {
  const { asks, session } = sharing();
  session.hold({ project: 'p1', client: 'claude_code' });
  session.addMany([item.review]);
  session.ask();
  asks[0].resolve(made({ kit: KIT, shared: [{ item: ids.review, label: null }], excluded: [] }));
  await settle();
  assert.equal(session.setName('Docs'), false);
  assert.equal(session.kit, KIT);
  assert.equal(session.name, 'Docs');
  // Once edited, a seed does not replace it.
  session.seedName('Testing');
  assert.equal(session.name, 'Docs');
  session.setFiles(true);
  session.ask();
  asks[1].resolve(packAnswer());
  await settle();
  assert.equal(session.setName('Docs 2'), true);
  assert.equal(session.kit, null);
  assert.equal(asks.length, 2);
});

test('a name the page refuses is not sent; the Kit then has no name', async () => {
  const { asks, session } = sharing();
  session.hold({ project: 'p1', client: 'claude_code' });
  session.addMany([item.review]);
  session.setFiles(true);
  for (const [i, bad] of ['!!!', 'a'.repeat(61), 'token: abc12345xyz'].entries()) {
    session.setName(bad);
    session.ask();
    assert.equal(asks[i].body.name, '', bad);
  }
});

test('after a refused name, a new name asks again', async () => {
  const { asks, session } = sharing();
  session.hold({ project: 'p1', client: 'claude_code' });
  session.addMany([item.review]);
  session.setFiles(true);
  session.setName('Fine name');
  session.ask();
  asks[0].resolve(made({ detail: 'The request is not valid.' }, 400));
  await settle();
  assert.equal(session.setName('Other name'), true);
  // With the switch off too: every request holds the name.
  session.setFiles(false);
  session.ask();
  asks[1].resolve(made({ detail: 'The request is not valid.' }, 400));
  await settle();
  assert.equal(session.setName('Third'), true);
});

test('a retry keeps the name the person typed', async () => {
  const { asks, session } = sharing();
  session.hold({ project: 'p1', client: 'claude_code' });
  session.seedName('Testing');
  session.setName('Mine');
  session.addMany([item.review]);
  session.setFiles(true);
  session.ask();
  asks[0].resolve(made({ detail: 'Kitden is busy.' }, 500));
  await settle();
  session.ask();
  assert.equal(asks[1].body.name, 'Mine');
  session.seedName('Testing');
  assert.equal(session.name, 'Mine');
});

test('resetFiles turns the switch off for a new Kit', async () => {
  const { asks, session } = sharing();
  session.hold({ project: 'p1', client: 'claude_code' });
  session.addMany([item.review]);
  session.setFiles(true);
  session.resetFiles();
  assert.equal(session.files, false);
  assert.equal(asks.length, 0);
  session.ask();
  assert.equal('with_files' in asks[0].body, false);
});

test('shareState keeps packed rows', () => {
  const view = shareState(packAnswer());
  assert.deepEqual([view.state, view.packed, view.package], ['doc', PACKED, true]);
  assert.deepEqual(shareState(made({ kit: KIT, shared: [], excluded: [], packed: [], package: false })).packed, []);
});

test('kitFields reads a package\'s kit', () => {
  assert.deepEqual(kitFields(PACKAGE), [{ title: 'review', path: 'demo-owner/review-skills', key: 'c0ffee0000000000000000000000000000000000', summary: 'skills/review' }]);
  assert.deepEqual(kitFields('{"format": "kitden-kit-with-files", "version": 1, "kit": null, "skills": []}'), []);
});

test('the save names the file from the Kit name', () => {
  const realURL = globalThis.URL;
  globalThis.URL = { createObjectURL: () => 'blob:kit', revokeObjectURL: () => {} };
  const clicked = [];
  const realCreate = document.createElement;
  document.createElement = (tag) => Object.assign(node(tag), { click() { clicked.push(this.download); }, remove() {} });
  document.body = { append: () => {} };
  try {
    saveKit(PACKAGE, 'website');
    saveKit(KIT, '');
  } finally {
    document.createElement = realCreate;
    globalThis.URL = realURL;
  }
  assert.deepEqual(clicked, ['kitden-kit-website.json', 'kitden-kit.json']);
});

const fileRow = (ordinal, name, key = 'missing') => ({ ordinal, name, kind: 'skill', key, status: `S-${key}`, reason: `R-${key}.`, has_files: true, files: [{ path: 'SKILL.md', size: 30 }] });
const fileResult = (ordinal, name, more = {}) => ({
  ordinal, name, id: `kit-${String(ordinal).repeat(24)}`, description: '', content: '', content_cut: false, has_files: true,
  files: [{ path: 'SKILL.md', script: false }], texts: [{ path: 'SKILL.md', size: 30, text: `---\nname: ${name}\n---\n<img src=x>\n` }],
  target: `/p1/.agents/skills/${name}`, readers: ['codex'], readers_known: true, ...more,
});

test('confirm on file rows only checks at once with no GitHub words, also while busy', async () => {
  const p = await picking({ rows: [...MIXED, fileRow(7, 'notes'), fileRow(8, 'lint', 'yours')] });
  assert.deepEqual(p.last().tickable, [1, 2, 7]);
  p.session.toggle(7);
  p.session.confirm();
  assert.equal(resolves(p.asks).length, 1);
  assert.deepEqual(resolves(p.asks)[0].body.rows, [7]);
  assert.equal(p.last().step, 'busy');
  assert.equal(refCount(p.last()), 0);
  assert.deepEqual(checkWords(p.last()), []);
  resolves(p.asks)[0].resolve(answer([fileResult(7, 'notes')]));
  await settle();
  assert.deepEqual([p.last().step, p.last().ready], ['done', true]);
  // A reference with it: today's notice, with the count of references only.
  p.session.toggle(1);
  p.session.confirm();
  assert.equal(p.last().step, 'confirm');
  assert.equal(refCount(p.last()), 1);
  assert.deepEqual(checkWords(p.last()), [checkCount(1), GITHUB_CHECK]);
  p.session.check();
  assert.deepEqual(checkWords(p.last()), [checkCount(1), GITHUB_CHECK]);
  assert.deepEqual(resolves(p.asks).at(-1).body.rows, [1, 7]);
});

test('resultBlock for a file row shows texts as text, the run fact, no GitHub link', () => {
  const texts = (node) => [node.textContent, ...node.children.flatMap((child) => (typeof child === 'string' ? [child] : texts(child)))].filter(Boolean);
  const find = (node, test) => (test(node) ? node : node.children.map((c) => (typeof c === 'string' ? null : find(c, test))).find(Boolean));
  const block = resultBlock(fileResult(7, 'notes', { runs: true }), 'codex');
  const all = texts(block);
  assert.equal(FROM_FILE, 'Kit file');
  assert.equal(RUNS, 'Claude Code can run commands from this skill by itself.');
  for (const word of ['Adds to', 'Read by', 'Source', 'Kit file', RUNS, 'Files', 'SKILL.md', '---\nname: notes\n---\n<img src=x>\n']) assert.ok(all.includes(word) || all.some((t) => t.includes(word)), word);
  for (const word of ['Commit', 'Folder', 'Open on GitHub']) assert.ok(!all.includes(word), word);
  assert.equal(find(block, (n) => n.tag === 'a'), undefined);
  assert.equal(find(block, (n) => n.tag === 'pre').textContent, '---\nname: notes\n---\n<img src=x>\n');
  assert.ok(!texts(resultBlock(fileResult(7, 'notes'), 'codex')).includes(RUNS));
});

test('the comparison shows a package\'s name and clears it', async () => {
  assert.equal(kitState({ ok: true, status: 200, data: { rows: [], name: 'website' } }).name, 'website');
  assert.equal(kitState({ ok: true, status: 200, data: { rows: [] } }).name, undefined);
  const views = [];
  const { asks, post } = route();
  const session = kitSession({ show: (view) => views.push(view), post });
  session.target({ project: 'p1', client: 'codex' });
  session.file({ text: 'one' });
  asks[0].resolve({ ok: true, status: 200, data: { rows: [fileRow(1, 'notes')], name: 'website' } });
  await settle();
  assert.equal(views.at(-1).name, 'website');
  session.file({ text: 'two' });
  asks[1].resolve(answer([row('here')]));
  await settle();
  assert.equal(views.at(-1).name, undefined);
});

// --- Share link: the person's own gh makes a secret gist; the page copies its address ----------

const { COPY_AGAIN, gistLink, LINK_COPIED, LINK_FACT, LINK_STALE, linkPart, linkSharing, linkSession, linkState, NOT_COPIED, OPEN_GITHUB, SHARE_LINK } = await import('../../src/kitden/web/static/js/kit-share.js');
const GIST_LINK = 'https://gist.github.com/someone/0123456789abcdef0123';
const UNSURE = 'Could not tell whether the link was made. Check your GitHub gists before sharing again.';
// What the route answers: the saved Kit and its rows.
const SAVED = { id: '0123456789abcdef0123', link: GIST_LINK, account: 1001, name: 'Team Kit', description: 'Kitden Kit: Team Kit', updated: '2026-12-25T10:00:00Z', revision: 'a'.repeat(40), rows: [] };
const shared = (more = {}) => made({ ...SAVED, ...more });
const copiedView = { state: 'made', link: GIST_LINK, saved: SAVED, message: 'Link copied' };

// A Share link session on a stand-in route and clipboard: each ask and copy waits for the test.
function linking() {
  const views = [];
  const { asks, post } = route();
  const copies = [];
  const copy = (text) => new Promise((resolve, reject) => copies.push({ text, resolve, reject }));
  let kit = KIT;
  let name = 'Team Kit';
  const session = linkSession({ show: (view) => views.push(view), post, copy, kit: () => kit, name: () => name });
  return { views, asks, copies, session, setKit: (text) => { kit = text; }, setName: (text) => { name = text; } };
}

test('the Share link words are the pinned ones', () => {
  assert.deepEqual(
    [SHARE_LINK, LINK_FACT, LINK_COPIED, NOT_COPIED, COPY_AGAIN, OPEN_GITHUB, LINK_STALE],
    ['Share link', 'Sends the Kit name and contents to GitHub. Anyone with the link can read them.', 'Link copied', 'Could not copy', 'Copy again', 'Open on GitHub', 'A link was made for an earlier version of this Kit.'],
  );
});

test('only a gist address is taken as the link', () => {
  assert.equal(gistLink(GIST_LINK), GIST_LINK);
  assert.equal(gistLink(`${GIST_LINK}/${'a'.repeat(40)}`), `${GIST_LINK}/${'a'.repeat(40)}`);
  for (const bad of ['https://example.com/x', 'javascript:alert(1)', 'https://gist.github.com/someone/0123456789abcdef0123/x', ' https://gist.github.com/a/1', 'https://gist.github.com.evil/a/1', 7, null]) assert.equal(gistLink(bad), null, String(bad));
  assert.deepEqual(linkState(made({ detail: 'The GitHub CLI is not signed in.', help: 'gh auth login' }, 409)), { state: 'failed', message: 'The GitHub CLI is not signed in.', help: 'gh auth login' });
  assert.deepEqual(linkState(made({ detail: 'Could not make the link.' }, 502)), { state: 'failed', message: 'Could not make the link.', help: null });
  // An answer that does not say what happened may follow a gist that was made: check first.
  for (const answer of [made({ link: 'https://example.com/x' }), made({}, 502), made({}, 500), { ok: false, status: 0, data: null }, null]) {
    assert.deepEqual(linkState(answer), { state: 'failed', message: UNSURE, help: null }, JSON.stringify(answer));
  }
});

test('Link copied, whatever is known of the revision', async () => {
  const { views, asks, copies, session } = linking();
  session.press();
  const saved = { ...SAVED, updated: null, revision: null };
  asks[0].resolve(made(saved));
  await settle();
  copies[0].resolve();
  await settle();
  assert.deepEqual(views.at(-1), { ...copiedView, saved });
  session.again();
  copies[1].resolve();
  await settle();
  assert.deepEqual(views.at(-1), { ...copiedView, saved });
});

test('a gist that came out public is shown with Open on GitHub, and its link is not copied', async () => {
  const { views, asks, copies, session } = linking();
  session.press();
  const race = 'Another change was detected. Review on GitHub.';
  asks[0].resolve(made({ detail: race, state: 'race', link: GIST_LINK }, 502));
  await settle();
  assert.deepEqual(views.at(-1), { state: 'failed', message: race, help: null, link: GIST_LINK });
  session.again();
  assert.deepEqual(copies, []);
  const part = linkPart(session);
  const [note, acts, more] = part.node.children;
  const [copyAgain, open] = acts.children;
  part.show(views.at(-1));
  assert.deepEqual([note.textContent, acts.hidden, copyAgain.hidden, open.href], [race, false, true, GIST_LINK]);
  assert.equal(more.children[1].textContent, GIST_LINK);
  // Only a gist's address is opened.
  assert.deepEqual(linkState(made({ detail: race, state: 'race', link: 'https://example.com/x' }, 502)), { state: 'failed', message: race, help: null });
  // A link that was made has both, another failure none.
  part.show(copiedView);
  assert.deepEqual([acts.hidden, copyAgain.hidden, open.href], [false, false, GIST_LINK]);
  part.show({ state: 'failed', message: UNSURE, help: null });
  assert.equal(acts.hidden, true);
});

test('a Share link answer after the Kit went copies and shows nothing', async () => {
  for (const answer of [shared(), made({ detail: 'Kitden is busy. Try again when it is done.' }, 409), null]) {
    const { views, asks, copies, session } = linking();
    session.press();
    session.drop();
    assert.deepEqual(views.at(-1), { state: 'idle' });
    // The press is still out on the page: another Kit's press sends nothing meanwhile.
    assert.ok(linkSharing());
    const other = linking();
    await Promise.race([other.session.press(), settle()]);
    assert.equal(other.asks.length, 0);
    const shown = views.length;
    asks[0].resolve(answer);
    await settle();
    assert.equal(linkSharing(), null);
    assert.deepEqual([copies.length, views.length], [0, shown], JSON.stringify(answer));
    session.again();
    assert.equal(copies.length, 0);
    other.session.press();
    assert.equal(other.asks.length, 1);
    other.asks[0].resolve(null);
    await settle();
  }
});

test('the uncertain Share link words are the server ones', () => {
  const server = readFileSync(new URL('../../src/kitden/kit_link.py', import.meta.url), 'utf8');
  const page = readFileSync(new URL('../../src/kitden/web/static/js/kit-share.js', import.meta.url), 'utf8');
  const said = /^const LINK_UNSURE = "([^"]+)";$/m.exec(page);
  assert.ok(said, 'LINK_UNSURE in kit-share.js');
  assert.ok(server.includes(`\nGH_UNSURE = (\n    "${said[1]}"\n)\n`), said[1]);
  assert.equal(said[1], UNSURE);
});

test('the request holds the text and the checked name', async () => {
  const { asks, session, setName } = linking();
  setName('');
  session.press();
  assert.deepEqual(asks.map((a) => [a.url, a.body]), [['/api/kits/link', { text: KIT, name: '' }]]);
  asks[0].resolve(null);
  await settle();
  // The name as the server takes it, none, or one that is refused: nothing is sent then.
  const kit = shareSession({ show: () => {}, post: () => assert.fail('sent') });
  for (const [typed, named] of [['', ''], ['  ', ''], [' Team Kit ', 'Team Kit'], ['...', null], ['password=hunter2abc99', null]]) {
    kit.setName(typed);
    assert.equal(kit.named, named, typed);
  }
  setName(null);
  await session.press();
  assert.equal(asks.length, 1);
});

test('Link copied only after the copy worked', async () => {
  const { views, asks, copies, session } = linking();
  session.press();
  assert.deepEqual(asks.map((a) => [a.url, a.body]), [['/api/kits/link', { text: KIT, name: 'Team Kit' }]]);
  assert.equal(views.at(-1).state, 'asking');
  asks[0].resolve(shared());
  await settle();
  assert.deepEqual(copies.map((c) => c.text), [GIST_LINK]);
  assert.ok(!views.some((v) => v.message === LINK_COPIED));
  copies[0].resolve();
  await settle();
  assert.deepEqual(views.at(-1), copiedView);
  // Copy again copies the same address, and says so only once it worked.
  session.again();
  assert.deepEqual(copies.map((c) => c.text), [GIST_LINK, GIST_LINK]);
  copies[1].resolve();
  await settle();
  assert.deepEqual(views.at(-1), copiedView);
});

test('clipboard failure says Could not copy', async () => {
  const { views, asks, copies, session } = linking();
  session.press();
  asks[0].resolve(shared());
  await settle();
  copies[0].reject(new Error('denied'));
  await settle();
  assert.deepEqual(views.at(-1), { ...copiedView, message: NOT_COPIED });
  // A copy that throws at once says the same.
  const thrown = [];
  const quick = linkSession({ show: (v) => thrown.push(v), post: async () => shared(), copy: () => { throw new Error('no clipboard'); }, kit: () => KIT, name: () => '' });
  await quick.press();
  assert.deepEqual(thrown.at(-1), { ...copiedView, message: NOT_COPIED });
});

test('a double press sends once', async () => {
  const { asks, copies, session } = linking();
  session.press();
  session.press();
  assert.equal(asks.length, 1);
  asks[0].resolve(shared());
  await settle();
  copies[0].resolve();
  await settle();
  // A later press is a new one.
  session.press();
  assert.equal(asks.length, 2);
  asks[1].resolve(null);
  await settle();
  // With no document shown, a press sends nothing.
  const none = linkSession({ show: () => {}, post: () => assert.fail('sent'), copy: () => assert.fail('copied'), kit: () => null, name: () => '' });
  await none.press();
});

test('a late answer for an earlier Kit copies nothing', async () => {
  // The document changed while the link was made.
  const one = linking();
  one.session.press();
  one.setKit(PACKAGE);
  one.asks[0].resolve(shared());
  await settle();
  assert.deepEqual(one.copies, []);
  assert.deepEqual(one.views.at(-1), { state: 'stale', message: LINK_STALE });
  // The Kit has another name now: the gist has the old one.
  const renamed = linking();
  renamed.session.press();
  renamed.setName('Other');
  renamed.asks[0].resolve(shared());
  await settle();
  assert.deepEqual(renamed.copies, []);
  assert.deepEqual(renamed.views.at(-1), { state: 'stale', message: LINK_STALE });
  // The page drew another answer meanwhile, with the same text.
  const two = linking();
  two.session.press();
  two.session.reset();
  two.asks[0].resolve(shared());
  await settle();
  assert.deepEqual(two.copies, []);
  assert.deepEqual(two.views.at(-1), { state: 'stale', message: LINK_STALE });
  // A new document drops what was shown, and Copy again copies nothing then.
  const three = linking();
  three.session.press();
  three.asks[0].resolve(shared());
  await settle();
  three.copies[0].resolve();
  await settle();
  three.session.reset();
  assert.deepEqual(three.views.at(-1), { state: 'idle' });
  three.session.again();
  assert.equal(three.copies.length, 1);
  // A copy that ends after the document changed says nothing.
  const four = linking();
  four.session.press();
  four.asks[0].resolve(shared());
  await settle();
  four.session.reset();
  four.copies[0].resolve();
  await settle();
  assert.deepEqual(four.views.at(-1), { state: 'idle' });
});

test('the word of a link for an earlier Kit stays until the next press or the end of the Kit', async () => {
  const { views, asks, session, setKit } = linking();
  const stale = { state: 'stale', message: LINK_STALE };
  session.press();
  setKit(null);
  asks[0].resolve(shared());
  await settle();
  assert.deepEqual(views.at(-1), stale);
  // The next views of the Kit: the gist is still in the person's account, so the line stays.
  session.reset();
  setKit(PACKAGE);
  session.reset();
  assert.deepEqual(views.at(-1), stale);
  // The next press takes it away, and a view after it is an ordinary one.
  session.press();
  assert.deepEqual(views.at(-1), { state: 'asking' });
  asks[1].resolve(made({ detail: 'Could not make the link.' }, 502));
  await settle();
  session.reset();
  assert.deepEqual(views.at(-1), { state: 'idle' });
  // The end of the Kit takes it away too.
  session.press();
  setKit(KIT);
  asks[2].resolve(shared());
  await settle();
  assert.deepEqual(views.at(-1), stale);
  session.drop();
  assert.deepEqual(views.at(-1), { state: 'idle' });
  session.reset();
  assert.deepEqual(views.at(-1), { state: 'idle' });
});

const RACE = { state: 'failed', message: 'Another change was detected. Review on GitHub.', help: null, link: GIST_LINK };
const raced = () => made({ detail: RACE.message, state: 'race', link: GIST_LINK }, 502);
const unsure = () => made({ detail: UNSURE, state: 'unsure' }, 502);

test('a gist that may be in the account is named until a new link is made or the Kit goes', async () => {
  for (const [answer, view] of [[raced, RACE], [unsure, { state: 'failed', message: UNSURE, help: null }]]) {
    const { views, asks, copies, session, setKit, setName } = linking();
    session.press();
    asks[0].resolve(answer());
    await settle();
    assert.deepEqual(views.at(-1), view);
    // A read of the setup, a change of the Kit, another name: the line is not even drawn again.
    const shown = views.length;
    setKit(null);
    session.reset();
    setKit(PACKAGE);
    setName('Other');
    session.reset();
    assert.equal(views.length, shown);
    // A press that made nothing says why; then the line is back.
    session.press();
    asks[1].resolve(made({ detail: 'Kitden is busy. Try again when it is done.' }, 409));
    await settle();
    assert.equal(views.at(-1).message, 'Kitden is busy. Try again when it is done.');
    session.reset();
    assert.deepEqual(views.at(-1), view);
    // A new link takes it away for good.
    session.press();
    asks[2].resolve(shared());
    await settle();
    copies[0].resolve();
    await settle();
    assert.deepEqual(views.at(-1), copiedView);
    session.reset();
    assert.deepEqual(views.at(-1), { state: 'idle' });
    // So does the end of the Kit.
    session.press();
    asks[3].resolve(answer());
    await settle();
    session.drop();
    session.reset();
    assert.deepEqual(views.at(-1), { state: 'idle' });
  }
});

test('the line of a gist that came out public stays also when it comes late, or before an unsure one', async () => {
  const { views, asks, session, setName } = linking();
  session.press();
  setName('Other');
  session.reset();
  asks[0].resolve(raced());
  await settle();
  session.reset();
  assert.deepEqual(views.at(-1), RACE);
  session.press();
  asks[1].resolve(unsure());
  await settle();
  assert.equal(views.at(-1).message, UNSURE);
  session.reset();
  assert.deepEqual(views.at(-1), RACE);
});

test('a link made with no name does not stand under a refused one', async () => {
  const { views, asks, copies, session, setName } = linking();
  setName('');
  session.press();
  setName(null);
  asks[0].resolve(shared());
  await settle();
  assert.deepEqual(copies, []);
  assert.deepEqual(views.at(-1), { state: 'stale', message: LINK_STALE });
});

test('the page puts the link in as text and an address only, and never in the demo', () => {
  const source = readFileSync(new URL('../../src/kitden/web/static/js/kit-share.js', import.meta.url), 'utf8');
  assert.ok(!/innerHTML|insertAdjacentHTML|outerHTML/.test(source));
  assert.ok(!/innerHTML|insertAdjacentHTML|outerHTML/.test(BUILDER_SOURCE));
  assert.match(BUILDER_SOURCE, /link\.hidden = [^;]*data\.demo/);
});

// --- Open a Kit link: the server reads the one file a gist link names; the page compares it ---

const { kitLink, LINK_LABEL, OPEN, OPEN_LINK, takeKitLink } = await import('../../src/kitden/web/static/js/kits.js');
const KIT_GIST = 'https://gist.github.com/someone/0123456789abcdef0123';

test('the Open a Kit link words are the pinned ones', () => {
  assert.deepEqual([OPEN_LINK, LINK_LABEL, OPEN], ['Open a Kit link…', 'Kit link', 'Open']);
});

test('takeKitLink takes only a gist link\'s parts from the address', () => {
  assert.equal(takeKitLink('#kit=someone/0123456789abcdef0123'), KIT_GIST);
  const pinned = `#kit=a-b/${'0123456789abcdef'.repeat(2)}/${'b'.repeat(40)}`;
  assert.equal(takeKitLink(pinned), `https://gist.github.com/${pinned.slice(5)}`);
  for (const bad of [
    '', '#library', '#kit=', '#kit=0123456789abcdef0123', '#kit=someone/0123456789ABCDEF0123',
    '#kit=someone/0123456789abcdef0123/', '#kit=someone/0123456789abcdef0123?x=1', '#kit=someone/0123456789abcdef0123#x',
    '#kit=someone/0123456789abcdef012', '#kit=-a/0123456789abcdef0123', '#kit=../0123456789abcdef0123',
    '#kit=someone/0123456789abcdef0123/raw/kitden-kit.json', '#kit=evil.example/0123456789abcdef0123',
    '#kit=someone%2F/0123456789abcdef0123', '#kit=someone/0123456789abcdef0123\n', ` #kit=someone/0123456789abcdef0123`,
    'kit=someone/0123456789abcdef0123', null, 7,
  ]) assert.equal(takeKitLink(bad), null, String(bad));
  // The same shape as the server's LINK and the Share link's address.
  assert.equal(kitLink(KIT_GIST), KIT_GIST);
  assert.equal(gistLink(KIT_GIST), KIT_GIST);
  for (const bad of ['https://gist.github.com/someone/0123abcd', `http://gist.github.com/someone/0123456789abcdef0123`, `${KIT_GIST}?a=1`]) {
    assert.equal(kitLink(bad), null, bad);
    assert.equal(gistLink(bad), null, bad);
  }
});

test('nothing is fetched before Open, and then the link once', async () => {
  const views = [];
  const { asks, post } = route();
  const session = kitSession({ show: (view) => views.push(view), post });
  await session.target({ project: 'p1', client: 'codex' });
  assert.equal(asks.length, 0);
  assert.equal(session.held, false);
  // Open: one fetch with the link alone, then the compare with the fetched text, as a file's.
  session.link(`  ${KIT_GIST} `);
  assert.deepEqual(asks.map((a) => [a.url, a.body]), [['/api/kits/fetch', { link: KIT_GIST }]]);
  assert.deepEqual(views.at(-1), { state: 'loading' });
  asks[0].resolve({ ok: true, status: 200, data: { text: '{"kit-text":1}' } });
  await settle();
  assert.deepEqual(asks[1].body, { project: 'p1', client: 'codex', text: '{"kit-text":1}' });
  asks[1].resolve(answer([row('missing')]));
  await settle();
  assert.equal(views.at(-1).state, 'rows');
  // Held for Compare again and the check, as a chosen file's text; nothing is fetched again.
  session.ask();
  assert.deepEqual(asks.map((a) => a.url), ['/api/kits/fetch', '/api/kits/compare', '/api/kits/compare']);
  assert.equal(asks[2].body.text, '{"kit-text":1}');
});

test('a link of another shape asks nothing; a refused one says the server words', async () => {
  const views = [];
  const { asks, post } = route();
  const session = kitSession({ show: (view) => views.push(view), post });
  await session.target({ project: 'p1', client: 'codex' });
  await session.link('https://example.com/someone/0123456789abcdef0123');
  assert.equal(asks.length, 0);
  assert.deepEqual(views.at(-1), { state: 'invalid', message: 'Use a gist.github.com link.' });
  const asked = session.link(KIT_GIST);
  asks[0].resolve({ ok: false, status: 422, data: { detail: 'No Kit at this link.' } });
  await asked;
  assert.deepEqual(views.at(-1), { state: 'invalid', message: 'No Kit at this link.' });
  assert.equal(session.held, false);
  const again = session.link(KIT_GIST);
  asks[1].resolve(null);
  await again;
  assert.deepEqual(views.at(-1), { state: 'invalid', message: 'Could not read this link. Try again later.' });
  assert.equal(asks.length, 2);
});

test('a late fetch after close is dropped', async () => {
  for (const after of ['close', 'file']) {
    const views = [];
    const { asks, post } = route();
    const session = kitSession({ show: (view) => views.push(view), post });
    await session.target({ project: 'p1', client: 'codex' });
    const asked = session.link(KIT_GIST);
    if (after === 'close') session.drop();
    if (after === 'file') session.file({ text: 'chosen' });
    const before = views.length;
    asks[0].resolve({ ok: true, status: 200, data: { text: 'late-text' } });
    await asked;
    await settle();
    assert.ok(!asks.some((a) => a.body.text === 'late-text'), after);
    assert.equal(views.length, before, after);
    if (after === 'close') assert.equal(session.held, false);
  }
});

test('a second Open while a link is read sends nothing until the read ends', async () => {
  const views = [];
  const { asks, post } = route();
  const session = kitSession({ show: (view) => views.push(view), post });
  await session.target({ project: 'p1', client: 'codex' });
  session.link(KIT_GIST);
  await session.link(KIT_GIST);
  await session.link(`https://gist.github.com/other/${'f'.repeat(32)}`);
  assert.deepEqual(asks.map((a) => a.url), ['/api/kits/fetch']);
  asks[0].resolve({ ok: true, status: 200, data: { text: 'kit-text' } });
  await settle();
  assert.equal(asks[1].body.text, 'kit-text');
  // Once the read ended, Open reads again.
  const again = session.link(KIT_GIST);
  assert.equal(asks.filter((a) => a.url === '/api/kits/fetch').length, 2);
  asks.at(-1).resolve({ ok: false, status: 422, data: { detail: 'No Kit at this link.' } });
  await again;
});

test('a close and reopen during a read sends nothing until its answer comes', async () => {
  const { linkReading } = await import('../../src/kitden/web/static/js/kits.js');
  const { asks, post } = route();
  const closed = kitSession({ show() {}, post });
  await closed.target({ project: 'p1', client: 'codex' });
  const first = closed.link(KIT_GIST);
  closed.drop();
  // A Kit opened anew: while the first read is out, its Open sends nothing.
  const views = [];
  const reopened = kitSession({ show: (view) => views.push(view), post });
  await reopened.target({ project: 'p1', client: 'codex' });
  assert.ok(linkReading());
  await reopened.link(KIT_GIST);
  assert.equal(asks.length, 1);
  assert.deepEqual(views, []);
  // The first answer comes and is dropped (its Kit was left); then Open reads again.
  asks[0].resolve({ ok: true, status: 200, data: { text: 'late-text' } });
  await first;
  assert.equal(linkReading(), null);
  assert.ok(!asks.some((a) => a.body.text === 'late-text'));
  assert.deepEqual(views, []);
  const second = reopened.link(KIT_GIST);
  assert.deepEqual(asks.map((a) => a.url), ['/api/kits/fetch', '/api/kits/fetch']);
  asks[1].resolve({ ok: false, status: 422, data: { detail: 'No Kit at this link.' } });
  await second;
  assert.deepEqual(views.at(-1), { state: 'invalid', message: 'No Kit at this link.' });
});

// A picked file whose read the test ends: `give(text)` or `fail()`, later.
function slowFile() {
  let give;
  let fail;
  const bytes = new Promise((resolve, reject) => { give = resolve; fail = reject; });
  return { file: { size: 10, arrayBuffer: () => bytes }, give: (text) => give(new TextEncoder().encode(text).buffer), fail: () => fail(new Error('gone')) };
}
const compares = (asks) => asks.filter((a) => a.url === '/api/kits/compare').map((a) => a.body.text);
const { NOT_READ } = await import('../../src/kitden/web/static/js/kits.js');


test('Replace file…: the rows go at once, and only the newest read is compared', async () => {
  for (const late of ['text', 'error']) {
    const p = await picking();
    const a = slowFile();
    const b = slowFile();
    p.session.pick(readKitFile(a.file));
    p.session.pick(readKitFile(b.file));
    b.give('B');
    await settle();
    if (late === 'text') a.give('A');
    else a.fail();
    await settle();
    assert.deepEqual(compares(p.asks), ['KIT TEXT', 'B'], late);
    assert.ok(!p.views.some((view) => view.message === NOT_READ), late);
  }
  // A read that ends after the Kit was left asks and shows nothing.
  const p = await picking();
  const a = slowFile();
  p.session.pick(readKitFile(a.file));
  p.session.drop();
  const shown = p.views.length;
  a.give('A');
  await settle();
  assert.deepEqual([compares(p.asks), p.views.length], [['KIT TEXT'], shown]);
});

test('pick says a file was taken only when its text was read', async () => {
  const p = await picking();
  const taken = [];
  for (const [name, end] of [['bad', 'fail'], ['good', 'give']]) {
    const slow = slowFile();
    p.session.pick(readKitFile(slow.file), () => taken.push(name));
    slow[end]('{}');
    await settle();
  }
  assert.deepEqual(taken, ['good']);
});

test('while a replacement is read, the old rows cannot be ticked, checked or previewed', async () => {
  const p = await picking();
  await checked(p, [1], [passed(1, 'tidy')]);
  assert.equal(p.last().ready, true);
  const a = slowFile();
  p.session.pick(readKitFile(a.file));
  assert.deepEqual([p.last().open, p.last().picked, p.last().step, p.last().results, p.last().ready], [false, [], 'idle', null, false]);
  assert.equal(p.views.at(-1).state, 'loading');
  p.session.toggle(2);
  await p.session.confirm();
  assert.equal(await p.session.preview(), false);
  assert.deepEqual([p.last().picked, p.last().step, resolves(p.asks).length, p.added.length], [[], 'idle', 1, 0]);
  a.give('A');
  await settle();
  assert.deepEqual(compares(p.asks), ['KIT TEXT', 'A']);
  // A compare asked before a pick answers late: it is dropped.
  const c = slowFile();
  p.session.pick(readKitFile(c.file));
  p.asks.at(-1).resolve(answer(MIXED));
  await settle();
  assert.equal(p.views.at(-1).state, 'loading');
  assert.equal(p.last().open, false);
});

// --- A file and a link: the newest source wins, and close drops both -------------------------

const fetches = (asks) => asks.filter((a) => a.url === '/api/kits/fetch');

test('a link answer that comes after a file pick is dropped', async () => {
  const p = await picking();
  p.session.link(KIT_GIST);
  const a = slowFile();
  p.session.pick(readKitFile(a.file));
  fetches(p.asks)[0].resolve({ ok: true, status: 200, data: { text: 'late-link' } });
  await settle();
  assert.deepEqual([compares(p.asks), p.views.at(-1).state], [['KIT TEXT'], 'loading']);
  a.give('A');
  await settle();
  assert.deepEqual(compares(p.asks), ['KIT TEXT', 'A']);
});

test('a file read that comes after a link was opened and read is dropped', async () => {
  const p = await picking();
  const a = slowFile();
  p.session.pick(readKitFile(a.file));
  p.session.link(KIT_GIST);
  fetches(p.asks)[0].resolve({ ok: true, status: 200, data: { text: 'LINK' } });
  await settle();
  a.give('A');
  await settle();
  assert.deepEqual(compares(p.asks), ['KIT TEXT', 'LINK']);
});

test('when a link is opened, the old rows go at once and cannot be ticked, checked or previewed', async () => {
  const p = await picking();
  await checked(p, [1], [passed(1, 'tidy')]);
  assert.equal(p.last().ready, true);
  p.session.link(KIT_GIST);
  assert.deepEqual([p.views.at(-1).state, p.last().open, p.last().picked, p.last().step, p.last().results], ['loading', false, [], 'idle', null]);
  p.session.toggle(2);
  await p.session.confirm();
  assert.equal(await p.session.preview(), false);
  assert.deepEqual([p.last().picked, resolves(p.asks).length, p.added.length], [[], 1, 0]);
  fetches(p.asks)[0].resolve({ ok: true, status: 200, data: { text: 'LINK' } });
  await settle();
  assert.deepEqual(compares(p.asks), ['KIT TEXT', 'LINK']);
});

test('a late link answer after close shows nothing, rows or ticks', async () => {
  const p = await picking();
  p.session.link(KIT_GIST);
  p.session.drop();
  const [views, checks] = [p.views.length, p.checks.length];
  fetches(p.asks)[0].resolve({ ok: true, status: 200, data: { text: 'late-link' } });
  await settle();
  assert.deepEqual([compares(p.asks), p.views.length, p.checks.length, p.session.held], [['KIT TEXT'], views, checks, false]);
});

// --- An edited link field: what was shown belongs to another link, and nothing is read before Open

test('an edit while a link is read drops its answer and waits for Open', async () => {
  const p = await picking();
  p.session.link(KIT_GIST);
  p.session.edit();
  fetches(p.asks)[0].resolve({ ok: true, status: 200, data: { text: 'OLD-LINK' } });
  await settle();
  assert.deepEqual(compares(p.asks), ['KIT TEXT']);
  assert.deepEqual([p.views.at(-1).state, p.last().open, p.session.held], ['idle', false, false]);
});

test('an edit after Check: no old row can be ticked, checked or previewed, and Check sends nothing', async () => {
  const p = await picking();
  await checked(p, [1], [passed(1, 'tidy')]);
  assert.equal(p.last().ready, true);
  p.session.edit();
  assert.deepEqual([p.views.at(-1).state, p.last().open, p.last().picked, p.last().step, p.last().results, p.last().ready], ['idle', false, [], 'idle', null, false]);
  p.session.toggle(2);
  await p.session.confirm();
  await p.session.check();
  assert.equal(await p.session.preview(), false);
  assert.deepEqual([resolves(p.asks).length, p.added.length], [1, 0]);
  // A check still out when the field changed is dropped too.
  const q = await picking();
  q.session.toggle(1);
  await q.session.confirm();
  q.session.check();
  q.session.edit();
  resolves(q.asks)[0].resolve({ ok: true, status: 200, data: { rows: [passed(1, 'tidy')] } });
  await settle();
  assert.deepEqual([q.last().step, q.last().results, q.last().ready], ['idle', null, false]);
  assert.ok(resolves(q.asks).every((a) => a.body.text === 'KIT TEXT'));
});

test('an edit before Replace file…: the new file is compared, the old text never again', async () => {
  const p = await picking();
  p.session.edit();
  const c = slowFile();
  p.session.pick(readKitFile(c.file));
  c.give('C');
  await settle();
  assert.deepEqual(compares(p.asks), ['KIT TEXT', 'C']);
});

// --- Another project or client while a file or a link is still read: the Kit held before comes back

test('a new place drops a file or link that is still read', async () => {
  const asked = (p) => compareAsks(p.asks).map((a) => [a.body.project, a.body.client, a.body.text]);
  for (const way of ['file', 'link']) {
    for (const good of [true, false]) {
      for (const held of [true, false]) {
        const what = `${way}, ${good ? 'read' : 'failed'}, ${held ? 'a Kit held' : 'none held'}`;
        const p = await picking();
        if (!held) p.session.edit();
        else p.session.toggle(1);
        const slow = slowFile();
        if (way === 'file') p.session.pick(readKitFile(slow.file));
        else p.session.link(KIT_GIST);
        assert.deepEqual(p.views.at(-1), { state: 'loading' }, what);
        p.session.target({ project: 'p2' });
        assert.deepEqual([p.views.at(-1), p.session.held], [{ state: held ? 'loading' : 'idle' }, held], what);
        p.session.target({ project: 'p1' });
        const late = good ? { ok: true, status: 200, data: { text: 'LATE' } } : { ok: false, status: 500, data: null };
        if (way === 'link') fetches(p.asks)[0].resolve(late);
        else if (good) slow.give('LATE');
        else slow.fail();
        await settle();
        const kept = [['p1', 'codex', 'KIT TEXT'], ['p2', 'codex', 'KIT TEXT'], ['p1', 'codex', 'KIT TEXT']];
        assert.deepEqual(asked(p), held ? kept : kept.slice(0, 1), what);
        if (held) {
          compareAsks(p.asks).at(-1).resolve(answer(MIXED));
          await settle();
        }
        assert.equal(p.views.at(-1).state, held ? 'rows' : 'idle', what);
        assert.deepEqual([p.last().picked, p.last().step], [[], 'idle'], what);
      }
    }
  }
});

test('the same place again leaves a read alone, and a read that ended forgets the Kit before it', async () => {
  const p = await picking();
  const first = slowFile();
  const second = slowFile();
  p.session.pick(readKitFile(first.file));
  p.session.target({ project: 'p1', client: 'codex' });
  assert.deepEqual([p.views.at(-1), p.session.held], [{ state: 'loading' }, false]);
  // Two reads with no end between them: the last held Kit is still the one that comes back.
  p.session.pick(readKitFile(second.file));
  p.session.target({ client: 'cursor' });
  assert.deepEqual(compares(p.asks), ['KIT TEXT', 'KIT TEXT']);
  const good = slowFile();
  p.session.pick(readKitFile(good.file));
  p.session.target({ client: 'cursor' });
  good.give('NEW');
  await settle();
  p.session.target({ client: 'codex' });
  assert.deepEqual(compares(p.asks).slice(2), ['NEW', 'NEW']);
  // After a bad file nothing comes back.
  const bad = slowFile();
  p.session.pick(readKitFile(bad.file));
  bad.fail();
  await settle();
  p.session.target({ client: 'cursor' });
  assert.deepEqual([p.views.at(-1).message, p.session.held, compares(p.asks).length], [NOT_READ, false, 4]);
  const after = slowFile();
  p.session.pick(readKitFile(after.file));
  p.session.target({ client: 'codex' });
  assert.deepEqual([p.views.at(-1), compares(p.asks).length], [{ state: 'idle' }, 4]);
  // An edited link and a close forget it too.
  for (const end of ['edit', 'drop']) {
    const q = await picking();
    q.session.pick(readKitFile(slowFile().file));
    q.session[end]();
    q.session.target({ project: 'p2' });
    assert.deepEqual([q.session.held, compares(q.asks)], [false, ['KIT TEXT']], end);
  }
});

test('the Kit\'s name is kept with its text and comes back with it', async () => {
  const named = (name) => ({ ok: true, status: 200, data: { rows: MIXED, ...(name ? { name } : {}) } });
  const p = await picking();
  assert.equal(p.session.name, '');
  p.session.file({ text: 'OURS' });
  compareAsks(p.asks).at(-1).resolve(named('Ours'));
  await settle();
  assert.equal(p.session.name, 'Ours');
  // Compared again: still this Kit. Another is read: no name. The place changes: the held one is back.
  p.session.ask();
  assert.equal(p.session.name, 'Ours');
  p.session.pick(readKitFile(slowFile().file));
  assert.equal(p.session.name, '');
  p.session.target({ project: '' });
  assert.deepEqual([p.session.name, p.views.at(-1).state], ['Ours', 'choose']);
  // Another file, a bad one, an edited link and a close each end it.
  const ends = [(q) => q.file({ text: 'NEXT' }), (q) => q.file({ error: NOT_READ }), (q) => q.edit(), (q) => q.drop()];
  for (const end of ends) {
    const q = await picking();
    q.session.file({ text: 'OURS' });
    compareAsks(q.asks).at(-1).resolve(named('Ours'));
    await settle();
    end(q.session);
    assert.equal(q.session.name, '', String(end));
  }
});

// --- A Kit link in the address, at the start and later: the newest address wins -------------

test('only the newest address opens its Kit link, once the start reads are done', async () => {
  const { addressLinks } = await import('../../src/kitden/web/static/js/kits.js');
  const B = `https://gist.github.com/other/${'f'.repeat(32)}`;
  const run = () => {
    const opened = [];
    let done;
    const ready = new Promise((resolve) => { done = resolve; });
    return { opened, done, want: addressLinks((link) => opened.push(link), () => ready) };
  };
  // Start with A, then the address says B: only B opens, and only once the reads are done.
  const one = run();
  one.want(KIT_GIST);
  one.want(B);
  await settle();
  assert.deepEqual(one.opened, []);
  one.done();
  await settle();
  assert.deepEqual(one.opened, [B]);
  // Start with A, then another place with no link: A does not open later.
  const two = run();
  two.want(KIT_GIST);
  two.want(null);
  two.done();
  await settle();
  assert.deepEqual(two.opened, []);
  // An open that waits can ask whether its link is still the newest.
  const asks = [];
  const three = addressLinks((link, newest) => asks.push(newest), () => Promise.resolve());
  three(KIT_GIST);
  await settle();
  assert.equal(asks[0](), true);
  three(null);
  assert.equal(asks[0](), false);
  // Once ready, a later link opens at once, and an older one never opens after it (so a Kit
  // that was left stays closed).
  one.want(KIT_GIST);
  await settle();
  assert.deepEqual(one.opened, [B, KIT_GIST]);
});

// The browser's own pair of events for one change of the address: popstate, then hashchange
// whose newURL is the address before Kitden took the link out of it.
test('a Kit link put in the address while the start reads run opens once they end', async () => {
  const { addressHandler, addressLinks } = await import('../../src/kitden/web/static/js/kits.js');
  const { hashFor, state } = await import('../../src/kitden/web/static/js/store.js');
  // app.js's takeLinkFromAddress, pinned to the page's below.
  const takeLinkFromAddress = () => {
    const given = takeKitLink(location.hash);
    if (location.hash.startsWith('#kit=')) history.replaceState(null, '', `${location.pathname}${location.search}${hashFor({ ...state, view: 'kits', q: '', selected: null })}`);
    return given;
  };
  const B = `https://gist.github.com/other/${'f'.repeat(32)}`;
  const BASE = 'http://127.0.0.1:8000/';
  const saved = [globalThis.location, globalThis.history];
  const go = (hash) => Object.assign(globalThis.location, { hash, href: `${BASE}${hash}` });
  globalThis.location = { pathname: '/', search: '', hash: '', href: BASE };
  globalThis.history = { replaceState: (state, title, url) => go(url.slice(url.indexOf('#'))) };
  const page = () => {
    const opened = [];
    const followed = [];
    let done;
    const ready = new Promise((resolve) => { done = resolve; });
    const want = addressLinks((link) => opened.push(link), () => ready);
    const changed = addressHandler({ take: takeLinkFromAddress, follow: () => followed.push(location.hash), want, here: () => location.href });
    // The browser changes the address, then sends its two events.
    const change = (hash) => {
      go(hash);
      const newURL = location.href;
      changed({ type: 'popstate' });
      changed({ type: 'hashchange', newURL });
    };
    return { opened, followed, done, want, change };
  };
  try {
    // Start with A; B is put in the address before the start reads end: B opens, once.
    go('#kit=someone/0123456789abcdef0123');
    const one = page();
    one.want(takeLinkFromAddress());
    assert.equal(location.hash, '#kits');
    one.change(`#kit=other/${'f'.repeat(32)}`);
    assert.equal(location.hash, '#kits');
    one.done();
    await settle();
    assert.deepEqual(one.opened, [B]);
    // After the start, another link opens once, and another place opens nothing.
    one.change('#kit=someone/0123456789abcdef0123');
    await settle();
    one.change('#context');
    await settle();
    assert.deepEqual(one.opened, [B, KIT_GIST]);
    assert.deepEqual(one.followed.slice(-1), ['#context']);
    // A link waiting for the start reads is dropped when the person goes elsewhere.
    go('#kit=someone/0123456789abcdef0123');
    const two = page();
    two.want(takeLinkFromAddress());
    two.change('#context');
    two.done();
    await settle();
    assert.deepEqual(two.opened, []);
  } finally {
    [globalThis.location, globalThis.history] = saved;
  }
  // The page uses these for the start address and for both events.
  const app = readFileSync(new URL('../../src/kitden/web/static/js/app.js', import.meta.url), 'utf8');
  assert.match(app, /const addressChanged = addressHandler\(\{ take: takeLinkFromAddress, follow: fromAddress, want: wantKitLink, here: \(\) => location\.href \}\);/);
  assert.ok(app.includes(`function takeLinkFromAddress() {
  const given = takeKitLink(location.hash);
  if (location.hash.startsWith("#kit=")) history.replaceState(null, "", \`\${location.pathname}\${location.search}\${hashFor({ ...state, view: "kits", q: "", selected: null })}\`);
  return given;
}`));
  assert.match(app, /window\.addEventListener\("hashchange", addressChanged\);\n\s+window\.addEventListener\("popstate", addressChanged\);/);
  assert.match(app, /const kitLinkGiven = takeLinkFromAddress\(\);/);
  assert.match(app, /wantKitLink\(kitLinkGiven\);/);
  assert.ok(!/openLink\(kitLinkGiven\)/.test(app));
});
