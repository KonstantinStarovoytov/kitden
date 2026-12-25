import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';

// kit-build.js: the Kit builder's rows, groups and shelf cards, from the Library's list and map
// answers. No page: the fake document is only for the modules it imports and a row's button.
globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });
function element() {
  const node = {
    className: '', children: [], dataset: {}, attributes: {},
    append(...nodes) { node.children.push(...nodes); },
    setAttribute(name, value) { node.attributes[name] = String(value); },
    addEventListener() {},
  };
  return node;
}
globalThis.document = { createElement: element, createElementNS: element };

const { buildGroups, buildLine, bulkPress, bulkRows, differsWords, fullWords, isKept, keepCopies, keptView, noFile, offersCopy, placeKept, quietAsk, rowMark, rowPicks, rowView, shelfCards } = await import('../../src/kitden/web/static/js/kit-build.js');
const { KIT_WHY, kitCopy, kitRows, roomWords, rowButton } = await import('../../src/kitden/web/static/js/kit-draft.js');
const { FILES_IN, fileCount, LEFT_OUT } = await import('../../src/kitden/web/static/js/kit-share.js');
const { itemFields } = await import('../../src/kitden/web/static/js/kits-details.js');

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
  { id: 'row-zeta', kind: 'plugin', name: 'Zeta Studio', plugin: 'zeta@market', technical: { marketplace: 'github.com/o/zeta' }, by: { codex: 'on' }, items: { codex: ['p-zeta'] } },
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
    { key: 'plugins:row-zeta', id: 'p-zeta', kind: 'plugin', name: 'Zeta Studio', plugin: 'zeta@market', market: 'github.com/o/zeta', why: null, bulk: true, own: 'row-zeta', copies: ['p-zeta'] },
    { key: 'plugins:row-alpha', id: 'p-alpha', kind: 'plugin', name: 'alpha', plugin: null, market: null, why: null, bulk: true, own: 'row-alpha', copies: ['p-alpha'] },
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
  assert.deepEqual(rowNamed('docs', 'tables'), { key: 'docs:row-tables', id: 'id-tables', kind: 'skill', name: 'tables', why: null, bulk: true, own: 'row-tables', copies: ['id-tables'] });
});

test('a same-name skill gets a plus that bulk presses skip', () => {
  assert.deepEqual(rowNamed('docs', 'twin'), { key: 'docs:row-twin', id: 'id-twin', kind: 'skill', name: 'twin', why: KIT_WHY.same, bulk: false, own: 'row-twin', copies: ['id-twin'] });
});

test('a skill that cannot go in has no plus and says why', () => {
  assert.deepEqual(rowNamed('automation', 'broken'), { key: 'automation:row-broken', id: null, kind: 'skill', name: 'broken', why: 'No SKILL.md', bulk: false, own: 'row-broken', copies: ['id-broken'] });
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
  assert.equal(review.key, 'code-review:row-lint');
  assert.equal(testing.key, 'testing:row-lint');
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

// A second copy hides the first: the answers name only the one that loads now.
const loads = (id, name = 'tables') => buildGroups(
  { groups: [{ items: [skill(name, ['docs', 'testing'])] }] },
  { groups: [{ items: [{ ...mapped(name, { id }), items: { codex: [id] } }] }] }, 'codex', tasksOf);
const twoCopies = () => keepCopies(loads('new'), loads('old')).flatMap((g) => g.rows);

test('a row keeps the copies its entry stood for on screen, through a second read too', () => {
  for (const row of twoCopies()) assert.deepEqual([row.id, row.copies], ['new', ['new', 'old']]);
  const [again] = keepCopies(loads('new'), keepCopies(loads('new'), loads('old')))[0].rows;
  assert.deepEqual(again.copies, ['new', 'old']);
  assert.deepEqual(keepCopies(loads('new'), loads('old', 'other'))[0].rows[0].copies, ['new']);
  assert.deepEqual(keepCopies(loads('new'), null)[0].rows[0].copies, ['new']);
});

test('a row holds the picks of any of its copies', () => {
  const [row] = twoCopies();
  assert.equal(row.id, 'new');
  assert.deepEqual(rowPicks(row, ['x', 'old']), ['old']);
  assert.deepEqual(rowPicks(row, ['new']), ['new']);
  assert.deepEqual(rowPicks(row, ['x']), []);
  assert.deepEqual(rowPicks({ ...row, id: null }, ['old']), ['old']);
  assert.deepEqual(rowPicks(bulkRow('a'), ['a', 'b']), ['a']);
});

test('a bulk press takes a row with another copy picked as in: never both', () => {
  const rows = [...twoCopies(), bulkRow('a')];
  assert.deepEqual(bulkPress(rows, ['old']).add.map((item) => item.id), ['a']);
  assert.deepEqual(bulkPress(rows, ['old', 'a', 'z']), { add: [], remove: ['old', 'a'], room: null });
  assert.equal(bulkPress(rows, ['old', ...ids(48)]).room, null);
  assert.equal(bulkPress(rows, ['old', ...ids(49)]).room, roomWords(50, 50));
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
  assert.equal(roomWords(50), '50 selected, the most a Kit holds.');
});

// The rules under the rows (kit-draft.js): which skills go in, and with which id.
const kitCell = (state) => ({ state, items: [] });
const kitEntry = (id, name, cells, fields = {}) => ({ id, kind: 'skill', name, same_name: false, cells, ...fields });
const kitMapped = (id, kit) => ({ id, kind: 'skill', kit });

test('each skill row goes in by the exact id the map names for the client, once', () => {
  const list = { groups: [
    { key: 'skills', items: [
      kitEntry('r1', 'frontend-design', { codex: kitCell('on'), cursor: kitCell('on') }),
      { id: 'p1', kind: 'plugin', name: 'tools', cells: { codex: kitCell('on') } },
      kitEntry('r2', 'twin', { codex: kitCell('on') }, { same_name: true }),
    ] },
    // The same row in a second group counts once.
    { key: 'project', items: [kitEntry('r1', 'frontend-design', { codex: kitCell('on') }), kitEntry('r3', 'only-cursor', { codex: kitCell('none'), cursor: kitCell('on') })] },
  ] };
  const entries = { groups: [{ items: [
    kitMapped('r1', { codex: { id: 'codex-copy' }, cursor: { id: 'cursor-copy' } }),
    kitMapped('r2', { codex: { id: 'twin-copy' } }),
    kitMapped('r3', { cursor: { id: 'c3' } }),
  ] }] };
  const rows = kitRows(list, entries, 'codex');
  assert.deepEqual(rows.map((row) => [row.entry.id, row.id || null, row.why || null]), [
    ['r1', 'codex-copy', null],
    ['r2', null, 'Another source has a skill with this name'],
    ['r3', null, 'Not in Codex'],
  ]);
  // A same-name skill's copy is known: its own plus may add it.
  assert.equal(rows[1].alone, 'twin-copy');
  // Each client's own id: never another client's.
  assert.equal(kitRows(list, entries, 'cursor')[0].id, 'cursor-copy');
});

test('a row the map cannot name, or that is not On, gives why', () => {
  const entry = kitEntry('r1', 'x', { codex: kitCell('on') });
  assert.deepEqual(kitCopy(entry, undefined, 'codex'), { why: 'Kitden cannot tell which copy loads here' });
  assert.deepEqual(kitCopy(entry, kitMapped('r1', { codex: { why: 'Built into Codex' } }), 'codex'), { why: 'Built into Codex' });
  const review = kitEntry('r1', 'x', { codex: kitCell('review') });
  assert.deepEqual(kitCopy(review, kitMapped('r1', { codex: { id: 'a' } }), 'codex'), { why: 'Another skill with this name loads here' });
  const unknown = kitEntry('r1', 'x', { codex: kitCell('unk') });
  assert.deepEqual(kitCopy(unknown, kitMapped('r1', { codex: { id: 'a' } }), 'codex'), { why: 'Kitden cannot tell which copy loads here' });
});

test("a group's button is a plus over two layers, with the tick beside it", () => {
  const node = rowButton('Your skills', () => {});
  // Both glyphs are always there; the class `on` (kits-builder.js) shows the tick in place of the plus.
  assert.deepEqual(node.children.map((glyph) => [glyph.dataset.icon, glyph.attributes.class]), [['stack-add', 'ic kit-glyph-add'], ['check', 'ic kit-glyph-on']]);
  assert.deepEqual([node.className.split(' ').includes('on'), node.attributes['aria-label'], node.attributes['aria-pressed']], [false, 'Add Your skills to Kit', undefined]);
});

test('nothing of the draft is kept or logged: no storage, address, history or console', () => {
  const source = readFileSync(new URL('../../src/kitden/web/static/js/kit-draft.js', import.meta.url), 'utf8');
  for (const word of ['localStorage', 'sessionStorage', 'history', 'location', 'setState', 'console', 'innerHTML', 'postJson', 'getJson', 'fetch(']) {
    assert.ok(!source.includes(word), word);
  }
});

const file = (path) => ({ path, size: 3, text: 'abc' });
const doc = {
  state: 'doc',
  shared: [{ item: 'a', label: 'Public copy' }],
  packed: [{ item: 'b', files: [file('SKILL.md'), file('run.sh')] }],
  excluded: [{ item: 'c', reason: 'Source unknown', download: false, pick: true, unknown: true }, { item: 'd', reason: 'Not on this computer', download: true, pick: false }],
};
const none = { state: 'none', message: 'Nothing to share', excluded: doc.excluded };
const picks = ['a', 'b', 'c', 'd', 'e'];
const onRow = (state, words = '', more = {}) => ({ state, words, pick: false, download: false, unknown: false, files: [], ...more });

test('a row that is not picked is out, whatever the answer says', () => {
  assert.deepEqual(rowView('a', [], doc), onRow('out'));
  assert.deepEqual(rowView(null, picks, doc), onRow('out'));
});

test('a picked row says what the current answer did with it', () => {
  assert.deepEqual(rowView('a', picks, doc), onRow('ready', 'Public copy'));
  assert.deepEqual(rowView('b', picks, doc), onRow('files', `${FILES_IN} · ${fileCount(2)}`, { files: doc.packed[0].files }));
  assert.deepEqual(rowView('c', picks, doc), onRow('left', 'Left out · Source unknown', { pick: true, unknown: true }));
  assert.deepEqual(rowView('d', picks, none), onRow('left', `${LEFT_OUT} · Not on this computer`, { download: true }));
  assert.deepEqual(rowView('e', picks, doc), onRow('in'));
});

test('a shared row the server gives no words for names a public source', () => {
  assert.deepEqual(rowView('a', picks, { ...doc, shared: [{ item: 'a', label: null }] }), onRow('ready', 'Public source'));
});

test('the fields in Details are the picked item\'s own', () => {
  const items = [
    { kind: 'skill', name: 'review', repo: 'o/skills', commit: 'c1', path: 'skills/review' },
    { kind: 'skill', name: 'lint', repo: 'o/skills', commit: 'c1', path: 'skills/lint' },
    { kind: 'plugin', name: 'review', repo: 'o/plugins' },
  ];
  const paths = (item) => itemFields(JSON.stringify({ version: 1, items }), item).map((row) => [row.path, row.summary]);
  assert.deepEqual(paths({ kind: 'skill', name: 'review' }), [['o/skills', 'skills/review']]);
  assert.deepEqual(paths({ kind: 'plugin', name: 'review@market' }), [['o/plugins', null]]);
  assert.deepEqual(paths({ kind: 'skill', name: 'other' }), []);
});

test('a plugin is found by its id, not by the name on screen', () => {
  const items = [
    { kind: 'plugin', name: 'app-6a3293e1', repo: 'o/apps' },
    { kind: 'plugin', name: 'photos', repo: 'o/photos' },
  ];
  const repos = (item) => itemFields(JSON.stringify({ version: 1, items }), { kind: 'plugin', ...item }).map((row) => row.path);
  assert.deepEqual(repos({ name: 'Photo Studio', plugin: 'app-6a3293e1@market' }), ['o/apps']);
  // One plugin shows the name another marketplace's plugin has in the file.
  assert.deepEqual(repos({ name: 'photos', plugin: 'app-6a3293e1@market' }), ['o/apps']);
  assert.deepEqual(repos({ name: 'photos@other', plugin: 'photos@other' }), ['o/photos']);
  assert.deepEqual(repos({ name: 'photos', plugin: 'lens@third' }), []);
  assert.deepEqual(repos({ name: 'photos', plugin: null }), ['o/photos']);
});

test('two plugins of one name from two marketplaces have their own fields', () => {
  const items = ['one/tools', 'two/tools'].map((repo) => ({ kind: 'plugin', name: 'notes', repo }));
  const repos = (item) => itemFields(JSON.stringify({ version: 1, items }), { kind: 'plugin', name: 'notes', ...item }).map((row) => row.path);
  assert.deepEqual(repos({ plugin: 'notes@first', market: 'github.com/one/tools' }), ['one/tools']);
  assert.deepEqual(repos({ plugin: 'notes@second', market: 'github.com/two/tools' }), ['two/tools']);
});

test('two plugins of one name that nothing tells apart show no repository', () => {
  const items = ['one/tools', 'two/tools'].map((repo) => ({ kind: 'plugin', name: 'notes', repo }));
  const repos = (market) => itemFields(JSON.stringify({ version: 1, items }), { kind: 'plugin', name: 'notes', plugin: 'notes@kitden-abc', market }).map((row) => row.path);
  assert.deepEqual(repos('/home/me/.cache/kitden/notes'), []);
  assert.deepEqual(repos(null), []);
  assert.deepEqual(repos(undefined), []);
  assert.deepEqual(repos('github.com/two/tools'), ['two/tools']);
});

test('two skills of one name show no fields', () => {
  const items = ['one/skills', 'two/skills'].map((repo) => ({ kind: 'skill', name: 'review', repo, commit: 'c1', path: 'skills/review' }));
  assert.deepEqual(itemFields(JSON.stringify({ version: 1, items }), { kind: 'skill', name: 'review' }), []);
});

test('the letter case of a marketplace address does not matter', () => {
  const items = ['one/tools', 'Two/Tools'].map((repo) => ({ kind: 'plugin', name: 'notes', repo }));
  const repos = (item) => itemFields(JSON.stringify({ version: 1, items }), { kind: 'plugin', name: 'notes', ...item }).map((row) => row.path);
  assert.deepEqual(repos({ plugin: 'notes@first', market: 'github.com/One/Tools' }), ['one/tools']);
  assert.deepEqual(repos({ plugin: 'notes@second', market: 'github.com/two/tools' }), ['Two/Tools']);
});

test('a picked row is only in while there is no current answer', () => {
  const waits = [null, { state: 'pick' }, { state: 'loading' }, { state: 'failed', message: 'x' }, { ...doc, stale: true }, { ...none, stale: true }];
  for (const view of waits) for (const id of ['a', 'b', 'c']) assert.deepEqual(rowView(id, picks, view), onRow('in'));
});

test('the foot says how many of the picks the file holds', () => {
  const line = (shared, packed, excluded, more = {}) => {
    const all = ids(shared + packed + excluded);
    const of = (from, to) => all.slice(from, to).map((item) => ({ item }));
    return buildLine({ state: 'doc', shared: of(0, shared), packed: of(shared, shared + packed), excluded: of(shared + packed), ...more }, all);
  };
  assert.equal(line(3, 2, 1), '5 of 6 included · 2 as files');
  assert.equal(line(2, 0, 0), '2 of 2 included');
  assert.equal(line(1, 0, 17), '1 of 18 included');
  assert.equal(line(0, 1, 0), '1 of 1 included · 1 as files');
  assert.equal(line(0, 0, 2, { state: 'none', shared: undefined, packed: undefined }), '0 of 2 included');
});

test('there is no ratio when the answer does not speak for every pick', () => {
  // Kept items that are too large with nothing else: the server looks at no pick and names no reason.
  const refused = { state: 'none', message: 'Too large for one Kit', excluded: [], kept: [{ item: 'kept:1:1', at: null }] };
  assert.equal(buildLine(refused, ['kept:1:1']), '');
  assert.equal(buildLine(refused, ['kept:1:1', 'a']), '');
  assert.equal(buildLine({ state: 'doc', shared: [], packed: [], excluded: [] }, []), '');
});

test('only a left-out pick with an unknown source and a choice has the button on its row', () => {
  const left = (more) => rowView('x', ['x'], { state: 'none', excluded: [{ item: 'x', reason: 'Source unknown', download: false, pick: true, unknown: true, ...more }] });
  assert.equal(offersCopy(left({})), true);
  assert.equal(offersCopy(left({ pick: false })), false);
  // Another reason a choice can answer keeps its button in Details, also with the same words.
  assert.equal(offersCopy(left({ unknown: false })), false);
  assert.equal(offersCopy(left({ reason: 'Other words' })), true);
  for (const view of [null, { state: 'loading' }, { state: 'failed' }, { ...none, stale: true }]) assert.equal(offersCopy(rowView('c', picks, view)), false);
  assert.equal(offersCopy(rowView('a', picks, doc)), false);
  assert.equal(offersCopy(rowView('c', [], doc)), false);
});

test('the mark between the cells tells what is known of the pick', () => {
  assert.equal(rowMark('out', false, 'left'), 'out');
  // A fresh pick, and one that is in the file or was: a check.
  for (const was of [undefined, 'out', 'in']) assert.equal(rowMark('in', false, was), 'in');
  for (const state of ['ready', 'files']) for (const was of ['left', 'wait', 'in']) assert.equal(rowMark(state, false, was), 'in');
  assert.equal(rowMark('left', false, 'in'), 'left');
  // One that was left out is asked again: no check before the answer.
  assert.equal(rowMark('in', false, 'left'), 'wait');
  assert.equal(rowMark('in', false, 'wait'), 'wait');
  // A failed read says nothing is in the file, nor does the wait after it.
  for (const was of ['in', 'left', undefined]) assert.equal(rowMark('in', true, was), 'wait');
});

test('an answer with no file has no check on any row', () => {
  const mark = (id, view, was) => rowMark(rowView(id, ['a', 'c'], view).state, noFile(view), was);
  // Kept items that are too large with nothing else: no pick has a reason, and none has a check.
  const refused = { state: 'none', message: 'Too large for one Kit', excluded: [] };
  for (const was of [undefined, 'in', 'left', 'wait']) assert.equal(mark('a', refused, was), 'wait');
  // "None of these items can be shared.": each has its reason, and keeps its warning.
  assert.equal(mark('c', none, 'in'), 'left');
  // The kept items are in no file either; with one they have the check.
  for (const was of [undefined, 'in', 'left', 'wait']) assert.deepEqual([rowMark('kept', true, was), rowMark('kept', false, was)], ['wait', 'in']);
  assert.equal(mark('a', { state: 'failed' }, 'in'), 'wait');
  assert.equal(mark('a', { ...doc, stale: true, scanFailed: true }, 'in'), 'wait');
  // The next file brings the check back; a wait for a first answer keeps it.
  assert.equal(mark('a', doc, 'wait'), 'in');
  for (const view of [null, { state: 'pick' }, { state: 'loading' }]) assert.equal(mark('a', view, 'in'), 'in');
});

test('there is no count line with no current answer', () => {
  for (const view of [null, { state: 'loading' }, { state: 'failed' }, { ...doc, stale: true }]) assert.equal(buildLine(view, ['a', 'b', 'c', 'd']), '');
});

// Items kept as they were shared: what a session gives as `kept`, from the server's rows.
const keptRow = (row, name, more = {}) => ({ row, kind: 'skill', name, files: [{ path: 'SKILL.md', size: 3, text: 'abc' }], in: true, ...more });
const keptPlugin = (row, name, repo) => ({ row, kind: 'plugin', name, fields: { kind: 'plugin', name, repo }, in: true });
const keptServer = (row, name) => ({ row, kind: 'mcp', name, fields: { kind: 'mcp', registry: name }, in: true });
const keep = (...rows) => new Map(rows.map((row) => [`kept:1:${row.row}`, row]));
const K = 'kept:1:1';
// The rows that hold `item`, and the ones under the heading.
const holds = (groups, item) => groups.flatMap((g) => g.rows).filter((row) => row.id === item || row.copies.includes(item)).map((row) => row.key);
const apart = (groups) => (groups.find((g) => g.id === 'kept') || { rows: [] }).rows;

test('a kept skill stands on its one row, or both when it has two kinds', () => {
  const one = placeKept(built(), keep(keptRow(1, 'Tables')), []);
  assert.deepEqual([holds(one, K), apart(one)], [['docs:row-tables'], []]);
  const two = placeKept(built(), keep(keptRow(1, 'lint')), []);
  assert.deepEqual([holds(two, K), apart(two)], [['code-review:row-lint', 'testing:row-lint'], []]);
  // The row stays this computer's: its own id and name.
  const row = one.flatMap((g) => g.rows).find((r) => r.key === 'docs:row-tables');
  assert.deepEqual([row.id, row.name, rowPicks(row, [K])], ['id-tables', 'tables', [K]]);
  // Without kept items nothing changes.
  assert.deepEqual(placeKept(built(), new Map(), ['id-tables']), built());
});

test('two copies of a name, or none, go under Kept from this Kit', () => {
  const twins = [{ id: 'docs', label: 'Docs', rows: [{ ...bulkRow('t1'), name: 'twin', copies: ['t1'] }, { ...bulkRow('t2'), name: 'twin', copies: ['t2'] }] }];
  const groups = placeKept(twins, keep(keptRow(1, 'twin'), keptRow(2, 'nowhere')), []);
  assert.deepEqual(groups.slice(0, -1), twins);
  assert.deepEqual(groups.at(-1), { id: 'kept', label: 'Kept from this Kit', rows: [
    { key: 'kept:skill:twin', id: K, kind: 'skill', name: 'twin', why: null, bulk: false, copies: [] },
    { key: 'kept:skill:nowhere', id: 'kept:1:2', kind: 'skill', name: 'nowhere', why: null, bulk: false, copies: [] },
  ] });
  // One that cannot be picked, or that is gone from this computer, is no place.
  assert.deepEqual(apart(placeKept(built(), keep(keptRow(1, 'broken')), [])).map((r) => r.id), [K]);
  const gone = [{ id: 'docs', label: 'Docs', rows: [{ ...bulkRow('old'), name: 'lost', copies: [], bulk: false, gone: true }] }];
  assert.deepEqual(apart(placeKept(gone, keep(keptRow(1, 'lost')), [])).map((r) => r.id), [K]);
});

test('a kept item whose row holds a left-out pick, also through a hidden copy, stands apart', () => {
  const kept = keep(keptRow(1, 'tables'));
  for (const [groups, pick] of [[loads('new'), 'new'], [keepCopies(loads('new'), loads('old')), 'old']]) {
    const placed = placeKept(groups, kept, [pick]);
    assert.deepEqual([holds(placed, K), holds(placed, pick)], [['kept:skill:tables'], ['testing:row-tables', 'docs:row-tables']]);
    // The pick taken out: the row is the kept item's.
    assert.deepEqual(holds(placeKept(groups, kept, []), K), ['testing:row-tables', 'docs:row-tables']);
  }
});

test('two eligible copies are counted before a pick is looked for', () => {
  const twins = [{ id: 'docs', label: 'Docs', rows: [{ ...bulkRow('t1'), name: 'twin', copies: ['t1'] }, { ...bulkRow('t2'), name: 'twin', copies: ['t2'] }] }];
  // The second copy is free, but it is not the kept item's place.
  assert.deepEqual(holds(placeKept(twins, keep(keptRow(1, 'twin')), ['t1']), K), ['kept:skill:twin']);
});

test('a kept item taken out is listed only while it has no place', () => {
  const out = keep(keptRow(1, 'tables', { in: false }), keptRow(2, 'nowhere', { in: false }));
  assert.deepEqual(apart(placeKept(built(), out, [])).map((r) => r.id), ['kept:1:2']);
  assert.deepEqual(apart(placeKept(built(), out, ['id-tables'])).map((r) => r.id), [K, 'kept:1:2']);
});

test('a row carries no kept item over from the rows before', () => {
  const before = placeKept(loads('old'), keep(keptRow(1, 'tables'), keptRow(2, 'nowhere')), []);
  assert.deepEqual(holds(before, K).length, 2);
  for (const row of keepCopies(loads('new'), before).flatMap((g) => g.rows)) assert.deepEqual(row.copies, ['new', 'old']);
  assert.deepEqual([K, 'id-tables', null].map(isKept), [true, false, false]);
});

test('a plugin is placed by its repository, not by its name alone', () => {
  assert.deepEqual(holds(placeKept(built(), keep(keptPlugin(1, 'zeta', 'O/Zeta')), []), K), ['plugins:row-zeta']);
  for (const other of [keptPlugin(1, 'zeta', 'x/zeta'), keptPlugin(1, 'Zeta Studio', 'o/zeta'), keptPlugin(1, 'alpha', 'o/alpha')]) {
    assert.deepEqual(holds(placeKept(built(), keep(other), []), K), [`kept:plugin:${other.fields.repo}/${other.name.toLowerCase()}`]);
  }
  // A skill and a plugin may share a name.
  assert.deepEqual(holds(placeKept(built(), keep(keptRow(1, 'alpha')), []), K), ['kept:skill:alpha']);
});

test('a server is always under the heading', () => {
  const groups = [...built(), { id: 'other', label: 'Other', rows: [{ ...bulkRow('s'), name: 'io.example/db', copies: ['s'] }] }];
  assert.deepEqual(holds(placeKept(groups, keep(keptServer(1, 'io.example/db')), []), K), ['kept:mcp:io.example/db']);
});

test('the key of a kept row is the same after its number changed', () => {
  const keys = (row, item) => apart(placeKept(built(), new Map([[item, { ...keptRow(row, 'Nowhere') }]]), [])).map((r) => [r.key, r.id]);
  assert.deepEqual([keys(1, 'kept:1:1'), keys(4, 'kept:2:4')], [[['kept:skill:nowhere', 'kept:1:1']], [['kept:skill:nowhere', 'kept:2:4']]]);
});

test('a group with kept items alone has no button', () => {
  const placed = placeKept(built(), keep(keptRow(1, 'tables'), keptRow(2, 'nowhere')), []);
  const group = (id) => placed.find((g) => g.id === id).rows;
  // twin is in Docs too, but no group press takes it.
  assert.deepEqual([bulkRows(group('docs'), [K]), bulkRows(group('kept'), ['kept:1:2'])], [[], []]);
  assert.deepEqual(bulkRows(group('testing'), [K]).map((row) => row.id), ['id-lint']);
  // Taken out, the row is this computer's again.
  assert.deepEqual(bulkRows(group('docs'), []).map((row) => row.id), ['id-tables']);
});

test("a group's button and Select all skip kept items", () => {
  const every = placeKept(built(), keep(keptRow(1, 'tables'), keptRow(2, 'nowhere')), []).flatMap((g) => g.rows);
  const inKit = [K, 'kept:1:2'];
  const press = bulkPress(every, inKit);
  assert.deepEqual([press.add.map((item) => item.id), press.remove], [['p-zeta', 'p-alpha', 'id-lint', 'id-plain'], []]);
  const all = bulkPress(every, [...inKit, 'p-zeta', 'p-alpha', 'id-lint', 'id-plain']);
  assert.deepEqual([all.add, all.remove], [[], ['p-zeta', 'p-alpha', 'id-lint', 'id-plain']]);
  // They do take room.
  assert.equal(bulkPress(every, [...inKit, ...ids(45)]).room, roomWords(47, 50));
});

test("a kept item's words: alone, with a reason, with a local difference, blocked", () => {
  const item = keptRow(1, 'lint');
  const view = (words, state = 'kept') => onRow(state, words, { files: item.files });
  assert.deepEqual(keptView(item, ''), view('Kept as shared'));
  assert.deepEqual(keptView({ ...item, why: 'Too large for one Kit' }, ''), view('Kept as shared · Too large for one Kit'));
  // That this computer has another copy is said first.
  assert.deepEqual(keptView({ ...item, why: 'Too large for one Kit' }, 'Local copy differs'), view('Kept as shared · Local copy differs'));
  assert.deepEqual(keptView(item, differsWords('edits')), view('Kept as shared · Local copy differs'));
  assert.deepEqual(keptView({ ...item, blocked: 'May hold a secret' }, 'Local copy differs'), view('May hold a secret', 'left'));
  assert.deepEqual(keptView(keptServer(1, 'io.example/db'), ''), onRow('kept', 'Kept as shared'));
  assert.deepEqual(['edits', 'yours', 'source', 'same', 'missing', undefined].map(differsWords), ['Local copy differs', 'Local copy differs', 'Different local source', '', '', '']);
});

test('the count holds kept items: 5 of 5 included · 2 as files', () => {
  const answered = { state: 'doc', shared: [{ item: 'a' }, { item: 'b' }], packed: [{ item: 'c', files: [] }], excluded: [], kept: [{ item: K, files: [] }, { item: 'kept:1:2', fields: {} }] };
  assert.equal(buildLine(answered, [K, 'kept:1:2', 'a', 'b', 'c']), '5 of 5 included · 2 as files');
});

// A timer moved by hand: `end()` runs the waits that are still set.
function asker() {
  const timers = new Map();
  const calls = [];
  let last = 0;
  const quiet = quietAsk({
    ask: () => calls.push(quiet.waiting),
    setTimer: (run, wait) => {
      assert.equal(wait, 300);
      timers.set(++last, run);
      return last;
    },
    clearTimer: (id) => timers.delete(id),
  });
  const end = () => {
    for (const [id, run] of [...timers]) {
      timers.delete(id);
      run();
    }
  };
  return { quiet, calls, timers, end };
}

test('ten touches ask once, after the last', () => {
  const { quiet, calls, timers, end } = asker();
  assert.equal(quiet.waiting, false);
  for (let at = 0; at < 10; at += 1) quiet.touch();
  assert.equal(timers.size, 1);
  assert.equal(quiet.waiting, true);
  assert.equal(calls.length, 0);
  end();
  // Nothing waits any more when ask() runs.
  assert.deepEqual(calls, [false]);
  assert.equal(quiet.waiting, false);
});

test('cancel drops the ask', () => {
  const { quiet, calls, end } = asker();
  quiet.touch();
  quiet.cancel();
  assert.equal(quiet.waiting, false);
  end();
  assert.equal(calls.length, 0);
});

test('nothing is asked while held, and release asks once', () => {
  const { quiet, calls, end } = asker();
  quiet.touch();
  quiet.hold();
  end();
  for (let at = 0; at < 3; at += 1) quiet.touch();
  end();
  assert.equal(calls.length, 0);
  assert.equal(quiet.waiting, true);
  quiet.touch();
  quiet.release();
  end();
  assert.equal(calls.length, 1);
  assert.equal(quiet.waiting, false);
});

test('release asks once with no touch', () => {
  const { quiet, calls } = asker();
  quiet.hold();
  assert.equal(quiet.waiting, true);
  quiet.release();
  assert.equal(calls.length, 1);
});

test('cancel does not end a hold: a later touch still waits for release', () => {
  const { quiet, calls, end } = asker();
  quiet.hold();
  quiet.cancel();
  assert.equal(quiet.waiting, true);
  quiet.touch();
  end();
  assert.equal(calls.length, 0);
  quiet.release();
  assert.equal(calls.length, 1);
});
