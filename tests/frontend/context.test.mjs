import assert from 'node:assert/strict';
import { test } from 'node:test';

// The pages need only these from a browser: a drawer and scrim for the panel, and a history with
// a real stack, so Back is the entry before (push adds after this one, replace overwrites it).
globalThis.matchMedia = () => ({ matches: false });
delete globalThis.navigator;
function node() {
  const classes = new Set();
  return {
    classList: {
      add: (name) => classes.add(name),
      remove: (name) => classes.delete(name),
      toggle: (name, on) => (on ? classes.add(name) : classes.delete(name)),
      contains: (name) => classes.has(name),
    },
    setAttribute() {}, removeAttribute() {}, replaceChildren() {}, focus() {}, contains: () => false,
  };
}
const nodes = { '#drawer': node(), '#scrim': node(), '#main': node(), '.shell': node() };
globalThis.document = {
  activeElement: null,
  createElement: () => ({}),
  getElementById: () => ({}),
  querySelector: (selector) => nodes[selector] ?? null,
  querySelectorAll: () => [],
  addEventListener() {},
};
const entries = ['#overview?project=a'];
let at = 0;
globalThis.history = {
  pushState: (_, __, url) => { entries.splice(at + 1, Infinity, url); at += 1; },
  replaceState: (_, __, url) => { entries[at] = url; },
};
const back = () => entries[(at -= 1)];
const rows = [{ key: 'row-github', kind: 'mcp_server', name: 'github', lookup: 'github' }];
// Every URL the pages ask for, so a test can say which reads happened.
const asked = [];
globalThis.fetch = async (url) => {
  asked.push(url);
  return { ok: true, status: 200, json: async () => (url.startsWith('/api/map') ? { rows } : {}) };
};
// The Library List's answer, with one skill (views/library.py library_list).
const tidy = { kind: 'skill', name: 'tidy' };
const answer = { groups: [{ key: 'skills', name: 'Your skills', kind: 'skills', items: [{ id: 'k-tidy', kind: 'skill', name: 'tidy', lookup: 'tidy', cells: {} }] }] };
const tidyRow = { id: 'item:k-tidy', sel: tidy };

const { data, followHash, goTo, parseHash, state, takeArrival } = await import('../../src/kitden/web/static/js/store.js');
const { arrivalIn, openRow } = await import('../../src/kitden/web/static/js/library.js');
const { targetSel } = await import('../../src/kitden/web/static/js/overview.js');
const { arrivalServer } = await import('../../src/kitden/web/static/js/gateway.js');
const { closePanel, isPanelOpen, openPanel } = await import('../../src/kitden/web/static/js/panel.js');
const { toolsWidth, toolsWords } = await import('../../src/kitden/web/static/js/context.js');

const github = { kind: 'mcp_server', name: 'github' };
const files = { kind: 'mcp_server', name: 'files' };
// The Gateway's model: files in the Kitden gateway, github outside it in Claude Code.
const model = {
  gateways: [{ kind: 'kitden', servers: [{ name: 'files' }] }],
  groups: { move: [{ name: 'github', clients: ['claude_code'], columns: ['claude_code'], items: ['g'], stays: null }], local: [], plugin: [] },
};

test('one project and one selection go from Overview to Library to Gateway, and Back returns', async () => {
  Object.assign(state, parseHash(entries[at]));
  goTo('library', targetSel({ view: 'map', kind: 'skill', name: 'tidy' }), { mode: 'list' });
  assert.equal(entries[at], '#library?kind=plugin&view=list&project=a&sel=skill%3Atidy');
  assert.equal(arrivalIn(answer), 'item:k-tidy'); // Details opens for this row
  openRow(tidyRow);
  assert.deepEqual(state.selected, tidy); // the row focus returns to
  assert.equal(entries.length, 2); // opening Details adds no history entry
  assert.equal(arrivalIn(answer), null); // a redraw keeps focus in Details
  // An MCP server's card opens the Gateway's List: the Library has no MCP servers.
  goTo('library', targetSel({ view: 'map', kind: 'mcp_server', name: 'github' }));
  assert.equal(entries[at], '#gateway?view=list&project=a&sel=mcp_server%3Agithub');
  assert.deepEqual(await arrivalServer(model), { outside: model.groups.move[0], group: 'move' });
  assert.equal(followHash(back()).same, false); // Back
  assert.equal(state.view, 'library');
  assert.equal(state.project, 'a');
  assert.equal(arrivalIn(answer), 'item:k-tidy');
  // The address already shown changes nothing and opens nothing; #main is not a page.
  assert.equal(followHash(entries[at]).same, true);
  assert.equal(arrivalIn(answer), null);
  assert.equal(followHash('#main'), null);
  // Back to the first page, whose address has no place: the Overview.
  assert.equal(followHash('').same, false);
  assert.equal(state.view, 'overview');
});

test('a link to a Library item lands on the map, and Back brings the item again', () => {
  Object.assign(state, parseHash('#overview?project=a'));
  goTo('library', tidy);
  assert.equal(entries[at], '#library?project=a&sel=skill%3Atidy');
  assert.deepEqual(takeArrival(), tidy);
  // An MCP server still goes to the Gateway's List.
  goTo('library', github);
  assert.equal(entries[at], '#gateway?view=list&project=a&sel=mcp_server%3Agithub');
  followHash(back());
  assert.deepEqual([state.view, state.mode], ['library', '']);
  assert.deepEqual(takeArrival(), tidy);
  assert.equal(takeArrival(), null);
  followHash('#overview?project=a');
});

test('a skill of its own wins over a plugin\'s skill of the same name', async () => {
  // Round 4, B5 (#253 left it): the Overview's copies card for brainstorming opened superpowers'
  // skill, whose Details do not list the copies; the plugin's group comes first.
  const plugin = { id: 'p-sp', kind: 'plugin', name: 'superpowers', lookup: 'superpowers', cells: {}, parts: [{ key: 'skill', kind: 'skill', name: 'brainstorming', lookup: 'brainstorming' }] };
  const own = { id: 'k-bs', kind: 'skill', name: 'brainstorming', lookup: 'brainstorming', cells: {} };
  const both = { groups: [{ key: 'marketplace:m', name: 'm', kind: 'marketplace', items: [plugin] }, { key: 'skills', name: 'Your skills', kind: 'skills', items: [own] }] };
  goTo('library', { kind: 'skill', name: 'brainstorming' }, { mode: 'list' });
  assert.equal(arrivalIn(both), 'item:k-bs');
  // With no skill of its own, the plugin opens for its skill, as before.
  goTo('library', { kind: 'skill', name: 'brainstorming' }, { mode: 'list' });
  assert.equal(arrivalIn({ groups: [both.groups[0]] }), 'part:p-sp:skill:brainstorming');
});

test("the person's own pick wins over an arrival that comes late", async () => {
  // The rows come after the person opened another row: nothing opens again.
  goTo('library', tidy);
  openRow({ id: 'item:other', sel: { kind: 'skill', name: 'other' } });
  assert.equal(arrivalIn(answer), null);
  // A panel the person opened (a review, Details) drops the arrival, also once it is closed
  // with the selection kept (as a place change closes it).
  goTo('library', tidy);
  openPanel([]);
  closePanel({ focus: false, keepSelection: true });
  assert.equal(arrivalIn(answer), null);
  // An arrival while a panel is open (Back into the same page) never replaces it.
  openPanel([]);
  followHash('#library?kind=plugin&view=list&project=a&q=t&sel=skill%3Atidy');
  assert.equal(arrivalIn(answer), null);
  assert.equal(isPanelOpen(), true);
  closePanel({ focus: false });
});

test('a direct entry with the name of a held server opens its own row, not the held one', async () => {
  // files is in the Kitden gateway and, written back by an app, in Claude Code too.
  const both = { ...model, groups: { ...model.groups, local: [{ name: 'files', clients: ['claude_code'], columns: ['claude_code'], items: ['f'], stays: null }] } };
  goTo('gateway', files);
  assert.equal((await arrivalServer(both)).held.name, 'files');
  goTo('gateway', { kind: 'direct', name: 'files' });
  assert.deepEqual(await arrivalServer(both), { outside: both.groups.local[0], group: 'local' });
  // A name with no direct entry opens nothing.
  goTo('gateway', { kind: 'direct', name: 'github-x' });
  assert.equal(await arrivalServer(both), null);
});

test('the Gateway opens a held server in its own panel, and never over a panel', async () => {
  goTo('gateway', files);
  assert.equal((await arrivalServer(model)).held.name, 'files');
  // After "No gateway yet" the arrival waits; a panel the person opens drops it, and so does
  // saving a gateway (save() in gateway.js, pinned in test_page_words.py).
  goTo('gateway', files);
  openPanel([]);
  closePanel({ focus: false, keepSelection: true });
  assert.equal(await arrivalServer(model), null);
  // While a panel is open nothing opens.
  openPanel([]);
  followHash('#gateway?project=a&sel=mcp_server%3Afiles&q=x');
  assert.equal(await arrivalServer(model), null);
  closePanel({ focus: false });
});

test('the Gateway finds a server outside it in its own model, and never reads the map', async () => {
  asked.length = 0;
  data.scope.map = null;
  goTo('gateway', github);
  assert.equal((await arrivalServer(model)).outside.name, 'github');
  assert.ok(!asked.some((url) => url.startsWith('/api/map')), asked.join(' '));
  // A name the Gateway does not list stays in the address and opens nothing.
  goTo('gateway', { kind: 'mcp_server', name: 'gone' });
  assert.equal(await arrivalServer(model), null);
});

test('a selected tool opens its server, a client and a group are found in the list', async () => {
  goTo('gateway', { kind: 'tool', name: 'files/read_file' });
  assert.deepEqual(await arrivalServer(model), { held: model.gateways[0].servers[0], tool: 'read_file' });
  goTo('gateway', { kind: 'client', name: 'codex' });
  assert.deepEqual(await arrivalServer(model), { client: 'codex' });
  goTo('gateway', { kind: 'group', name: 'outside' });
  assert.deepEqual(await arrivalServer(model), { group: 'outside' });
  goTo('gateway', { kind: 'tool', name: 'tracker/list_issues' });
  assert.equal(await arrivalServer(model), null);
});

// What the last Claude Code chat sent for MCP tools (the card's `tools`), on the window strip.
const TOOLS = { names: { n: 369, chars: 12400 }, full: { n: 33, chars: 51300, start: 33, loaded: 0 }, chars: 63700, search: 'on', servers: [], failed: [] };

test('the fact names what was sent and leaves out what was not', () => {
  assert.equal(toolsWords(TOOLS), 'MCP tools: 369 names · 33 in full · 63,700 characters');
  assert.equal(toolsWords({ ...TOOLS, full: null, chars: 12400 }), 'MCP tools: 369 names · 12,400 characters');
  assert.equal(toolsWords({ ...TOOLS, names: null, chars: 51300 }), 'MCP tools: 33 in full · 51,300 characters');
  assert.equal(toolsWords({ ...TOOLS, full: { n: 0, chars: 0, start: 0, loaded: 0 }, chars: 12400 }), 'MCP tools: 369 names · 12,400 characters');
  assert.equal(toolsWords({ ...TOOLS, names: { n: 1, chars: 25 }, full: null, chars: 25 }), 'MCP tools: 1 name · 25 characters');
});

test('tool search off is said at the end of the fact', () => {
  const off = { names: null, full: { n: 212, chars: 148300, start: 212, loaded: 0 }, chars: 148300, search: 'off', servers: [], failed: [] };
  assert.equal(toolsWords(off), 'MCP tools: 212 in full · 148,300 characters · tool search off');
});

test('the piece keeps the scale of the skills piece', () => {
  assert.equal(toolsWidth(TOOLS, 30000), 2 * 63700 / 30000);   // about 4.25
  assert.equal(toolsWidth({ ...TOOLS, chars: 100 }, 30000), 0.5);
  assert.equal(toolsWidth({ ...TOOLS, chars: 900000 }, 30000), 40);
  assert.equal(toolsWidth(TOOLS, 0), 1);
});
