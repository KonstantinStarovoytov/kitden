import assert from 'node:assert/strict';
import { test } from 'node:test';

// kit-build.js: the Kit builder's rows, groups and shelf cards, from the Library's list and map
// answers. No page: the fake document is only for the modules it imports.
globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });
globalThis.document = { createElement: () => ({}), createElementNS: () => ({}) };

const { buildGroups, bulkPress, fullWords, shelfCards } = await import('../../src/kitden/web/static/js/kit-build.js');
const { KIT_WHY, roomWords } = await import('../../src/kitden/web/static/js/kit-draft.js');

const on = { state: 'on' };
const skill = (name, tasks = [], extra = {}) => ({ id: `row-${name}`, kind: 'skill', name, tasks, cells: { codex: on }, ...extra });
const answer = { groups: [{ items: [
  skill('tables', ['docs']),
  skill('lint', ['testing', 'code-review']),
  skill('plain'),
  skill('twin', ['docs'], { same_name: true }),
  skill('elsewhere', ['docs'], { cells: { 'claude-code': on } }),
  skill('broken', ['automation']),
] }] };
const mapped = (name, kit) => ({ id: `row-${name}`, kind: 'skill', name, by: { codex: 'on' }, items: { codex: [`id-${name}`] }, kit: { codex: kit } });
const map = { groups: [{ items: [
  { id: 'row-zeta', kind: 'plugin', name: 'zeta', by: { codex: 'on' }, items: { codex: ['p-zeta'] } },
  mapped('tables', { id: 'id-tables' }),
  mapped('lint', { id: 'id-lint' }),
  mapped('plain', { id: 'id-plain' }),
  mapped('twin', { id: 'id-twin' }),
  { ...mapped('elsewhere', null), by: {}, items: {} },
  mapped('broken', { why: 'No SKILL.md' }),
  { id: 'row-alpha', kind: 'plugin', name: 'alpha', by: { codex: 'on' }, items: { codex: ['p-alpha'] } },
] }] };
const tasksOf = (entry) => entry.tasks;
const built = () => buildGroups(answer, map, 'codex', tasksOf);
const rowsOf = (group) => built().find((g) => g.id === group).rows;
const rowNamed = (group, name) => rowsOf(group).find((r) => r.name === name);

const bulkRow = (id, group = 'docs') => ({ key: `${group}:${id}`, id, kind: 'skill', name: `n-${id}`, why: null, bulk: true });
const ids = (n, from = 0) => Array.from({ length: n }, (_, at) => `s${from + at}`);

test('plugins stand first, in the map order, under Plugins', () => {
  const [plugins] = built();
  assert.equal(plugins.id, 'plugins');
  assert.equal(plugins.label, 'Plugins');
  assert.deepEqual(plugins.rows, [
    { key: 'plugins:p-zeta', id: 'p-zeta', kind: 'plugin', name: 'zeta', why: null, bulk: true },
    { key: 'plugins:p-alpha', id: 'p-alpha', kind: 'plugin', name: 'alpha', why: null, bulk: true },
  ]);
});

test('task groups follow TASKS order, then Other; an empty group is left out', () => {
  assert.deepEqual(built().map((g) => [g.id, g.label]), [
    ['plugins', 'Plugins'], ['code-review', 'Code review'], ['testing', 'Testing'], ['docs', 'Docs'],
    ['automation', 'Automation'], ['other', 'Other'],
  ]);
  assert.deepEqual(buildGroups({ groups: [] }, { groups: [] }, 'codex', tasksOf), []);
});

test('a skill not in the client is dropped', () => {
  assert.equal(built().flatMap((g) => g.rows).some((r) => r.name === 'elsewhere'), false);
});

test('a skill with a copy gets a plus and joins bulk presses', () => {
  assert.deepEqual(rowNamed('docs', 'tables'), { key: 'docs:id-tables', id: 'id-tables', kind: 'skill', name: 'tables', why: null, bulk: true });
});

test('a same-name skill gets a plus that bulk presses skip', () => {
  assert.deepEqual(rowNamed('docs', 'twin'), { key: 'docs:id-twin', id: 'id-twin', kind: 'skill', name: 'twin', why: KIT_WHY.same, bulk: false });
});

test('a skill that cannot go in has no plus and says why', () => {
  assert.deepEqual(rowNamed('automation', 'broken'), { key: 'automation:row-broken', id: null, kind: 'skill', name: 'broken', why: 'No SKILL.md', bulk: false });
});

test('two skills with one name and no id in a group get two keys', () => {
  const twice = { groups: [{ items: [skill('broken'), skill('broken', [], { id: 'row-broken-2' })] }] };
  const why = { why: 'No SKILL.md' };
  const entries = { groups: [{ items: [mapped('broken', why), { ...mapped('broken', why), id: 'row-broken-2' }] }] };
  const [other] = buildGroups(twice, entries, 'codex', tasksOf);
  assert.deepEqual(other.rows.map((r) => r.key), ['other:row-broken', 'other:row-broken-2']);
});

test('a skill with two tasks is in both groups, with one id and two keys', () => {
  const [review] = rowsOf('code-review');
  const [testing] = rowsOf('testing');
  assert.equal(review.id, 'id-lint');
  assert.equal(testing.id, 'id-lint');
  assert.equal(review.key, 'code-review:id-lint');
  assert.equal(testing.key, 'testing:id-lint');
});

test('a shelf card per task group and Other, none for plugins or a group with nothing to add', () => {
  const cards = shelfCards(built());
  assert.deepEqual(cards.map((c) => [c.id, c.label, c.count]), [
    ['code-review', 'Code review', 1], ['testing', 'Testing', 1], ['docs', 'Docs', 1], ['other', 'Other', 1],
  ]);
  assert.deepEqual(cards.find((c) => c.id === 'docs').items, [{ id: 'id-tables', kind: 'skill', name: 'tables' }]);
});

test('a card counts an id once, and holds no items past the limit', () => {
  const group = (rows) => [{ id: 'docs', label: 'Docs', rows }];
  const [twice] = shelfCards(group([bulkRow('a'), bulkRow('a'), bulkRow('b')]));
  assert.equal(twice.count, 2);
  assert.equal(twice.items.length, 2);
  const [fits] = shelfCards(group(ids(50).map((id) => bulkRow(id))));
  assert.equal(fits.items.length, 50);
  const [over] = shelfCards(group(ids(51).map((id) => bulkRow(id))));
  assert.equal(over.count, 51);
  assert.deepEqual(over.items, []);
});

test('a bulk press adds what is not picked and skips rows with no bulk', () => {
  const rows = [...rowsOf('docs'), ...rowsOf('automation'), ...rowsOf('other')];
  assert.deepEqual(bulkPress(rows, ['id-tables']), { add: [{ id: 'id-plain', kind: 'skill', name: 'plain' }], remove: [], room: null });
});

test('with every bulk id picked, a bulk press removes them all', () => {
  const rows = [bulkRow('a'), bulkRow('a', 'testing'), bulkRow('b'), { ...bulkRow('c'), bulk: false }];
  assert.deepEqual(bulkPress(rows, ['a', 'b', 'z']), { add: [], remove: ['a', 'b'], room: null });
});

test('a bulk press past the limit adds none and says the room left', () => {
  const rows = ids(51).map((id) => bulkRow(id));
  assert.deepEqual(bulkPress(rows, []), { add: [], remove: [], room: roomWords(0, 50) });
  assert.deepEqual(bulkPress([bulkRow('new')], ids(50, 100)), { add: [], remove: [], room: roomWords(50, 50) });
});

test('a bulk press over two groups adds a shared id once', () => {
  const press = bulkPress([...rowsOf('code-review'), ...rowsOf('testing')], []);
  assert.deepEqual(press.add, [{ id: 'id-lint', kind: 'skill', name: 'lint' }]);
});

test('50 distinct ids in 60 rows fit', () => {
  const rows = [...ids(50).map((id) => bulkRow(id)), ...ids(10).map((id) => bulkRow(id, 'testing'))];
  const press = bulkPress(rows, []);
  assert.equal(press.add.length, 50);
  assert.equal(press.room, null);
});

test('a single plus says the Kit is full only at the limit', () => {
  assert.equal(fullWords(ids(49)), null);
  assert.equal(fullWords(ids(50)), roomWords(50, 50));
});
