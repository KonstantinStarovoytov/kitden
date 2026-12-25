import assert from 'node:assert/strict';
import { test } from 'node:test';

// library.js needs only these from a browser to load. The stub element knows classes,
// attributes, children and listeners.
globalThis.matchMedia = () => ({ matches: false });
delete globalThis.navigator;
function element(tag) {
  const node = {
    tag, className: '', textContent: '', title: '', children: [], attributes: {}, dataset: {},
    classList: {
      contains: (name) => node.className.split(' ').includes(name),
      add: (name) => { if (!node.classList.contains(name)) node.className = `${node.className} ${name}`.trim(); },
      remove: (name) => { node.className = node.className.split(' ').filter((c) => c !== name).join(' '); },
    },
    append(...nodes) { node.children.push(...nodes); },
    setAttribute(name, value) { node.attributes[name] = value; },
    getAttribute: (name) => node.attributes[name] ?? null,
    listeners: {},
    addEventListener(type, fn) { (node.listeners[type] ||= []).push(fn); },
  };
  return node;
}
globalThis.document = { createElement: element, querySelector: () => null, querySelectorAll: () => [] };
// Each request waits until the test answers it, so a test decides which answer comes first.
const requests = [];
globalThis.fetch = (url) => new Promise((resolve) => {
  requests.push({ url, answer: (body, ok = true) => resolve({ ok, status: ok ? 200 : 500, json: async () => body }) });
});
const { linkPress, listSkill, loadLibrary, noClients, raceSlow, readyLibrary } = await import('../../src/kitden/web/static/js/library.js');
const { data, freshness, loadShared, state, visits } = await import('../../src/kitden/web/static/js/store.js');
const later = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const PLAIN_URL = '/api/library-list?kind=plugin&show=mine';
// An answer with one skill of this name.
const rowsWith = (name) => ({ groups: [{ key: 'skills', name: 'Your skills', kind: 'skills', items: [{ id: name, kind: 'skill', name, tasks: [] }] }] });
const has = (name) => Boolean(listSkill(`item:${name}`));
const listAsks = () => requests.filter((r) => r.url.startsWith('/api/library-list'));
// The page `view` for All projects, with a reload that began just now and nothing asked since.
function opened(view) {
  Object.assign(state, { view, project: '', q: '', selected: null });
  freshness.reloadStartedAt = performance.now();
  requests.length = 0;
}

test('no clients: the page says what Kitden looks for, the folders and the demo behind Details', () => {
  assert.deepEqual(noClients().children.map((c) => c.textContent), ['Kitden found no AI coding clients.', 'It looks for Claude Code, Codex and Cursor.', 'Details', 'Choose clients…']);
  assert.equal(noClients().className, 'empty');
});

test('an older answer never replaces a newer one for the same list', async () => {
  opened('library');
  const older = loadLibrary();
  await later(2);
  // A rescan: the first request is now old, so the page asks again.
  freshness.reloadStartedAt = performance.now();
  const newer = loadLibrary();
  assert.deepEqual(requests.map((r) => r.url), [PLAIN_URL, PLAIN_URL]);
  requests[1].answer(rowsWith('new'));
  await newer;
  requests[0].answer(rowsWith('old'));
  await older;
  assert.deepEqual([has('new'), has('old')], [true, false]);
  // Nothing more to ask (a request starts at once).
  loadLibrary();
  assert.equal(requests.length, 2);
});

test('rows read before the Library shows are kept for it', async () => {
  opened('overview');
  state.q = 'x';
  // Off the Library a reload reads none; a link to it does.
  loadLibrary();
  assert.equal(requests.length, 0);
  const ready = readyLibrary();
  assert.deepEqual(listAsks().map((r) => r.url), [PLAIN_URL]);
  listAsks()[0].answer(rowsWith('tidy'));
  await ready;
  assert.equal(has('tidy'), true);
  // Another link, or showing the Library, asks nothing new.
  readyLibrary();
  Object.assign(state, { view: 'library', q: '' });
  loadLibrary();
  assert.equal(listAsks().length, 1);
  // The map read the link began ends too, so the next test asks for its own.
  for (const request of requests) if (request.url.startsWith('/api/library-map')) request.answer({ clients: [], groups: [] });
  await later(2);
  data.libraryMap = null;
});

test('rows that failed to come are not asked again until the next reload', async () => {
  opened('library');
  const first = loadLibrary();
  requests[0].answer({}, false);
  await first;
  await loadLibrary();
  assert.equal(requests.length, 1);
  await later(2);
  freshness.reloadStartedAt = performance.now();
  const next = loadLibrary();
  assert.equal(requests.length, 2);
  requests[1].answer(rowsWith('tidy'));
  await next;
  assert.equal(has('tidy'), true);
});

// The shared read (clients, projects, changes) answers with `projects`; a refresh starts the
// Library's read before that answer.
async function libraryReadsAfterShared(projects) {
  Object.assign(state, { view: 'library', project: 'gone', q: '' });
  data.projects = [{ id: 'gone', path: '/w/gone' }];
  freshness.reloadStartedAt = performance.now();
  requests.length = 0;
  const shared = loadShared();
  const rows = loadLibrary();
  assert.equal(requests.length, 3);
  for (const request of requests.slice()) request.answer(request.url === '/api/projects' ? projects : []);
  await shared;
  await later(2);
  const asked = requests.filter((r) => r.url.startsWith('/api/library')).map((r) => r.url);
  for (const request of requests.slice(3)) request.answer(rowsWith('tidy'));
  await rows;
  Object.assign(state, { view: 'overview', project: '' });
  Object.assign(data, { projects: null, clients: null, changes: null });
  return asked;
}

test('the Library reads nothing for a project that left the list', async () => {
  assert.deepEqual(await libraryReadsAfterShared([{ id: 'a', path: '/w/a' }]), []);
  assert.deepEqual(await libraryReadsAfterShared([{ id: 'gone', path: '/w/gone' }]), ['/api/library-list?project=gone&kind=plugin&show=mine']);
});

test('a quick answer is waited for; a slow one is not', async () => {
  assert.equal(await raceSlow(new Promise((done) => setTimeout(done, 5)), 100), true);
  assert.equal(await raceSlow(new Promise((done) => setTimeout(done, 200)), 20), false);
  assert.equal(await raceSlow(Promise.reject(new Error('no')), 100), true); // an error is an answer too
});

test('a link that waits is dropped when the person moves on', async () => {
  opened('overview');
  // Every read is held: nothing answers before the link's 300 ms.
  const began = performance.now();
  assert.equal(await readyLibrary(), true); // a slow read alone opens the page
  assert.ok(performance.now() - began >= 290);
  assert.ok(requests.some((r) => r.url.startsWith('/api/library-list')));
  assert.ok(requests.some((r) => r.url.startsWith('/api/library-map')));
  // Another page, also when they are back before the read ends.
  const away = readyLibrary();
  visits.n += 1;
  assert.equal(await away, false);
  // Another project on the same page.
  const switched = readyLibrary();
  state.project = 'b';
  assert.equal(await switched, false);
  state.project = '';
  // Another such link: only the newer one opens.
  assert.deepEqual(await Promise.all([readyLibrary(), readyLibrary()]), [false, true]);
  // A press that waits for something else first counts from the press.
  const still = linkPress();
  visits.n += 1;
  assert.equal(await readyLibrary(still), false);
  const older = linkPress();
  assert.deepEqual(await Promise.all([readyLibrary(), readyLibrary(older)]), [true, false]);
});
