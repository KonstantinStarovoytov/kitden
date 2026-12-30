import assert from 'node:assert/strict';
import { test } from 'node:test';

// tray.js needs only this from a browser to load.
globalThis.matchMedia = () => ({ matches: false });
delete globalThis.navigator;

// A stand-in document: tray.js listens for the progress events of a running change.
const listeners = new Map();
globalThis.document = {
  addEventListener(type, listener) { if (!listeners.has(type)) listeners.set(type, new Set()); listeners.get(type).add(listener); },
  removeEventListener(type, listener) { if (listeners.has(type)) listeners.get(type).delete(listener); },
  fire(type, detail) { for (const listener of [...(listeners.get(type) || [])]) listener({ detail }); },
};
const listening = () => (listeners.get('kitden:progress') || new Set()).size;

// A stand-in server. Every request is recorded as it is made. Each address answers from its own
// queue: a reply, a function of the request body that returns one, or either one as a promise.
// An address with nothing queued answers 200 with an empty body.
const calls = [];
const replies = new Map();
const standIn = (url, init = {}) => {
  const call = { url, method: init.method || 'GET', body: init.body ? JSON.parse(init.body) : null };
  calls.push(call);
  const waiting = replies.get(url) || [];
  const next = waiting.length ? waiting.shift() : { status: 200, json: {} };
  const reply = typeof next === 'function' ? next(call.body) : next;
  return Promise.resolve(reply).then((made) => ({ ok: made.status < 400, status: made.status, json: async () => made.json }));
};
globalThis.fetch = standIn;
const queue = (url, ...items) => replies.set(url, [...(replies.get(url) || []), ...items]);
const asked = (url) => calls.filter((call) => call.url === url);
const urls = () => calls.map((call) => `${call.method} ${call.url}`);

const { PENDING_TITLE, addRowsToTray, addToTray, applyTray, cancelTray, checkTrayStale, endApplied, giveAccess, iconFor, inTray, keyFor, LEAVES, onTray, partOf, readyRows, setTrayWords, takeOut, tray, tryAgain, waitingRows } = await import('../../src/kitden/web/static/js/tray.js');
const { busy, setBusy, state } = await import('../../src/kitden/web/static/js/store.js');

const PREVIEW = '/api/batch/preview';
const add = (name) => ({ action: 'mcp.add', targets: [{ client: 'codex' }], params: { item: name } });
const target = { scope: 'all', project: null, others_unchanged: false };

// The server's answer to a batch: one step per request, each row naming its step.
const batch = (id, requests) => ({
  status: 200,
  json: {
    id, action: requests.length === 1 ? requests[0].kind : 'batch', state: 'previewed', error: null, target,
    steps: requests.map((request) => ({ client: 'codex', name: request.params.item })),
    undo_note: null,
    rows: requests.map((request, index) => ({
      id: request.id, kind: request.kind, title: request.title, detail: request.detail, project: null, steps: [index],
      target, after: [`after ${request.params.item}`], undo_note: null,
    })),
  },
});
// A preview that answers with this change id, whatever was asked.
const previewed = (id) => (sent) => batch(id, sent.requests);
// A preview that waits until `release()`, then answers as `previewed(id)` would.
function slowPreview(id) {
  let release;
  let sent = null;
  const held = new Promise((resolve) => { release = resolve; });
  return { reply: (body) => { sent = body; return held; }, release: () => release(batch(id, sent.requests)) };
}
// Any other reply that waits until `release(reply)`.
function slow() {
  let release;
  const held = new Promise((resolve) => { release = resolve; });
  return { reply: () => held, release };
}
const refusal = (detail, row = null) => ({ status: 422, json: { detail, row } });
const verified = (id) => ({ status: 200, json: { id, state: 'verified', steps: [] } });
async function quietly(fn) {
  const log = console.error;
  console.error = () => {};
  try { return await fn(); } finally { console.error = log; }
}

// The tray starts empty and the stand-in server starts quiet in every test.
async function fresh() {
  await cancelTray();
  endApplied();
  calls.length = 0;
  replies.clear();
  state.project = '';
}
// Two rows in the tray, answered as change `c2` (the first ask answered as `c1`).
async function twoRows() {
  queue(PREVIEW, previewed('c1'), previewed('c2'));
  await addToTray(add('github'));
  await addToTray(add('neon'));
}
const words = (part, body, note) => ({ title: `Add ${body.params.item}`, detail: note || '' });

// This test comes first: no words are registered yet.
test('a row asked before the words are set is sent as New change', async () => {
  await fresh();
  queue(PREVIEW, previewed('c1'));
  assert.equal(await addToTray(add('github')), true);
  assert.equal(PENDING_TITLE, 'New change');
  assert.deepEqual(asked(PREVIEW)[0].body.requests.map((r) => [r.title, r.detail]), [['New change', '']]);
  assert.deepEqual(tray.rows.map((row) => [row.title, row.detail]), [['', '']]);
  setTrayWords(words);
});

test('keyFor names a changed secret by its server and name, so Replace and Remove replace each other', () => {
  const access = (value) => ({ action: 'gateway.access', targets: [], params: { server: 'neon', field: 'headers', name: 'Authorization', value } });
  assert.equal(keyFor(access('Bearer x')), 'access:neon/headers/Authorization');
  assert.equal(keyFor(access(null)), keyFor(access('Bearer y')));
});

test('keyFor names a sign-in again by its server', () => {
  const again = (id) => ({ action: 'gateway.sign_in', targets: [], params: { server: 'neon', sign_in: id } });
  assert.equal(keyFor(again('s1')), 'signin:neon');
  assert.equal(keyFor(again('s1')), keyFor(again('s2')));
});

test('keyFor names a switch by what it switches', () => {
  const on = { action: 'plugin.enable', targets: [{ item: 'i1' }], params: {} };
  const off = { action: 'plugin.disable', targets: [{ item: 'i1' }], params: {} };
  assert.equal(keyFor(on), keyFor(off));
  assert.equal(keyFor(on), 'switch:i1');
  assert.notEqual(keyFor(on), keyFor({ ...on, targets: [{ item: 'i2' }] }));
  const rule = (state, project) => ({ action: 'gateway.rule', targets: [], params: { server: 'files', tool: 'read_file', state, project } });
  assert.equal(keyFor(rule('on')), keyFor(rule('off')));
  assert.equal(keyFor(rule('on', 'p1')), 'rule:files/read_file@p1');
  assert.equal(keyFor(rule('on')), 'rule:files/read_file@');
  assert.notEqual(keyFor(rule('on', 'p1')), keyFor(rule('on')));
  assert.equal(keyFor({ action: 'gateway.strict', targets: [], params: { server: 'files', state: 'on' } }), 'strict:files');
  assert.equal(keyFor({ action: 'project.align', targets: [], params: { project: 'p1', chosen: null } }), 'align:p1');
  const pair = (...clients) => keyFor({ action: 'project.align', targets: clients.map((client) => ({ client })), params: { project: 'p1' } });
  assert.equal(pair('claude_code', 'codex'), pair('codex', 'claude_code'));
  assert.notEqual(pair('claude_code', 'codex'), pair('cursor', 'codex'));
  assert.notEqual(pair('claude_code', 'codex'), pair());
  // A marketplace server added to the Kitden gateway is keyed by its row in the Add panel.
  assert.equal(keyFor({ action: 'gateway.add', targets: [], params: { server: 'db-tools@demo-market/db-query' } }), 'add:db-tools@demo-market/db-query');
  // A skill rule is keyed by its client, its item and its project: a second press replaces it.
  const skill = (project, off = true) => ({ action: 'skill.rule', targets: [{ client: 'claude_code', item: 'i1' }], params: { scope: project ? 'project' : 'all', project, off } });
  assert.equal(keyFor(skill()), 'skill:claude_code:i1@');
  assert.equal(keyFor(skill('p1')), 'skill:claude_code:i1@p1');
  assert.equal(keyFor(skill('p1', false)), keyFor(skill('p1')));
  assert.notEqual(keyFor({ ...skill(), targets: [{ client: 'codex', item: 'i1' }] }), keyFor(skill()));
  // The skill list limit: one row per client, whatever its share, so another share replaces it.
  const limit = (fraction) => ({ action: 'skill.limit', targets: [{ client: 'claude_code' }], params: { fraction } });
  assert.equal(keyFor(limit(0.015)), 'limit:claude_code');
  assert.equal(keyFor(limit('default')), keyFor(limit(0.015)));
  // Any other change: its action, targets and params, whatever order the params came in.
  const first = { action: 'mcp.add', targets: [{ client: 'codex' }], params: { item: 'x', scope: 'user' } };
  const second = { action: 'mcp.add', targets: [{ client: 'codex' }], params: { scope: 'user', item: 'x' } };
  assert.equal(keyFor(first), keyFor(second));
  assert.notEqual(keyFor(first), keyFor({ ...first, params: { item: 'y', scope: 'user' } }));
});

test('a server moves out to one client: another pick replaces its row', async () => {
  const out = (client, server = 'files') => ({ action: 'gateway.move_out', targets: [{ client }], params: { server } });
  assert.equal(keyFor(out('codex')), 'moveout:files');
  assert.equal(keyFor(out('cursor')), keyFor(out('codex')));
  assert.notEqual(keyFor(out('codex', 'tracker')), keyFor(out('codex')));
  await fresh();
  queue(PREVIEW, previewed('c1'), previewed('c2'));
  try {
    await addToTray(out('codex'));
    await addToTray(out('cursor'));
    // Two moves of one server into two clients never wait in one tray: the second replaces the first.
    assert.deepEqual(tray.rows.map((row) => [row.key, row.body.targets[0].client]), [['moveout:files', 'cursor']]);
  } finally {
    await cancelTray();
  }
});

test("iconFor picks the mockup's icon", () => {
  const icon = (action, params = {}) => iconFor({ action, targets: [], params });
  assert.equal(icon('gateway.remove'), 'x');
  for (const action of ['mcp.remove_direct', 'plugin.remove', 'skill.remove']) assert.equal(icon(action), 'x', action);
  assert.equal(icon('gateway.rule', { project: 'p1' }), 'folder');
  assert.equal(icon('project.align', { project: 'p1' }), 'folder');
  assert.equal(icon('gateway.rule', { server: 's', project: null }), 'toggle-right');
  for (const action of ['gateway.rules', 'gateway.strict', 'plugin.enable', 'plugin.disable', 'setup_server.enable', 'skill.rule']) assert.equal(icon(action), 'toggle-right', action);
  assert.equal(icon('skill.rule', { scope: 'project', project: 'p1' }), 'folder');
  assert.equal(icon('skill.limit', { fraction: 0.015 }), 'toggle-right');
  for (const action of ['gateway.move', 'gateway.put_back', 'gateway.keychain']) assert.equal(icon(action), 'arrow-right', action);
  assert.equal(icon('gateway.move_out', { server: 'files' }), 'log-out');
  for (const action of ['setup_server.register', 'setup_server.update', 'client.disconnect']) assert.equal(icon(action), 'plug', action);
  for (const action of ['plugin.install', 'skill.install', 'mcp.add', 'marketplace.add', 'plugin.skills', 'gateway.add']) assert.equal(icon(action), 'plus', action);
  assert.equal(icon('skill.link'), 'plus');
  assert.equal(icon('skill.unlink'), 'x');
  assert.equal(LEAVES.test('skill.unlink'), false); // the skill stays on the map
  assert.equal(icon('something.else'), 'file-text');
});

test('partOf is the change as one row sees it', () => {
  const change = { id: 'c1', action: 'batch', state: 'previewed', steps: ['s0', 's1', 's2'], rows: [{ id: 'r1' }], target: { scope: 'all' }, undo_note: 'whole' };
  const row = { id: 'r1', kind: 'skill.install', steps: [2, 0], target: { scope: 'project' }, after: ['x'], undo_note: 'mine', left_out: ['y'], align: { z: 1 } };
  const part = partOf(change, row);
  assert.equal(part.action, 'skill.install');
  assert.deepEqual(part.steps, ['s2', 's0']);
  assert.deepEqual([part.target, part.after, part.undo_note, part.left_out, part.align], [{ scope: 'project' }, ['x'], 'mine', ['y'], { z: 1 }]);
  assert.equal(part.id, 'c1'); // the same change, so its review can say which one it is
  assert.equal('rows' in part, false);
  assert.equal(partOf(change, { id: 'r2', kind: 'mcp.add', steps: [1], target: null, after: [], undo_note: null }).left_out, undefined);
});

test('an add previews every row as one change', async () => {
  await fresh();
  queue(PREVIEW, previewed('c1'), previewed('c2'));
  assert.equal(await addToTray(add('github'), { note: 'Note A' }), true);
  assert.equal(tray.phase, 'ready');
  assert.equal(tray.change.id, 'c1');
  assert.equal(await addToTray(add('neon')), true);
  const [one, two] = asked(PREVIEW);
  assert.equal(one.body.requests.length, 1);
  assert.deepEqual(two.body.requests.map((r) => [r.kind, r.title, r.detail, r.targets, r.params, r.picked]), [
    ['mcp.add', 'Add github', 'Note A', [{ client: 'codex' }], { item: 'github' }, null],
    ['mcp.add', 'New change', '', [{ client: 'codex' }], { item: 'neon' }, null],
  ]);
  assert.equal('picked' in two.body, false); // each request carries its own
  assert.equal(tray.phase, 'ready');
  assert.equal(tray.change.id, 'c2');
  assert.deepEqual(tray.rows.map((row) => [row.title, row.detail, row.status, row.icon]), [['Add github', 'Note A', '', 'plus'], ['Add neon', '', '', 'plus']]);
  // The first change is gone from the server once the second answered, and only then.
  assert.ok(urls().indexOf('POST /api/changes/c1/cancel') > urls().lastIndexOf(`POST ${PREVIEW}`));
  assert.equal(asked('/api/changes/c2/cancel').length, 0);
  // Each row is its own part of the change.
  assert.deepEqual(tray.rows.map((row) => row.part.steps), [[{ client: 'codex', name: 'github' }], [{ client: 'codex', name: 'neon' }]]);
  assert.deepEqual(tray.rows.map((row) => row.part.after), [['after github'], ['after neon']]);
  assert.equal(inTray(tray.rows[0].key), true);
  assert.equal(inTray('nothing'), false);
});

test('an add with the same key replaces the row and puts it last', async () => {
  await fresh();
  queue(PREVIEW, previewed('c1'), previewed('c2'), previewed('c3'));
  await addToTray(add('github'), { note: 'old' });
  await addToTray(add('neon'));
  await addToTray(add('github'), { note: 'new' });
  assert.deepEqual(asked(PREVIEW)[2].body.requests.map((r) => r.params.item), ['neon', 'github']);
  assert.deepEqual(tray.rows.map((row) => [row.title, row.detail]), [['Add neon', ''], ['Add github', 'new']]);
});

test('a row added again keeps its words and its project until its answer', async () => {
  await fresh();
  queue(PREVIEW, previewed('c1'));
  state.project = 'p1';
  await addToTray(add('github'), { note: 'old' });
  const [old] = tray.rows;
  state.project = 'p2';
  const late = slowPreview('c2');
  queue(PREVIEW, late.reply);
  const adding = addToTray(add('github'), { note: 'new', picked: old.picked });
  // While it is asked the bar still has the row's words and its part to draw.
  assert.equal(tray.phase, 'asking');
  assert.deepEqual(tray.rows.map((row) => [row.title, row.part, row.note, row.picked]), [[old.title, old.part, 'new', 'p1']]);
  assert.deepEqual(asked(PREVIEW)[1].body.requests.map((r) => [r.title, r.picked]), [[old.title, 'p1']]);
  late.release();
  assert.equal(await adding, true);
  assert.deepEqual(tray.rows.map((row) => [row.detail, row.picked]), [['new', 'p1']]);
  state.project = '';
});

test('a refused add that would replace a row puts the old row back', async () => {
  await fresh();
  queue(PREVIEW, previewed('c1'), previewed('c2'), refusal('No.'));
  await addToTray(add('github'), { note: 'old' });
  await addToTray(add('neon'));
  const rows = [...tray.rows];
  assert.equal(await addToTray(add('github'), { note: 'new' }), false);
  assert.deepEqual(tray.rows, rows);
  assert.equal(tray.rows[0].detail, 'old');
  assert.equal(tray.change.id, 'c2');
  assert.equal(tray.phase, 'ready');
});

test('addRowsToTray previews every row in one ask', async () => {
  await fresh();
  queue(PREVIEW, previewed('c1'), previewed('c2'));
  await addToTray(add('github'));
  calls.length = 0;
  assert.equal(await addRowsToTray([add('a'), add('b'), add('c')]), true);
  assert.equal(asked(PREVIEW).length, 1);
  assert.equal(asked(PREVIEW)[0].body.requests.length, 4);
  assert.equal(tray.rows.length, 4);
  assert.equal(tray.phase, 'ready');
});

test('addRowsToTray replaces rows by key and puts them last', async () => {
  await fresh();
  queue(PREVIEW, previewed('c1'), previewed('c2'), previewed('c3'));
  await addToTray(add('a'), { note: 'old' });
  await addToTray(add('b'));
  assert.equal(await addRowsToTray([add('a'), add('c')], { note: 'new' }), true);
  assert.deepEqual(tray.rows.map((row) => [row.body.params.item, row.note]), [['b', null], ['a', 'new'], ['c', 'new']]);
  // Nothing to add asks nothing.
  calls.length = 0;
  assert.equal(await addRowsToTray([]), true);
  assert.deepEqual(calls, []);
});

test('a Kit add goes to the batch as an ordinary skill add with its id and project only', async () => {
  // kits.js kitBody: the server's id, one client and the project (task D3's contract).
  await fresh();
  state.project = 'p-page';
  queue(PREVIEW, previewed('c1'));
  const kit = (n) => ({ action: 'skill.install', targets: [{ client: 'codex' }], params: { discovery: `kit-${String(n).repeat(24)}`, project: 'p1' } });
  assert.equal(await addRowsToTray([kit(1), kit(2)], { picked: 'p1' }), true);
  const sent = asked(PREVIEW)[0].body.requests;
  assert.deepEqual(sent.map(({ kind, targets, params, picked }) => ({ kind, targets, params, picked })), [
    { kind: 'skill.install', targets: [{ client: 'codex' }], params: { discovery: 'kit-111111111111111111111111', project: 'p1' }, picked: 'p1' },
    { kind: 'skill.install', targets: [{ client: 'codex' }], params: { discovery: 'kit-222222222222222222222222', project: 'p1' }, picked: 'p1' },
  ]);
  assert.deepEqual(Object.keys(sent[0]).sort(), ['detail', 'id', 'kind', 'params', 'picked', 'targets', 'title']);
  assert.notEqual(keyFor(kit(1)), keyFor(kit(2)));
});

test('a refused addRowsToTray names the row the server named, by its key', async () => {
  await fresh();
  queue(PREVIEW, (sent) => refusal('Check this skill\'s source again.', sent.requests[1].id));
  assert.equal(await addRowsToTray([add('a'), add('b')]), false);
  assert.deepEqual(tray.refused, { reason: 'Check this skill\'s source again.', key: keyFor(add('b')) });
  // No row named, or one that is not in this ask: the reason only.
  queue(PREVIEW, refusal('no'));
  assert.equal(await addRowsToTray([add('a')]), false);
  assert.deepEqual(tray.refused, { reason: 'no' });
});

test('a refused addRowsToTray leaves the tray as it was', async () => {
  await fresh();
  queue(PREVIEW, previewed('c1'), previewed('c2'), refusal('no'));
  await addToTray(add('a'), { note: 'old' });
  await addToTray(add('b'));
  const rows = [...tray.rows];
  assert.equal(await addRowsToTray([add('a'), add('c'), add('d')]), false);
  assert.deepEqual(tray.rows, rows);
  assert.equal(tray.rows[0].note, 'old');
  assert.equal(tray.change.id, 'c2');
  assert.equal(tray.phase, 'ready');
  assert.equal(tray.refused.reason, 'no');
});

test('an older answer is dropped and its change cancelled', async () => {
  await fresh();
  const late = slowPreview('c1');
  queue(PREVIEW, late.reply, previewed('c2'));
  const first = addToTray(add('github'));
  const second = addToTray(add('neon'));
  // The second ask holds both rows, the first still unanswered.
  assert.deepEqual(asked(PREVIEW)[1].body.requests.map((r) => r.params.item), ['github', 'neon']);
  assert.equal(await second, true);
  assert.equal(tray.change.id, 'c2');
  late.release();
  assert.equal(await first, true); // its row is in the tray, inside the second change
  assert.equal(tray.change.id, 'c2');
  assert.equal(tray.phase, 'ready');
  assert.equal(asked('/api/changes/c1/cancel').length, 1);
  assert.equal(asked('/api/changes/c2/cancel').length, 0);
  assert.deepEqual(tray.rows.map((row) => row.title), ['Add github', 'Add neon']);
});

test('a refused add does not join', async () => {
  await fresh();
  const reason = 'Choose a server in the Kitden gateway.';
  queue(PREVIEW, previewed('c1'), (sent) => refusal(reason, sent.requests[1].id), previewed('c3'));
  await addToTray(add('github'));
  const rows = [...tray.rows];
  const change = tray.change;
  assert.equal(await addToTray(add('neon')), false);
  assert.deepEqual(tray.rows, rows);
  assert.equal(tray.change, change);
  assert.equal(tray.phase, 'ready');
  assert.deepEqual(tray.refused, { reason, key: keyFor(add('neon')) }); // the row the server named
  assert.equal(inTray(keyFor(add('neon'))), false);
  assert.equal(asked('/api/changes/c1/cancel').length, 0); // the change still stands
  // The next add clears it.
  assert.equal(await addToTray(add('slack')), true);
  assert.equal(tray.refused, null);
  assert.deepEqual(tray.rows.map((row) => row.title), ['Add github', 'Add slack']);
});

test('a refused first add leaves an empty tray that says why', async () => {
  await fresh();
  queue(PREVIEW, refusal('Nothing to change.', null));
  assert.equal(await addToTray(add('github')), false);
  assert.deepEqual(tray.rows, []);
  assert.equal(tray.change, null);
  assert.equal(tray.phase, 'idle');
  assert.deepEqual(tray.refused, { reason: 'Nothing to change.' });
  await cancelTray(); // Close
  assert.equal(tray.refused, null);
});

test('an answer with no words and a lost connection both give a reason', async () => {
  await fresh();
  queue(PREVIEW, { status: 500, json: null });
  assert.equal(await addToTray(add('github')), false);
  assert.equal(tray.refused.reason, 'Could not prepare this change. Try again.');
  globalThis.fetch = () => Promise.reject(new Error('offline'));
  try {
    assert.equal(await quietly(() => addToTray(add('github'))), false);
  } finally {
    globalThis.fetch = standIn;
  }
  assert.equal(tray.refused.reason, 'Kitden is not running. Start it with kitden open, then try again.');
  assert.equal(tray.phase, 'idle');
});

test('a refused add while another ask is out asks for the other rows again', async () => {
  await fresh();
  const late = slowPreview('c1');
  queue(PREVIEW, late.reply, (sent) => refusal('Apply the preview first, or take that one out.', sent.requests[1].id), previewed('c3'));
  const first = addToTray(add('github'));
  assert.equal(await addToTray(add('neon')), false);
  // The first ask was dropped by the second, so the refusal asked for github alone.
  assert.deepEqual(asked(PREVIEW)[2].body.requests.map((r) => r.params.item), ['github']);
  assert.equal(tray.phase, 'ready');
  assert.equal(tray.change.id, 'c3');
  assert.deepEqual(tray.refused, { reason: 'Apply the preview first, or take that one out.' });
  assert.deepEqual(tray.rows.map((row) => row.title), ['Add github']);
  late.release();
  assert.equal(await first, true);
  assert.equal(tray.change.id, 'c3');
  assert.equal(asked('/api/changes/c1/cancel').length, 1);
});

test('a row keeps the project it was asked in', async () => {
  await fresh();
  queue(PREVIEW, previewed('c1'), previewed('c2'));
  state.project = 'p1';
  await addToTray(add('github'));
  state.project = 'p2';
  await addToTray(add('neon'));
  assert.deepEqual(asked(PREVIEW)[1].body.requests.map((r) => r.picked), ['p1', 'p2']);
  assert.deepEqual(tray.rows.map((row) => row.picked), ['p1', 'p2']);
});

test('taking out the last row cancels the change', async () => {
  await fresh();
  queue(PREVIEW, previewed('c1'));
  await addToTray(add('github'));
  await takeOut('nothing in the tray has this key');
  assert.equal(tray.rows.length, 1);
  await takeOut(tray.rows[0].key);
  assert.deepEqual(tray.rows, []);
  assert.equal(tray.change, null);
  assert.equal(tray.phase, 'idle');
  assert.equal(asked('/api/changes/c1/cancel').length, 1);
  assert.equal(asked(PREVIEW).length, 1); // nothing left to preview
});

test('taking out one of two previews the rest', async () => {
  await fresh();
  await twoRows();
  const next = slowPreview('c3');
  queue(PREVIEW, next.reply);
  const out = takeOut(tray.rows[0].key);
  assert.equal(tray.phase, 'asking');
  assert.deepEqual(tray.rows.map((row) => row.title), ['Add neon']);
  // Apply waits for the new preview, so the row that left is never written.
  await applyTray();
  assert.equal(asked('/api/changes/c2/apply').length, 0);
  assert.equal(tray.phase, 'asking');
  assert.equal(busy.change, false);
  next.release();
  await out;
  assert.deepEqual(asked(PREVIEW).at(-1).body.requests.map((r) => [r.params.item, r.title]), [['neon', 'Add neon']]);
  assert.equal(tray.phase, 'ready');
  assert.equal(tray.change.id, 'c3');
  assert.equal(asked('/api/changes/c2/cancel').length, 1);
});

test('a refused take-out leaves the rows with no change', async () => {
  await fresh();
  await twoRows();
  queue(PREVIEW, refusal('Apply the preview first, or take that one out.'));
  const part = tray.rows[1].part;
  await takeOut(tray.rows[0].key);
  assert.deepEqual(tray.rows.map((row) => row.title), ['Add neon']);
  assert.equal(tray.rows[0].part, part); // its words stay
  assert.equal(tray.change, null);
  assert.equal(tray.phase, 'failed');
  assert.equal(tray.failure, null);
  assert.deepEqual(tray.refused, { reason: 'Apply the preview first, or take that one out.' });
  assert.equal(asked('/api/changes/c2/cancel').length, 1); // the old change is not left on the server
  // Try again asks the rows afresh.
  queue(PREVIEW, previewed('c4'));
  await tryAgain();
  assert.equal(tray.phase, 'ready');
  assert.equal(tray.refused, null);
  assert.equal(tray.change.id, 'c4');
  assert.equal(asked('/api/changes/c2/cancel').length, 1);
});

test('Cancel all while a preview is on its way drops the late answer', async () => {
  await fresh();
  const late = slowPreview('c1');
  queue(PREVIEW, late.reply);
  const adding = addToTray(add('github'));
  assert.equal(tray.phase, 'asking');
  await cancelTray();
  assert.equal(tray.phase, 'idle');
  assert.deepEqual(tray.rows, []);
  late.release();
  assert.equal(await adding, false);
  assert.deepEqual(tray.rows, []);
  assert.equal(tray.change, null);
  assert.equal(tray.phase, 'idle');
  assert.equal(asked('/api/changes/c1/cancel').length, 1);
});

test('apply names each row as its steps end', async () => {
  await fresh();
  await twoRows();
  const writing = slow();
  queue('/api/changes/c2/apply', writing.reply);
  const second = tray.rows[1];
  const applying = applyTray();
  assert.equal(tray.phase, 'applying');
  assert.equal(busy.change, true);
  assert.equal(listening(), 1);
  assert.deepEqual(tray.rows.map((row) => row.status), ['busy', '']); // the first row at once
  document.fire('kitden:progress', { id: 'c2', done: 1, total: 3, row: second.id });
  assert.equal(tray.done, 1);
  assert.equal(tray.total, 3);
  assert.equal(second.status, 'busy');
  writing.release(verified('c2'));
  await applying;
  assert.deepEqual(tray.rows.map((row) => row.status), ['done', 'done']);
  assert.equal(tray.phase, 'applied');
  assert.equal(tray.change.state, 'verified');
  assert.equal(tray.change.id, 'c2');
  assert.equal(busy.change, false);
  assert.equal(listening(), 0);
  assert.equal(asked('/api/changes/c2/apply').length, 1);
});

test('progress for another change or an unknown row changes only the counts', async () => {
  await fresh();
  await twoRows();
  const writing = slow();
  queue('/api/changes/c2/apply', writing.reply);
  const applying = applyTray();
  document.fire('kitden:progress', { id: 'other', done: 2, total: 4, row: tray.rows[1].id });
  assert.deepEqual([tray.done, tray.total, tray.rows[1].status], [0, 0, '']);
  document.fire('kitden:progress', { id: 'c2', done: 1, total: 3, row: null });
  assert.deepEqual([tray.done, tray.total, tray.rows[1].status], [1, 3, '']);
  document.fire('kitden:progress', { id: 'c2', done: 2, total: 3, row: 'no such row' });
  assert.deepEqual([tray.done, tray.total, tray.rows[1].status], [2, 3, '']);
  writing.release(verified('c2'));
  await applying;
});

test('applying runs only from a ready tray', async () => {
  await fresh();
  await applyTray(); // empty
  queue(PREVIEW, previewed('c1'));
  await addToTray(add('github'));
  const writing = slow();
  queue('/api/changes/c1/apply', writing.reply);
  const applying = applyTray();
  await applyTray(); // already applying
  assert.equal(asked('/api/changes/c1/apply').length, 1);
  writing.release(verified('c1'));
  await applying;
  await applyTray(); // applied
  assert.equal(asked('/api/changes/c1/apply').length, 1);
});

test('Apply all sends the titles the rows show now', async () => {
  await fresh();
  await twoRows();
  // The preview it applies was asked while the last row was still "New change".
  assert.deepEqual(asked(PREVIEW).at(-1).body.requests.map((r) => r.title), ['Add github', 'New change']);
  queue('/api/changes/c2/apply', verified('c2'));
  await applyTray();
  assert.deepEqual(asked('/api/changes/c2/apply')[0].body, { titles: ['Add github', 'Add neon'] });
  endApplied();
});

test('a stale apply keeps the rows', async () => {
  await fresh();
  await twoRows();
  queue('/api/changes/c2/apply', { status: 409, json: { id: 'c2', state: 'stale', error: 'Settings changed.' } });
  await applyTray();
  assert.equal(tray.phase, 'failed');
  assert.deepEqual(tray.failure, { state: 'stale', error: 'Settings changed.' });
  assert.deepEqual(tray.rows.map((row) => [row.title, row.status]), [['Add github', ''], ['Add neon', '']]);
  assert.equal(busy.change, false);
  assert.equal(listening(), 0);
  // Try again asks a fresh preview of the same rows; the person presses Apply again.
  queue(PREVIEW, previewed('c3'));
  await tryAgain();
  assert.deepEqual(asked(PREVIEW).at(-1).body.requests.map((r) => r.params.item), ['github', 'neon']);
  assert.equal(tray.phase, 'ready');
  assert.equal(tray.failure, null);
  assert.equal(tray.change.id, 'c3');
  assert.equal(asked('/api/changes/c2/apply').length, 1);
  assert.equal(asked('/api/changes/c3/apply').length, 0);
  assert.equal(asked('/api/changes/c2/cancel').length, 0); // the server ended it already
});

test('an add after a failed Apply: a new answer clears the failure, a refusal keeps it', async () => {
  await fresh();
  await twoRows();
  const failure = { state: 'stale', error: 'Settings changed.' };
  queue('/api/changes/c2/apply', { status: 409, json: { id: 'c2', ...failure } });
  await applyTray();
  assert.deepEqual([tray.phase, tray.failure], ['failed', failure]);
  // Refused: the tray is as it was, failure and all, and says why.
  queue(PREVIEW, refusal('Choose a known item.'));
  assert.equal(await addToTray(add('slack')), false);
  assert.deepEqual([tray.phase, tray.failure, tray.refused, tray.rows.length], ['failed', failure, { reason: 'Choose a known item.' }, 2]);
  // Joined: a fresh preview of every row, ready to apply.
  queue(PREVIEW, previewed('c4'));
  assert.equal(await addToTray(add('slack')), true);
  assert.deepEqual([tray.phase, tray.failure, tray.refused, tray.change.id], ['ready', null, null, 'c4']);
  assert.deepEqual(tray.rows.map((row) => row.body.params.item), ['github', 'neon', 'slack']);
  assert.equal(asked('/api/changes/c4/apply').length, 0);
});

test('an apply that did not run keeps its rows, and Try again drops the preview', async () => {
  await fresh();
  await twoRows();
  queue('/api/changes/c2/apply', { status: 422, json: { detail: 'nothing to change in ~/.claude.json' } });
  await applyTray();
  assert.equal(tray.phase, 'failed');
  assert.deepEqual(tray.failure, { state: null, error: null }); // the end is not known
  assert.deepEqual(tray.rows.map((row) => row.status), ['', '']);
  queue(PREVIEW, previewed('c3'));
  await tryAgain();
  // The change was still only previewed on the server: it goes before the new preview.
  assert.equal(asked('/api/changes/c2/cancel').length, 1);
  assert.ok(urls().indexOf('POST /api/changes/c2/cancel') < urls().lastIndexOf(`POST ${PREVIEW}`));
  assert.equal(tray.phase, 'ready');
});

test('a failure keeps who refused the change and its row, so the bar can name them', async () => {
  await fresh();
  await twoRows();
  const error = '`codex plugin install` failed: not allowed. The original settings were restored.';
  const failure = { state: 'restored', error, refused_by: 'codex', failed_row: 'r2' };
  queue('/api/changes/c2/apply', { status: 500, json: { id: 'c2', ...failure } });
  await applyTray();
  assert.equal(tray.phase, 'failed');
  // The shape the bar reads: who refused rides along with the end and the error.
  assert.deepEqual(tray.failure, failure);
  assert.deepEqual(tray.rows.map((row) => row.status), ['', '']);
});

test('a refused Try again keeps the rows and says why', async () => {
  await fresh();
  await twoRows();
  queue('/api/changes/c2/apply', { status: 409, json: { id: 'c2', state: 'stale', error: 'Settings changed.' } });
  await applyTray();
  queue(PREVIEW, refusal('Nothing to change.'));
  await tryAgain();
  assert.equal(tray.phase, 'failed');
  assert.equal(tray.failure, null);
  assert.deepEqual(tray.refused, { reason: 'Nothing to change.' });
  assert.equal(tray.change, null);
  assert.equal(tray.rows.length, 2);
  await tryAgain(); // the tray can ask again
  assert.equal(asked(PREVIEW).length, 4);
});

test('an add while applying does nothing', async () => {
  await fresh();
  await twoRows();
  const writing = slow();
  queue('/api/changes/c2/apply', writing.reply);
  const applying = applyTray();
  const before = calls.length;
  assert.equal(await addToTray(add('slack')), false);
  await takeOut(tray.rows[0].key);
  await cancelTray(); // a change being written cannot be cancelled
  await tryAgain();
  assert.equal(calls.length, before);
  assert.equal(tray.rows.length, 2);
  assert.equal(tray.phase, 'applying');
  writing.release(verified('c2'));
  await applying;
  // Nor once it is applied, until the page has taken the result in.
  assert.equal(await addToTray(add('slack')), false);
  assert.equal(calls.length, before);
  endApplied();
  queue(PREVIEW, previewed('c5'));
  assert.equal(await addToTray(add('slack')), true);
  // Nor while another change is written.
  setBusy(true);
  try {
    const count = calls.length;
    assert.equal(await addToTray(add('github')), false);
    assert.equal(calls.length, count);
  } finally {
    setBusy(false);
  }
});

test('endApplied empties the tray', async () => {
  await fresh();
  queue(PREVIEW, previewed('c1'));
  await addToTray(add('github'));
  queue('/api/changes/c1/apply', verified('c1'));
  await applyTray();
  const seen = [];
  const stop = onTray((now) => seen.push(now.phase));
  endApplied();
  stop();
  assert.deepEqual(seen, ['idle']);
  assert.deepEqual(tray.rows, []);
  assert.equal(tray.change, null);
  assert.deepEqual([tray.phase, tray.done, tray.total, tray.refused, tray.failure, tray.stale], ['idle', 0, 0, null, null, false]);
});

test('checkTrayStale marks a stale preview', async () => {
  await fresh();
  const none = calls.length;
  await checkTrayStale(); // nothing in the tray, nothing asked
  assert.equal(calls.length, none);
  queue(PREVIEW, previewed('c1'));
  await addToTray(add('github'));
  queue('/api/changes/c1', { status: 200, json: { id: 'c1', state: 'previewed', stale: false } }, { status: 200, json: { id: 'c1', state: 'previewed', stale: true } });
  await checkTrayStale();
  assert.equal(tray.stale, false);
  await checkTrayStale();
  assert.equal(tray.stale, true);
  // A new preview is a new start.
  queue(PREVIEW, previewed('c2'));
  await tryAgain();
  assert.equal(tray.stale, false);
  assert.equal(asked('/api/changes/c1/cancel').length, 1);
});

test('a stale answer that comes after the tray moved on changes nothing', async () => {
  await fresh();
  queue(PREVIEW, previewed('c1'));
  await addToTray(add('github'));
  const read = slow();
  queue('/api/changes/c1', read.reply);
  const checking = checkTrayStale();
  await cancelTray();
  read.release({ status: 200, json: { id: 'c1', state: 'previewed', stale: true } });
  await checking;
  assert.equal(tray.stale, false);
  assert.equal(tray.phase, 'idle');
});

test('listeners hear every change of state once', async () => {
  await fresh();
  const seen = [];
  const stop = onTray((now) => seen.push([now === tray, now.phase, now.rows.length]));
  queue(PREVIEW, previewed('c1'));
  await addToTray(add('github'));
  assert.deepEqual(seen, [[true, 'asking', 1], [true, 'ready', 1]]);
  await cancelTray();
  assert.deepEqual(seen.at(-1), [true, 'idle', 0]);
  assert.equal(seen.length, 3);
  stop();
  queue(PREVIEW, previewed('c2'));
  await addToTray(add('github'));
  assert.equal(seen.length, 3);
});

// A server that waits for access: the 422 answer names the row and what it needs.
const FIELD = { field: 'headers', name: 'Authorization', label: 'Access token', prefix: 'Bearer ' };
const needs = (server, { refused = false, kind = 'token' } = {}) => (sent) => {
  const row = sent.requests.find((request) => request.params.item === server);
  const reason = refused ? `${server} did not accept this token.` : `${server} needs a token.`;
  return { status: 422, json: { detail: reason, row: row.id, needs: { server, kind, fields: [FIELD], reason, refused } } };
};

test('a needs answer makes the row join as waiting', async () => {
  await fresh();
  queue(PREVIEW, needs('neon'));
  assert.equal(await addToTray(add('neon')), true);
  assert.equal(tray.phase, 'waiting');
  assert.equal(tray.change, null);
  assert.equal(tray.refused, null);
  const [row] = tray.rows;
  assert.equal(row.waits.kind, 'token');
  assert.equal(row.waits.checking, false);
  assert.deepEqual([row.title, row.detail], ['neon', 'neon needs a token.']);
  assert.equal(asked(PREVIEW).length, 1);
  assert.deepEqual(waitingRows(), [row]);
  assert.deepEqual(readyRows(), []);
});

test('a waiting row is not sent with the ready rows', async () => {
  await fresh();
  queue(PREVIEW, needs('neon'), previewed('c1'));
  await addToTray(add('neon'));
  assert.equal(await addToTray(add('github')), true);
  const last = asked(PREVIEW).at(-1).body.requests;
  assert.deepEqual(last.map((request) => request.params.item), ['github']);
  assert.equal(tray.phase, 'ready');
  assert.equal(tray.change.id, 'c1');
  assert.equal(tray.rows.length, 2);
});

test('a row that waits after a ready one: the ready one is asked for again on its own', async () => {
  await fresh();
  queue(PREVIEW, previewed('c1'), needs('neon'), previewed('c2'));
  await addToTray(add('github'));
  assert.equal(await addToTray(add('neon')), true);
  assert.equal(tray.change.id, 'c2');
  assert.equal(tray.phase, 'ready');
  assert.deepEqual(asked(PREVIEW).at(-1).body.requests.map((request) => request.params.item), ['github']);
});

test('a working token makes the row ready and marks it works', async () => {
  await fresh();
  queue(PREVIEW, needs('neon'), previewed('c1'));
  await addToTray(add('neon'));
  const key = tray.rows[0].key;
  const seen = [];
  const stop = onTray((now) => seen.push(now.rows[0]?.waits?.checking));
  assert.equal(await giveAccess(key, { headers: { Authorization: 'Bearer good' } }), true);
  stop();
  assert.equal(seen[0], true);
  const sent = asked(PREVIEW).at(-1).body.requests;
  assert.deepEqual(sent[0].params.headers, { Authorization: 'Bearer good' });
  const [row] = tray.rows;
  assert.equal(row.waits, null);
  assert.equal(row.works, true);
  assert.equal(tray.phase, 'ready');
  assert.equal(tray.change.id, 'c1');
});

test('a refused token keeps the row waiting with the reason, and the rest are asked again', async () => {
  await fresh();
  queue(PREVIEW, previewed('c1'), needs('neon'), previewed('c2'), needs('neon', { refused: true }), previewed('c3'));
  await addToTray(add('github'));
  await addToTray(add('neon'));
  const row = tray.rows.find((each) => each.waits);
  assert.equal(await giveAccess(row.key, { headers: { Authorization: 'Bearer bad' } }), false);
  assert.equal(row.waits.refused, true);
  assert.equal(row.waits.reason, 'neon did not accept this token.');
  assert.equal(row.waits.checking, false);
  assert.equal(row.body.params.headers, undefined);
  assert.equal(tray.change.id, 'c3');
  assert.equal(tray.phase, 'ready');
  assert.equal(tray.refused, null);
});

test('another refusal of a check keeps the row waiting with that reason', async () => {
  await fresh();
  queue(PREVIEW, needs('neon'), refusal('Kitden could not reach neon.', null));
  await addToTray(add('neon'));
  const [row] = tray.rows;
  assert.equal(await giveAccess(row.key, { headers: { Authorization: 'Bearer x' } }), false);
  assert.deepEqual([row.waits.reason, row.waits.refused], ['Kitden could not reach neon.', true]);
  assert.equal(tray.phase, 'waiting');
});

test('apply waits while a token is checked', async () => {
  await fresh();
  const held = slowPreview('c3');
  queue(PREVIEW, previewed('c1'), needs('neon'), previewed('c2'), held.reply);
  await addToTray(add('github'));
  await addToTray(add('neon'));
  const row = tray.rows.find((each) => each.waits);
  const checking = giveAccess(row.key, { headers: { Authorization: 'Bearer good' } });
  await applyTray();
  assert.equal(asked('/api/changes/c2/apply').length, 0);
  held.release();
  await checking;
  assert.equal(tray.change.id, 'c3');
});

test('a partial apply keeps the waiting rows', async () => {
  await fresh();
  queue(PREVIEW, previewed('c1'), needs('neon'), previewed('c2'));
  await addToTray(add('github'));
  await addToTray(add('neon'));
  queue('/api/changes/c2/apply', verified('c2'));
  await applyTray();
  assert.equal(tray.phase, 'applied');
  endApplied();
  assert.deepEqual(tray.rows.map((row) => row.title), ['neon']);
  assert.equal(tray.phase, 'waiting');
  assert.equal(tray.change, null);
});

test('a tray with only waiting rows has nothing to apply', async () => {
  await fresh();
  queue(PREVIEW, needs('neon'));
  await addToTray(add('neon'));
  await applyTray();
  assert.deepEqual(urls().filter((url) => url.includes('/apply')), []);
});

test('taking out a waiting row asks nothing', async () => {
  await fresh();
  queue(PREVIEW, previewed('c1'), needs('neon'), previewed('c2'));
  await addToTray(add('github'));
  await addToTray(add('neon'));
  const before = asked(PREVIEW).length;
  await takeOut(tray.rows.find((row) => row.waits).key);
  assert.equal(asked(PREVIEW).length, before);
  assert.equal(tray.rows.length, 1);
  assert.equal(tray.change.id, 'c2');
});

test('taking out the ready row leaves the waiting one and cancels the change', async () => {
  await fresh();
  queue(PREVIEW, previewed('c1'), needs('neon'));
  await addToTray(add('github'));
  await addToTray(add('neon'));
  const before = asked(PREVIEW).length;
  await takeOut(tray.rows.find((row) => !row.waits).key);
  assert.equal(asked(PREVIEW).length, before);
  assert.deepEqual(asked('/api/changes/c1/cancel').length, 1);
  assert.equal(tray.phase, 'waiting');
});

test('a group drop keeps the servers that need access as waiting rows', async () => {
  // gateway-drag.js addInTurn adds them one by one and goes on while each joins.
  await fresh();
  queue(PREVIEW, previewed('c1'), needs('neon'), previewed('c2'), previewed('c3'));
  const joined = [];
  for (const name of ['github', 'neon', 'docs']) joined.push(await addToTray(add(name)));
  assert.deepEqual(joined, [true, true, true]);
  assert.deepEqual(tray.rows.map((row) => [row.body.params.item, Boolean(row.waits)]), [['github', false], ['neon', true], ['docs', false]]);
  assert.deepEqual(asked(PREVIEW).at(-1).body.requests.map((request) => request.params.item), ['github', 'docs']);
  assert.equal(tray.change.id, 'c3');
});

// Found by the final review: asks that cross a token check or each other.
const needsFor = (pick) => (sent) => {
  const row = pick(sent.requests);
  const server = row.params.item;
  const reason = `${server} needs a token.`;
  return { status: 422, json: { detail: reason, row: row.id, needs: { server, kind: 'token', fields: [FIELD], reason, refused: false } } };
};

test('taking out a row while its token is checked keeps it out of the change', async () => {
  await fresh();
  queue(PREVIEW, previewed('c1'), needs('neon'));
  await addToTray(add('github'));
  await addToTray(add('neon'));
  const held = slowPreview('c2');
  queue(PREVIEW, held.reply, previewed('c3'));
  const waiting = tray.rows.find((row) => row.waits);
  const checking = giveAccess(waiting.key, { headers: { Authorization: 'Bearer t' } });
  await takeOut(waiting.key);
  held.release();
  await checking;
  assert.deepEqual(tray.rows.map((row) => row.body.params.item), ['github']);
  assert.equal(tray.change.rows.length, 1);
  assert.equal(tray.phase, 'ready');
});

test('an add that waits after a refused preview asks for the other rows again', async () => {
  await fresh();
  queue(PREVIEW, previewed('c1'));
  await addToTray(add('github'));
  queue(PREVIEW, refusal('Kitden could not reach github.'));
  await quietly(() => tryAgain());
  assert.equal(tray.phase, 'failed');
  queue(PREVIEW, needs('neon'), previewed('c3'));
  assert.equal(await addToTray(add('neon')), true);
  assert.equal(tray.phase, 'ready');
  assert.equal(tray.change.id, 'c3');
  assert.deepEqual(tray.change.rows.map((row) => row.id), [tray.rows[0].id]);
});

test('two quick adds that both need a token both wait', async () => {
  await fresh();
  const gate = slow();
  queue(PREVIEW, needsFor((rows) => rows.at(-1)), (sent) => gate.reply().then(() => needsFor((rows) => rows[0])(sent)), needsFor((rows) => rows[0]));
  const first = addToTray(add('github'));
  const second = addToTray(add('neon'));
  gate.release();
  assert.deepEqual([await first, await second], [true, true]);
  assert.deepEqual(tray.rows.map((row) => [row.body.params.item, Boolean(row.waits)]), [['github', true], ['neon', true]]);
  assert.equal(tray.phase, 'waiting');
  assert.equal(tray.refused, null);
});

test('a needs answer for another row during a check does not mark the checked row refused', async () => {
  await fresh();
  queue(PREVIEW, needs('neon'), needs('linear'));
  await addToTray(add('neon'));
  await addToTray(add('linear'));
  const neon = tray.rows.find((row) => row.body.params.item === 'neon');
  // The check asks for neon only (linear waits); here the answer is a refusal of neon's token.
  queue(PREVIEW, needs('neon', { refused: true }));
  assert.equal(await giveAccess(neon.key, { headers: { Authorization: 'Bearer bad' } }), false);
  assert.equal(neon.waits.refused, true);
  const linear = tray.rows.find((row) => row.body.params.item === 'linear');
  assert.equal(linear.waits.refused, false);
});

test('a check dropped by another ask says nothing', async () => {
  await fresh();
  queue(PREVIEW, needs('neon'));
  await addToTray(add('neon'));
  const held = slowPreview('c2');
  queue(PREVIEW, held.reply, previewed('c3'));
  const checking = giveAccess(tray.rows[0].key, { headers: { Authorization: 'Bearer t' } });
  const other = addToTray(add('github'));
  held.release();
  assert.equal(await checking, null);
  await other;
});

test('a control shows In preview only once the preview took its row, or the row waits', async () => {
  const { shownInTray, inTray, tray } = await import('../../src/kitden/web/static/js/tray.js');
  const saved = tray.rows;
  try {
    tray.rows = [{ key: 'k', part: null, waits: null }];
    // Being asked for: in the tray, but a refusal may take it out at once.
    assert.deepEqual([inTray('k'), shownInTray('k')], [true, false]);
    tray.rows = [{ key: 'k', part: { steps: [] }, waits: null }];
    assert.equal(shownInTray('k'), true);
    tray.rows = [{ key: 'k', part: null, waits: { kind: 'token' } }];
    assert.equal(shownInTray('k'), true);
  } finally {
    tray.rows = saved;
  }
});

test('every row and card marks a waiting change the same way: by its items, or its gateway server', async () => {
  const { markedRows, rowsAbout } = await import('../../src/kitden/web/static/js/tray.js');
  const off = { key: 'switch:p1', part: {}, body: { action: 'plugin.disable', targets: [{ item: 'p1' }], params: {} } };
  const rule = { key: 'rule:files/x@', part: {}, body: { action: 'gateway.rule', targets: [], params: { server: 'files', tool: 'x' } } };
  const direct = { key: 'd', part: {}, body: { action: 'mcp.remove', targets: [{ item: 'd1' }], params: { server: 'files' } } };
  const asked = { key: 'a', part: null, body: { action: 'plugin.enable', targets: [{ item: 'p2' }], params: {} } };
  const rows = [off, rule, direct, asked];
  assert.deepEqual(rowsAbout(rows, { items: ['p1', 'zz'] }), [off]);
  // By server name, only a change to the gateway's server: not one to a server outside it.
  assert.deepEqual(rowsAbout(rows, { server: 'files' }), [rule]);
  // A row the preview has not taken yet marks nothing; once applied, none do.
  assert.deepEqual(markedRows({ phase: 'idle', rows }).map((r) => r.key), ['switch:p1', 'rule:files/x@', 'd']);
  assert.deepEqual(markedRows({ phase: 'applied', rows }), []);
});

test('leaving the page with changes in preview asks first; an empty or applied tray does not (02-N15)', async () => {
  const { leaveWarns } = await import('../../src/kitden/web/static/js/tray.js');
  assert.equal(leaveWarns({ phase: 'preview', rows: [] }), false);
  assert.equal(leaveWarns({ phase: 'preview', rows: [{ key: 'k', part: {} }] }), true);
  assert.equal(leaveWarns({ phase: 'applied', rows: [{ key: 'k', part: {} }] }), false);
});

