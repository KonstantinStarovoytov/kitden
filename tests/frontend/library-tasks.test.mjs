import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as tasks from '../../src/kitden/web/static/js/library-tasks.js';

const { kindLabel, kindRows, taskItems } = tasks;

test('the icon row is gone: no task icons and no tasksHere', () => {
  assert.equal('TASK_ICONS' in tasks, false);
  assert.equal('tasksHere' in tasks, false);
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

test('the menu keeps the kinds in their order with corrections, and no All items or All skills', () => {
  assert.deepEqual(kindRows(ANSWER, serverTasks).map((row) => row.id), ['ui-design', 'testing', 'other']);
  const fixed = (entry) => (entry.id === 's3' ? ['automation', 'docs'] : serverTasks(entry));
  const here = kindRows(ANSWER, fixed).map((row) => row.id);
  assert.deepEqual(here, ['ui-design', 'testing', 'docs', 'automation']);
  for (const choice of ['all', 'skills', 'other']) assert.equal(here.includes(choice), false);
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

test('a skill in two groups counts once', () => {
  const twice = { ...KIND_ANSWER, groups: [...KIND_ANSWER.groups, { id: 'project', items: [{ id: 's2', kind: 'skill', cells: {}, tasks: ['ui-design', 'testing'] }] }] };
  assert.deepEqual(kindRows(twice, serverTasks), kindRows(KIND_ANSWER, serverTasks));
  assert.deepEqual(taskItems(twice, 'testing', serverTasks), new Set(['s2']));
});

test('the menu has no Other when every skill has a kind, and Other follows corrections', () => {
  const all = (entry) => (entry.tasks && entry.tasks.length ? entry.tasks : ['docs']);
  assert.equal(kindRows(KIND_ANSWER, all).some((row) => row.id === 'other'), false);
  const fixed = (entry) => (entry.id === 's3' ? ['docs'] : serverTasks(entry));
  assert.deepEqual(kindRows(KIND_ANSWER, fixed).at(-1), { id: 'other', label: 'Other', count: 1 });
  assert.deepEqual(kindRows({ columns: [], groups: [] }, serverTasks), []);
});
