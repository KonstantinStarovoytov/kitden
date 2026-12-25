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
const { COPY_COMMAND, LOAD, SHARE_NEW } = W;
const OPEN_GITHUB = 'Open on GitHub';

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));
const ID = '0123456789abcdef0123';
const ID2 = 'fedcba9876543210fedc';
const address = (id) => `https://gist.github.com/someone/${id}`;
const [R1, R2, R3] = ['1', '2', '3'].map((n) => n.repeat(40));
const NOTHING_DONE = 'No changes made.';
const ok = (data) => ({ ok: true, status: 200, data });
const HTTP = { blocked: 422, limit: 502, no_answer: 502, unsure: 502, race: 502 };
const no = (state, detail, more = {}) => ({ ok: false, status: HTTP[state] || 409, data: { detail, state, ...more } });
const ANOTHER = 'Another GitHub account is signed in. A new Kit will use it.';
const other = (now) => no('account', ANOTHER, { now });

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
  it.foot = () => page.footWords(it);
  it.nameOf = (id) => it.session.kept.get(id)?.name || id.slice(2);
  it.names = () => it.session.items.map(it.nameOf);
  it.can = () => ({ unsent: page.hasUnsent(it), update: page.canUpdate(it), fresh: page.canShareNew(it), load: page.canLoad(it) });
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
// A Kit whose update had no clear end: `more` was added to it.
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
  const words = {
    UPDATE_UNSURE: 'Could not tell whether the update was saved.',
    GH_UNSURE: 'Could not tell whether the link was made. Check your GitHub gists before sharing again.',
    KIT_CHANGED_THERE: 'Changed on GitHub. Not updated.',
    GH_NO_ANSWER: 'GitHub did not answer.',
    CANNOT_SEND: 'One item cannot be sent. Take it out.',
  };
  for (const [name, said] of Object.entries(words)) {
    assert.equal(W[name], said);
    assert.ok(new RegExp(`^${name} = (\\(\\n    )?"${said.replaceAll('.', '\\.')}"`, 'm').test(SERVER), name);
  }
  assert.deepEqual([W.RUN_THIS, COPY_COMMAND, LOAD, SHARE_NEW], ['Run this in your terminal, then try again.', 'Copy sign-in command', 'Load from GitHub', 'Share as new']);
});

test('nothing about a shared Kit is stored or put in the address', () => {
  for (const word of ['localStorage', 'sessionStorage', 'indexedDB', 'document.', 'location', 'history.', 'console.', 'innerHTML']) assert.equal(SOURCE.includes(word), false, word);
});

// A shared Kit loaded from GitHub, its rows all kept, and the compare route with its asks held.
async function comparing() {
  const page = await load();
  const it = await shared(['a', 'b'], {}, page);
  const open = async (text, more) => {
    it.saver.load();
    await it.reply(there(it, text, { name: 'Team', ...more }));
  };
  const text = it.saver.saved.text;
  await open(text);
  Object.assign(it, { project: 'p1', client: 'codex', differs: new Map(), comparing: null, compares: [] });
  it.compare = () => page.compareKept(it, (url, body) => new Promise((resolve, reject) => it.compares.push({ url, body, resolve, reject })));
  // What the page shows, by name; and an answer to the ask `n` that calls every row `key`.
  it.marks = () => [...it.differs].map(([item, words]) => [it.nameOf(item), words]);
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
  assert.deepEqual([it.saver.busy, it.saver.paused, it.saver.unsure], [null, false, false]);
  assert.deepEqual([it.copied, it.views.at(-1)], [[address(ID)], { message: 'Link copied', error: false, acts: [], help: null }]);
  assert.deepEqual([it.ended, it.exports.length, it.foot(), it.can()], [1, 2, '', { unsent: false, update: false, fresh: true, load: true }]);
  assert.equal(rows.length, 1);
});

test('1 of 18 is shared: unsent work, Update off; one more of the 17 becomes eligible: Update on', async () => {
  const names = Array.from({ length: 18 }, (_, n) => `k${String(n).padStart(2, '0')}`);
  const it = await shared(names, { gone: new Set(names.slice(1)) });
  assert.deepEqual([it.can().unsent, it.can().update], [true, false]);
  it.gone.delete('k05');
  it.session.ask();
  await settle();
  assert.deepEqual([it.can().unsent, it.can().update], [true, true]);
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
  assert.equal(it.can().unsent, false);
  // A Kit never shared: it has an item.
  assert.deepEqual([(await started([])).can().unsent, (await started(['a'])).can().unsent], [false, true]);
});

test('Update is on for other bytes or another description, and for nothing else', async () => {
  const it = await shared(['a']);
  assert.equal(it.can().update, false);
  await it.add('b');
  assert.equal(it.can().update, true);
  await it.change(() => it.session.remove('s-b'));
  assert.deepEqual([it.can().update, it.can().unsent, it.foot()], [false, false, '']);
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

test('Load from GitHub and Share as new do not need a difference; a Kit never shared has nothing to load or copy', async () => {
  const { load, fresh } = (await shared(['a'])).can();
  assert.deepEqual([load, fresh], [true, true]);
  const never = await started(['a']);
  assert.deepEqual([never.can().load, never.can().fresh], [false, true]);
  never.saver.load();
  never.saver.copyLink();
  assert.deepEqual([never.asks, never.copied], [[], []]);
});

test("each server state gives its words and acts, and never gh's", async () => {
  const both = [LOAD, SHARE_NEW];
  const cases = [
    // state, words, more, the acts.
    ['missing', 'This needs the GitHub CLI (gh).', { help: 'https://cli.github.com' }, []],
    ['sign_in', 'The GitHub CLI is not signed in.', { help: 'gh auth login' }, [COPY_COMMAND]],
    ['account', ANOTHER, { now: 2 }, [SHARE_NEW]],
    ['unavailable', 'Kitden cannot update this gist.', {}, both],
    ['not_ours', 'Kitden cannot update this gist.', {}, both],
    ['changed', 'Changed on GitHub. Not updated.', {}, both],
    ['race', 'Changed on GitHub.', {}, both],
    ['no_answer', `GitHub did not answer. ${NOTHING_DONE}`, {}, []],
    ['limit', 'GitHub refused this. Try again later.', {}, []],
    ['busy', 'Kitden is busy.', {}, []],
    ['blocked', 'This name cannot be used.', {}, []],
  ];
  for (const [state, words, more, acts] of cases) {
    // What gh said, if it ever came, goes nowhere.
    const answer = no(state, words, { ...more, stderr: 'GH-SAID', message: 'GH-SAID' });
    const it = await shared(['a']);
    await it.add('b');
    const before = [it.saver.saved, it.session.items];
    it.saver.update();
    await it.reply(answer);
    const view = { message: words, error: true, acts, help: more.help || null };
    assert.deepEqual(it.view(), view, `update ${state}`);
    assert.deepEqual([[it.saver.saved, it.session.items], it.saver.unsure, it.saver.paused, it.can().update], [before, state === 'race', false, true], state);
    if (acts === both) continue;
    const first = await started(['a']);
    first.saver.share();
    await first.reply(answer);
    assert.deepEqual(first.view(), view, `share ${state}`);
    assert.deepEqual([first.saver.saved, first.copied, first.can().fresh], [null, [], true]);
  }
});

test('a refusal with no state says its words; no words of its own are made up', async () => {
  const it = await shared(['a']);
  await it.add('b');
  it.saver.update();
  await it.reply({ ok: false, status: 400, data: { detail: 'The request is not valid.' } });
  assert.deepEqual([it.view(), it.saver.unsure], [{ message: 'The request is not valid.', error: true, acts: [], help: null }, false]);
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
  assert.equal(it.foot(), '');
});

test('after an update that sorts A before B each item has its new row, and a name edited meanwhile stays', async () => {
  const it = await shared(['b']);
  it.saver.load();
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

// The server compares before it writes (test_kit_link.py): the page only sends the draft again.
test('an update with no clear end: the sentence, the rows free, and only a new press sends, with what was held before', async () => {
  const it = await unsure('a');
  assert.deepEqual([it.view(), it.saver.paused, it.foot()], [{ message: W.UPDATE_UNSURE, error: true, acts: [], help: null }, false, '']);
  assert.deepEqual(it.can(), { unsent: true, update: true, fresh: true, load: true });
  await settle();
  assert.deepEqual(urls(it), ['link', 'mine/update']);
  const first = last(it).body;
  it.saver.update();
  assert.deepEqual([last(it).url, last(it).body, first.revision], ['mine/update', first, R1]);
  await it.reply(ok(it.kit({ revision: R2 })));
  assert.deepEqual([it.foot(), it.view().message, it.saver.saved.revision, it.can().unsent, it.can().update], ['Updated', '', R2, false, false]);
  // Edited meanwhile: the draft as it is now goes, and GitHub has the first one.
  const more = await unsure('a');
  await more.add('c');
  await more.rename('Later');
  more.saver.update();
  assert.deepEqual(last(more).body, { account: 1, id: ID, revision: R1, description: 'Kitden Kit: Team', text: more.session.kit, name: 'Later' });
  await more.reply(no('changed', W.KIT_CHANGED_THERE));
  assert.deepEqual([more.view().message, more.view().acts, more.names()], [W.KIT_CHANGED_THERE, [LOAD, SHARE_NEW], ['b', 'a', 'c']]);
});

test('after it the Kit is not sent, also with the old text back, until an update or a load ended well', async () => {
  const old = async () => {
    const it = await unsure('a');
    await it.change(() => it.session.remove('s-a'));
    assert.equal(it.session.kit, it.saver.saved.text);
    // A press that was refused, or a read that failed, says nothing about the first one.
    it.saver.update();
    await it.reply(no('no_answer', `GitHub did not answer. ${NOTHING_DONE}`));
    it.saver.load();
    await it.reply(null);
    assert.deepEqual([it.can().unsent, it.can().update, it.foot()], [true, true, '']);
    return it;
  };
  const sent = await old();
  sent.saver.update();
  await sent.reply(ok(sent.kit()));
  assert.deepEqual([sent.can().unsent, sent.can().update, sent.foot()], [false, false, 'Updated']);
  const read = await old();
  read.saver.load();
  await read.reply(there(read, read.saver.saved.text));
  assert.deepEqual([read.can().unsent, read.can().update, read.view().message], [false, false, '']);
});

test('a lost answer never leaves "Updated" of the update before it, also with the old file back', async () => {
  const it = await shared(['a']);
  await it.add('b');
  it.saver.update();
  await it.reply(ok(it.kit({ revision: R2 })));
  assert.equal(it.foot(), 'Updated');
  // The skill is edited on disk, and later put back: a rescan is no change by the person.
  const rescan = async (version) => {
    it.disk.set('a', version);
    it.session.ask();
    await settle();
  };
  await rescan('v2');
  it.saver.update();
  await it.reply(null);
  await rescan('v1');
  assert.equal(it.session.kit, it.saver.saved.text);
  assert.deepEqual([it.foot(), it.view().message, it.can().unsent], ['', W.UPDATE_UNSURE, true]);
});

test('after a change on GitHub during an update the Kit is not sent, also with the old text back', async () => {
  const it = await shared(['b']);
  await it.add('a');
  it.saver.update();
  await it.reply(no('race', 'Changed on GitHub.'));
  await it.change(() => it.session.remove('s-a'));
  assert.equal(it.session.kit, it.saver.saved.text);
  assert.deepEqual([it.can().unsent, it.can().update], [true, true]);
});

test('an update that failed before a write does not hide that the one before it may be there', async () => {
  for (const [state, words] of [['no_answer', `GitHub did not answer. ${NOTHING_DONE}`], ['limit', 'GitHub refused this. Try again later.'], ['busy', 'Kitden is busy.']]) {
    const it = await unsure('a');
    it.saver.update();
    await it.reply(no(state, words));
    assert.equal(it.view().message, W.UPDATE_UNSURE, state);
    await it.rename('Later');
    assert.equal(it.view().message, W.UPDATE_UNSURE, state);
  }
  // What the person can do something about is said.
  const it = await unsure('a');
  it.saver.update();
  await it.reply(no('sign_in', 'The GitHub CLI is not signed in.', { help: 'gh auth login' }));
  assert.deepEqual([it.view().message, it.view().acts, it.can().unsent], ['The GitHub CLI is not signed in.', [COPY_COMMAND], true]);
});

test('a name refused while a share is out: the link is copied, and the Kit is not sent until the name is good', async () => {
  const it = await started(['a']);
  it.saver.share();
  await it.rename('A\u0007');
  await it.reply(ok(it.kit()));
  assert.deepEqual([it.saver.saved.name, it.view().message, it.copied], ['Team', 'Link copied', [address(ID)]]);
  assert.deepEqual([it.can().unsent, it.can().update, it.can().fresh], [true, false, false]);
  await it.rename('Team');
  assert.deepEqual([it.view().message, it.can().unsent], ['', false]);
});

test('the session is frozen before the request goes, and let go on every way out', async () => {
  const answers = [null, ok(null), other(2), no('busy', 'Kitden is busy.'), 'throws'];
  for (const kind of ['share', 'shareAsNew', 'load', 'update']) {
    for (const answer of answers) {
      const it = kind === 'share' ? await started(['a']) : await shared(['a']);
      if (kind === 'update') await it.add('b');
      it.saver[kind]();
      assert.deepEqual([it.saver.paused, it.session.addMany([{ id: 's-z', name: 'z' }]), it.session.remove('s-a')], [true, false, false], kind);
      if (answer === 'throws') last(it).reject(new Error('gone'));
      else last(it).resolve(answer);
      await settle();
      assert.deepEqual([it.saver.busy, it.saver.paused, it.session.addMany([{ id: 's-z', name: 'z' }])], [null, false, true], kind);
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
  it.saver.load();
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

test('while an update is out there is unsent work, also with the old name back', async () => {
  const it = await shared(['a']);
  await it.rename('Other');
  it.saver.update();
  await it.rename('Team');
  assert.deepEqual([it.saver.busy, it.can().unsent], ['update', true]);
  await it.reply(null);
});

test('a failed Load from GitHub and a failed Share as new leave the draft', async () => {
  const it = await shared(['a']);
  await it.add('b');
  await it.rename('Later');
  const draft = [it.names(), it.session.name];
  for (const [press, answer, words] of [
    ['load', no('no_answer', 'GitHub did not answer.'), 'GitHub did not answer.'],
    ['load', null, 'GitHub did not answer.'],
    ['shareAsNew', no('limit', 'GitHub refused this. Try again later.'), 'GitHub refused this. Try again later.'],
    ['shareAsNew', null, W.GH_UNSURE],
  ]) {
    it.saver[press]();
    await it.reply(answer);
    assert.deepEqual(it.view(), { message: words, error: true, acts: [], help: null });
    assert.deepEqual([[it.names(), it.session.name], it.can()], [draft, { unsent: true, update: true, fresh: true, load: true }]);
  }
});

test('a good Share as new starts a clean base', async () => {
  const it = await unsure('a');
  it.saver.shareAsNew();
  assert.deepEqual([last(it).url, last(it).body], ['link', { text: it.session.kit, name: 'Team', account: 1 }]);
  await it.reply(ok(it.kit({ id: ID2, revision: R3 })));
  assert.deepEqual([it.saver.saved.id, it.saver.unsure, it.can().unsent], [ID2, false, false]);
  assert.deepEqual([it.copied.at(-1), it.view()], [address(ID2), { message: 'Link copied', error: false, acts: [], help: null }]);
  await it.add('c');
  it.saver.update();
  assert.deepEqual([last(it).url, last(it).body.id, last(it).body.revision], ['mine/update', ID2, R3]);
});

test('a good Load from GitHub puts what is there in place of the draft', async () => {
  const it = await shared(['a']);
  await it.add('b');
  it.texts.set('THERE', [{ row: 1, kind: 'skill', name: 'z', fields: { path: 'v1' } }]);
  it.saver.load();
  await it.reply(there(it, 'THERE', { revision: R3, name: 'Theirs' }));
  assert.deepEqual([it.saver.saved.revision, it.saver.saved.text, it.names(), it.session.name, it.session.picked], [R3, 'THERE', ['z'], 'Theirs', []]);
  assert.equal(it.view().message, '');
});

test('Share as new is off with no file, no item, a blocked item, a refused name or a run out', async () => {
  const off = {
    'no file': (it) => it.session.read(),
    'no item': (it) => it.change(() => it.session.clear()),
    'a blocked item': (it) => it.session.block('s-a', 'May hold a secret'),
    'a refused name': (it) => it.rename('A\u0007'),
    'a run out': (it) => { it.saver.load(); },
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
});

test('a blocked item is marked, and its name is in no sentence', async () => {
  const it = await shared(['a']);
  await it.add('review');
  it.saver.update();
  await it.reply(no('blocked', W.CANNOT_SEND, { row: 2, reason: 'May hold a secret' }));
  assert.deepEqual([[...it.session.blocked], it.foot(), it.view().message, it.can().update], [[['s-review', 'May hold a secret']], W.CANNOT_SEND, W.CANNOT_SEND, false]);
  await it.change(() => it.session.remove('s-review'));
  assert.deepEqual([it.foot(), it.view().message], ['', '']);
  await it.change(() => it.session.clear());
  assert.equal(it.foot(), 'A Kit needs one item.');
});

test('a share with no revision: the first press of Update only reads, and an edit made since the share stays', async () => {
  const made = async () => {
    const it = await started(['b']);
    await it.share({ revision: null });
    assert.deepEqual([it.view().message, it.copied], ['Link copied', [address(ID)]]);
    await it.add('a');
    it.saver.update();
    assert.deepEqual([last(it).url, last(it).body, it.saver.busy], ['mine/open', { id: ID, account: 1 }, 'check']);
    return it;
  };
  const it = await made();
  const items = it.session.items;
  await it.reply(there(it, it.saver.saved.text));
  assert.deepEqual([it.saver.saved.revision, it.saver.saved.updated, it.session.items, urls(it), it.can().update], [R1, '2026-12-25T10:00:00Z', items, ['link', 'mine/open'], true]);
  it.saver.update();
  assert.deepEqual([last(it).url, last(it).body.revision], ['mine/update', R1]);
  // Another text or name is there: the two ways out, and no write.
  for (const found of [{ text: 'X' }, { name: 'Else' }]) {
    const other = await made();
    other.texts.set('X', []);
    await other.reply(there(other, found.text || other.saver.saved.text, { name: 'Team', ...found }));
    assert.deepEqual([other.view().message, other.view().acts, other.saver.saved.revision, other.names()], [W.KIT_CHANGED_THERE, [LOAD, SHARE_NEW], null, ['b', 'a']]);
  }
  // A read that fails: the next press reads again.
  const failed = await made();
  await failed.reply(null);
  assert.equal(failed.view().message, 'GitHub did not answer.');
  failed.saver.update();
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
    assert.deepEqual([up.saver.unsure, up.saver.saved, up.view().message], [true, saved, W.UPDATE_UNSURE], `update ${n}`);
    const first = await started(['a']);
    first.saver.share();
    await first.reply(answer(first));
    assert.deepEqual([first.saver.saved, first.view().message, first.copied, first.can().unsent], [null, W.GH_UNSURE, [], true], `share ${n}`);
    const read = await shared(['a']);
    read.saver.load();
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
    it.saver.load();
    await it.reply(answer);
    assert.equal(it.view().message, 'GitHub did not answer.');
  }
  for (const more of [{ id: ID2 }, { account: 2 }, { revision: null }]) {
    const up = await shared(['a']);
    await up.add('b');
    up.saver.update();
    await up.reply(ok(up.kit(more)));
    assert.equal(up.saver.unsure, true);
  }
  // The server's own word for it.
  const said = await shared(['a']);
  await said.add('b');
  said.saver.update();
  await said.reply(no('unsure', W.UPDATE_UNSURE));
  assert.deepEqual([said.saver.unsure, said.view().message], [true, W.UPDATE_UNSURE]);
  const first = await started(['a']);
  first.saver.share();
  await first.reply(no('unsure', W.GH_UNSURE));
  assert.deepEqual([first.saver.saved, first.view()], [null, { message: W.GH_UNSURE, error: true, acts: [], help: null }]);
  // Rows that are no rows.
  it.saver.load();
  await it.reply(there(it, it.saver.saved.text, { rows: [null] }));
  assert.deepEqual([it.view().message, it.names()], ['GitHub did not answer.', ['a']]);
  // An uncertain share whose address came all the same can be opened.
  const known = await started(['a']);
  known.saver.share();
  await known.reply(ok({ link: address(ID2) }));
  assert.deepEqual([known.saver.saved, known.view().acts, known.saver.said.stray.link, known.copied], [null, [OPEN_GITHUB], address(ID2), []]);
});

test('Share as new goes to the account the refusal told of, and to the Kit\'s own before; one that changed again is refused', async () => {
  const page = await load();
  const it = await shared(['a'], {}, page);
  await it.add('b');
  // A conflict on account 1, and gh has account 2 by the next press.
  it.saver.update();
  await it.reply(no('changed', W.KIT_CHANGED_THERE));
  it.saver.shareAsNew();
  assert.equal(last(it).body.account, 1);
  await it.reply(other(2));
  assert.deepEqual([it.view().message, it.view().acts], [ANOTHER, [SHARE_NEW]]);
  // It stays when the Kit changes.
  await it.rename('Later');
  it.saver.shareAsNew();
  assert.equal(last(it).body.account, 2);
  await it.reply(other(3));
  assert.deepEqual([it.view().message, it.saver.saved.id], [ANOTHER, ID]);
  // Update stays with the Kit's own.
  it.saver.update();
  assert.equal(last(it).body.account, 1);
  await it.reply(other(3));
  it.saver.shareAsNew();
  assert.equal(last(it).body.account, 3);
  await it.reply(ok(it.kit({ id: ID2, account: 3 })));
  assert.deepEqual([it.saver.saved.account, page.knownAccount()], [3, 3]);
});

test('a second, never shared Kit after A was known and B signed in: Share as new names B', async () => {
  const page = await load();
  await shared(['a'], {}, page);
  const it = await started(['a'], {}, page);
  it.saver.share();
  assert.equal(last(it).body.account, 1);
  await it.reply(other(2));
  it.saver.shareAsNew();
  assert.deepEqual([last(it).url, last(it).body.account], ['link', 2]);
  await it.reply(ok(it.kit({ id: ID2, account: 2 })));
  assert.equal(it.saver.saved.account, 2);
});

test('a load\'s answer after the Kit went changes nothing', async () => {
  const page = await load();
  const it = await shared(['a'], {}, page);
  it.saver.load();
  const answer = there(it, it.saver.saved.text, { name: 'Theirs' });
  it.saver.drop();
  it.session.drop();
  const [views, ended] = [it.views.length, it.ended];
  await it.reply(answer);
  assert.deepEqual([it.saver.saved, it.session.items, it.session.name, it.views.length, it.ended, page.running()], [null, [], 'Team', views, ended, null]);
});

test('while Load from GitHub reads, the name and the items stay as they are', async () => {
  const it = await shared(['a']);
  await it.add('b');
  const before = [it.session.name, it.session.items, it.session.files];
  it.saver.load();
  assert.deepEqual([it.saver.busy, it.saver.paused], ['load', true]);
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

test('a refused clipboard says Could not copy; Copy link copies the same address, also with work that is not sent', async () => {
  for (const refuses of [() => Promise.reject(new Error('no')), () => { throw new TypeError('no clipboard'); }]) {
    const it = await started(['a']);
    it.clipboard = refuses;
    await it.share();
    assert.deepEqual([it.view(), it.saver.saved.id], [{ message: 'Could not copy', error: false, acts: [], help: null }, ID]);
    assert.equal(await it.saver.copyLink(), false);
    it.clipboard = null;
    await it.add('b');
    assert.equal(await it.saver.copyLink(), true);
    assert.deepEqual([it.view().message, it.copied.at(-1), it.asks.length], ['Link copied', address(ID), 1]);
  }
});

test("a refusal whose link is not a gist's address offers no Open on GitHub", async () => {
  for (const link of ['https://gist.example.com/someone/0123456789abcdef0123', 'javascript:alert(1)', 7]) {
    const it = await started(['a']);
    it.saver.share();
    await it.reply(no('race', 'Another change was detected. Review on GitHub.', { link }));
    assert.deepEqual([it.view().message, it.view().acts], ['Another change was detected. Review on GitHub.', []]);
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
const strayLink = (it) => it.saver.said.stray?.link || null;

test('a gist that came out public is only to be opened: not copied, not taken as the Kit', async () => {
  const it = await started(['a']);
  it.saver.share();
  await it.reply(raced());
  assert.deepEqual([it.view(), strayLink(it)], [{ message: RACE, error: true, acts: [OPEN_GITHUB], help: null }, address(ID2)]);
  assert.deepEqual([it.saver.saved, it.copied, it.can().unsent], [null, [], true]);
  // From a shared Kit: it stays the one it was.
  const had = await shared(['a']);
  had.saver.shareAsNew();
  await had.reply(raced());
  assert.deepEqual([had.saver.saved.id, had.view().acts, strayLink(had), had.copied], [ID, [OPEN_GITHUB, LOAD], address(ID2), [address(ID)]]);
});

test('its line stays through changes, a failure and an uncertain share, until a share that worked', async () => {
  const it = await started(['a']);
  it.saver.share();
  await it.reply(raced());
  await it.add('b');
  await it.rename('Other');
  assert.deepEqual([it.view().message, strayLink(it)], [RACE, address(ID2)]);
  it.saver.share();
  await it.reply(no('busy', 'Kitden is busy.'));
  assert.deepEqual([it.view().message, it.view().acts], [`${RACE} Kitden is busy.`, [OPEN_GITHUB]]);
  // One that may have been made does not take its place.
  it.saver.share();
  await it.reply(null);
  assert.deepEqual([it.view().message, strayLink(it)], [`${RACE} ${W.GH_UNSURE}`, address(ID2)]);
  it.saver.share();
  await it.rename('Later');
  await it.reply(ok(it.kit()));
  // It was on screen before this press.
  assert.deepEqual([it.saver.saved.id, it.view(), strayLink(it)], [ID, { message: 'Link copied', error: false, acts: [], help: null }, null]);
});

test('its line goes after any run that worked, and not after one that failed', async () => {
  const runs = {
    update: async (it) => { await it.add('b'); it.saver.update(); return ok(it.kit({ revision: R2 })); },
    load: (it) => { it.saver.load(); return there(it, it.saver.saved.text); },
    check: async (it) => { await it.add('b'); it.saver.update(); return there(it, it.saver.saved.text); },
  };
  for (const [name, run] of Object.entries(runs)) {
    const it = await started(['a']);
    await it.share({ revision: name === 'check' ? null : R1 });
    it.saver.shareAsNew();
    await it.reply(raced());
    const line = [RACE, address(ID2)];
    assert.deepEqual([it.view().message, strayLink(it)], line, name);
    it.saver.load();
    await it.reply(null);
    assert.deepEqual([it.view().message, strayLink(it)], [`${RACE} GitHub did not answer.`, line[1]], name);
    await it.reply(await run(it));
    assert.deepEqual([it.view(), strayLink(it)], [{ message: '', error: false, acts: [], help: null }, null], name);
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

test('two gists that came out public: the button goes to the newest, the first was on screen before', async () => {
  const it = await started(['a']);
  it.saver.share();
  await it.reply(raced(ID));
  assert.deepEqual([it.views.at(-1), strayLink(it)], [{ message: RACE, error: true, acts: [OPEN_GITHUB], help: null }, address(ID)]);
  it.saver.share();
  await it.reply(raced(ID2));
  assert.deepEqual([it.view(), strayLink(it)], [{ message: RACE, error: true, acts: [OPEN_GITHUB], help: null }, address(ID2)]);
});

test('its line is there after a visit to another page, also when the answer came during it', async () => {
  const it = await started(['a']);
  it.saver.share();
  await it.reply(raced());
  it.saver.leave();
  assert.deepEqual([it.view().message, strayLink(it)], [RACE, address(ID2)]);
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
    assert.deepEqual([it.view().message, it.saver.saved.id], [works ? 'Link copied' : 'Could not copy', ID]);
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
  const whole = (revision) => assert.deepEqual([saver.saved.revision, saver.busy, saver.paused, page.running(), page.hasUnsent({ session, saver })], [revision, null, false, null, false]);
  await session.ask();
  broken = true;
  answer = gist(R1);
  await assert.rejects(saver.share(), /drawn wrong/);
  await session.ask();
  whole(R1);
  assert.deepEqual([saver.saved.id, saver.saved.text, page.knownAccount(), ended], [ID, 'T', 1, 1]);
  // The same for an update and Load from GitHub.
  session.setName('New');
  answer = gist(R2, { name: 'New', description: 'Kitden Kit: New' });
  await assert.rejects(saver.update(), /drawn wrong/);
  await session.ask();
  whole(R2);
  answer = gist(R1, { name: 'Theirs', description: 'Kitden Kit: Theirs', text: 'THERE' });
  await assert.rejects(saver.load(), /drawn wrong/);
  assert.deepEqual([saver.saved.revision, saver.saved.text, session.name, saver.paused, ended], [R1, 'THERE', 'Theirs', false, 3]);
});

test('a Kit that goes during a run lets its session go', async () => {
  const it = await shared(['a']);
  it.saver.load();
  assert.equal(it.saver.paused, true);
  it.saver.drop();
  it.session.drop();
  it.session.hold({ project: 'p1', client: 'codex' });
  assert.equal(it.session.addMany([{ id: 's-z', name: 'z' }]), true);
});
