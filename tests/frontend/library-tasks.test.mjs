import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ICONS } from '../../src/kitden/web/static/js/icons.js';
import { TASK_ICONS, kindLabel, kindRows, taskItems, tasksHere } from '../../src/kitden/web/static/js/library-tasks.js';
import { TASKS } from '../../src/kitden/web/static/js/words.js';

test('each task has its icon, and the icon is in the set', () => {
  assert.deepEqual(TASK_ICONS, { 'ui-design': 'palette', 'code-review': 'git-pull-request', testing: 'clipboard-check', docs: 'book-open', automation: 'cog-cycle' });
  for (const name of Object.values(TASK_ICONS)) assert.ok(Array.isArray(ICONS[name]) && ICONS[name].length > 0, name);
  assert.deepEqual(Object.keys(TASK_ICONS), TASKS.map(([id]) => id));
});

// A small List answer: two groups, a plugin, a hook and three skills.
const ANSWER = {
  columns: [],
  groups: [
    { id: 'a', items: [
      { id: 'p', kind: 'plugin', cells: {} },
      { id: 's1', kind: 'skill', cells: {}, tasks: ['ui-design'] },
    ] },
    { id: 'b', items: [
      { id: 'h', kind: 'hook', cells: {} },
      { id: 's2', kind: 'skill', cells: {}, tasks: ['ui-design', 'testing'] },
      { id: 's3', kind: 'skill', cells: {}, tasks: [] },
    ] },
  ],
};
const serverTasks = (entry) => entry.tasks || [];

test('taskItems gives the ids of the skills a task keeps, with the tasks from tasksOf', () => {
  assert.deepEqual(taskItems(ANSWER, 'ui-design', serverTasks), new Set(['s1', 's2']));
  assert.deepEqual(taskItems(ANSWER, 'testing', serverTasks), new Set(['s2']));
  assert.deepEqual(taskItems(ANSWER, 'docs', serverTasks), new Set());
  const fixed = (entry) => (entry.id === 's3' ? ['ui-design'] : serverTasks(entry));
  assert.deepEqual(taskItems(ANSWER, 'ui-design', fixed), new Set(['s1', 's2', 's3']));
});

test('tasksHere gives the tasks that have a skill, in the menu\'s order', () => {
  assert.deepEqual(tasksHere(ANSWER, serverTasks), ['ui-design', 'testing']);
  const fixed = (entry) => (entry.id === 's3' ? ['automation', 'docs'] : serverTasks(entry));
  const here = tasksHere(ANSWER, fixed);
  assert.deepEqual(here, ['ui-design', 'testing', 'docs', 'automation']);
  for (const choice of ['all', 'skills', 'other']) assert.equal(here.includes(choice), false);
  assert.deepEqual(tasksHere({ columns: [], groups: [] }, serverTasks), []);
});

const KIND_ANSWER = { columns: [], groups: [{ id: 'a', items: [
  ...ANSWER.groups[0].items,
  ...ANSWER.groups[1].items,
  { id: 's4', kind: 'skill', cells: {}, tasks: [] },
] }] };

test('the menu lists the kinds that have a skill here, then Other', () => {
  assert.deepEqual(kindRows(KIND_ANSWER, serverTasks), [
    { id: 'ui-design', label: 'UI & design', count: 2 },
    { id: 'testing', label: 'Testing', count: 1 },
    { id: 'other', label: 'Other', count: 2 },
  ]);
  assert.deepEqual([...taskItems(KIND_ANSWER, 'other', serverTasks)].sort(), ['s3', 's4']);
  assert.equal(kindLabel('other'), 'Other');
  assert.equal(kindLabel('ui-design'), 'UI & design');
});

test('the menu has no Other when every skill has a kind, and Other follows corrections', () => {
  const all = (entry) => (entry.tasks && entry.tasks.length ? entry.tasks : ['docs']);
  assert.equal(kindRows(KIND_ANSWER, all).some((row) => row.id === 'other'), false);
  const fixed = (entry) => (entry.id === 's3' ? ['docs'] : serverTasks(entry));
  assert.deepEqual(kindRows(KIND_ANSWER, fixed).at(-1), { id: 'other', label: 'Other', count: 1 });
  assert.deepEqual(kindRows({ columns: [], groups: [] }, serverTasks), []);
});
