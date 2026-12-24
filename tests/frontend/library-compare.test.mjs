import assert from 'node:assert/strict';
import { test } from 'node:test';
import { compareTree, differing, keepTree, nextPair, pairCounts, pairWords } from '../../src/kitden/web/static/js/library-compare.js';

const CC = 'client:claude_code', CX = 'client:codex', CU = 'client:cursor';
const NAMES = { claude_code: 'Claude Code', codex: 'Codex', cursor: 'Cursor' };
const cell = (state) => ({ state });

test('a press on a second client makes a pair, and presses change it', () => {
  assert.deepEqual(nextPair(null, null, CC), { pair: null, selected: CC });
  assert.deepEqual(nextPair(null, CC, CX), { pair: [CC, CX], selected: null });
  // One of the two lets go; the other stays selected alone.
  assert.deepEqual(nextPair([CC, CX], null, CC), { pair: null, selected: CX });
  // A third takes the place of the one picked first.
  assert.deepEqual(nextPair([CC, CX], null, CU), { pair: [CX, CU], selected: null });
  // A card open inside the comparison is let go by a client press.
  assert.deepEqual(nextPair([CC, CX], 'item:a', CU), { pair: [CX, CU], selected: null });
  // The selected client pressed again lets go, as today.
  assert.deepEqual(nextPair(null, CC, CC), { pair: null, selected: null });
  // A selected card is not a client: the press selects the client.
  assert.deepEqual(nextPair(null, 'item:a', CX), { pair: null, selected: CX });
  // Nor is a link from a client.
  assert.deepEqual(nextPair(null, `${CC}>item:a`, CX), { pair: null, selected: CX });
});

test('a client that cannot be compared is selected alone and never joins a pair', () => {
  const pairs = (id) => id !== CU;
  assert.deepEqual(nextPair(null, CC, CU, pairs), { pair: null, selected: CU });
  assert.deepEqual(nextPair(null, CU, CC, pairs), { pair: null, selected: CC });
  assert.deepEqual(nextPair(null, CU, CU, pairs), { pair: null, selected: null });
  assert.deepEqual(nextPair([CC, CX], null, CU, pairs), { pair: null, selected: CU });
  assert.deepEqual(nextPair(null, CC, CX, pairs), { pair: [CC, CX], selected: null });
});

test('words only where a line cannot say it', () => {
  const pair = [CC, CX];
  const say = (cells, inside = false, review = {}) => pairWords({ cells, inside }, pair, NAMES, review);
  const other = 'Same name, another source.';
  assert.equal(say({ claude_code: cell('on'), codex: cell('none') }), null);
  assert.equal(say({ claude_code: cell('on'), codex: cell('off') }), 'Off in Codex');
  assert.equal(say({ claude_code: cell('unk'), codex: cell('on') }), 'Not known in Claude Code');
  // A review is the card's own word: the reply's cell alone says nothing.
  assert.equal(say({ claude_code: cell('review'), codex: cell('on') }, false, { claude_code: other }), 'Needs review in Claude Code');
  assert.equal(say({ claude_code: cell('review'), codex: cell('on') }), null);
  assert.equal(say({ claude_code: cell('on'), codex: cell('on') }, false, { codex: other, claude_code: other }), 'Needs review in Claude Code');
  // One client off and the other in review: the first of the pair is said.
  assert.equal(say({ claude_code: cell('off'), codex: cell('on') }, false, { codex: other }), 'Off in Claude Code');
  // The same client: the card's review wins over the cell of a reply that is older.
  assert.equal(say({ claude_code: cell('on'), codex: cell('off') }, false, { codex: other }), 'Needs review in Codex');
  assert.equal(say({ claude_code: cell('unk'), codex: cell('on') }, false, { claude_code: other }), 'Needs review in Claude Code');
  assert.equal(say({ claude_code: cell('off'), codex: cell('unk') }), 'Off in Claude Code');
  assert.equal(say({ claude_code: cell('on'), codex: cell('on') }, true), 'Differs inside');
});

// A small Library tree: three clients, two groups, four items (1 a plugin with a part, 2 and 3
// skill rows, 4 a hook row in the second group), each client's links of kind "on".
function makeModel() {
  const client = (id) => ({ id: `client:${id}`, column: 'clients', kind: 'client', name: NAMES[id], client: id });
  const item = (n, kind, group, row) => ({ id: `item:${n}`, column: 'plugins', parent: group, kind, name: `Item ${n}`, item: { id: String(n) }, ...(row ? { h: 30, label: { words: kind } } : { meta: '1 item' }) });
  return {
    columns: [{ id: 'clients' }, { id: 'plugins' }, { id: 'inside' }],
    blocks: [
      client('claude_code'), client('codex'), client('cursor'),
      { id: 'group:a', column: 'plugins', kind: 'group', name: 'A' },
      item(1, 'plugin', 'group:a', false),
      { id: 'part:1:skills:x', column: 'inside', parent: 'item:1', kind: 'part', name: 'x', label: { words: 'Skill' } },
      item(2, 'skill', 'group:a', true),
      { id: 'group:b', column: 'plugins', kind: 'group', name: 'B' },
      item(3, 'skill', 'group:b', true),
      item(4, 'hook', 'group:b', true),
    ],
    links: [
      { from: CC, to: 'item:1', kind: 'on' }, { from: CX, to: 'item:1', kind: 'on' }, { from: CU, to: 'item:1', kind: 'on' },
      { from: CC, to: 'item:2', kind: 'on' }, { from: CU, to: 'item:3', kind: 'on' }, { from: CX, to: 'item:4', kind: 'on' },
      { from: 'item:1', to: 'part:1:skills:x', kind: 'on' },
    ],
  };
}

const answerOf = (items) => ({ columns: [], groups: [{ items: items.slice(0, 1) }, { items: items.slice(1) }] });

test('differing keeps each item of every group and marks one that differs only inside', () => {
  const diff = differing(answerOf([
    { id: '1', kind: 'plugin', cells: { claude_code: cell('on'), codex: cell('on'), cursor: cell('none') }, parts: [{ cells: {} }] },
    { id: '2', kind: 'skill', cells: { claude_code: cell('on'), codex: cell('none') } },
    { id: '4', kind: 'hook', cells: { claude_code: cell('off'), codex: cell('on') } },
  ]), [CC, CX]);
  assert.deepEqual([...diff.keys()], ['1', '2', '4']);
  assert.equal(diff.get('1').inside, true);
  assert.equal(diff.get('2').inside, false);
  assert.equal(diff.get('4').inside, false);
  assert.deepEqual(diff.get('2').cells, { claude_code: cell('on'), codex: cell('none') });
});

test('differing keeps what the pair can add, and why a project cannot take the rest', () => {
  const offer = { key: '2:codex', to: 'codex' };
  const cells = { claude_code: cell('on'), codex: cell('none') };
  const diff = differing(answerOf([
    { id: '1', kind: 'plugin', cells, mirror_held: 'Codex plugins are for all projects.' },
    { id: '2', kind: 'skill', cells, mirror: offer },
  ]), [CC, CX]);
  assert.deepEqual([...diff.values()].map((entry) => [entry.mirror, entry.held]), [[undefined, 'Codex plugins are for all projects.'], [offer, undefined]]);
});

test('an item kept for a cell from the last good read does not say it differs inside', () => {
  const stale = { state: 'on', stale_at: '2026-12-18T10:00:00' };
  const diff = differing(answerOf([
    // The server keeps the first two for a stale cell of one of the pair.
    { id: '1', kind: 'hook', cells: { claude_code: stale, codex: cell('on'), cursor: cell('on') } },
    { id: '2', kind: 'plugin', cells: { claude_code: stale, codex: cell('on'), cursor: cell('none') }, parts: [{ cells: {} }] },
    { id: '3', kind: 'plugin', cells: { claude_code: cell('on'), codex: cell('on') }, parts: [] },
    // A stale cell of the client outside the pair says nothing: this one is kept for a part.
    { id: '4', kind: 'plugin', cells: { claude_code: cell('on'), codex: cell('on'), cursor: stale }, parts: [{ cells: {} }] },
    // "On" and "Has its skills" are one class for the server, so this one too is kept for a part.
    { id: '5', kind: 'plugin', cells: { claude_code: cell('on'), codex: cell('done') }, parts: [{ cells: {} }] },
    // Not known in both: the server keeps it for that, not for a part.
    { id: '6', kind: 'plugin', cells: { claude_code: cell('unk'), codex: cell('unk') }, parts: [{ cells: {} }] },
  ]), [CC, CX]);
  assert.deepEqual([...diff.values()].map((entry) => entry.inside), [false, false, false, true, true, false]);
});

test('the pair\'s tree keeps the clients and only what the two do not have the same', () => {
  const model = makeModel();
  const before = structuredClone(model);
  const diff = new Map([
    ['1', { cells: { claude_code: cell('on'), codex: cell('on') }, inside: true }],
    ['2', { cells: { claude_code: cell('on'), codex: cell('none') }, inside: false }],
  ]);
  const tree = compareTree(model, [CC, CX], diff);
  assert.deepEqual(model, before);
  assert.deepEqual(tree.blocks.map((b) => b.id), [CC, CX, CU, 'group:a', 'item:1', 'part:1:skills:x', 'item:2']);
  assert.equal(tree.columns, model.columns);
  // Words on a card that has them; a row with words is drawn as a card.
  const plugin = tree.blocks.find((b) => b.id === 'item:1');
  assert.equal(plugin.meta, 'Differs inside');
  const row = tree.blocks.find((b) => b.id === 'item:2');
  assert.deepEqual(row, before.blocks.find((b) => b.id === 'item:2'));
  // Only the pair's links, and none to a block that is gone.
  assert.deepEqual(tree.links, [
    { from: CC, to: 'item:1', kind: 'on' }, { from: CX, to: 'item:1', kind: 'on' },
    { from: CC, to: 'item:2', kind: 'on' }, { from: 'item:1', to: 'part:1:skills:x', kind: 'on' },
  ]);
});

test('a row with words turns into a card, and an item a change waits for stays', () => {
  const model = makeModel();
  model.blocks.find((b) => b.id === 'item:3').rows = ['k'];
  // A removal waiting in the tray marks the link leaving (library-map.js withLeaving).
  model.links.find((l) => l.to === 'item:4').leaving = true;
  const diff = new Map([['2', { cells: { claude_code: cell('unk'), codex: cell('on') }, inside: false }]]);
  const tree = compareTree(model, [CC, CX], diff);
  assert.deepEqual(tree.blocks.map((b) => b.id), [CC, CX, CU, 'group:a', 'item:2', 'group:b', 'item:3', 'item:4']);
  const row = tree.blocks.find((b) => b.id === 'item:2');
  assert.equal(row.meta, 'Not known in Claude Code');
  assert.equal('label' in row, false);
  assert.equal('h' in row, false);
  // Not in the answer: no words, unchanged.
  assert.deepEqual(tree.blocks.find((b) => b.id === 'item:3'), model.blocks.find((b) => b.id === 'item:3'));
});

test('an item whose switch or rule waits in the tray stays, and a waiting card keeps its own meta', () => {
  const model = makeModel();
  // A waiting switch or rule (library-map.js withWaiting): the preview mark, no rows.
  Object.assign(model.blocks.find((b) => b.id === 'item:3'), { lamp: 'preview', wait: ' · In preview', pinned: true });
  // A waiting add: its rows and "Preview · Codex".
  Object.assign(model.blocks.find((b) => b.id === 'item:1'), { rows: ['k'], meta: 'Preview · Codex', state: 'preview' });
  const diff = new Map([['1', { cells: { claude_code: cell('on'), codex: cell('unk') }, inside: false }]]);
  const tree = compareTree(model, [CC, CX], diff);
  assert.deepEqual(tree.blocks.filter((b) => b.id.startsWith('item:')).map((b) => b.id), ['item:1', 'item:3']);
  assert.equal(tree.blocks.find((b) => b.id === 'item:1').meta, 'Preview · Codex');
});

test('the pair\'s counts: only in the first, only in the second, and the rest', () => {
  const model = makeModel();
  model.blocks.find((b) => b.id === 'item:4').rows = ['k'];
  const diff = new Map([
    ['1', { cells: { claude_code: cell('on'), codex: cell('on') }, inside: true }],
    ['2', { cells: { claude_code: cell('on'), codex: cell('none') }, inside: false }],
    ['3', { cells: { claude_code: cell('via'), codex: cell('on') }, inside: false }],
    ['5', { cells: { claude_code: cell('on'), codex: cell('none') }, inside: false }],
  ]);
  // 1 differs inside (other), 2 only in Claude Code, 3 only in Codex; 4 is kept for its change
  // but not in the answer, 5 is in the answer but not on the map.
  assert.deepEqual(pairCounts(model, [CC, CX], diff), { first: 1, second: 1, other: 1 });
  model.blocks.find((b) => b.id === 'item:3').item = { id: '6' };
  assert.deepEqual(pairCounts(model, [CC, CX], new Map([['6', { cells: { claude_code: cell('off'), codex: cell('on') }, inside: false }]])), { first: 0, second: 0, other: 1 });
  // "Has its skills" and a server in the gateway count as having it, as the server's rule does.
  for (const state of ['done', 'gw']) {
    assert.deepEqual(pairCounts(model, [CC, CX], new Map([['6', { cells: { claude_code: cell('none'), codex: cell(state) }, inside: false }]])), { first: 0, second: 1, other: 0 });
  }
});

test('keepTree keeps every client, the kept items, their groups and only links between kept blocks', () => {
  const model = makeModel();
  const before = structuredClone(model);
  const tree = keepTree(model, new Set(['2']));
  assert.deepEqual(model, before);
  assert.deepEqual(tree.blocks.map((b) => b.id), [CC, CX, CU, 'group:a', 'item:2']);
  // No block is changed.
  for (const block of tree.blocks) assert.equal(block, model.blocks.find((b) => b.id === block.id));
  assert.equal(tree.columns, model.columns);
  assert.deepEqual(tree.links, [{ from: CC, to: 'item:2', kind: 'on' }]);
});

test('keepTree keeps a plugin with its parts, and an item a change waits for', () => {
  const model = makeModel();
  model.blocks.find((b) => b.id === 'item:3').rows = ['k'];
  model.blocks.find((b) => b.id === 'item:4').wait = ' · In preview';
  const before = structuredClone(model);
  const tree = keepTree(model, new Set(['1']));
  assert.deepEqual(model, before);
  assert.deepEqual(tree.blocks.map((b) => b.id), [CC, CX, CU, 'group:a', 'item:1', 'part:1:skills:x', 'group:b', 'item:3', 'item:4']);
  // Every client's links stay, not only a pair's; the one to item:2 goes with it.
  assert.deepEqual(tree.links, model.links.filter((l) => l.to !== 'item:2'));
  assert.deepEqual(keepTree(model, new Set()).blocks.map((b) => b.id), [CC, CX, CU, 'group:b', 'item:3', 'item:4']);
});
