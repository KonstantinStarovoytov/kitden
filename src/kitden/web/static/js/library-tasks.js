// The Library List's Task menu: which top-level skills a task keeps, and how many each choice
// has. Pure: library.js draws the menu and the rows. The server gives each skill its task ids
// (views/tasks.py); their labels are words.js TASKS.
import { TASKS } from "./words.js";

// The menu's choices in order: All items (the whole List), All skills, each task, then Other
// (skills with no task).
const TASK_LABELS = { all: "All items", skills: "All skills", ...Object.fromEntries(TASKS), other: "Other" };
export const TASK_CHOICES = Object.keys(TASK_LABELS);
export const TASK_WORDS = { menu: "Task", clear: "Clear task", empty: "No skills to show" };
// The menu button's words: "Task" with All items, else the choice's label.
export const taskLabel = (choice) => (choice === "all" ? TASK_WORDS.menu : TASK_LABELS[choice]);

// The server's tasks of a List entry.
const serverTasks = (entry) => entry.tasks || [];

function keeps(entry, choice, tasksOf) {
  if (choice === "all") return true;
  if (entry.kind !== "skill") return false;
  if (choice === "skills") return true;
  const tasks = tasksOf(entry);
  return choice === "other" ? tasks.length === 0 : tasks.includes(choice);
}

// The List's answer narrowed to one choice, and each choice's count of distinct rows in the answer
// as it came (after project, shown clients, search and Needs attention; folded groups count too).
// A kept group loses its note and says how many rows it keeps (`matches`); an empty one goes.
// `tasksOf(entry)` gives an entry's task ids: the server's by default. The answer is never changed;
// All items returns it as it is.
export function filterByTask(answer, choice, tasksOf = serverTasks) {
  const seen = Object.fromEntries(TASK_CHOICES.map((id) => [id, new Set()]));
  for (const group of answer.groups) {
    for (const entry of group.items) {
      for (const id of TASK_CHOICES) if (keeps(entry, id, tasksOf)) seen[id].add(entry.id);
    }
  }
  const counts = Object.fromEntries(TASK_CHOICES.map((id) => [id, seen[id].size]));
  if (choice === "all") return { answer, counts };
  const groups = answer.groups
    .map((group) => {
      const items = group.items.filter((entry) => keeps(entry, choice, tasksOf));
      return { ...group, note: null, items, matches: new Set(items.map((entry) => entry.id)).size };
    })
    .filter((group) => group.items.length);
  return { answer: { ...answer, groups }, counts };
}

// Each task's icon on the Library map (icons.js), in the menu's order.
export const TASK_ICONS = { "ui-design": "palette", "code-review": "git-pull-request", testing: "clipboard-check", docs: "book-open", automation: "cog-cycle" };

// The ids of the entries a task keeps.
export function taskItems(answer, task, tasksOf) {
  const kept = filterByTask(answer, task, tasksOf).answer.groups;
  return new Set(kept.flatMap((group) => group.items.map((entry) => entry.id)));
}

// The tasks that keep a skill in the answer, in the menu's order.
export function tasksHere(answer, tasksOf) {
  const { counts } = filterByTask(answer, "all", tasksOf);
  return TASK_IDS.filter((id) => counts[id] > 0);
}

// The funnel menu's rows: each kind with a skill here, in the menu's order, then Other when a skill
// has no kind. Counts are filterByTask's.
export function kindRows(answer, tasksOf) {
  const { counts } = filterByTask(answer, "all", tasksOf);
  return [...TASK_IDS, "other"].filter((id) => counts[id] > 0).map((id) => ({ id, label: TASK_LABELS[id], count: counts[id] }));
}

// A kind's name, for the filter's chip.
export const kindLabel = taskLabel;

// The menu's rows: a choice with nothing is left out, unless it is the one on; All items always
// shows.
export function taskMenuRows(counts, choice) {
  return TASK_CHOICES
    .filter((id) => id === "all" || id === choice || counts[id] > 0)
    .map((id) => ({ id, label: TASK_LABELS[id], count: counts[id] }));
}

// Corrections ------------------------------------------------------------------------------------
// A person's own tasks for a skill, set in its Details (library-details.js tasksNode). They stay in
// this browser only, under one key: `{ v: 1, skills: { <id>: [task ids] } }`, where `[]` is Other.
// A skill's key (taskKeys) is the server's row key (views/load_map.py row_key, a hash of 16
// characters), never a name or a path; an entry whose id is anything else gets no correction. Storage that refuses a write
// keeps them in memory for the tab; a damaged value, another version or an unknown task id is
// left out.
export const TASK_FIXES_KEY = "kitden-skill-tasks";
const FIXES_VERSION = 1;
const TASK_IDS = TASKS.map(([id]) => id);
export const fixableId = (id) => typeof id === "string" && /^[0-9a-f]{16}$/.test(id);
// What a storage would not keep, by storage; NO_STORAGE stands for a page that has none.
const keptHere = new WeakMap();
const NO_STORAGE = {};

// The page's own storage; reading it can throw where the browser blocks it.
function pageStorage() {
  try {
    return globalThis.localStorage || NO_STORAGE;
  } catch {
    return NO_STORAGE;
  }
}

// The known task ids of a stored list, in menu order; null when the list says nothing known.
function knownTasks(tasks) {
  if (!Array.isArray(tasks)) return null;
  const known = TASK_IDS.filter((id) => tasks.includes(id));
  return known.length || !tasks.length ? known : null;
}

// Every correction: `{ <id>: [task ids] }`.
export function taskFixes(storage = pageStorage()) {
  const store = storage || NO_STORAGE;
  if (keptHere.has(store)) return keptHere.get(store);
  try {
    const stored = JSON.parse(store.getItem(TASK_FIXES_KEY));
    const skills = stored && stored.v === FIXES_VERSION ? stored.skills : null;
    if (!skills || typeof skills !== "object" || Array.isArray(skills)) return {};
    const fixes = {};
    for (const [id, tasks] of Object.entries(skills)) {
      const known = fixableId(id) ? knownTasks(tasks) : null;
      if (known) fixes[id] = known;
    }
    return fixes;
  } catch {
    return {}; // no storage, or a damaged value
  }
}

// Keep a skill's tasks (`null`: back to Kitden's own).
export function setTaskFix(id, tasks, storage = pageStorage()) {
  const store = storage || NO_STORAGE;
  const fixes = { ...taskFixes(store) };
  if (tasks) fixes[id] = TASK_IDS.filter((task) => tasks.includes(task));
  else delete fixes[id];
  try {
    store.setItem(TASK_FIXES_KEY, JSON.stringify({ v: FIXES_VERSION, skills: fixes }));
    keptHere.delete(store);
  } catch {
    keptHere.set(store, fixes);
  }
}

// The skills a correction would not surely be about: the server took their tasks from the name
// alone (another source has a skill of that name, or a client loads another one: Needs review),
// or two entries share the id.
export function unsureSkills(answer) {
  const seen = new Set();
  const unsure = new Set();
  for (const entry of answer.groups.flatMap((group) => group.items)) {
    if (entry.kind !== "skill") continue;
    const review = Object.values(entry.cells || {}).some((cell) => cell.state === "review");
    if (entry.same_name || review || seen.has(entry.id)) unsure.add(entry.id);
    seen.add(entry.id);
  }
  return unsure;
}

// A short hash made in the browser: 16 hex characters from two 32-bit FNV-1a hashes. An identity,
// not a secret.
function shortHash(text) {
  let a = 0x811c9dc5;
  let b = 0x050c5d1f;
  for (let i = 0; i < text.length; i += 1) {
    const code = text.charCodeAt(i);
    a = Math.imul(a ^ code, 0x01000193);
    b = Math.imul(b ^ code, 0x5bd1e995);
  }
  return [a, b].map((part) => (part >>> 0).toString(16).padStart(8, "0")).join("");
}

// The key each skill's correction is kept by, by entry (null: none). The row key stands for a
// name, which is the same skill wherever the user's own skills load; a project's own skill (the
// group "Only this project", views/library_map.py PROJECT, drawn only with that project picked)
// gets a hash of the project and its row key, so another project's skill of that name is not it.
export function taskKeys(answer, project) {
  const keys = new Map();
  for (const group of answer.groups) {
    for (const entry of group.items) {
      let key = entry.kind === "skill" && fixableId(entry.id) ? entry.id : null;
      if (key && group.kind === "project") key = project ? shortHash(`${project}\u001f${key}`) : null;
      keys.set(entry, key);
    }
  }
  return keys;
}

// filterByTask's `tasksOf` with the corrections for the List of `project`: a skill's own tasks
// where it has one, else the server's.
export function fixedTasks(answer, project, fixes = taskFixes()) {
  const unsure = unsureSkills(answer);
  const keys = taskKeys(answer, project);
  return (entry) => {
    const key = keys.get(entry);
    return key && !unsure.has(entry.id) && Object.hasOwn(fixes, key) ? fixes[key] : serverTasks(entry);
  };
}
