import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';

// store.js needs only these from a browser; fetch answers from the maps below.
globalThis.matchMedia = () => ({ matches: false });
// A place change draws through `transition`, which scrolls #content to the top.
globalThis.document = { getElementById: () => ({}) };
let answers = {};
let failing = null;
const asked = []; // every url read, in order
globalThis.fetch = async (url) => {
  asked.push(url);
  if (url === failing) throw new Error(`${url}: offline`);
  const body = url === '/api/projects' ? (answers['/api/projects'] ?? [{ id: 'a' }, { id: 'b' }]) : (answers[url] ?? {});
  return { ok: true, status: 200, json: async () => body };
};
function fetchAnswers(map) { answers = map; failing = null; }
function fetchFails(url) { failing = url; }
const ALL_OK = {};

const { arrival, compareNow, comparePair, current, currentError, data, dropChat, foldedInto, followHash, freshness, go, goTo, hashFor, isOldAddress, loadChats, loadCompare, loadContext, loadLibraryMap, loadMap, parseHash, parseSel, projectGone, readForSearch, readLibraryMap, reload, retry, samePlace, searchPlace, selFor, setCompare, setRenderer, setState, setSwitcher, setTask, state, switchProject, takeArrival, toolSel, viewMode } = await import('../../src/kitden/web/static/js/store.js');

beforeEach(() => { state.project = ''; });

test('a failed read for a new project never shows the old project', async () => {
  fetchAnswers({ '/api/map?project=a': { rows: ['a-row'] } });
  state.project = 'a'; await reload();
  assert.equal(current('map').rows[0], 'a-row');
  fetchFails('/api/map?project=b');
  state.project = 'b'; await reload();
  assert.equal(current('map'), null);
  assert.ok(data.errors.map);
});

test('the last good read time moves only when every read worked', async () => {
  fetchAnswers(ALL_OK); await reload();
  const good = freshness.lastGoodRead;
  assert.ok(good);
  fetchFails('/api/overview'); await reload();
  assert.equal(freshness.lastGoodRead, good);
  assert.equal(freshness.lastReadFailed, true);
});

test('a Retry that works clears the rail note; one that fails keeps it and the old time', async () => {
  let drawn = 0;
  setRenderer(() => { drawn += 1; });
  fetchAnswers(ALL_OK); await reload();
  const good = freshness.lastGoodRead;
  fetchFails('/api/map'); await reload();
  await retry();
  assert.equal(freshness.lastReadFailed, true);
  assert.equal(freshness.lastGoodRead, good);
  fetchAnswers(ALL_OK);
  await retry();
  assert.equal(freshness.lastReadFailed, false);
  assert.ok(freshness.lastGoodRead >= good);
  assert.equal(data.errors.map, undefined);
  assert.equal(drawn, 2);
  setRenderer(() => {});
});

test('an answer for a project no longer shown is dropped', async () => {
  fetchAnswers({ '/api/map?project=b': { rows: ['b-row'] } });
  state.project = 'b'; await reload();
  state.project = 'a';
  const late = loadMap();
  state.project = 'b';
  await late;
  assert.equal(current('map').rows[0], 'b-row');

  fetchFails('/api/map?project=a');
  state.project = 'a';
  const lateFailure = loadMap();
  state.project = 'b';
  await lateFailure;
  assert.equal(data.errors.map, undefined);
});

test('an error for one project is not an error for the next one', async () => {
  fetchFails('/api/map?project=a');
  state.project = 'a'; await reload();
  assert.ok(currentError('map'));
  state.project = 'b';
  const pending = loadMap();
  assert.equal(currentError('map'), null);
  await pending;
  assert.equal(currentError('map'), null);
});

test('a project no longer on the list stays picked and is said', async () => {
  fetchAnswers(ALL_OK);
  asked.length = 0;
  state.project = 'gone';
  await reload();
  assert.equal(state.project, 'gone');
  assert.equal(projectGone(), true);
  assert.ok(!asked.some((url) => url.includes('project=gone')));
  assert.ok(asked.includes('/api/setup-server'));
  // Nothing read earlier for it shows either.
  assert.equal(current('overview'), null);
  state.project = 'a';
  assert.equal(projectGone(), false);
});

test('a link with a folded project opens the row it folded into', async () => {
  const rows = [{ id: 'main', folded: ['wt'] }];
  fetchAnswers({ '/api/projects': rows });
  const entries = [];
  globalThis.history = { pushState: (_, __, hash) => entries.push(['push', hash]), replaceState: (_, __, hash) => entries.push(['replace', hash]) };
  try {
    asked.length = 0;
    state.project = 'wt';
    await reload();
    assert.equal(state.project, 'main');
    assert.equal(projectGone(), false);
    assert.ok(!asked.some((url) => url.includes('project=wt')));
    // The address is replaced, so Back does not return to the folded id.
    assert.deepEqual(entries.map(([how]) => how), ['replace']);
    assert.ok(entries[0][1].includes('project=main'));
  } finally {
    delete globalThis.history;
  }
  assert.equal(foldedInto(rows, 'wt'), 'main');
  assert.equal(foldedInto(rows, 'x'), null);
  assert.equal(foldedInto(rows, ''), null);
});

test('parseSel takes only kind:name', () => {
  assert.deepEqual(parseSel('mcp_server:github'), { kind: 'mcp_server', name: 'github' });
  assert.deepEqual(parseSel('mcp_server:a:b'), { kind: 'mcp_server', name: 'a:b' });
  // A server's entry outside the gateway, when the gateway holds one of the same name too.
  assert.deepEqual(parseSel('direct:pencil'), { kind: 'direct', name: 'pencil' });
  for (const bad of [null, '', 'nope', 'mcp_server:', 'wizard:x', ':github']) assert.equal(parseSel(bad), null);
  // The Library map's own names: a part of a plugin, and a skill built into Codex.
  for (const x of [{ kind: 'part', name: 'superpowers@demo-market/commands/ship' }, { kind: 'built_in', name: 'tidy' }]) assert.deepEqual(parseSel(selFor(x)), x);
  assert.equal(selFor(null), '');
  assert.equal(selFor({ kind: 'skill', name: 'tidy' }), 'skill:tidy');
});

test('every place writes the selection and the project into the address', () => {
  const s = { ...parseHash('#gateway?project=a&sel=mcp_server%3Agithub') };
  assert.deepEqual(s.selected, { kind: 'mcp_server', name: 'github' });
  assert.equal(hashFor(s), '#gateway?project=a&sel=mcp_server%3Agithub');
  assert.equal(hashFor({ ...s, view: 'library', kind: 'plugin', show: 'mine', mode: 'list' }), '#library?kind=plugin&view=list&project=a&sel=mcp_server%3Agithub');
  // With no view the first tab is left out: a kind with no view is an old address.
  assert.equal(hashFor({ ...s, view: 'library', kind: 'plugin', show: 'mine' }), '#library?project=a&sel=mcp_server%3Agithub');
});

test('an arrival opens once', () => {
  goTo('library', { kind: 'skill', name: 'tidy' });
  assert.equal(state.kind, 'plugin'); // a skill is on Plugins and skills
  assert.deepEqual(takeArrival(), { kind: 'skill', name: 'tidy' });
  assert.equal(takeArrival(), null);
});

test('a plain place change opens no selection', () => {
  // From the List: only the map lets its item go.
  goTo('library', { kind: 'skill', name: 'tidy' }, { mode: 'list' });
  go('overview');
  go('library', { kind: 'mcp_server' });
  assert.equal(takeArrival(), null);
  assert.deepEqual(state.selected, { kind: 'skill', name: 'tidy' }); // it stays for the next page
});

test('the view choice stays in the address, and the map opens first at any size', () => {
  assert.equal(parseHash('#gateway?view=list').mode, 'list');
  assert.equal(parseHash('#gateway?view=nope').mode, '');
  // Only the Gateway and the Library have a Map and a List.
  assert.equal(parseHash('#overview?view=map').mode, '');
  assert.equal(hashFor({ ...state, view: 'gateway', mode: 'map', project: '', q: '', selected: null }), '#gateway?view=map');
  assert.equal(hashFor({ ...state, view: 'overview', mode: 'map', project: '', q: '', selected: null }), '#overview');
  // With no choice in the address a page opens on its map, at any size.
  assert.equal(viewMode({ mode: '' }), 'map'); assert.equal(viewMode({ mode: '' }, 157), 'map'); assert.equal(viewMode({ mode: 'list' }), 'list');
  assert.deepEqual(toolSel('github/push/files'), { server: 'github', tool: 'push/files' });
  assert.equal(toolSel('github'), null);
  assert.deepEqual(parseSel('tool:github/push_files'), { kind: 'tool', name: 'github/push_files' });
  assert.deepEqual(parseSel('group:outside'), { kind: 'group', name: 'outside' });
  assert.deepEqual(parseSel('client:codex'), { kind: 'client', name: 'codex' });
});

test('Back to another project on the Gateway waits for the read: the page draws then, in place', () => {
  const drawn = [];
  setRenderer(() => drawn.push(`${state.view} ${state.project}`));
  try {
    go('gateway');
    drawn.length = 0;
    // Another project on the Gateway: nothing is drawn before app.js has read it.
    const back = followHash('#gateway?project=a&sel=client%3Acodex');
    assert.deepEqual([back.same, back.newProject, back.inPlace], [false, true, true]);
    assert.deepEqual([state.project, drawn], ['a', []]);
    assert.deepEqual(state.selected, { kind: 'client', name: 'codex' });
    // Another place with another project draws at once, as before.
    const away = followHash('#overview?project=b');
    assert.deepEqual([away.newProject, away.inPlace], [true, false]);
    assert.deepEqual(drawn, ['overview b']);
  } finally {
    setRenderer(() => {});
    go('overview', { project: '', selected: null });
  }
});

test('old kind links land in their new place', () => {
  // MCP servers moved to the Gateway's List; hooks and marketplaces are on the Library's map; the
  // other kinds keep the List. Every kind lands on the Library's plugins and skills. An address
  // with a view is not old.
  assert.deepEqual([parseHash('#library?kind=mcp_server&sel=mcp_server%3Agithub')].map((s) => [s.view, s.mode, s.selected.name]), [['gateway', 'list', 'github']]);
  assert.deepEqual(['hook', 'marketplace', 'plugin', 'skill', 'instructions'].map((kind) => parseHash(`#library?kind=${kind}`).mode), ['map', 'map', 'list', 'list', 'list']);
  for (const kind of ['hook', 'marketplace', 'plugin', 'skill', 'instructions']) assert.equal(parseHash(`#library?kind=${kind}`).kind, 'plugin', kind);
  assert.equal(parseHash('#library?kind=mcp_server&view=map').view, 'library');
  assert.equal(parseHash('#library').mode, '');
  assert.equal(isOldAddress('#library?kind=skill'), true);
  assert.equal(isOldAddress('#library?kind=skill&view=list'), false);
  assert.equal(isOldAddress('#library'), false);
  assert.equal(isOldAddress('#map'), true);
  // What the page writes back reads back the same.
  for (const hash of ['#library', '#library?view=map', '#library?kind=plugin&view=list']) assert.equal(hashFor(parseHash(hash)), hash);
});

test('an old Instructions address opens the Library', () => {
  const plain = parseHash('#library?kind=instructions');
  assert.deepEqual([plain.view, plain.kind, plain.mode], ['library', 'plugin', 'list']);
  const map = parseHash('#library?kind=instructions&view=map');
  assert.deepEqual([map.view, map.kind, map.mode], ['library', 'plugin', 'map']);
  assert.equal(hashFor(map), '#library?view=map');
  const picked = parseHash('#library?sel=instructions:CLAUDE.md');
  assert.equal(picked.view, 'library');
  assert.equal(picked.selected, null);
});

test('Back switches Map and List, and a mode passed to go wins over the clear', () => {
  followHash('#gateway?view=map');
  assert.equal(state.mode, 'map');
  assert.equal(followHash('#gateway?view=map').same, true);
  // Only the view differs: Back is a change of state.
  const back = followHash('#gateway?view=list');
  assert.equal(back.same, false);
  assert.equal(state.mode, 'list');
  go('gateway', { q: 'docs' }); // the same place keeps it
  assert.equal(state.mode, 'list');
  // A switch adds a history entry, so Back has one to go back to; a search only replaces it.
  const entries = [];
  globalThis.history = { pushState: (_, __, hash) => entries.push(['push', hash]), replaceState: (_, __, hash) => entries.push(['replace', hash]) };
  go('gateway', { mode: 'map' });
  go('gateway', { q: 'files' });
  delete globalThis.history;
  assert.deepEqual(entries, [['push', '#gateway?view=map&q=docs'], ['replace', '#gateway?view=map&q=files']]);
  go('overview');
  assert.equal(state.mode, '');
  go('gateway', { mode: 'list' });
  assert.equal(state.mode, 'list');
  // A selection opens on the Library's map, or on its List when the link says so.
  goTo('library', { kind: 'skill', name: 'tidy' });
  assert.equal(state.mode, '');
  goTo('library', { kind: 'skill', name: 'tidy' }, { mode: 'list' });
  assert.equal(state.mode, 'list');
  goTo('gateway', { kind: 'tool', name: 'files/read_file' }, { mode: 'map' });
  assert.equal(state.mode, 'map');
  assert.deepEqual(takeArrival(), { kind: 'tool', name: 'files/read_file' });
});

test('switching a project writes a new address entry and runs the switcher once', async () => {
  const entries = [];
  globalThis.history = { pushState: (_, __, hash) => entries.push(['push', hash]), replaceState: (_, __, hash) => entries.push(['replace', hash]) };
  const order = [];
  setSwitcher(async () => { order.push(`switch ${state.project}`); });
  setRenderer(() => order.push('render'));
  try {
    go('overview');
    go('gateway'); // no Map or List choice in the address
    entries.length = 0;
    order.length = 0;
    state.selected = { kind: 'mcp_server', name: 'github' };
    await switchProject('a');
    assert.equal(state.project, 'a');
    assert.equal(state.selected, null);
    assert.deepEqual(entries, [['push', '#gateway?project=a']]);
    assert.deepEqual(order, ['switch a']);
    // The project that is picked already: nothing is written or read again.
    await switchProject('a');
    assert.equal(entries.length, 1);
    assert.deepEqual(order, ['switch a']);
    // A project asked for with goTo is switched to first; the selection and the place come after.
    const tool = { kind: 'tool', name: 'files/read_file' };
    order.length = 0;
    await goTo('library', tool, { project: 'b', mode: 'list' });
    assert.deepEqual(order, ['switch b', 'render']);
    assert.equal(state.project, 'b');
    assert.equal(state.view, 'library');
    assert.deepEqual(state.selected, tool);
    assert.deepEqual(takeArrival(), tool);
    // The same project, or none asked for: no switch.
    order.length = 0;
    await goTo('gateway', tool, { project: 'b' });
    await goTo('gateway', tool);
    assert.deepEqual(order, ['render', 'render']);
    // All projects is a project too: the empty id.
    order.length = 0;
    await goTo('gateway', null, { project: '' });
    assert.equal(state.project, '');
    assert.deepEqual(order, ['switch ', 'render']);
  } finally {
    delete globalThis.history;
    setSwitcher(async () => {});
    setRenderer(() => {});
  }
});

test("the Library's map is read only while the Library shows, and when it opens", async () => {
  const drawn = [];
  setRenderer(() => drawn.push(state.view));
  try {
    fetchAnswers({ '/api/library-map': { groups: ['g'] } });
    go('gateway');
    asked.length = 0;
    await reload();
    assert.ok(!asked.includes('/api/library-map'));
    // Opening the Library reads it, and draws the page again with the answer.
    drawn.length = 0;
    go('library');
    assert.deepEqual(drawn, ['library']);
    await new Promise((done) => setImmediate(done));
    // One read, of the one map: the Library has no other.
    assert.equal(asked.filter((url) => url === '/api/library-map').length, 1);
    assert.ok(!asked.some((url) => url.includes('instructions')));
    assert.deepEqual([current('libraryMap'), drawn], [{ groups: ['g'] }, ['library', 'library']]);
    // Back again with no reload since: nothing to read.
    go('gateway');
    asked.length = 0;
    go('library');
    await new Promise((done) => setImmediate(done));
    assert.ok(!asked.includes('/api/library-map'));
    // While it shows, a reload reads it.
    asked.length = 0;
    await reload();
    assert.ok(asked.includes('/api/library-map'));
    // A failed read there marks only the Library: another page's reload is no failure.
    fetchFails('/api/library-map');
    await reload();
    assert.equal(freshness.lastReadFailed, true);
    go('gateway');
    fetchAnswers(ALL_OK);
    await reload();
    assert.equal(freshness.lastReadFailed, false);
  } finally {
    setRenderer(() => {});
    go('overview', { project: '', selected: null });
  }
});

test('a failed map read is read again on the next open', async () => {
  setRenderer(() => {});
  try {
    fetchAnswers({ '/api/library-map': { groups: ['g'] } });
    go('library');
    await new Promise((done) => setImmediate(done));
    assert.equal(readLibraryMap(), null);
    // The reload while the Library shows fails: the old answer stays on the page, but is not fresh.
    fetchFails('/api/library-map');
    await reload();
    assert.deepEqual(current('libraryMap'), { groups: ['g'] });
    go('gateway');
    fetchAnswers({ '/api/library-map': { groups: ['h'] } });
    asked.length = 0;
    go('library');
    await new Promise((done) => setImmediate(done));
    assert.ok(asked.includes('/api/library-map'));
    assert.deepEqual(current('libraryMap'), { groups: ['h'] });
  } finally {
    go('overview', { project: '', selected: null });
  }
});

test('an older read never marks newer data fresh', async () => {
  setRenderer(() => {});
  const plain = globalThis.fetch;
  let release = () => {};
  const held = new Promise((done) => { release = done; });
  let early = false;
  // The first read of the map answers late.
  globalThis.fetch = (url, options) => {
    const answer = plain(url, options);
    if (url !== '/api/library-map' || !early) return answer;
    early = false;
    return held.then(() => answer);
  };
  try {
    fetchAnswers({ '/api/library-map': { groups: ['old'] } });
    go('library');
    await reload();
    early = true;
    const older = loadLibraryMap();
    // A newer reload fails while the older read waits; then the older read answers.
    fetchFails('/api/library-map');
    await reload();
    release();
    await older;
    assert.notEqual(readLibraryMap(), null);
    await readLibraryMap();
  } finally {
    globalThis.fetch = plain;
    go('overview', { project: '', selected: null });
  }
});

test('one search box: a search goes where something of that name is, the Gateway for a server', () => {
  // 02-R03: from the Overview, "filesystem" (a server) went to the Library and found nothing.
  const was = { libraryMap: data.libraryMap, gateway: data.gateway };
  try {
    data.libraryMap = { groups: [{ name: 'demo-market', items: [{ kind: 'plugin', name: 'superpowers', inside: { skills: ['brainstorming'] } }, { kind: 'skill', name: 'playwright' }] }] };
    data.gateway = { groups: { move: [{ name: 'filesystem' }], local: [{ name: 'playwright' }] }, gateways: [{ servers: [{ name: 'files', tool_list: [{ name: 'read_file' }] }] }] };
    Object.assign(data.scope, { libraryMap: state.project, gateway: state.project });
    // From a page with no search of its own: where the name is, the Library first.
    assert.equal(searchPlace('overview', 'filesystem'), 'gateway');
    assert.equal(searchPlace('context', 'read_file'), 'gateway');
    assert.equal(searchPlace('overview', 'playwright'), 'library');
    assert.equal(searchPlace('changes', 'brainstorm'), 'library');
    assert.equal(searchPlace('overview', 'nothing-here'), 'library');
    // A page that searches itself keeps the search while it finds something; with none there
    // and a match on the other, the search goes there.
    assert.equal(searchPlace('library', 'filesystem'), 'gateway');
    assert.equal(searchPlace('gateway', 'superpowers'), 'library');
    assert.equal(searchPlace('gateway', 'brainstorm'), 'library'); // a plugin's own skill
    assert.equal(searchPlace('gateway', 'playwright'), 'gateway');
    assert.equal(searchPlace('library', 'nothing-here'), 'library');
    assert.equal(searchPlace('gateway', ''), 'gateway');
    // Read for another project (Lantern on #239): it does not count, so the search stays.
    data.scope.gateway = 'other';
    assert.equal(searchPlace('library', 'filesystem'), 'library');
    data.scope.gateway = state.project;
    // Not read yet: the search stays.
    data.gateway = null;
    assert.equal(searchPlace('library', 'filesystem'), 'library');
  } finally {
    Object.assign(data, was);
  }
});

test('a search reads what it looks in, and joins the Library map read that runs', async () => {
  // Lantern on #239: a second Library map read undid the Library's own, which then never drew.
  const was = { view: state.view, libraryMap: data.libraryMap, gateway: data.gateway };
  try {
    Object.assign(data, { libraryMap: null, gateway: null });
    state.view = 'library';
    asked.length = 0;
    const own = readLibraryMap(); // the Library's own read, still running
    await readForSearch();
    await own;
    assert.ok(asked.some((url) => url.startsWith('/api/gateway-view')));
    assert.equal(asked.filter((url) => url.startsWith('/api/library-map')).length, 1);
  } finally {
    state.view = was.view;
    Object.assign(data, { libraryMap: was.libraryMap, gateway: was.gateway });
  }
});

// The chat menu's pick (chat-choice step 2): a look, kept only in the address, on Context only.
test('parseHash and hashFor keep chat on Context only', () => {
  const s = parseHash('#context?project=a&chat=3f6c-1&sel=client%3Acodex');
  assert.equal(s.chat, '3f6c-1');
  assert.equal(hashFor(s), '#context?project=a&chat=3f6c-1&sel=client%3Acodex');
  assert.equal(parseHash('#overview?chat=3f6c-1').chat, '');
  assert.equal(hashFor({ ...s, view: 'overview' }), '#overview?project=a&sel=client%3Acodex');
  assert.equal(parseHash('#context').chat, '');
});

test('a project switch drops the chat, and so does another place', async () => {
  const entries = [];
  globalThis.history = { pushState: (_, __, hash) => entries.push(['push', hash]), replaceState: (_, __, hash) => entries.push(['replace', hash]) };
  setSwitcher(async () => {});
  try {
    go('context');
    setState({ chat: 'c1' });
    await switchProject('a');
    assert.equal(state.chat, '');
    assert.deepEqual(entries.at(-1), ['push', '#context?project=a']);
    setState({ chat: 'c1' });
    go('overview');
    assert.equal(state.chat, '');
    go('context');
    assert.equal(hashFor(state), '#context?project=a');
  } finally {
    delete globalThis.history;
    go('overview', { project: '', selected: null });
  }
});

test('a new pick gets its own address entry; dropChat replaces the entry', () => {
  const entries = [];
  globalThis.history = { pushState: (_, __, hash) => entries.push(['push', hash]), replaceState: (_, __, hash) => entries.push(['replace', hash]) };
  try {
    go('context');
    entries.length = 0;
    setState({ chat: 'c1' });
    assert.deepEqual(entries, [['push', '#context?chat=c1']]);
    setState({ chat: 'c1' });
    assert.deepEqual(entries.at(-1), ['replace', '#context?chat=c1']);
    entries.length = 0;
    dropChat();
    assert.equal(state.chat, '');
    assert.deepEqual(entries, [['replace', '#context']]);
  } finally {
    delete globalThis.history;
    go('overview', { project: '', selected: null });
  }
});

test('followHash says newChat', () => {
  go('context');
  try {
    const picked = followHash('#context?chat=c1');
    assert.deepEqual([picked.same, picked.newChat, picked.newProject], [false, true, false]);
    assert.equal(state.chat, 'c1');
    assert.equal(followHash('#context?chat=c1').same, true);
    const back = followHash('#context');
    assert.deepEqual([back.same, back.newChat], [false, true]);
    assert.equal(state.chat, '');
  } finally {
    go('overview', { project: '', selected: null });
  }
});

test('Context sends the pick, and the menu reads its rows for the project and the client', async () => {
  fetchAnswers({ '/api/chats?project=a&client=codex': { chats: [{ id: 'x' }] } });
  go('context', { project: 'a' });
  try {
    setState({ chat: 'c1' });
    asked.length = 0;
    await loadContext();
    assert.deepEqual(asked, ['/api/context?project=a&chat=c1']);
    // The page knows which chat its answer is for.
    assert.equal(data.contextChat, 'c1');
    assert.deepEqual(await loadChats('codex'), { chats: [{ id: 'x' }] });
  } finally {
    go('overview', { project: '', selected: null });
  }
});

// The two clients compared on the Library's map: kept in `compare` and the address, never in `sel`.
test('the pair is read from a Library address only, as two different clients', () => {
  const s = parseHash('#library?compare=claude_code,codex');
  assert.equal(s.compare, 'claude_code,codex');
  assert.equal(s.selected, null);
  assert.equal(hashFor(s), '#library?compare=claude_code,codex');
  // The List compares nothing.
  for (const bad of ['#library?compare=codex', '#library?compare=codex,codex', '#library?compare=codex,nobody', '#gateway?compare=claude_code,codex', '#library?view=list&compare=claude_code,codex']) {
    assert.equal(parseHash(bad).compare, '', bad);
  }
  assert.equal(hashFor({ ...s, view: 'gateway' }), '#gateway');
});

test('setCompare writes the pair in the order picked, with no new address entry', () => {
  const entries = [];
  globalThis.history = { pushState: (_, __, hash) => entries.push(['push', hash]), replaceState: (_, __, hash) => entries.push(['replace', hash]) };
  try {
    go('library');
    entries.length = 0;
    setCompare(['client:codex', 'client:cursor']);
    assert.equal(state.compare, 'codex,cursor');
    assert.deepEqual(comparePair(), ['client:codex', 'client:cursor']);
    assert.deepEqual(entries, [['replace', '#library?compare=codex,cursor']]);
    setCompare(null);
    assert.equal(state.compare, '');
    assert.equal(comparePair(), null);
    assert.deepEqual(entries.at(-1), ['replace', '#library']);
  } finally {
    delete globalThis.history;
    go('overview', { project: '', selected: null });
  }
});

test('a project switch keeps the pair, leaving the Library clears it, Back brings it back', async () => {
  setSwitcher(async () => {});
  try {
    go('library');
    setCompare(['client:claude_code', 'client:codex']);
    await switchProject('a');
    assert.equal(state.compare, 'claude_code,codex');
    assert.equal(hashFor(state), '#library?project=a&compare=claude_code,codex');
    go('gateway');
    assert.equal(state.compare, '');
    const back = followHash('#library?project=a&compare=claude_code,codex');
    assert.equal(back.same, false);
    assert.equal(state.compare, 'claude_code,codex');
    assert.equal(followHash('#library?project=a').same, false);
    assert.equal(state.compare, '');
  } finally {
    go('overview', { project: '', selected: null });
  }
});

test('loadCompare asks for the pair once, and again after a reload began', async () => {
  const was = data.clients;
  try {
    data.clients = [{ id: 'claude_code' }, { id: 'codex' }, { id: 'cursor' }];
    fetchAnswers({ '/api/library-list?show=diff&hidden=cursor&pair=1': { rows: ['first'] }, '/api/library-list?show=diff&project=a&hidden=cursor&pair=1': { rows: ['a'] } });
    go('library');
    setCompare(['client:claude_code', 'client:codex']);
    asked.length = 0;
    assert.equal(compareNow(), null);
    assert.deepEqual(await loadCompare(), { rows: ['first'] });
    assert.deepEqual(await loadCompare(), { rows: ['first'] });
    assert.deepEqual(asked, ['/api/library-list?show=diff&hidden=cursor&pair=1']);
    assert.deepEqual(compareNow(), { rows: ['first'] });
    // A reload began: the next call asks again, and the old answer shows until the new one is in.
    freshness.reloadStartedAt = performance.now();
    fetchAnswers({ '/api/library-list?show=diff&hidden=cursor&pair=1': { rows: ['second'] } });
    const again = loadCompare();
    assert.deepEqual(compareNow(), { rows: ['first'] });
    assert.deepEqual(await again, { rows: ['second'] });
    assert.deepEqual(compareNow(), { rows: ['second'] });
    assert.equal(asked.length, 2);
    // A project picked goes with the question; the answer for another project is not shown.
    state.project = 'a';
    assert.equal(compareNow(), null);
    fetchAnswers({ '/api/library-list?show=diff&project=a&hidden=cursor&pair=1': { rows: ['a'] } });
    assert.deepEqual(await loadCompare(), { rows: ['a'] });
    assert.equal(asked.at(-1), '/api/library-list?show=diff&project=a&hidden=cursor&pair=1');
  } finally {
    data.clients = was;
    setCompare(null);
    go('overview', { project: '', selected: null });
  }
});

test('an answer that comes after the pair changed resolves null and is not kept', async () => {
  const was = data.clients;
  const plain = globalThis.fetch;
  let release = () => {};
  const held = new Promise((done) => { release = done; });
  globalThis.fetch = (url, options) => held.then(() => plain(url, options));
  try {
    data.clients = [{ id: 'claude_code' }, { id: 'codex' }, { id: 'cursor' }];
    fetchAnswers({ '/api/library-list?show=diff&hidden=claude_code&pair=1': { rows: ['late'] } });
    go('library');
    setCompare(['client:codex', 'client:cursor']);
    const late = loadCompare();
    setCompare(['client:claude_code', 'client:codex']);
    release();
    assert.equal(await late, null);
    setCompare(['client:codex', 'client:cursor']);
    assert.equal(compareNow(), null);
  } finally {
    globalThis.fetch = plain;
    data.clients = was;
    setCompare(null);
    go('overview', { project: '', selected: null });
  }
});

test('before the clients are read, loadCompare asks nothing and keeps nothing', async () => {
  const was = data.clients;
  try {
    data.clients = null;
    fetchAnswers({ '/api/library-list?show=diff&pair=1': { rows: ['every client'] } });
    go('library');
    setCompare(['client:claude_code', 'client:codex']);
    asked.length = 0;
    assert.equal(await loadCompare(), null);
    assert.deepEqual(asked, []);
    assert.equal(compareNow(), null);
    // Once they are in, it asks with the other clients left out.
    data.clients = [{ id: 'claude_code' }, { id: 'codex' }, { id: 'cursor' }];
    fetchAnswers({ '/api/library-list?show=diff&hidden=cursor&pair=1': { rows: ['pair'] } });
    assert.deepEqual(await loadCompare(), { rows: ['pair'] });
    assert.deepEqual(asked, ['/api/library-list?show=diff&hidden=cursor&pair=1']);
  } finally {
    data.clients = was;
    setCompare(null);
    go('overview', { project: '', selected: null });
  }
});

// The kind of work the Library's map is filtered to: kept in `task` and the address, before `compare`.
test('the task is read from a Library map address only, as a known id', () => {
  const s = parseHash('#library?task=ui-design');
  assert.equal(s.task, 'ui-design');
  assert.equal(s.selected, null);
  assert.equal(hashFor(s), '#library?task=ui-design');
  for (const bad of ['#library?task=nothing', '#library?view=list&task=docs', '#gateway?task=docs', '#library']) {
    assert.equal(parseHash(bad).task, '', bad);
  }
  assert.equal(hashFor({ ...s, view: 'gateway' }), '#gateway');
  assert.equal(parseHash('#library?task=other').task, 'other');
  assert.equal(hashFor(parseHash('#library?task=other')), '#library?task=other');
  assert.equal(parseHash('#library?view=list&task=other').task, '');
  const both = parseHash('#library?compare=claude_code,codex&task=docs');
  assert.equal(both.task, 'docs');
  assert.equal(both.compare, 'claude_code,codex');
  assert.equal(hashFor(both), '#library?task=docs&compare=claude_code,codex');
  assert.equal(hashFor(parseHash('#library?project=a&task=testing')), '#library?project=a&task=testing');
});

test('setTask writes the task with no new address entry, and an unknown id is none', () => {
  const entries = [];
  globalThis.history = { pushState: (_, __, hash) => entries.push(['push', hash]), replaceState: (_, __, hash) => entries.push(['replace', hash]) };
  try {
    go('library');
    entries.length = 0;
    setTask('docs');
    assert.equal(state.task, 'docs');
    assert.deepEqual(entries, [['replace', '#library?task=docs']]);
    setTask(null);
    assert.equal(state.task, '');
    assert.deepEqual(entries.at(-1), ['replace', '#library']);
    setTask('other');
    assert.equal(state.task, 'other');
    assert.deepEqual(entries.at(-1), ['replace', '#library?task=other']);
    setTask('nothing');
    assert.equal(state.task, '');
    setTask('docs');
    setTask('');
    assert.equal(state.task, '');
  } finally {
    delete globalThis.history;
    go('overview', { project: '', selected: null });
  }
});

test('a project switch keeps the task, leaving the Library clears it, Back brings it back', async () => {
  setSwitcher(async () => {});
  try {
    go('library');
    setTask('automation');
    await switchProject('a');
    assert.equal(state.task, 'automation');
    assert.equal(hashFor(state), '#library?project=a&task=automation');
    go('gateway');
    assert.equal(state.task, '');
    followHash('#library?project=a&task=automation');
    assert.equal(state.task, 'automation');
    assert.equal(followHash('#library?project=a').same, false);
    assert.equal(state.task, '');
  } finally {
    go('overview', { project: '', selected: null });
  }
});

test('the List keeps no task: it is not written, and a switch to the List clears it', () => {
  const s = parseHash('#library?task=docs');
  assert.equal(hashFor({ ...s, mode: 'list' }).includes('task='), false);
  globalThis.history = { pushState: () => {}, replaceState: () => {} };
  try {
    go('library', { mode: 'map' });
    setTask('docs');
    go('library', { mode: 'list' });
    assert.equal(state.task, '');
    assert.equal(hashFor(state).includes('task='), false);
    go('library', { mode: 'map' });
    assert.equal(state.task, '');
  } finally {
    delete globalThis.history;
    go('overview', { project: '', selected: null });
  }
});

// An item has a name in the address only while no pair and no task is on.
test('an item is not named beside a pair or a task', () => {
  const tidy = { kind: 'skill', name: 'tidy' };
  for (const [more, compare, task] of [['compare=claude_code,codex', 'claude_code,codex', ''], ['task=docs', '', 'docs']]) {
    for (const place of ['#library?', '#library?view=map&']) {
      const address = `${place}sel=skill:tidy&${more}`;
      const s = parseHash(address);
      assert.deepEqual([s.selected, s.compare, s.task], [null, compare, task], address);
      assert.equal(isOldAddress(address), true, address);
      // The short form the page writes is not old.
      assert.equal(isOldAddress(hashFor(s)), false, address);
    }
    const onList = `#library?view=list&sel=skill:tidy&${more}`;
    assert.deepEqual(parseHash(onList).selected, tidy, onList);
    assert.equal(isOldAddress(onList), false, onList);
  }
  for (const wrong of ['compare=claude_code', 'compare=codex,codex', 'compare=codex,nobody', 'task=nothing']) {
    const address = `#library?sel=skill:tidy&${wrong}`;
    assert.deepEqual(parseHash(address).selected, tidy, address);
    assert.equal(isOldAddress(address), false, address);
  }
});

test('a pair or a task that comes takes the item out of the address, also one that waits', () => {
  const entries = [];
  globalThis.history = { pushState: (_, __, hash) => entries.push(['push', hash]), replaceState: (_, __, hash) => entries.push(['replace', hash]) };
  const tidy = { kind: 'skill', name: 'tidy' };
  const wait = () => {
    Object.assign(state, { selected: tidy, compare: '', task: '' });
    arrival.pending = true;
    entries.length = 0;
  };
  try {
    go('library');
    for (const [set, address] of [[() => setCompare(['client:claude_code', 'client:codex']), '#library?compare=claude_code,codex'], [() => setTask('docs'), '#library?task=docs']]) {
      wait();
      set();
      assert.deepEqual([state.selected, arrival.pending], [null, false], address);
      assert.deepEqual(entries, [['replace', address]]);
    }
    for (const set of [() => setCompare(null), () => setCompare(['client:codex', 'client:codex']), () => setTask(''), () => setTask('nothing')]) {
      wait();
      set();
      assert.deepEqual([state.selected, arrival.pending], [tidy, true], String(set));
      assert.deepEqual(entries, [['replace', '#library?sel=skill%3Atidy']], String(set));
    }
  } finally {
    delete globalThis.history;
    go('overview', { project: '', selected: null, compare: '', task: '' });
  }
});

test('`before` hears another address first, with the old state still there', () => {
  const heard = [];
  const before = (next) => heard.push([selFor(state.selected), selFor(next.selected), next.project]);
  try {
    go('library', { project: '', selected: { kind: 'skill', name: 'tidy' }, mode: '' });
    followHash('#library?project=a&sel=client:codex', { before });
    assert.deepEqual(heard, [['skill:tidy', 'client:codex', 'a']]);
    assert.deepEqual([selFor(state.selected), state.project], ['client:codex', 'a']);
    // The address shown already, and one that is not a page.
    followHash('#library?project=a&sel=client:codex', { before });
    followHash('#main', { before });
    assert.equal(heard.length, 1);
  } finally {
    go('overview', { project: '', selected: null });
  }
});

test('the same place: every field but the search words, and no view is the Map', () => {
  try {
    followHash('#library?project=a&sel=skill:tidy');
    for (const same of ['#library?project=a&sel=skill:tidy', '#library?view=map&project=a&sel=skill:tidy', '#library?project=a&q=words&sel=skill:tidy']) assert.equal(samePlace(parseHash(same)), true, same);
    for (const other of ['#context?project=a&sel=skill:tidy', '#library?sel=skill:tidy', '#library?project=a', '#library?project=a&sel=skill:other', '#library?project=a&sel=skill:tidy&attention=1',
      '#library?project=a&sel=skill:tidy&show=diff', '#library?view=list&project=a&sel=skill:tidy', '#library?project=a&compare=codex,cursor', '#library?project=a&task=docs']) assert.equal(samePlace(parseHash(other)), false, other);
    // followHash still takes the search words and the view as they are written.
    assert.equal(followHash('#library?view=map&project=a&sel=skill:tidy').same, false);
    assert.equal(followHash('#library?view=map&project=a&q=words&sel=skill:tidy').same, false);
  } finally {
    go('overview', { project: '', selected: null, q: '' });
  }
});

// `fn(entries)` on `address`, with an address bar that keeps what the page pushes and replaces.
function onAddress(address, fn) {
  const entries = [];
  followHash(address);
  globalThis.history = { pushState: (_, __, hash) => entries.push(['push', hash]), replaceState: (_, __, hash) => entries.push(['replace', hash]) };
  try {
    fn(entries);
  } finally {
    delete globalThis.history;
    go('overview', { project: '', selected: null });
  }
}

test("leaving the Library's map drops its item from the new entry only", () => {
  onAddress('#library?sel=client:codex', (entries) => {
    go('context');
    assert.equal(state.selected, null);
    // One new entry and nothing replaced: the entry left keeps its name.
    assert.deepEqual(entries, [['push', '#context']]);
  });
  onAddress('#library?sel=client:codex', (entries) => {
    goTo('context', { kind: 'client', name: 'cursor' });
    assert.deepEqual(entries, [['push', '#context?sel=client%3Acursor']]);
  });
  // The List carries its item on, as before.
  onAddress('#library?view=list&sel=skill:tidy', (entries) => {
    go('context');
    assert.deepEqual(entries, [['push', '#context?sel=skill%3Atidy']]);
  });
});

test("another page's item steps over the map", () => {
  const cursor = '#context?sel=client:cursor';
  onAddress(cursor, (entries) => {
    go('library');
    // A card pressed on the map writes its name; it stays the map's own.
    setState({ selected: { kind: 'client', name: 'codex' } });
    go('context');
    assert.deepEqual(entries, [['push', '#library'], ['replace', '#library?sel=client%3Acodex'], ['push', '#context?sel=client%3Acursor']]);
    assert.equal(arrival.pending, false); // it opens nothing
    // It is used up, and a visit from a page with no item keeps none.
    setState({ selected: null });
    go('library');
    go('context');
    assert.deepEqual(entries.slice(-2), [['push', '#library'], ['push', '#context']]);
  });
  // Back, then Forward to the map: a plain visit.
  onAddress(cursor, (entries) => {
    go('library');
    followHash(cursor);
    followHash('#library');
    go('context');
    assert.deepEqual(entries, [['push', '#library'], ['push', '#context']]);
  });
  // The link's own item wins.
  onAddress(cursor, (entries) => {
    go('library');
    goTo('context', { kind: 'client', name: 'codex' });
    assert.deepEqual(entries.at(-1), ['push', '#context?sel=client%3Acodex']);
  });
  // Another project picked on the map lets it go, as it does everywhere.
  onAddress(cursor, (entries) => {
    go('library');
    switchProject('a');
    go('context');
    assert.deepEqual(entries.at(-1), ['push', '#context?project=a']);
    state.project = '';
  });
  // Left by the List, the kept item is not there for a later visit.
  onAddress(cursor, (entries) => {
    go('library');
    go('library', { mode: 'list' });
    go('overview');
    go('library', { mode: 'list' });
    go('library', { mode: 'map' });
    go('context');
    assert.deepEqual(entries.at(-1), ['push', '#context']);
  });
});

test('a plain visit to the map brings no item', () => {
  onAddress('#context?sel=client:codex', (entries) => {
    go('library');
    assert.equal(state.selected, null);
    assert.deepEqual(entries, [['push', '#library']]);
  });
  onAddress('#context?sel=client:codex', (entries) => {
    goTo('library', { kind: 'skill', name: 'tidy' }, { mode: 'map' });
    assert.deepEqual(entries, [['push', '#library?view=map&sel=skill%3Atidy']]);
  });
});
