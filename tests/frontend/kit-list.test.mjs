import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';

// kit-list.js: the Kits you shared, as the page holds them. No page and no network: `post` is a
// stand-in, and the test gives each answer. The list and the savers here use the one kit-saved.js
// that kit-list.js imports, so the run that is out and the known account go from test to test: each
// test ends its runs.
globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });
delete globalThis.navigator;
globalThis.fetch = () => { throw new Error('A test asked the network.'); };

const JS = '../../src/kitden/web/static/js';
const { kitList } = await import(`${JS}/kit-list.js`);
const { BUSY, canShareNew, canUpdate, running, savedKit } = await import(`${JS}/kit-saved.js`);
const { shareSession } = await import(`${JS}/kit-share.js`);

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));
const [ID, ID2, ID3, ID4] = ['a', 'b', 'c', 'd'].map((letter) => letter.repeat(20));
const [DAY1, DAY2, DAY3, DAY4] = ['21', '22', '23', '24'].map((day) => `2026-12-${day}T10:00:00Z`);
const R1 = '1'.repeat(40);
const NO_ANSWER = 'GitHub did not answer.';
const OTHER = 'Another GitHub account is signed in.';
const address = (id) => `https://gist.github.com/someone/${id}`;
const row = (id, name, updated, more = {}) => ({ id, link: address(id), name, updated, ours: true, ...more });
const ok = (data) => ({ ok: true, status: 200, data });
const no = (state, detail, more = {}) => ({ ok: false, status: 409, data: { detail, state, ...more } });
const mine = (kits, more = {}) => ok({ account: 1, kits, more: false, unread: 0, ...more });
const gist = (id, name, updated, more = {}) => ({
  id, link: address(id), account: 1, name, description: name ? `Kitden Kit: ${name}` : 'Kitden Kit', updated, revision: updated && R1,
  rows: [{ row: 1, kind: 'skill', name: 'a', fields: {} }], ...more,
});
const opened = (...args) => ({ ...gist(...args), text: 'T' });

function make() {
  const it = { asks: [], shows: 0, copied: [], clipboard: null };
  const post = (url, body) => new Promise((resolve, reject) => it.asks.push({ url, body: JSON.parse(JSON.stringify(body)), resolve, reject }));
  it.list = kitList({
    show: () => { it.shows += 1; },
    post,
    copy: (text) => { it.copied.push(text); return it.clipboard ? it.clipboard() : Promise.resolve(); },
  });
  it.reply = async (answer) => {
    it.asks.at(-1).resolve(answer);
    await settle();
  };
  it.sent = () => it.asks.map(({ url, body }) => ({ url, body }));
  // A new Kit with one skill and its file, that tells the list what it hears. The list is on screen.
  it.draft = async () => {
    const session = shareSession({ show() {}, post: async () => ok({ kit: 'T', excluded: [], packed: [], package: false, kept: [], shared: [{ item: 's-a', label: null, at: 1 }] }) });
    session.hold({ project: 'p1', client: 'codex' });
    session.addMany([{ id: 's-a', kind: 'skill', name: 'a' }]);
    await session.ask();
    const kit = { session };
    kit.saver = savedKit({ session, post, show() {}, ended() { session.ask(); }, copy: async () => {}, heard: it.list.heard, account: it.list.account });
    return kit;
  };
  return it;
}
const names = ({ list }) => list.kits.map(({ name }) => name);
const last = (it) => ({ url: it.asks.at(-1).url, body: it.asks.at(-1).body });
const state = ({ list }) => [list.account, list.kits, list.more, list.unread, list.busy];
// A list of account 1 with A and the newer B.
async function read(more = {}) {
  const it = make();
  it.list.read();
  await it.reply(mine([row(ID, 'A', DAY2), row(ID2, 'B', DAY4)], more));
  return it;
}
// The account that a share of `kit` names; the share is refused with `answer`.
async function shareOf(it, kit, press = 'share', answer = no('limit', 'Not now.')) {
  const before = it.asks.length;
  kit.saver[press]();
  assert.equal(it.asks.length, before + 1);
  const { url, body } = last(it);
  assert.equal(url, '/api/kits/link');
  await it.reply(answer);
  return body.account;
}

// Must be the first test: no account is known yet.
test('a draft made before any list takes the account of the first one, and keeps it', async () => {
  const it = make();
  const kit = await it.draft();
  kit.saver.expect(it.list.account);
  assert.equal(await shareOf(it, kit), undefined);
  it.list.read();
  await it.reply(mine([]));
  kit.saver.expect(it.list.account);
  it.list.read();
  await it.reply(mine([], { account: 2 }));
  kit.saver.expect(it.list.account);
  assert.equal(await shareOf(it, kit), 1);
});

test('nothing is asked before the first press, which reads page 1 with no account', async () => {
  const it = make();
  assert.deepEqual([it.asks, it.list.account, it.list.kits, it.shows], [[], null, [], 0]);
  it.list.loadMore();
  assert.deepEqual(it.asks, []);
  it.list.read();
  assert.deepEqual([it.sent(), it.list.busy, it.shows], [[{ url: '/api/kits/mine', body: { page: 1 } }], 'read', 1]);
  await it.reply(mine([row(ID, 'A', DAY2), row(ID2, 'B', DAY4)], { more: true, unread: 1 }));
  assert.deepEqual([names(it), it.list.more, it.list.unread, it.list.busy, it.list.failed, it.shows], [['B', 'A'], true, 1, null, null, 2]);
});

test('the list is held in memory only', () => {
  const source = readFileSync(new URL(`${JS}/kit-list.js`, import.meta.url), 'utf8');
  for (const word of ['localStorage', 'sessionStorage', 'indexedDB', 'cookie', 'location', 'history.', 'console.', 'innerHTML']) assert.equal(source.includes(word), false, word);
});

test('Load more asks the next page for the same account and shows no gist twice; Refresh starts over', async () => {
  const it = await read({ more: true, unread: 1 });
  it.list.loadMore();
  assert.deepEqual([last(it).body, it.list.busy, names(it)], [{ page: 2, account: 1 }, 'more', ['B', 'A']]);
  await it.reply(mine([row(ID, 'A', DAY2), row(ID3, 'C', DAY1)], { more: true, unread: 2 }));
  assert.deepEqual([names(it), it.list.unread, it.list.more], [['B', 'A', 'C'], 3, true]);
  it.list.loadMore();
  assert.deepEqual(last(it).body, { page: 3, account: 1 });
  await it.reply(mine([]));
  assert.equal(it.list.more, false);
  // The last page was read.
  it.list.loadMore();
  assert.equal(it.asks.length, 3);
  it.list.read();
  assert.deepEqual([last(it).body, names(it)], [{ page: 1 }, ['B', 'A', 'C']]);
  await it.reply(mine([row(ID4, 'D', DAY1)], { account: 2, more: true }));
  assert.deepEqual([it.list.account, names(it), it.list.unread], [2, ['D'], 0]);
  it.list.loadMore();
  assert.deepEqual(last(it).body, { page: 2, account: 2 });
  await it.reply(null);
});

test('after a share or a delete Load more reads page 1 again, once', async () => {
  const changes = [
    [(it) => it.list.heard({ deleted: true }, ID), ['B']],
    [(it) => it.list.heard({ kit: gist(ID4, 'New', null) }, undefined), ['New', 'B', 'A']],
  ];
  for (const [change, left] of changes) {
    const it = await read({ more: true, unread: 2 });
    change(it);
    assert.deepEqual([it.asks.length, names(it)], [1, left]);
    it.list.loadMore();
    assert.deepEqual([last(it).body, names(it)], [{ page: 1, account: 1 }, left]);
    await it.reply(mine([row(ID2, 'B', DAY4), row(ID3, 'C', DAY1)], { more: true, unread: 1 }));
    assert.deepEqual([names(it), it.list.unread], [[...left, 'C'], 1]);
    it.list.loadMore();
    assert.deepEqual(last(it).body, { page: 2, account: 1 });
    await it.reply(mine([]));
  }
  // A gist that has no card here moves them too.
  const none = await read({ more: true });
  none.list.heard({ deleted: true }, ID4);
  assert.deepEqual([none.asks.length, names(none)], [1, ['B', 'A']]);
  none.list.loadMore();
  assert.deepEqual(last(none).body, { page: 1, account: 1 });
  await none.reply(mine([]));
  // An update moves no page.
  const it = await read({ more: true });
  it.list.heard({ kit: gist(ID, 'A2', DAY4) }, ID);
  it.list.loadMore();
  assert.deepEqual(last(it).body, { page: 2, account: 1 });
  await it.reply(mine([]));
});

test('Load more from page 1 after a switch of the account is refused and changes nothing', async () => {
  const it = await read({ more: true });
  it.list.heard({ deleted: true }, ID);
  const before = state(it);
  for (let n = 0; n < 2; n++) {
    it.list.loadMore();
    assert.deepEqual(last(it).body, { page: 1, account: 1 });
    await it.reply(no('account', OTHER, { now: 2 }));
    assert.deepEqual([state(it), it.list.failed.message, it.list.failed.now], [before, OTHER, 2]);
  }
  assert.equal(await shareOf(it, await it.draft()), 1);
  // An answer for another account is none.
  it.list.loadMore();
  await it.reply(mine([row(ID3, 'C', DAY1)], { account: 2 }));
  assert.deepEqual([state(it), it.list.failed.message], [before, NO_ANSWER]);
  it.list.read();
  assert.deepEqual(last(it).body, { page: 1 });
  await it.reply(null);
});

test('the account of the last list is the one a new Kit is shared to', async () => {
  const it = make();
  it.list.read();
  await it.reply(mine([]));
  assert.deepEqual([it.list.account, it.list.kits], [1, []]);
  const kit = await it.draft();
  const words = `${OTHER} A new Kit will use it.`;
  assert.equal(await shareOf(it, kit, 'share', no('account', words, { now: 2 })), 1);
  assert.deepEqual([kit.saver.said.failed.message, it.asks.length], [words, 2]);
  assert.equal(await shareOf(it, kit, 'shareAsNew'), 2);
  // A draft keeps the account it started with.
  const old = await it.draft();
  it.list.read();
  await it.reply(mine([], { account: 2 }));
  old.saver.expect(it.list.account);
  assert.equal(await shareOf(it, old), 1);
  assert.equal(await shareOf(it, old, 'shareAsNew'), 1);
  assert.equal(await shareOf(it, await it.draft()), 2);
});

test('a failed read keeps the cards, the next page and the account', async () => {
  const good = row(ID3, 'C', DAY1);
  const whole = { account: 1, kits: [good], more: false, unread: 0 };
  const odd = [
    { ...good, id: 7 }, { ...good, id: ID4 }, { ...good, link: `https://example.com/someone/${ID3}` }, { ...good, name: null },
    { ...good, updated: null }, { ...good, ours: 'yes' }, null,
  ].map((one) => ok({ ...whole, kits: [good, one] }));
  const lost = [
    null, ok(null), { ok: false, status: 502, data: null }, ok({}), ok({ deleted: true }), ...odd,
    ok({ ...whole, account: 0 }), ok({ ...whole, kits: null }), ok({ ...whole, more: 1 }), ok({ ...whole, unread: -1 }), ok({ ...whole, unread: 0.5 }),
  ].map((answer) => [answer, NO_ANSWER]);
  const refused = [
    [no('sign_in', 'Not signed in.', { help: 'gh auth login' }), 'Not signed in.'], [no('limit', 'Not now.'), 'Not now.'],
    [no('account', OTHER, { now: 2 }), OTHER], [no('no_answer', NO_ANSWER), NO_ANSWER],
  ];
  const it = await read({ more: true, unread: 1 });
  const first = make();
  const [before, none] = [state(it), state(first)];
  for (const [answer, words] of [...refused, ...lost]) {
    for (const press of ['read', 'loadMore']) {
      it.list[press]();
      assert.equal(it.list.failed, null);
      await it.reply(answer);
      assert.deepEqual([state(it), it.list.failed.message], [before, words]);
    }
    first.list.read();
    await first.reply(answer);
    assert.deepEqual([state(first), first.list.failed.message], [none, words]);
  }
  assert.deepEqual(none, [null, [], false, 0, null]);
  // The request itself failed.
  it.list.read();
  it.asks.at(-1).reject(new Error('gone'));
  await settle();
  assert.deepEqual([state(it), it.list.failed.message], [before, NO_ANSWER]);
  // The next page and the account are as before, and a good read ends the words.
  it.list.loadMore();
  assert.deepEqual(last(it).body, { page: 2, account: 1 });
  await it.reply(mine([]));
  assert.equal(it.list.failed, null);
  assert.equal(await shareOf(it, await it.draft()), 1);
});

test('a press while another run is out sends nothing and says Kitden is busy.', async () => {
  const it = await read({ more: true });
  const kit = await it.draft();
  const before = state(it);
  kit.saver.share();
  for (const press of ['read', 'loadMore']) {
    await it.list[press]();
    assert.deepEqual([it.asks.length, state(it), it.list.failed], [2, before, { state: 'busy', message: BUSY }], press);
  }
  assert.deepEqual(await it.list.open({ id: ID }), { refused: { state: 'busy', message: BUSY } });
  it.list.ended();
  assert.equal(it.asks.length, 2);
  await it.reply(ok(gist(ID3, '', DAY1)));
  assert.deepEqual([canUpdate(kit), canShareNew(kit)], [false, true]);
  kit.session.setName('Other');
  assert.equal(canUpdate(kit), true);
  // The list read out: no saver sends, none is paused, and a second press leaves the first alone.
  it.list.read();
  assert.deepEqual([canUpdate(kit), canShareNew(kit), kit.saver.paused], [false, false, false]);
  kit.saver.update();
  await it.list.loadMore();
  assert.deepEqual(await it.list.open({ id: ID }), { refused: { state: 'busy', message: BUSY } });
  assert.deepEqual([it.asks.length, it.list.busy, it.list.failed.message], [3, 'read', BUSY]);
  await it.reply(mine([]));
  assert.deepEqual([it.list.busy, it.list.failed, running(), canUpdate(kit)], [null, null, null, true]);
});

test('a share, an update and a delete change the list, and nothing is asked', async () => {
  const it = await read();
  const kit = await it.draft();
  kit.saver.share();
  await it.reply(ok(gist(ID3, 'C', '2026-12-25T10:00:00Z')));
  assert.deepEqual([names(it), it.list.kits[0]], [['C', 'B', 'A'], row(ID3, 'C', '2026-12-25T10:00:00Z')]);
  it.list.heard({ kit: gist(ID, 'A2', DAY3) }, ID);
  assert.deepEqual(it.list.kits.map(({ name, updated }) => [name, updated]).slice(1), [['B', DAY4], ['A2', DAY3]]);
  // No date: it counts as the newest.
  it.list.heard({ kit: gist(ID4, '', null) }, undefined);
  assert.deepEqual(names(it), ['', 'C', 'B', 'A2']);
  it.list.heard({ deleted: true }, ID4);
  assert.deepEqual(names(it), ['C', 'B', 'A2']);
  // Another account's Kit, and an answer about another gist than the one asked for.
  const shows = it.shows;
  it.list.heard({ kit: gist(ID4, 'D', DAY4, { account: 2 }) }, undefined);
  it.list.heard({ kit: gist(ID4, 'D', DAY4) }, ID);
  assert.deepEqual([names(it), it.shows], [['C', 'B', 'A2'], shows]);
  assert.equal(it.asks.length, 2);
  // A list never read.
  const none = make();
  none.list.heard({ kit: gist(ID, 'A', DAY1) }, undefined);
  none.list.heard({ deleted: true }, ID);
  assert.deepEqual([none.list.account, none.list.kits, none.shows, none.asks], [null, [], 0, []]);
});

test('a card opens only the gist and account it stands for', async () => {
  const it = await read();
  const press = async (answer) => {
    const got = it.list.open({ id: ID });
    assert.deepEqual([last(it), it.list.busy, it.list.failed], [{ url: '/api/kits/mine/open', body: { id: ID, account: 1 } }, ID, null]);
    const [shows, kits] = [it.shows, it.list.kits];
    await it.reply(answer);
    // The page decides: nothing changed yet.
    assert.deepEqual([it.shows, it.list.kits, it.list.failed, it.list.busy], [shows, kits, null, ID]);
    return got;
  };
  const good = opened(ID, 'A2', '2026-12-25T10:00:00Z');
  const { text, ...bare } = good;
  assert.equal(text, 'T');
  for (const bad of [opened(ID2, 'B', DAY4), { ...good, account: 2 }, bare, { ...good, revision: null, updated: null }, null]) {
    assert.deepEqual(await press(ok(bad)), { refused: { state: 'no_answer', message: NO_ANSWER } });
    it.list.ended();
    assert.deepEqual([it.list.busy, it.list.failed], [null, null]);
  }
  const { refused } = await press(no('unavailable', 'Kitden cannot update this gist.'));
  it.list.ended({ refused });
  assert.deepEqual([it.list.busy, it.list.failed.message, names(it)], [null, 'Kitden cannot update this gist.', ['B', 'A']]);
  const { kit } = await press(ok(good));
  assert.deepEqual(kit, good);
  // The card is still the page's: no read starts.
  const asked = it.asks.length;
  await it.list.read();
  assert.deepEqual([it.asks.length, it.list.busy], [asked, ID]);
  const { shows } = it;
  it.list.ended({ kit });
  assert.deepEqual([it.list.kits[0], names(it), it.list.busy, it.list.failed, it.shows], [row(ID, 'A2', '2026-12-25T10:00:00Z'), ['A2', 'B'], null, null, shows + 1]);
});

test('the sign-in command is copied, or the page is told that it was not', async () => {
  const it = make();
  assert.equal(await it.list.copyCommand(), false);
  it.list.read();
  await it.reply(no('sign_in', 'Not signed in.', { help: 'gh auth login' }));
  assert.equal(await it.list.copyCommand(), true);
  assert.deepEqual([it.copied, it.list.note], [['gh auth login'], 'Run this in your terminal, then try again.']);
  for (const refuses of [() => Promise.reject(new Error('no')), () => { throw new TypeError('no clipboard'); }]) {
    it.clipboard = refuses;
    assert.equal(await it.list.copyCommand(), false);
    assert.equal(it.list.note, 'Could not copy');
  }
  // A copy that ends after the next press says nothing.
  let end;
  it.clipboard = () => new Promise((resolve) => { end = resolve; });
  const copying = it.list.copyCommand();
  it.list.read();
  assert.equal(it.list.note, null);
  end();
  await copying;
  assert.equal(it.list.note, null);
  await it.reply(mine([]));
});
