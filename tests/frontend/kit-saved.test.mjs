import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';

// kit-saved.js: what was shared, apart from what is being edited, and the presses that reach GitHub.
// No page and no network: `post` is a stand-in. The export route is played by a small server that
// writes a text from the disk and the base; each answer of a route that reaches GitHub is given by
// the test.
globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });
delete globalThis.navigator;
globalThis.fetch = () => { throw new Error('A test asked the network.'); };

const JS = '../../src/kitden/web/static/js';
const { shareSession } = await import(`${JS}/kit-share.js`);
const SOURCE = readFileSync(new URL(`${JS}/kit-saved.js`, import.meta.url), 'utf8');
const SERVER = readFileSync(new URL('../../src/kitden/kit_link.py', import.meta.url), 'utf8');

// The module as a page that was just loaded has it: no run out, no known account.
let pages = 0;
const load = () => import(`${JS}/kit-saved.js?page=${++pages}`);
const W = await load();
const { ACCOUNT_NOW, CHECK, COPY_COMMAND, KEEP_EDITING, OPEN_AGAIN, SHARE_NEW, TRY_AGAIN } = W;
const [COPY_AGAIN, OPEN_GITHUB] = ['Copy again', 'Open on GitHub'];

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));
const ID = '0123456789abcdef0123';
const ID2 = 'fedcba9876543210fedc';
const address = (id) => `https://gist.github.com/someone/${id}`;
const [R1, R2, R3] = ['1', '2', '3'].map((n) => n.repeat(40));
const NOTHING_DONE = 'No changes made.';
const ok = (data) => ({ ok: true, status: 200, data });
const HTTP = { blocked: 422, limit: 502, no_answer: 502, unsure: 502, race: 502 };
const no = (state, detail, more = {}) => ({ ok: false, status: HTTP[state] || 409, data: { detail, state, ...more } });
const other = (now) => no('account', 'The GitHub account changed.', { now });

// One Kit on `page` with the skills `names` on the disk and in the Kit. `gone`: names that cannot go.
function make(page, names = ['a'], { disk = new Map(), gone = new Set() } = {}) {
  const texts = new Map(); // a text -> its rows, as the server reads them
  const it = { asks: [], exports: [], copied: [], views: [], ended: 0, disk, gone, texts, clipboard: null, held: null };
  const item = (name) => ({ id: `s-${name}`, kind: 'skill', name });
  const write = (body) => {
    const kept = (body.keep || []).map((n) => ({ kept: n, data: texts.get(body.base).find((row) => row.row === n) }));
    const picks = body.items.filter((id) => !gone.has(id.slice(2))).map((id) => ({ pick: id, data: { kind: 'skill', name: id.slice(2), fields: { path: body.chosen?.[id] || disk.get(id.slice(2)) || 'v1' } } }));
    const rows = [...kept, ...picks].sort((x, y) => (x.data.name < y.data.name ? -1 : 1)).map((one, n) => ({ ...one, at: n + 1 }));
    const excluded = body.items.filter((id) => gone.has(id.slice(2))).map((id) => ({ item: id, reason: 'Too large for one Kit' }));
    if (!rows.length) return { ok: false, status: 422, data: { detail: 'None of these items can be shared.', excluded, kept: [] } };
    const text = JSON.stringify(rows.map(({ data }) => [data.name, data.fields]));
    texts.set(text, rows.map(({ at, data }) => ({ ...data, row: at })));
    return ok({
      kit: text, excluded, packed: [], package: false,
      shared: rows.filter((one) => one.pick).map((one) => ({ item: one.pick, label: null, at: one.at })),
      kept: rows.filter((one) => one.kept).map((one) => ({ ...one.data, row: one.kept, at: one.at })),
    });
  };
  const post = (url, body) => {
    // As JSON: an undefined field does not go.
    const sent = JSON.parse(JSON.stringify(body));
    if (url === '/api/kits/export') {
      it.exports.push(sent);
      return it.held ? new Promise((resolve) => it.held.push(() => resolve(write(sent)))) : Promise.resolve(write(sent));
    }
    return new Promise((resolve, reject) => it.asks.push({ url: url.replace('/api/kits/', ''), body: sent, resolve, reject }));
  };
  it.session = shareSession({ show: () => {}, post });
  it.session.hold({ project: 'p1', client: 'codex' });
  it.saver = page.savedKit({
    session: it.session, post,
    show: (view) => it.views.push(view),
    ended: () => { it.ended += 1; it.ask(); },
    copy: (text) => { it.copied.push(text); return it.clipboard ? it.clipboard() : Promise.resolve(); },
  });
  // As the page asks: when there is no file and something is in.
  it.ask = () => { if (it.session.kit === null && it.session.items.length) it.session.ask(); };
  it.add = (...more) => it.change(() => it.session.addMany(more.map(item)));
  it.change = async (act) => {
    const took = act();
    it.saver.changed();
    it.ask();
    await settle();
    return took;
  };
  it.rename = (name) => it.change(() => it.session.setName(name));
  // Answer the newest ask of a GitHub route.
  it.reply = async (answer) => {
    it.asks.at(-1).resolve(answer);
    await settle();
  };
  // The saved Kit for `text` (the one last sent, when not given), with its rows.
  it.kit = ({ text = it.asks.at(-1).body.text, id = ID, name = it.asks.at(-1).body.name ?? it.saver.saved.name, account = 1, revision = R1, ...more } = {}) => ({
    id, link: address(id), account, name, description: name ? `Kitden Kit: ${name}` : 'Kitden Kit', updated: revision && '2026-12-25T10:00:00Z', revision, rows: texts.get(text), ...more,
  });
  it.view = () => page.viewOf(it.saver);
  it.foot = () => page.footWords(it, it.saver.done);
  it.names = () => it.session.items.map((id) => it.session.nameOf(id));
  it.can = () => ({ unsent: page.hasUnsent(it), update: page.canUpdate(it), fresh: page.canShareNew(it), check: page.canCheck(it), open: page.canOpenAgain(it) });
  it.start = async () => {
    it.session.seedName('Team');
    if (names.length) await it.add(...names);
    return it;
  };
  it.share = async (more) => {
    it.saver.share();
    await it.reply(ok(it.kit(more)));
    return it;
  };
  return it;
}
const started = async (names, more, page) => make(page || await load(), names, more).start();
const shared = async (names, more, page) => (await started(names, more, page)).share();
// A Kit whose update has no known end: `more` was added to it.
async function unsure(...more) {
  const it = await shared(['b']);
  await it.add(...more);
  it.saver.update();
  await it.reply(null);
  return it;
}
// The answer of the open route for what is on GitHub.
const there = (it, text, more = {}) => ok({ ...it.kit({ text, ...more }), text });
const last = (it) => it.asks.at(-1);
const urls = (it) => it.asks.map((ask) => ask.url);

test('the words are the pinned ones, and the server has the same', () => {
  assert.deepEqual(
    [W.UPDATE_UNSURE, W.GH_UNSURE, W.KIT_CHANGED_THERE, W.NO_CHANGES, W.GH_NO_ANSWER],
    ['Could not tell whether the update was saved.', 'Could not tell whether the link was made. Check your GitHub gists before sharing again.', 'Changed on GitHub since you opened it.', NOTHING_DONE, 'GitHub did not answer.'],
  );
  for (const name of ['UPDATE_UNSURE', 'GH_UNSURE', 'KIT_CHANGED_THERE', 'NO_CHANGES', 'GH_NO_ANSWER']) assert.ok(new RegExp(`^${name} = (\\(\\n    )?"${W[name].replaceAll('.', '\\.')}"`, 'm').test(SERVER), name);
  assert.ok(SERVER.includes('CANNOT_SEND = "{name} cannot be sent. Take it out."') && SERVER.includes('ROW_CANNOT_SEND = "Item {row} cannot be sent. Take it out."'));
  assert.deepEqual([W.cannotSend('review'), W.rowCannotSend(3)], ['review cannot be sent. Take it out.', 'Item 3 cannot be sent. Take it out.']);
  assert.deepEqual([ACCOUNT_NOW, W.RUN_THIS], ['A new Kit will use the current GitHub account.', 'Run this in your terminal, then try again.']);
  assert.deepEqual([CHECK, COPY_COMMAND, KEEP_EDITING, OPEN_AGAIN, SHARE_NEW, TRY_AGAIN], ['Check on GitHub', 'Copy sign-in command', 'Keep editing', 'Open again', 'Share as new Kit', 'Try again']);
});

test('nothing about a shared Kit is stored or put in the address', () => {
  for (const word of ['localStorage', 'sessionStorage', 'indexedDB', 'document.', 'location', 'history.', 'console.', 'innerHTML']) assert.equal(SOURCE.includes(word), false, word);
});

// A shared Kit opened again, its rows all kept, and the compare route with its asks held.
async function comparing() {
  const page = await load();
  const it = await shared(['a', 'b'], {}, page);
  const open = async (text, more) => {
    it.saver.openAgain();
    await it.reply(there(it, text, { name: 'Team', ...more }));
  };
  const text = it.saver.saved.text;
  await open(text);
  Object.assign(it, { project: 'p1', client: 'codex', differs: new Map(), comparing: null, compares: [] });
  it.compare = () => page.compareKept(it, (url, body) => new Promise((resolve, reject) => it.compares.push({ url, body, resolve, reject })));
  // What the page shows, by name; and an answer to the ask `n` that calls every row `key`.
  it.marks = () => [...it.differs].map(([item, words]) => [it.session.nameOf(item), words]);
  it.says = async (n, key) => {
    it.compares.at(n).resolve(ok({ rows: [1, 2].map((ordinal) => ({ ordinal, key })) }));
    await settle();
  };
  it.open = open;
  it.text = text;
  return it;
}

test('this computer\'s copies are compared with the text of the base, by row', async () => {
  const it = await comparing();
  const marked = it.compare();
  assert.deepEqual(it.compares.map(({ url, body }) => [url, body]), [['/api/kits/compare', { project: 'p1', client: 'codex', text: it.text }]]);
  it.compares[0].resolve(ok({ rows: [{ ordinal: 1, key: 'edits' }, { ordinal: 2, key: 'here' }] }));
  assert.equal(await marked, true);
  assert.deepEqual(it.marks(), [['a', 'Local copy differs']]);
  it.compare();
  await it.says(-1, 'source');
  assert.deepEqual(it.marks(), [['a', 'Different local source'], ['b', 'Different local source']]);
  // One that fails leaves no mark of before.
  for (const fails of [(ask) => ask.resolve(no('busy', 'x')), (ask) => ask.reject(new Error('x')), (ask) => ask.resolve(null)]) {
    it.compare();
    await it.says(-1, 'edits');
    it.compare();
    fails(it.compares.at(-1));
    await settle();
    assert.deepEqual(it.marks(), []);
  }
  // With nothing kept nothing is asked.
  const plain = await shared(['a']);
  Object.assign(plain, { differs: new Map() });
  assert.equal(await W.compareKept(plain, () => assert.fail('asked')), false);
});

test('an old comparison is dropped after a new base, client or scan', async () => {
  const it = await comparing();
  // A new base: the later ask counts, in either order of the answers.
  it.compare();
  await it.open(it.text, { revision: R2 });
  it.compare();
  await it.says(0, 'edits');
  assert.deepEqual(it.marks(), []);
  await it.says(1, 'source');
  assert.equal(it.marks().length, 2);
  await it.says(0, 'edits');
  assert.equal(it.marks()[0][1], 'Different local source');
  // A scan began.
  it.differs = new Map();
  it.compare();
  it.comparing = null;
  await it.says(-1, 'edits');
  assert.deepEqual(it.marks(), []);
  // Another client: the Kit goes.
  it.compare();
  it.saver.drop();
  await it.says(-1, 'edits');
  assert.equal(it.differs.size, 0);
});

test('a new base shows no mark of the old one', async () => {
  const it = await comparing();
  it.compare();
  await it.says(-1, 'edits');
  assert.equal(it.marks().length, 2);
  await it.open(it.text, { revision: R2 });
  it.compare();
  assert.deepEqual([it.differs.size, it.compares.length], [0, 2]);
});

// Must be the first run on its page.
test('with no known account the request has no such field', async () => {
  const page = await load();
  assert.equal(page.knownAccount(), null);
  const it = await started(['a'], {}, page);
  it.saver.share();
  assert.deepEqual([last(it).url, last(it).body], ['link', { text: it.session.kit, name: 'Team' }]);
  await it.reply(ok(it.kit()));
  assert.equal(page.knownAccount(), 1);
  const two = await started(['a'], {}, await load());
  two.saver.shareAsNew();
  assert.equal('account' in last(two).body, false);
});

test('a share: saved, settled, its link copied, and the page asks for the file once', async () => {
  const it = await started(['a']);
  const text = it.session.kit;
  it.saver.share();
  assert.deepEqual([it.saver.busy, it.saver.paused, it.view()], ['share', true, { message: '', error: false, acts: [], help: null }]);
  const kit = it.kit();
  await it.reply(ok(kit));
  const { rows, ...saved } = kit;
  assert.deepEqual(it.saver.saved, { ...saved, text });
  assert.deepEqual([it.saver.busy, it.saver.paused, it.saver.pending, it.saver.adrift, it.saver.checkFailed, it.saver.now], [null, false, null, false, false, null]);
  assert.deepEqual([it.copied, it.views.at(-1)], [[address(ID)], { message: 'Link copied', error: false, acts: [], help: null }]);
  assert.deepEqual([it.ended, it.exports.length, it.foot(), it.can()], [1, 2, 'Shared', { unsent: false, update: false, fresh: true, check: false, open: true }]);
  assert.equal(rows.length, 1);
});

test('1 of 18 is shared: Shared, unsent work, Update off; one more of the 17 becomes eligible: Update on', async () => {
  const names = Array.from({ length: 18 }, (_, n) => `k${String(n).padStart(2, '0')}`);
  const it = await shared(names, { gone: new Set(names.slice(1)) });
  assert.deepEqual([it.foot(), it.can().unsent, it.can().update], ['Shared', true, false]);
  // Also without the word of the press.
  assert.equal(W.footWords(it, null), 'Shared');
  it.gone.delete('k05');
  it.session.ask();
  await settle();
  assert.deepEqual([it.foot(), it.can().unsent, it.can().update], ['', true, true]);
});

test('each thing that counts as unsent work', async () => {
  const cases = {
    'a left-out pick': (it) => { it.gone.add('c'); return it.add('c'); },
    'a new pick': (it) => it.add('c'),
    'an item taken out': (it) => it.change(() => it.session.remove('s-a')),
    'a public copy chosen': async (it) => {
      // Added again it is a new pick, and the file is the saved one: nothing is unsent yet.
      await it.change(() => it.session.remove('s-a'));
      await it.add('a');
      assert.equal(it.can().unsent, false);
      assert.equal(await it.change(() => it.session.take('s-a', 'c'.repeat(24))), true);
      assert.notEqual(it.session.kit, null);
    },
    'another name': (it) => it.rename('Other'),
    'a cleared name': (it) => it.rename(''),
    'a refused name': (it) => it.rename('A\u0007'),
    'no items': (it) => it.change(() => it.session.clear()),
    'a file still being made': (it) => { it.held = []; it.session.ask(); },
    'a stale answer': (it) => it.session.read(),
    'a pending update': async (it) => {
      await it.add('c');
      it.saver.update();
      await it.reply(null);
    },
  };
  for (const [name, act] of Object.entries(cases)) {
    const it = await shared(['a', 'b']);
    assert.equal(it.can().unsent, false, name);
    await act(it);
    assert.equal(it.can().unsent, true, name);
  }
  // A share whose revision is not known has nothing unsent.
  const it = await started(['a']);
  await it.share({ revision: null });
  assert.deepEqual([it.can().unsent, it.saver.pending.kind], [false, 'create']);
  // A Kit never shared: it has an item.
  assert.deepEqual([(await started([])).can().unsent, (await started(['a'])).can().unsent], [false, true]);
});

test('Update is on for other bytes or another description, and for nothing else', async () => {
  const it = await shared(['a']);
  assert.equal(it.can().update, false);
  await it.add('b');
  assert.equal(it.can().update, true);
  await it.change(() => it.session.remove('s-b'));
  assert.deepEqual([it.can().update, it.can().unsent, it.foot()], [false, false, 'No local changes']);
  await it.rename('Other');
  assert.deepEqual([it.can().update, it.can().unsent], [true, true]);
  // Spaces and the way a letter is composed are no difference.
  const cafe = await started(['a']);
  await cafe.rename('Caf\u00e9');
  await cafe.share();
  await cafe.rename('  Cafe\u0301 ');
  assert.deepEqual([cafe.can().update, cafe.can().unsent], [false, false]);
  for (const act of [(one) => one.change(() => one.session.clear()), (one) => one.rename('A\u0007'), (one) => one.session.read()]) {
    const off = await shared(['a']);
    await off.add('b');
    await act(off);
    assert.equal(off.can().update, false);
    off.saver.update();
    assert.deepEqual(urls(off), ['link']);
  }
  // Never shared: there is nothing to update.
  assert.equal((await started(['a'])).can().update, false);
});

test("only the file's form differs", async () => {
  const it = await shared(['a']);
  const rows = [{ row: 1, kind: 'skill', name: 'a', fields: { path: 'v1' } }, { row: 2, kind: 'skill', name: 'b', fields: { path: 'v1' } }];
  it.texts.set('BY HAND', rows);
  it.saver.openAgain();
  await it.reply(ok({ ...it.kit({ text: 'BY HAND', revision: R2 }), text: 'BY HAND' }));
  const form = 'Same items, saved in another form';
  assert.deepEqual([it.foot(), it.can().update, it.can().unsent], [form, true, true]);
  // Not with another name, a pick, or one of them out.
  await it.rename('Other');
  assert.equal(it.foot(), '');
  await it.rename('Team');
  assert.equal(it.foot(), form);
  await it.add('c');
  assert.equal(it.foot(), '');
  await it.change(() => it.session.clear());
  const [a] = it.session.items;
  await it.change(() => it.session.remove(a));
  assert.equal(it.foot(), '');
});

test('Check, Open again and Share as new Kit do not need a difference', async () => {
  const it = await started(['a']);
  await it.share({ revision: null });
  assert.deepEqual(it.can(), { unsent: false, update: false, fresh: true, check: true, open: true });
  const known = await shared(['a']);
  assert.deepEqual([known.can().check, known.can().open, known.can().fresh], [false, true, true]);
  known.saver.check();
  assert.equal(known.asks.length, 1);
  const never = await started(['a']);
  assert.deepEqual([never.can().check, never.can().open, never.can().fresh], [false, false, true]);
  never.saver.openAgain();
  never.saver.copyLink();
  assert.deepEqual([never.asks, never.copied], [[], []]);
});

test("each server state gives its words and acts, and never gh's", async () => {
  const LOGIN = 'gh auth login';
  const cases = [
    // state, words, more, the acts after an update, after a first share.
    ['missing', 'This needs the GitHub CLI (gh).', { help: 'https://cli.github.com' }, [], []],
    ['sign_in', 'The GitHub CLI is not signed in.', { help: LOGIN }, [COPY_COMMAND], [COPY_COMMAND]],
    ['sign_in', 'The GitHub CLI cannot make gists yet.', { help: 'gh auth refresh -h github.com -s gist' }, [COPY_COMMAND], [COPY_COMMAND]],
    ['account', 'The GitHub account changed.', { now: 2 }, [ACCOUNT_NOW, SHARE_NEW], [ACCOUNT_NOW, SHARE_NEW]],
    ['unavailable', 'Kit unavailable. Check your GitHub account.', {}, [SHARE_NEW], [SHARE_NEW]],
    ['not_ours', 'Kitden cannot change this gist any more.', {}, [OPEN_GITHUB, SHARE_NEW], null],
    ['changed', 'Changed on GitHub since you opened it.', {}, [OPEN_AGAIN, SHARE_NEW], null],
    ['no_answer', 'GitHub did not answer.', {}, [OPEN_AGAIN], []],
    ['race', 'Another change was detected. Review on GitHub.', {}, [OPEN_GITHUB, OPEN_AGAIN], null],
    ['limit', 'GitHub refused this. Try again later.', {}, [], []],
    ['busy', 'Kitden is busy. Try again when it is done.', {}, [], []],
    ['blocked', 'This name cannot be used.', {}, [], []],
  ];
  for (const [state, words, more, afterUpdate, afterShare] of cases) {
    const said = ['race', 'busy'].includes(state) ? words : `${words} ${NOTHING_DONE}`;
    // What gh said, if it ever came, goes nowhere.
    const answer = (detail) => no(state, detail, { ...more, stderr: 'GH-SAID', message: 'GH-SAID' });
    const it = await shared(['a']);
    await it.add('b');
    const before = [it.saver.saved, it.session.items];
    it.saver.update();
    await it.reply(answer(said));
    assert.deepEqual(it.view(), { message: said, error: true, acts: afterUpdate, help: more.help || null }, `update ${state}`);
    assert.deepEqual([[it.saver.saved, it.session.items], it.saver.pending, it.saver.paused, it.can().update], [before, null, false, true], state);
    if (afterUpdate.includes(OPEN_GITHUB)) assert.equal(it.saver.openLink, address(ID));
    if (!afterShare) continue;
    const first = await started(['a']);
    first.saver.share();
    await first.reply(answer(words));
    assert.deepEqual(first.view(), { message: words, error: true, acts: afterShare, help: more.help || null }, `share ${state}`);
    assert.deepEqual([first.saver.saved, first.copied, first.can().fresh], [null, [], true]);
  }
  // A read that gave no answer can be tried again, and only the read.
  const it = await shared(['a']);
  it.saver.openAgain();
  await it.reply(no('no_answer', 'GitHub did not answer.'));
  assert.deepEqual(it.view().acts, [TRY_AGAIN, OPEN_AGAIN]);
  it.saver.tryAgain();
  assert.deepEqual([urls(it), last(it).body], [['link', 'mine/open', 'mine/open'], { id: ID, account: 1 }]);
  // After a write that gave none, it repeats nothing.
  const wrote = await shared(['a']);
  await wrote.add('b');
  wrote.saver.update();
  await wrote.reply(no('no_answer', `GitHub did not answer. ${NOTHING_DONE}`));
  wrote.saver.tryAgain();
  assert.equal(wrote.asks.length, 2);
});

test('a refusal with no state says its words; no words of its own are made up', async () => {
  const it = await shared(['a']);
  await it.add('b');
  it.saver.update();
  await it.reply({ ok: false, status: 400, data: { detail: 'The request is not valid.' } });
  assert.deepEqual([it.view(), it.saver.pending], [{ message: 'The request is not valid.', error: true, acts: [], help: null }, null]);
});

test('after a share the next press is an update; the create route is not asked again', async () => {
  const it = await shared(['a']);
  await it.add('b');
  it.saver.share();
  assert.deepEqual(urls(it), ['link']);
  it.saver.update();
  assert.deepEqual([urls(it), last(it).body], [['link', 'mine/update'], { account: 1, id: ID, revision: R1, description: 'Kitden Kit: Team', text: it.session.kit, name: 'Team' }]);
  // A second press while it is out sends nothing.
  it.saver.update();
  it.saver.shareAsNew();
  assert.equal(it.asks.length, 2);
  await it.reply(ok(it.kit({ revision: R2 })));
  assert.deepEqual([it.saver.saved.revision, it.foot(), it.can().update, it.view().message, it.copied.length], [R2, 'Updated', false, '', 1]);
  // The word goes with the next change, also when it is taken back.
  await it.add('c');
  assert.equal(it.foot(), '');
  await it.change(() => it.session.remove('s-c'));
  assert.equal(it.foot(), 'No local changes');
});

test('after an update that sorts A before B each item has its new row, and a name edited meanwhile stays', async () => {
  const it = await shared(['b']);
  it.saver.openAgain();
  await it.reply(there(it, it.saver.saved.text));
  assert.deepEqual([it.session.picked, it.names()], [[], ['b']]);
  await it.add('a');
  it.saver.update();
  await it.rename('Later');
  assert.equal(it.asks.at(-1).body.name, 'Team');
  await it.reply(ok(it.kit({ revision: R2 })));
  assert.deepEqual([...it.session.kept.values()].map((row) => [row.name, row.row]), [['b', 2]]);
  assert.deepEqual([it.session.name, it.saver.saved.name, it.can().unsent, it.can().update, it.foot()], ['Later', 'Team', true, true, '']);
  assert.deepEqual([it.exports.at(-1).base, it.exports.at(-1).keep, it.exports.at(-1).items], [it.saver.saved.text, [2], ['s-a']]);
  // A cannot go any more: its own new row is what goes back.
  it.gone.add('a');
  it.session.ask();
  await settle();
  assert.deepEqual([it.exports.at(-1).keep, it.names()], [[1, 2], ['a', 'b']]);
});

test("B taken out, the update's answer lost: nothing can be added until the check, then B is this computer's to add", async () => {
  for (const saved of [true, false]) {
    const it = await shared(['a', 'b']);
    it.saver.openAgain();
    await it.reply(there(it, it.saver.saved.text));
    const b = it.session.items[1];
    const old = it.saver.saved.text;
    await it.change(() => it.session.remove(b));
    it.saver.update();
    const sent = last(it).body.text;
    await it.reply(null);
    assert.deepEqual([it.saver.paused, it.saver.pending.kind, it.names()], [true, 'update', ['a']]);
    assert.equal(it.session.addMany([{ id: b }]), false);
    assert.equal(it.session.addMany([{ id: 's-b', name: 'b' }]), false);
    it.saver.check();
    await it.reply(saved ? there(it, sent, { revision: R2 }) : there(it, old));
    assert.deepEqual([it.saver.paused, it.saver.pending, it.names()], [false, null, ['a']]);
    // Saved: the shared B is gone, and a plus takes this computer's. Not saved: its plus puts it back.
    assert.equal(it.session.addMany([{ id: b }]), !saved);
    if (saved) assert.equal(it.session.addMany([{ id: 's-b', name: 'b' }]), true);
    assert.deepEqual([it.names(), it.session.picked], [['a', 'b'], saved ? ['s-b'] : []]);
  }
});

test('a rescan during an uncertain update turns no pick back until the check', async () => {
  for (const saved of [true, false]) {
    const it = await unsure('a');
    it.gone.add('b');
    it.session.read();
    it.ask();
    await settle();
    assert.deepEqual([it.session.picked, it.exports.length], [['s-b', 's-a'], 3]);
    const { attempt } = it.saver.pending;
    it.saver.check();
    await it.reply(saved ? there(it, attempt.text, { revision: R2 }) : there(it, it.saver.saved.text));
    // The page asked after the pause: B has its shared form, at its row in what is there.
    assert.deepEqual([it.names(), it.session.picked], [['b', 'a'], ['s-a']]);
    assert.deepEqual([...it.session.kept.values()].map((row) => row.row), [saved ? 2 : 1]);
  }
});

test('the session is frozen before the request goes, and let go on every way out', async () => {
  const answers = [null, ok(null), other(2), no('busy', 'Kitden is busy. Try again when it is done.'), 'throws'];
  for (const kind of ['share', 'shareAsNew', 'openAgain', 'update']) {
    for (const answer of answers) {
      const it = kind === 'share' ? await started(['a']) : await shared(['a']);
      if (kind === 'update') await it.add('b');
      it.saver[kind]();
      assert.deepEqual([it.saver.paused, it.session.addMany([{ id: 's-z', name: 'z' }]), it.session.remove('s-a')], [true, false, false], kind);
      if (answer === 'throws') last(it).reject(new Error('gone'));
      else last(it).resolve(answer);
      await settle();
      const open = kind === 'update' && it.saver.pending !== null;
      assert.deepEqual([it.saver.busy, it.saver.paused, it.session.addMany([{ id: 's-z', name: 'z' }])], [null, open, !open], kind);
    }
  }
  // The request itself finds the session frozen.
  const it = await shared(['a']);
  await it.add('b');
  let during = null;
  const saver = W.savedKit({ session: it.session, show() {}, ended() {}, copy: async () => {}, post: () => { during = it.session.addMany([{ id: 's-y', name: 'y' }]); return Promise.resolve(null); } });
  saver.shareAsNew();
  await settle();
  assert.equal(during, false);
});

test('a shared pick is not lost when a rescan comes between the press and the answer', async () => {
  const it = await shared(['a', 'b']);
  await it.add('c');
  it.saver.update();
  it.gone.add('b');
  it.session.read();
  it.ask();
  await settle();
  await it.reply(ok(it.kit({ revision: R2 })));
  assert.deepEqual(it.names(), ['b', 'a', 'c']);
  assert.deepEqual([JSON.parse(it.session.kit).map(([name]) => name), it.foot()], [['a', 'b', 'c'], 'Updated']);
});

test('a file that came while the Kit was paused and lacks a shared pick is asked for again', async () => {
  const it = await shared(['a', 'b']);
  it.gone.add('b');
  it.held = [];
  it.session.ask();
  it.saver.openAgain();
  it.held.shift()();
  await settle();
  // Nothing went back, and the file without B is not offered.
  assert.deepEqual([it.session.picked, it.session.kit], [['s-a', 's-b'], null]);
  it.held = null;
  const before = it.exports.length;
  await it.reply(no('no_answer', 'GitHub did not answer.'));
  assert.deepEqual([it.exports.length, it.names()], [before + 2, ['b', 'a']]);
  assert.deepEqual([JSON.parse(it.session.kit).map(([name]) => name), it.can().unsent], [['a', 'b'], false]);
});

test('Check after an update: saved, not saved, changed by someone else, the same text at another revision', async () => {
  // Saved.
  let it = await unsure('a');
  const sent = it.saver.pending.attempt;
  assert.deepEqual([sent.text, sent.name, sent.description, sent.account, sent.gist, sent.revision, [...sent.at.keys()]], [last(it).body.text, 'Team', 'Kitden Kit: Team', 1, ID, R1, ['s-a', 's-b']]);
  const unknown = { message: W.UPDATE_UNSURE, error: true, acts: [CHECK], help: null };
  assert.deepEqual([it.view(), it.saver.saved.revision, it.foot()], [unknown, R1, '']);
  assert.deepEqual(it.can(), { unsent: true, update: false, fresh: false, check: true, open: true });
  it.saver.update();
  assert.deepEqual([last(it).url, last(it).body, it.saver.busy], ['mine/open', { id: ID, account: 1 }, 'check']);
  await it.reply(there(it, sent.text, { revision: R2 }));
  assert.deepEqual([it.foot(), it.saver.saved.revision, it.saver.saved.text, it.saver.pending, it.view().message, it.can().unsent], ['Updated', R2, sent.text, null, '', false]);
  // Not saved: all is as it was, and Update is there again.
  it = await unsure('a');
  const { saved } = it.saver;
  it.saver.check();
  await it.reply(there(it, saved.text));
  assert.deepEqual([it.view(), it.saver.saved, it.saver.pending, it.can().update, it.names()], [{ message: NOTHING_DONE, error: false, acts: [], help: null }, saved, null, true, ['b', 'a']]);
  // Another text, another description, or the same text at another revision.
  for (const found of [{ text: 'X' }, { name: 'Else' }, { revision: R3 }]) {
    it = await unsure('a');
    it.texts.set('X', []);
    it.saver.check();
    await it.reply(there(it, found.text || it.saver.saved.text, { name: 'Team', ...found }));
    assert.deepEqual([it.view(), it.saver.pending, it.saver.adrift, it.saver.paused], [{ message: W.KIT_CHANGED_THERE, error: true, acts: [OPEN_AGAIN, SHARE_NEW], help: null }, null, true, false]);
    assert.deepEqual([it.saver.saved.revision, it.can(), it.names()], [R1, { unsent: true, update: false, fresh: true, check: false, open: true }, ['b', 'a']]);
  }
  // A rename while it is not certain does not change what is compared.
  it = await unsure('a');
  const { attempt } = it.saver.pending;
  await it.rename('Later');
  it.saver.check();
  await it.reply(there(it, attempt.text, { revision: R2, name: 'Team' }));
  assert.deepEqual([it.saver.adrift, it.saver.saved.name, it.session.name, it.can().update], [false, 'Team', 'Later', true]);
});

test('a failed check keeps the attempt and offers Keep editing, also after a 404 or another account, and offers no write', async () => {
  const failures = [
    [null, 'GitHub did not answer.', []],
    [no('no_answer', 'GitHub did not answer.'), 'GitHub did not answer.', []],
    [no('unavailable', 'Kit unavailable. Check your GitHub account.'), 'Kit unavailable. Check your GitHub account.', []],
    [other(2), 'The GitHub account changed.', []],
    [no('sign_in', 'The GitHub CLI is not signed in.', { help: 'gh auth login' }), 'The GitHub CLI is not signed in.', [COPY_COMMAND]],
    [no('missing', 'This needs the GitHub CLI (gh).', { help: 'https://cli.github.com' }), 'This needs the GitHub CLI (gh).', []],
  ];
  for (const [answer, words, more] of failures) {
    const it = await unsure('a');
    const { pending } = it.saver;
    it.saver.check();
    await it.reply(answer);
    assert.deepEqual([it.view().message, it.view().acts], [`${W.UPDATE_UNSURE} ${words}`, [CHECK, KEEP_EDITING, ...more]]);
    assert.deepEqual([it.saver.pending, it.saver.checkFailed, it.saver.paused], [pending, true, true]);
    assert.deepEqual([it.can().update, it.can().fresh, it.can().check], [false, false, true]);
    const asked = it.asks.length;
    it.saver.shareAsNew();
    assert.equal(it.asks.length, asked);
    // The next check may still find it.
    it.saver.check();
    await it.reply(there(it, pending.attempt.text, { revision: R2 }));
    assert.deepEqual([it.foot(), it.saver.checkFailed, it.saver.now], ['Updated', false, null]);
  }
});

// An update that is not certain, whose check failed too, given up.
async function given(answer = null) {
  const it = await unsure('a');
  it.saver.check();
  await it.reply(answer);
  await it.rename('Later');
  return it;
}

test('Keep editing drops the attempt, keeps the draft with a later rename, reads nothing, and asks for the file once', async () => {
  // Not before a check has failed.
  const early = await unsure('a');
  early.saver.keepEditing();
  assert.equal(early.saver.pending.kind, 'update');
  const it = await given();
  // A read of the setup came meanwhile, so the file must be made again.
  it.session.read();
  const [asked, exported, ended] = [it.asks.length, it.exports.length, it.ended];
  it.saver.keepEditing();
  await settle();
  assert.deepEqual([it.saver.pending, it.saver.checkFailed, it.saver.adrift, it.saver.paused], [null, false, true, false]);
  assert.deepEqual([it.names(), it.session.name, it.saver.saved.revision], [['b', 'a'], 'Later', R1]);
  assert.deepEqual([it.asks.length, it.exports.length, it.ended], [asked, exported + 1, ended + 1]);
  assert.deepEqual(it.view(), { message: W.UPDATE_UNSURE, error: true, acts: [OPEN_AGAIN, SHARE_NEW], help: null });
  assert.equal(it.session.addMany([{ id: 's-c', name: 'c' }]), true);
});

test('a late answer to the dropped attempt changes nothing', async () => {
  const it = await given();
  const { attempt } = it.saver.pending;
  it.saver.check();
  it.saver.keepEditing();
  await settle();
  // The run is still out: no other may start.
  assert.deepEqual([it.saver.paused, it.can().fresh, it.can().open], [false, false, false]);
  const before = [it.saver.saved, it.names(), it.view(), it.ended];
  await it.reply(there(it, attempt.text, { revision: R2, name: 'Team' }));
  assert.deepEqual([it.saver.saved, it.names(), it.view(), it.ended], before);
  assert.deepEqual([it.saver.adrift, it.saver.pending, it.can().fresh, it.can().open], [true, null, true, true]);
});

test('adrift there is unsent work also with the saved bytes, and no Check, Update or No local changes', async () => {
  const it = await given();
  it.saver.keepEditing();
  await it.rename('Team');
  await it.change(() => it.session.remove('s-a'));
  assert.equal(it.session.kit, it.saver.saved.text);
  assert.deepEqual([it.can(), it.foot(), W.footWords(it, 'Updated')], [{ unsent: true, update: false, fresh: true, check: false, open: true }, '', '']);
  const asked = it.asks.length;
  await it.add('c');
  it.saver.update();
  it.saver.check();
  assert.equal(it.asks.length, asked);
  // Also when the revision was never known.
  const found = await started(['a']);
  await found.share({ revision: null });
  found.saver.check();
  found.texts.set('X', []);
  await found.reply(there(found, 'X', { name: 'Team' }));
  assert.deepEqual([found.saver.adrift, found.can().check, found.can().unsent, found.view().message], [true, false, true, W.KIT_CHANGED_THERE]);
});

test('while an update is not certain the foot never says No local changes', async () => {
  const it = await shared(['a']);
  await it.rename('Other');
  it.saver.update();
  await it.reply(null);
  // GitHub may have the other name.
  await it.rename('Team');
  assert.deepEqual([it.view().message, it.foot(), it.can().unsent], [W.UPDATE_UNSURE, '', true]);
});

test('while an update is out the foot never says No local changes', async () => {
  const it = await shared(['a']);
  await it.rename('Other');
  it.saver.update();
  // The name that GitHub had when the press began.
  await it.rename('Team');
  assert.deepEqual([it.saver.busy, it.foot(), it.can().unsent], ['update', '', true]);
  await it.reply(null);
});

test('a failed Open again and a failed Share as new Kit leave both', async () => {
  const it = await given();
  it.saver.keepEditing();
  await settle();
  const draft = [it.names(), it.session.name];
  for (const [press, answer, words] of [
    ['openAgain', no('no_answer', 'GitHub did not answer.'), 'GitHub did not answer.'],
    ['openAgain', null, 'GitHub did not answer.'],
    ['shareAsNew', no('limit', 'GitHub refused this. Try again later.'), 'GitHub refused this. Try again later.'],
  ]) {
    it.saver[press]();
    await it.reply(answer);
    assert.deepEqual(it.view(), { message: `${W.UPDATE_UNSURE} ${words}`, error: true, acts: [OPEN_AGAIN, SHARE_NEW], help: null });
    assert.deepEqual([[it.names(), it.session.name], it.saver.adrift, it.can().fresh, it.can().open], [draft, true, true, true]);
  }
  // One that may have been made says so too.
  it.saver.shareAsNew();
  await it.reply(null);
  assert.deepEqual([it.view().message, it.view().acts, it.saver.adrift], [`${W.GH_UNSURE} ${W.UPDATE_UNSURE}`, [OPEN_AGAIN, SHARE_NEW], true]);
});

test('a good Share as new Kit starts a clean base', async () => {
  const it = await given(other(2));
  it.saver.keepEditing();
  await settle();
  it.saver.shareAsNew();
  assert.deepEqual([last(it).url, last(it).body], ['link', { text: it.session.kit, name: 'Later', account: 2 }]);
  await it.reply(ok(it.kit({ id: ID2, account: 2, revision: R3 })));
  assert.deepEqual([it.saver.saved.id, it.saver.saved.account, it.saver.adrift, it.saver.now, it.saver.pending], [ID2, 2, false, null, null]);
  assert.deepEqual([it.copied.at(-1), it.view(), it.foot(), it.can().unsent], [address(ID2), { message: 'Link copied', error: false, acts: [], help: null }, 'Shared', false]);
  await it.add('c');
  it.saver.update();
  assert.deepEqual([last(it).url, last(it).body.id, last(it).body.account, last(it).body.revision], ['mine/update', ID2, 2, R3]);
});

test('a good Open again ends adrift too', async () => {
  const it = await given();
  it.saver.keepEditing();
  await settle();
  it.saver.openAgain();
  it.texts.set('THERE', [{ row: 1, kind: 'skill', name: 'z', fields: { path: 'v1' } }]);
  await it.reply(there(it, 'THERE', { revision: R3, name: 'Theirs' }));
  assert.deepEqual([it.saver.adrift, it.saver.saved.revision, it.saver.saved.text, it.names(), it.session.name, it.session.picked], [false, R3, 'THERE', ['z'], 'Theirs', []]);
  assert.equal(it.view().message, '');
});

test('Share as new Kit is off with no file, no item, a blocked item, a refused name, a run out or a pending Update, and on adrift', async () => {
  const off = {
    'no file': (it) => it.session.read(),
    'no item': (it) => it.change(() => it.session.clear()),
    'a blocked item': (it) => it.session.block('s-a', 'May hold a secret'),
    'a refused name': (it) => it.rename('A\u0007'),
    'a run out': (it) => { it.saver.openAgain(); },
    'a pending Update': async (it) => {
      await it.add('b');
      it.saver.update();
      await it.reply(null);
    },
  };
  for (const [name, act] of Object.entries(off)) {
    const it = await shared(['a']);
    assert.equal(it.can().fresh, true, name);
    await act(it);
    assert.equal(it.can().fresh, false, name);
    const asked = it.asks.length;
    it.saver.shareAsNew();
    assert.equal(it.asks.length, asked, name);
  }
  const it = await given();
  it.saver.keepEditing();
  await settle();
  assert.equal(it.can().fresh, true);
});

test('a blocked item with a name like a secret is said by its number, and the name is in no sentence', async () => {
  const secret = `sk-${'a1'.repeat(12)}`;
  const it = await shared(['a']);
  await it.add(secret);
  it.saver.update();
  await it.reply(no('blocked', `Item 2 cannot be sent. Take it out. ${NOTHING_DONE}`, { row: 2, reason: 'May hold a secret' }));
  assert.deepEqual([[...it.session.blocked], it.foot(), it.can().update], [[[`s-${secret}`, 'May hold a secret']], 'Item 2 cannot be sent. Take it out.', false]);
  assert.equal(JSON.stringify([it.view(), it.foot()]).includes(secret), false);
  // With no file its number is not known.
  it.session.read();
  assert.equal(it.foot(), '');
  // A longer one too, up to what a skill's name may have: its length does not hide what it is.
  for (const long of [`github_pat_${'a1'.repeat(30)}`, `sk-${'a1'.repeat(48)}x`, `token: ${'a1'.repeat(40)}`]) {
    const one = await shared(['a']);
    await one.add(long);
    one.session.block(`s-${long}`, 'May hold a secret');
    assert.equal(one.foot(), 'Item 2 cannot be sent. Take it out.', String(long.length));
  }
  // An ordinary name is said, also a long one, and the sentence goes with the item.
  const wide = await shared(['a']);
  await wide.add('w'.repeat(80));
  wide.session.block(`s-${'w'.repeat(80)}`, 'x');
  assert.equal(wide.foot(), `${'w'.repeat(80)} cannot be sent. Take it out.`);
  const plain = await shared(['a']);
  await plain.add('review');
  plain.saver.update();
  await plain.reply(no('blocked', `review cannot be sent. Take it out. ${NOTHING_DONE}`, { row: 2, reason: 'May hold a secret' }));
  assert.deepEqual([plain.foot(), plain.view().error], ['review cannot be sent. Take it out.', true]);
  await plain.change(() => plain.session.remove('s-review'));
  assert.deepEqual([plain.foot(), plain.view().message], ['No local changes', '']);
  await plain.change(() => plain.session.clear());
  assert.equal(plain.foot(), 'A Kit needs one item.');
});

test('a share with no revision is settled once: an edit made after it stays when the first update reads; that press writes nothing', async () => {
  const it = await started(['b']);
  await it.share({ revision: null });
  assert.deepEqual([it.saver.pending.kind, it.saver.paused, it.view().message, it.foot(), it.copied], ['create', false, 'Link copied', 'Shared', [address(ID)]]);
  await it.add('a');
  const items = it.session.items;
  assert.equal(it.can().update, true);
  it.saver.update();
  assert.deepEqual([last(it).url, it.saver.busy], ['mine/open', 'check']);
  await it.reply(there(it, it.saver.saved.text));
  assert.deepEqual([it.saver.pending, it.saver.saved.revision, it.saver.saved.updated, it.session.items], [null, R1, '2026-12-25T10:00:00Z', items]);
  assert.deepEqual([urls(it), it.can().update], [['link', 'mine/open'], true]);
  it.saver.update();
  assert.deepEqual([last(it).url, last(it).body.revision], ['mine/update', R1]);
  // A shared item taken out since stays out.
  const less = await shared(['a', 'b']);
  less.saver.openAgain();
  await less.reply(there(less, less.saver.saved.text));
  less.saver.shareAsNew();
  await less.reply(ok(less.kit({ id: ID2, revision: null })));
  await less.change(() => less.session.remove(less.session.items[1]));
  less.saver.update();
  await less.reply(there(less, less.saver.saved.text, { id: ID2 }));
  assert.deepEqual([less.names(), less.saver.pending, less.can().update], [['a'], null, true]);
  // A check of it that fails keeps it pending, and there is nothing to give up.
  const failed = await started(['a']);
  await failed.share({ revision: null });
  failed.saver.check();
  await failed.reply(null);
  assert.deepEqual([failed.saver.pending.kind, failed.saver.checkFailed, failed.view().acts], ['create', true, [TRY_AGAIN, OPEN_AGAIN]]);
  failed.saver.keepEditing();
  assert.deepEqual([failed.saver.pending.kind, failed.saver.adrift], ['create', false]);
  failed.saver.tryAgain();
  assert.equal(last(failed).url, 'mine/open');
});

test('a lost answer, a page of HTML and a 200 with a field missing are not certain', async () => {
  const fields = ['id', 'link', 'account', 'name', 'description', 'updated', 'revision', 'rows'];
  const without = (kit, field) => Object.fromEntries(Object.entries(kit).filter(([key]) => key !== field));
  const bad = (it) => [null, ok(null), { ok: false, status: 502, data: null }, { ok: false, status: 500, data: { detail: 'x' } }, no('strange', 'x'), ok({ ...it.kit({ revision: R2 }), rows: [] }), ok({ ...it.kit(), revision: 'x' }), ok({ ...it.kit(), account: '1' })];
  const count = 8 + fields.length;
  for (let n = 0; n < count; n++) {
    const answer = (it) => (n < 8 ? bad(it)[n] : ok(without(it.kit({ revision: R2 }), fields[n - 8])));
    const up = await shared(['a']);
    await up.add('b');
    const { saved } = up.saver;
    up.saver.update();
    await up.reply(answer(up));
    assert.deepEqual([up.saver.pending?.kind, up.saver.saved, up.view().message, up.saver.paused], ['update', saved, W.UPDATE_UNSURE, true], `update ${n}`);
    const first = await started(['a']);
    first.saver.share();
    await first.reply(answer(first));
    assert.deepEqual([first.saver.saved, first.saver.pending, first.view().message, first.copied, first.can().unsent, first.can().check], [null, null, W.GH_UNSURE, [], true, false], `share ${n}`);
    const read = await shared(['a']);
    read.saver.openAgain();
    // The rows of a text that is opened may be any: none is no lost answer there.
    if (n !== 5) {
      const said = answer(read);
      await read.reply(said && said.ok && said.data ? ok({ ...said.data, text: 'T' }) : said);
      assert.deepEqual([read.view().message, read.names()], ['GitHub did not answer.', ['a']], `open ${n}`);
    }
  }
  // The text is a field of an open answer; another gist, or an update with no revision, is no answer.
  const it = await shared(['a']);
  for (const answer of [ok(it.kit()), there(it, it.saver.saved.text, { id: ID2 }), there(it, it.saver.saved.text, { account: 2 }), there(it, it.saver.saved.text, { revision: null })]) {
    it.saver.openAgain();
    await it.reply(answer);
    assert.equal(it.view().message, 'GitHub did not answer.');
  }
  for (const more of [{ id: ID2 }, { account: 2 }, { revision: null }]) {
    const up = await shared(['a']);
    await up.add('b');
    up.saver.update();
    await up.reply(ok(up.kit(more)));
    assert.equal(up.saver.pending.kind, 'update');
  }
  // The server's own word for it.
  const said = await shared(['a']);
  await said.add('b');
  said.saver.update();
  await said.reply(no('unsure', W.UPDATE_UNSURE));
  assert.deepEqual([said.saver.pending.kind, said.view().acts], ['update', [CHECK]]);
  const first = await started(['a']);
  first.saver.share();
  await first.reply(no('unsure', W.GH_UNSURE));
  assert.deepEqual([first.saver.saved, first.view()], [null, { message: W.GH_UNSURE, error: true, acts: [], help: null }]);
  // A check that finds the attempt, but not all of its rows, has found nothing out.
  const half = await unsure('a');
  const { pending } = half.saver;
  half.saver.check();
  await half.reply(there(half, pending.attempt.text, { revision: R2, rows: [] }));
  assert.deepEqual([half.saver.pending, half.saver.checkFailed, half.saver.adrift, half.view().message], [pending, true, false, `${W.UPDATE_UNSURE} GitHub did not answer.`]);
  // Rows that are no rows.
  it.saver.openAgain();
  await it.reply(there(it, it.saver.saved.text, { rows: [null] }));
  assert.deepEqual([it.view().message, it.names()], ['GitHub did not answer.', ['a']]);
  // An uncertain share whose address came all the same can be opened.
  const known = await started(['a']);
  known.saver.share();
  await known.reply(ok({ link: address(ID2) }));
  assert.deepEqual([known.saver.saved, known.view().acts, known.saver.openLink, known.copied], [null, [OPEN_GITHUB], address(ID2), []]);
});

test('the account changed from A to B: Share link and Update still name A; Share as new Kit names B; when C is signed in by then it is refused before the create and the next press names C', async () => {
  const page = await load();
  const one = await shared(['a'], {}, page);
  await one.add('b');
  one.saver.update();
  await one.reply(other(2));
  assert.deepEqual([one.saver.now, one.view().acts], [2, [ACCOUNT_NOW, SHARE_NEW]]);
  one.saver.update();
  assert.equal(last(one).body.account, 1);
  await one.reply(other(2));
  // A second Kit, never shared.
  const two = await started(['a'], {}, page);
  two.saver.share();
  assert.equal(last(two).body.account, 1);
  await two.reply(other(2));
  assert.deepEqual([two.saver.now, two.view().acts], [2, [ACCOUNT_NOW, SHARE_NEW]]);
  // The account line stays when the Kit changes.
  await two.add('b');
  assert.deepEqual(two.view().acts, [ACCOUNT_NOW, SHARE_NEW]);
  two.saver.share();
  assert.equal(last(two).body.account, 1);
  await two.reply(other(2));
  // When C is signed in by then it is refused before the create, and the next press names C.
  two.saver.shareAsNew();
  assert.equal(last(two).body.account, 2);
  await two.reply(other(3));
  assert.deepEqual([two.saver.now, two.saver.saved, page.knownAccount()], [3, null, 1]);
  two.saver.shareAsNew();
  assert.equal(last(two).body.account, 3);
  await two.reply(ok(two.kit({ id: ID2, account: 3 })));
  assert.deepEqual([two.saver.now, page.knownAccount(), two.saver.saved.account], [null, 3, 3]);
  // The first Kit stays with its own.
  one.saver.openAgain();
  assert.equal(last(one).body.account, 1);
});

test('a second, never shared Kit after A was known and B signed in: Share as new Kit names B', async () => {
  const page = await load();
  await shared(['a'], {}, page);
  const it = await started(['a'], {}, page);
  it.saver.share();
  await it.reply(other(2));
  it.saver.shareAsNew();
  assert.deepEqual([last(it).url, last(it).body.account], ['link', 2]);
  await it.reply(ok(it.kit({ id: ID2, account: 2 })));
  assert.deepEqual([it.saver.saved.account, it.foot()], [2, 'Shared']);
});

test('the account line stays after Keep editing', async () => {
  const it = await given(other(2));
  it.saver.keepEditing();
  await settle();
  assert.deepEqual([it.saver.now, it.view().acts], [2, [OPEN_AGAIN, ACCOUNT_NOW, SHARE_NEW]]);
});

test('an open answer after the Kit went changes nothing', async () => {
  const page = await load();
  const it = await shared(['a'], {}, page);
  it.saver.openAgain();
  const answer = there(it, it.saver.saved.text, { name: 'Theirs' });
  it.saver.drop();
  it.session.drop();
  const [views, ended] = [it.views.length, it.ended];
  await it.reply(answer);
  assert.deepEqual([it.saver.saved, it.session.items, it.session.name, it.views.length, it.ended, page.running()], [null, [], 'Team', views, ended, null]);
});

test('while Open again reads, the name and the items stay as they are', async () => {
  const it = await shared(['a']);
  await it.add('b');
  const before = [it.session.name, it.session.items, it.session.files];
  it.saver.openAgain();
  assert.deepEqual([it.saver.busy, it.saver.paused], ['open', true]);
  it.session.setName('Typed');
  it.session.addMany([{ id: 's-c', name: 'c' }]);
  it.session.remove('s-a');
  it.session.setFiles(true);
  assert.deepEqual([it.session.name, it.session.items, it.session.files], before);
  await it.reply(null);
  assert.deepEqual([[it.session.name, it.session.items, it.session.files], it.saver.paused], [before, false]);
  it.session.setName('Typed');
  assert.equal(it.session.name, 'Typed');
});

test('a share after another Kit was started changes only its own Kit and copies nothing', async () => {
  const page = await load();
  const one = await started(['a'], {}, page);
  one.saver.share();
  const answer = ok(one.kit());
  one.saver.drop();
  one.session.drop();
  const two = await started(['b'], {}, page);
  const before = [two.names(), two.view(), two.saver.saved];
  await one.reply(answer);
  assert.deepEqual([two.names(), two.view(), two.saver.saved], before);
  assert.deepEqual([one.copied, two.copied, one.saver.saved], [[], [], null]);
});

test('a share that ends after the page was left copies nothing and is kept', async () => {
  const it = await started(['a']);
  it.saver.share();
  it.saver.leave();
  const views = it.views.length;
  await it.reply(ok(it.kit()));
  assert.deepEqual([it.saver.saved.id, it.copied, it.views.length, it.saver.busy, it.ended, it.view().message, it.can().unsent], [ID, [], views, null, 1, '', false]);
  // The next press copies as always.
  await it.saver.copyLink();
  assert.deepEqual([it.copied, it.view().message], [[address(ID)], 'Link copied']);
});

test('one run at a time across Kits', async () => {
  const page = await load();
  const one = await started(['a'], {}, page);
  const two = await started(['b'], {}, page);
  assert.equal(page.running(), null);
  one.saver.share();
  const out = page.running();
  assert.ok(out instanceof Promise);
  assert.equal(two.can().fresh, false);
  two.saver.share();
  two.saver.shareAsNew();
  assert.equal(two.asks.length, 0);
  // Whoever waits for the run finds it over.
  let after;
  out.then(() => { after = page.running(); });
  await one.reply(ok(one.kit()));
  assert.equal(after, null);
  two.saver.share();
  assert.equal(two.asks.length, 1);
});

test('a refused clipboard says Could not copy, with Copy again, which only copies', async () => {
  const it = await started(['a']);
  it.clipboard = () => Promise.reject(new Error('no'));
  await it.share();
  const view = { message: 'Could not copy', error: false, acts: [COPY_AGAIN], help: null };
  assert.deepEqual([it.view(), it.saver.saved.id, it.foot()], [view, ID, 'Shared']);
  assert.equal(await it.saver.copyLink(), false);
  assert.deepEqual(it.view(), view);
  it.clipboard = null;
  assert.equal(await it.saver.copyLink(), true);
  assert.deepEqual([it.view().message, it.view().acts, it.asks.length, it.copied.length], ['Link copied', [], 1, 3]);
  // With work that is not sent it is the shared version's link.
  await it.add('b');
  await it.saver.copyLink();
  assert.deepEqual([it.view().message, it.copied.at(-1)], ['Link to shared version copied', address(ID)]);
});

test('a clipboard that throws at once says Could not copy', async () => {
  const it = await started(['a']);
  it.clipboard = () => { throw new TypeError('no clipboard'); };
  await it.share();
  assert.deepEqual([it.view().message, it.view().acts, it.saver.saved.id], ['Could not copy', [COPY_AGAIN], ID]);
  assert.equal(await it.saver.copyLink(), false);
});

test("a refusal whose link is not a gist's address offers no Open on GitHub", async () => {
  for (const link of ['https://gist.example.com/someone/0123456789abcdef0123', 'javascript:alert(1)', 7]) {
    const it = await started(['a']);
    it.saver.share();
    await it.reply(no('race', 'Another change was detected. Review on GitHub.', { link }));
    assert.deepEqual([it.view().message, it.view().acts, it.saver.openLink], ['Another change was detected. Review on GitHub.', [], null]);
  }
});

test('a "busy" or "limit" sentence goes at the next change', async () => {
  for (const state of ['busy', 'limit']) {
    const it = await shared(['a']);
    await it.add('b');
    it.saver.update();
    await it.reply(no(state, 'Not now.'));
    assert.equal(it.view().message, 'Not now.');
    await it.rename('Other');
    assert.deepEqual(it.view(), { message: '', error: false, acts: [], help: null }, state);
  }
});

test('a copied sign-in command says what to do; a refused one opens Details', async () => {
  const it = await shared(['a']);
  await it.add('b');
  it.saver.update();
  const said = `The GitHub CLI is not signed in. ${NOTHING_DONE}`;
  await it.reply(no('sign_in', said, { help: 'gh auth login' }));
  assert.equal(await it.saver.copyCommand(), true);
  assert.deepEqual([it.copied.at(-1), it.view()], ['gh auth login', { message: `${said} ${W.RUN_THIS}`, error: true, acts: [COPY_COMMAND], help: 'gh auth login' }]);
  it.clipboard = () => Promise.reject(new Error('no'));
  // False: the page opens Details, which hold the command.
  assert.equal(await it.saver.copyCommand(), false);
  assert.deepEqual(it.view(), { message: `${said} Could not copy`, error: true, acts: [COPY_COMMAND], help: 'gh auth login' });
  // No write starts by itself.
  assert.deepEqual(urls(it), ['link', 'mine/update']);
});

// A gist that was made is never forgotten without the person seeing it.
const RACE = 'Another change was detected. Review on GitHub.';
const raced = (id = ID2) => no('race', RACE, { link: address(id) });

test('a gist that came out public is only to be opened: not copied, not taken as the Kit', async () => {
  const it = await started(['a']);
  it.saver.share();
  await it.reply(raced());
  assert.deepEqual([it.view(), it.saver.openLink], [{ message: RACE, error: true, acts: [OPEN_GITHUB], help: null }, address(ID2)]);
  assert.deepEqual([it.saver.saved, it.copied, it.saver.pending, it.can().unsent], [null, [], null, true]);
  // From a shared Kit: it stays the one it was.
  const had = await shared(['a']);
  had.saver.shareAsNew();
  await had.reply(raced());
  assert.deepEqual([had.saver.saved.id, had.view().acts, had.saver.openLink, had.copied], [ID, [OPEN_GITHUB, OPEN_AGAIN], address(ID2), [address(ID)]]);
});

test('its line stays through changes, a failure and an uncertain share, until a share that worked', async () => {
  const it = await started(['a']);
  it.saver.share();
  await it.reply(raced());
  await it.add('b');
  await it.rename('Other');
  assert.deepEqual([it.view().message, it.saver.openLink], [RACE, address(ID2)]);
  it.saver.share();
  await it.reply(no('busy', 'Kitden is busy. Try again when it is done.'));
  assert.deepEqual([it.view().message, it.view().acts], [`${RACE} Kitden is busy. Try again when it is done.`, [OPEN_GITHUB]]);
  // One that may have been made does not take its place.
  it.saver.share();
  await it.reply(null);
  assert.deepEqual([it.view().message, it.saver.openLink], [`${RACE} ${W.GH_UNSURE}`, address(ID2)]);
  it.saver.share();
  await it.rename('Later');
  await it.reply(ok(it.kit()));
  // It was on screen before this press.
  assert.deepEqual([it.saver.saved.id, it.view(), it.saver.openLink], [ID, { message: 'Link to shared version copied', error: false, acts: [], help: null }, address(ID)]);
});

test('its line goes after any run that worked, and not after one that failed', async () => {
  const runs = {
    update: async (it) => { await it.add('b'); it.saver.update(); return ok(it.kit({ revision: R2 })); },
    open: (it) => { it.saver.openAgain(); return there(it, it.saver.saved.text); },
    check: (it) => { it.saver.check(); return there(it, it.saver.saved.text); },
  };
  for (const [name, run] of Object.entries(runs)) {
    const it = await started(['a']);
    await it.share({ revision: name === 'check' ? null : R1 });
    it.saver.shareAsNew();
    await it.reply(raced());
    const line = [RACE, address(ID2)];
    assert.deepEqual([it.view().message, it.saver.openLink], line, name);
    it.saver.openAgain();
    await it.reply(null);
    assert.deepEqual([it.view().message, it.saver.openLink], [`${RACE} GitHub did not answer.`, line[1]], name);
    await it.reply(await run(it));
    assert.deepEqual([it.view(), it.saver.openLink], [{ message: '', error: false, acts: [], help: null }, address(ID)], name);
  }
});

test('a lost share, then a good one: only Link copied', async () => {
  const it = await started(['a']);
  it.saver.share();
  await it.reply(null);
  assert.equal(it.view().message, W.GH_UNSURE);
  await it.share();
  assert.deepEqual(it.view(), { message: 'Link copied', error: false, acts: [], help: null });
  // An update proves nothing about it: only a share that worked ends it.
  it.saver.shareAsNew();
  await it.reply(null);
  await it.add('b');
  it.saver.update();
  await it.reply(ok(it.kit({ revision: R2 })));
  assert.equal(it.view().message, W.GH_UNSURE);
  it.saver.shareAsNew();
  await it.reply(ok(it.kit({ id: ID2 })));
  assert.equal(it.view().message, 'Link copied');
});

test("a refusal about the Kit's own gist opens that one, also beside the line of an odd gist", async () => {
  for (const [state, words] of [['not_ours', 'Kitden cannot change this gist any more.'], ['race', RACE]]) {
    const it = await shared(['a']);
    it.saver.shareAsNew();
    await it.reply(raced());
    await it.add('b');
    it.saver.update();
    await it.reply(no(state, words));
    assert.equal(it.view().acts[0], OPEN_GITHUB);
    assert.equal(it.saver.openLink, address(ID), state);
    // The next press takes the refusal away: the line has its own address again.
    it.saver.openAgain();
    await it.reply(null);
    assert.equal(it.saver.openLink, address(ID2), state);
  }
  // Adrift, a refusal has no button of its own: this one is the line's.
  const it = await given();
  it.saver.keepEditing();
  await settle();
  it.saver.shareAsNew();
  await it.reply(raced());
  it.saver.openAgain();
  await it.reply(no('not_ours', 'Kitden cannot change this gist any more.'));
  assert.deepEqual([it.view().acts.includes(OPEN_GITHUB), it.saver.openLink], [true, address(ID2)]);
});

test('two gists that came out public: the button goes to the newest, the first was on screen before', async () => {
  const it = await started(['a']);
  it.saver.share();
  await it.reply(raced(ID));
  assert.deepEqual([it.views.at(-1), it.saver.openLink], [{ message: RACE, error: true, acts: [OPEN_GITHUB], help: null }, address(ID)]);
  it.saver.share();
  await it.reply(raced(ID2));
  assert.deepEqual([it.view(), it.saver.openLink], [{ message: RACE, error: true, acts: [OPEN_GITHUB], help: null }, address(ID2)]);
});

test('its line is there after a visit to another page, also when the answer came during it', async () => {
  const it = await started(['a']);
  it.saver.share();
  await it.reply(raced());
  it.saver.leave();
  assert.deepEqual([it.view().message, it.saver.openLink], [RACE, address(ID2)]);
  for (const [answer, words] of [[raced(), RACE], [null, W.GH_UNSURE]]) {
    const away = await started(['a']);
    away.saver.share();
    away.saver.leave();
    const views = away.views.length;
    await away.reply(answer);
    assert.deepEqual([away.views.length, away.view().message, away.view().error], [views, words, true]);
  }
});

test('a change between the answer and the end of the copy: the copy is said all the same', async () => {
  for (const works of [true, false]) {
    const it = await started(['a']);
    let end;
    it.clipboard = () => new Promise((resolve, reject) => { end = works ? resolve : () => reject(new Error('no')); });
    await it.share();
    assert.equal(it.view().message, '');
    await it.add('b');
    end();
    await settle();
    assert.deepEqual([it.view().message, it.saver.saved.id], [works ? 'Link to shared version copied' : 'Could not copy', ID]);
  }
  // Not after the page was left.
  const it = await started(['a']);
  let end;
  it.clipboard = () => new Promise((resolve) => { end = resolve; });
  await it.share();
  it.saver.leave();
  end();
  await settle();
  assert.deepEqual([it.view().message, it.saver.saved.id], ['', ID]);
});

test('a page that throws as the items move does not lose what was made', async () => {
  const page = await load();
  let broken = false;
  const session = shareSession({ show() {}, rows: () => { if (broken) throw new Error('drawn wrong'); }, post: async () => ok({ kit: 'T', excluded: [], packed: [], package: false, kept: [], shared: [{ item: 's-a', label: null, at: 1 }] }) });
  session.hold({ project: 'p1', client: 'codex' });
  session.addMany([{ id: 's-a', kind: 'skill', name: 'a' }]);
  const rows = [{ row: 1, kind: 'skill', name: 'a', fields: {} }];
  let answer;
  let ended = 0;
  const saver = page.savedKit({ session, show() {}, ended() { ended += 1; }, copy: async () => {}, post: async () => answer });
  const gist = (revision, more = {}) => ok({ id: ID, link: address(ID), account: 1, name: '', description: 'Kitden Kit', updated: '2026-12-25T10:00:00Z', revision, rows, ...more });
  const whole = (revision) => assert.deepEqual([saver.saved.revision, saver.busy, saver.paused, saver.pending, page.running(), page.hasUnsent({ session, saver })], [revision, null, false, null, null, false]);
  await session.ask();
  broken = true;
  answer = gist(R1);
  await assert.rejects(saver.share(), /drawn wrong/);
  await session.ask();
  whole(R1);
  assert.deepEqual([saver.saved.id, saver.saved.text, page.knownAccount(), ended], [ID, 'T', 1, 1]);
  // The same for an update, its check and Open again.
  session.setName('New');
  answer = gist(R2, { name: 'New', description: 'Kitden Kit: New' });
  await assert.rejects(saver.update(), /drawn wrong/);
  await session.ask();
  whole(R2);
  session.setName('Newer');
  answer = null;
  await saver.update();
  assert.equal(saver.pending.kind, 'update');
  answer = gist(R3, { name: 'Newer', description: 'Kitden Kit: Newer', text: 'T' });
  await assert.rejects(saver.check(), /drawn wrong/);
  await session.ask();
  whole(R3);
  answer = gist(R1, { name: 'Theirs', description: 'Kitden Kit: Theirs', text: 'THERE' });
  await assert.rejects(saver.openAgain(), /drawn wrong/);
  assert.deepEqual([saver.saved.revision, saver.saved.text, session.name, saver.paused, ended], [R1, 'THERE', 'Theirs', false, 5]);
});

test('an answer that is lost leaves the account of the last refusal', async () => {
  const it = await shared(['a']);
  await it.add('b');
  it.saver.update();
  await it.reply(other(2));
  // A whole saved Kit, but with no text, of another gist, or with a row missing.
  for (const [press, answer] of [['openAgain', () => ok(it.kit({ text: it.saver.saved.text }))], ['openAgain', () => there(it, it.saver.saved.text, { id: ID2 })], ['shareAsNew', () => ok({ ...it.kit(), rows: [] })], ['update', () => ok(it.kit({ id: ID2 }))]]) {
    it.saver[press]();
    await it.reply(answer());
    assert.equal(it.saver.now, 2, press);
  }
});

test('a Kit that goes during a run or an uncertain update lets its session go', async () => {
  const out = await shared(['a']);
  out.saver.openAgain();
  const late = await unsure('a');
  for (const it of [out, late]) {
    assert.equal(it.saver.paused, true);
    it.saver.drop();
    it.session.drop();
    it.session.hold({ project: 'p1', client: 'codex' });
    assert.equal(it.session.addMany([{ id: 's-z', name: 'z' }]), true);
  }
});
