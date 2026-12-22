import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { test } from 'node:test';

const { tipFor } = await import('../../src/kitden/web/static/js/tips.js');

const JS = new URL('../../src/kitden/web/static/js/', import.meta.url);
const source = readdirSync(JS).filter((f) => f.endsWith('.js')).map((f) => readFileSync(new URL(f, JS), 'utf8')).join('\n');

// Words that end in "…" but are not actions: a wait, a placeholder, a search box, a step of an update.
const NOT_ACTIONS = new Set(['Applying…', 'Bearer …', 'Checking the version…', 'Checking…', 'Comparing plugins and skills…', 'Downloading…', 'Find a project…', 'Installing…', 'Loading…', 'Reloading…', 'Restarting Kitden…', 'Search MCP servers…', 'Search plugins and skills…', 'Searching…', 'Still checking …', 'Waiting for browser…']);
// Actions whose label says it all: hover words would only repeat it.
const SAYS_IT_ALL = new Set(['Add…', 'Add to Codex…', 'Add to Claude Code or Codex…', 'Show…', 'Update…']);

test('every action label has hover words, or is known to say it all', () => {
  const labels = [...new Set([...source.matchAll(/"([A-Z][A-Za-z ,'/-]{2,40}…)"/g)].map((m) => m[1]))].filter((l) => !NOT_ACTIONS.has(l));
  assert.ok(labels.length > 30);
  assert.deepEqual(labels.filter((label) => !tipFor(label) && !SAYS_IT_ALL.has(label)), []);
});

test("Pick skills by task… says the Kit builder's words, no new ones", () => {
  assert.equal(tipFor('Pick skills by task…'), tipFor('Add 4 to Kit'));
});

test('hover words never repeat a plain label', () => {
  for (const label of ['Close', 'Done', 'Cancel', 'Cancel all', 'Details', 'More', 'Map', 'List', 'Remove', 'Preview', 'Sign in', 'Show all', 'Try again', 'Take it out', 'Add to Codex…']) {
    assert.equal(tipFor(label), null, label);
  }
});

test('labels built with a name get words that add something', () => {
  for (const label of [
    'Connect Cursor to the gateway…', 'Disconnect Codex from the gateway…', 'Move all 3…',
    'Move secrets to the Keychain…', 'Put back in Cursor…', 'Remove from Codex…', 'Set up in Cursor…',
    'Turn off in website…', 'Turn on search_docs in website…', 'Turn it on in Codex…', 'Turn off Figma in this project…',
    "Update neon's Kitden entry…", 'Follow website…', 'Apply', 'Apply all', 'Apply 3', 'Undo', 'Replace…', 'Sign out', 'Add access…',
  ]) assert.ok(tipFor(label), label);
});

test('the words say what the label leaves out', () => {
  assert.equal(tipFor('Move all 3…'), 'Moves every server outside the gateway that can move into it, in one change. Servers set up differently in two clients stay out until you keep one.');
  assert.equal(tipFor('Turn off in some projects…'), 'You pick the projects. Every other project keeps the shared rule, and new projects follow it too.');
  assert.equal(tipFor('Turn off in website…'), 'A rule for website only. The shared rule and other projects stay as they are.');
});

const { wordsOf } = await import('../../src/kitden/web/static/js/tips.js');

test('words already on screen are not shown again, unless they are cut off', () => {
  globalThis.getComputedStyle = () => ({ textOverflow: 'ellipsis' });
  const node = (text, title, cut = false) => ({
    title, textContent: text, dataset: {}, disabled: false, scrollWidth: 100, clientWidth: 100,
    removeAttribute(name) { if (name === 'title') this.title = ''; },
    getAttribute: () => null,
    querySelectorAll: () => [{ scrollWidth: cut ? 200 : 100, clientWidth: 100 }],
  });
  assert.equal(wordsOf(node('Add to Codex…', 'Add to Codex…')), null);
  assert.equal(wordsOf(node('Add to Codex…', 'Add to Codex…', true)), 'Add to Codex…');
  // A map block's title is its name, already shown beside its state.
  assert.equal(wordsOf(node('Kitden gateway On this computer 3 clients 7 servers', 'Kitden gateway')), null);
  assert.equal(wordsOf(node('reference-lang… 2 of 2 on', 'reference-langfuse-docs', true)), 'reference-langfuse-docs');
  assert.equal(wordsOf(node('Move all 3…', 'Move all 3…')), tipFor('Move all 3…'));
  assert.equal(wordsOf(node('', 'In preview. Press to take it out.')), 'In preview. Press to take it out.');
});

test('an icon whose name is written beside it gets no hover words', () => {
  const icon = {
    title: 'Kitden gateway', textContent: '', dataset: {}, disabled: false, scrollWidth: 24, clientWidth: 24,
    parentElement: { textContent: ' Kitden gateway 7 servers' },
    getAttribute: () => null, querySelectorAll: () => [],
  };
  assert.equal(wordsOf(icon), null);
  // Alone, as a client tile among others, its name is the hover words.
  assert.equal(wordsOf({ ...icon, parentElement: { textContent: '' } }), 'Kitden gateway');
});

test('the Kit place tip says what a Kit holds and that nothing is installed', () => {
  assert.equal(tipFor('Choose project and client…'), 'A Kit holds skills of one project and one client. Nothing is installed.');
});

test('the Kit builder tip: the bulk action and Review Kit gather skills and install nothing', () => {
  const words = 'Gathers skills for a Kit file. Nothing is installed.';
  for (const label of ['Add 4 to Kit', 'Add 2 more', 'All added', 'No skills to add', 'Review Kit']) assert.equal(tipFor(label), words, label);
  assert.equal(tipFor('Add 4 to the tray'), null);
});

// An icon button whose title is its spoken name ("Share setup…" in the Library's head): its
// name, then the label's own words; a name with no words (Add's) stays as it is.
const iconButton = (words) => ({
  title: words, textContent: '', dataset: {}, disabled: false, scrollWidth: 30, clientWidth: 30,
  parentElement: { textContent: ' Choose project Map List' },
  getAttribute: (name) => (name === 'aria-label' ? words : null), querySelectorAll: () => [],
});

test('an icon button named by its title says its name, then the words of the label', () => {
  assert.equal(wordsOf(iconButton('Share setup…')), `Share setup… ${tipFor('Share setup…')}`);
  assert.equal(wordsOf(iconButton('Add plugins, skills or servers from the catalogs')), 'Add plugins, skills or servers from the catalogs');
  assert.equal(wordsOf(iconButton('Filter')), 'Filter');
});

// startTips on a small page: elements with attributes, and the events it listens to.
function page() {
  const listeners = {};
  const make = (tag) => {
    const attributes = new Map();
    const node = {
      tagName: tag, dataset: {}, children: [], parentElement: null, textContent: '', hidden: false, disabled: false,
      scrollWidth: 30, clientWidth: 30, isConnected: true, style: {},
      classList: { add() {}, remove() {}, toggle() {} },
      get title() { return attributes.get('title') || ''; },
      set title(value) { attributes.set('title', String(value)); },
      get id() { return attributes.get('id') || ''; },
      set id(value) { attributes.set('id', String(value)); },
      setAttribute(name, value) { attributes.set(name, String(value)); },
      getAttribute: (name) => (attributes.has(name) ? attributes.get(name) : null),
      removeAttribute(name) { attributes.delete(name); },
      append(...nodes) { for (const n of nodes) { node.children.push(n); n.parentElement = node; } },
      contains: (other) => other === node,
      closest: () => node,
      matches: (selector) => selector === ':focus-visible',
      querySelectorAll: () => [],
      getBoundingClientRect: () => ({ top: 0, bottom: 28, left: 0, width: 30, height: 28 }),
    };
    return node;
  };
  const body = make('BODY');
  globalThis.document = { body, createElement: (tag) => make(tag.toUpperCase()) };
  globalThis.innerWidth = 1440;
  globalThis.innerHeight = 900;
  globalThis.addEventListener = (type, fn) => { listeners[type] = fn; };
  globalThis.getComputedStyle = () => ({ textOverflow: 'clip' });
  const root = { addEventListener: (type, fn) => { listeners[type] = fn; } };
  const fire = (type, target, more = {}) => listeners[type]({ target, ...more });
  const button = (name, words = name) => {
    const node = make('BUTTON');
    node.setAttribute('aria-label', name);
    node.title = words;
    body.append(node);
    return node;
  };
  return { root, fire, button, tip: () => body.children[0] };
}
const later = () => new Promise((done) => setTimeout(done, 5));

test('a tip adds its own id to what describes the element, and keeps the ids the element had', async () => {
  const { startTips } = await import('../../src/kitden/web/static/js/tips.js');
  const { root, fire, button, tip } = page();
  startTips(root);
  // The funnel with a kind on: the chip's name describes it; its tip says only its name.
  const funnel = button('Filter');
  funnel.setAttribute('aria-describedby', 'filter-kind');
  const share = button('Share setup…');
  for (const event of ['pointerover', 'focusin']) {
    fire(event, share, { pointerType: 'mouse' });
    if (event === 'pointerover') await new Promise((done) => setTimeout(done, 450)); else await later();
    assert.equal(tip().hidden, false, event);
    assert.equal(tip().textContent, `Share setup… ${tipFor('Share setup…')}`);
    assert.equal(share.getAttribute('aria-describedby'), 'tip', event);
    fire(event === 'pointerover' ? 'pointerout' : 'focusout', share, { relatedTarget: null });
    assert.equal(share.getAttribute('aria-describedby'), null, event);
  }
  fire('focusin', funnel);
  await later();
  // The tip shows for the eye, but a name heard twice is not: the kind on stays the description.
  assert.deepEqual([tip().hidden, tip().textContent], [false, 'Filter']);
  assert.equal(funnel.getAttribute('aria-describedby'), 'filter-kind');
  fire('focusout', funnel);
  assert.equal(funnel.getAttribute('aria-describedby'), 'filter-kind');
  // An element described by its own words keeps them beside the tip's.
  const own = button('Share setup…');
  own.setAttribute('aria-describedby', 'kit-note');
  fire('focusin', own);
  await later();
  assert.equal(own.getAttribute('aria-describedby'), 'kit-note tip');
  fire('focusout', own);
  assert.equal(own.getAttribute('aria-describedby'), 'kit-note');
});

test('a scroll takes a tip away only when it moves the element', async () => {
  const { startTips } = await import('../../src/kitden/web/static/js/tips.js');
  const { root, fire, button, tip } = page();
  startTips(root);
  const share = button('Share setup…');
  let top = 0;
  share.getBoundingClientRect = () => ({ top, bottom: top + 28, left: 0, width: 30, height: 28 });
  // While the tip waits to show, and once it shows.
  fire('focusin', share);
  fire('scroll', document);
  await later();
  assert.equal(tip().hidden, false);
  fire('scroll', document);
  assert.equal(tip().hidden, false);
  top = -40;
  fire('scroll', document);
  assert.equal(tip().hidden, true);
  fire('focusin', share);
  top = -80;
  fire('scroll', document);
  await later();
  assert.equal(tip().hidden, true);
});

test('a button shows no tip while its menu is open', async () => {
  const { startTips } = await import('../../src/kitden/web/static/js/tips.js');
  const { root, fire, button, tip } = page();
  startTips(root);
  const funnel = button('Filter');
  funnel.setAttribute('aria-haspopup', 'listbox');
  funnel.setAttribute('aria-expanded', 'true');
  fire('focusin', funnel);
  await later();
  assert.equal(tip().hidden, true);
  assert.equal(funnel.getAttribute('aria-describedby'), null);
  // Closed again, it shows.
  funnel.setAttribute('aria-expanded', 'false');
  fire('focusout', funnel);
  fire('focusin', funnel);
  await later();
  assert.equal(tip().hidden, false);
  fire('focusout', funnel);
  // An open group (a map block's count) opens no menu: its tip stays.
  const count = button('3 more', 'Show the 3 skills folded here');
  count.setAttribute('aria-expanded', 'true');
  fire('focusin', count);
  await later();
  assert.deepEqual([tip().hidden, tip().textContent], [false, 'Show the 3 skills folded here']);
});
