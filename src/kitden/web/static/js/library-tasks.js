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

// The menu's rows: a choice with nothing is left out, unless it is the one on; All items always
// shows.
export function taskMenuRows(counts, choice) {
  return TASK_CHOICES
    .filter((id) => id === "all" || id === choice || counts[id] > 0)
    .map((id) => ({ id, label: TASK_LABELS[id], count: counts[id] }));
}
