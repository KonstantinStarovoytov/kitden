// The Kits page's build screen: the client's plugins and skills on the left, the Kit on the right,
// drawn as the Library's comparison (library-mirror.js). A plus puts its item in the Kit, a second
// press takes it out; a group's button and Select all do it for their rows.
//
// The page (kits-page.js) owns the Kit and gives it here:
// `kit`: { client, session (kit-share.js shareSession), groups (kit-build.js Group[], or null while
//   they are read), said (the foot's line), leave() (back to the shelf), built }.
// `built` is this file's own: the nodes, made once and put back at each draw. They are made again
// only for other rows, so a pick or a redraw loses no focus and stops no arrow on its way.
import { button, el, icon } from "./dom.js";
import { NO_ITEMS } from "./kit-share.js";
import { rowButton } from "./kit-draft.js";
import { bulkPress, fullWords } from "./kit-build.js";
import { stackCue, stackMark } from "./kit-stack.js";
import { KIND_ICONS } from "./kits.js";
import { arrow, cell } from "./library-mirror.js";
import { CLIENT_NAMES, mark } from "./parts.js";

export const NEW_KIT = "New Kit";

function headNodes(kit) {
  const back = button("Kits", () => kit.leave(), "btn ghost small kits-back");
  back.prepend(icon("arrow-left", 14));
  back.dataset.focus = "kits:back";
  const head = el("div", "page-head kits-head");
  head.append(el("h1", null, kit.session.name || NEW_KIT));
  return [back, head];
}

// The empty places of three rows, while the items are read.
function emptyRows() {
  const grid = el("div", "mirror kit-mirror");
  for (let row = 0; row < 3; row++) grid.append(el("span", "sk"), el("span"), el("span", "sk"));
  grid.setAttribute("aria-busy", "true");
  grid.setAttribute("aria-label", "Loading");
  return grid;
}

function columnHeads(client, stack) {
  const from = el("span", "mirror-client");
  from.append(mark(client), CLIENT_NAMES[client] || client);
  const to = el("span", "mirror-client");
  to.append("Kit", stack);
  return [from, el("span"), to];
}

// One row of the grid: { nodes, set }. `set(on, animate)` shows whether its item is in the Kit;
// null for a row that cannot go in.
function mirrorRow({ key, id, kind, name, why }, on, press) {
  const item = { name };
  const note = why ? el("p", "note mirror-note", why) : null;
  const source = cell(item, KIND_ICONS[kind]);
  if (!id) return { nodes: [source, el("span"), el("span"), ...(note ? [note] : [])], set: null };
  const link = arrow(true);
  const target = cell(item, KIND_ICONS[kind], "button");
  target.type = "button";
  target.dataset.focus = `kits:row:${key}`;
  target.setAttribute("aria-label", `Add ${name} to Kit`);
  target.append(icon("plus", 15, "mirror-plus"));
  target.addEventListener("click", press);
  const set = (now, animate) => {
    target.setAttribute("aria-pressed", String(now));
    if (note) note.hidden = now;
    link.set(now, animate);
  };
  set(on, false);
  return { nodes: [source, link.node, target, ...(note ? [note] : [])], set };
}

// The grid and the foot for the Kit's groups, and `update()`: what changed in the picks, shown.
function bodyNodes(kit) {
  const { client, groups, session } = kit;
  let shown = new Set(session.picked);
  const stack = stackMark(shown.size);
  const line = el("p", "muted kit-room-line", kit.said);
  line.setAttribute("aria-live", "polite");
  const say = (words) => {
    kit.said = words || "";
    if (line.textContent !== kit.said) line.textContent = kit.said;
  };

  const one = ({ id, kind, name }) => {
    if (session.picked.includes(id)) session.remove(id);
    else if (!session.addMany([{ id, kind, name }])) return say(fullWords(session.picked));
    return say("");
  };
  const many = (rows) => {
    const { add, remove, room } = bulkPress(rows, session.picked);
    if (add.length) session.addMany(add);
    for (const id of remove) session.remove(id);
    say(room);
  };
  const canBulk = (rows) => rows.some((row) => row.bulk);
  const allIn = (rows) => {
    const { add, room } = bulkPress(rows, [...shown]);
    return !add.length && !room;
  };

  const grid = el("div", "mirror kit-mirror");
  grid.append(...columnHeads(client, stack));
  // An item in two groups has a row in each.
  const setters = new Map();
  // What says whether all of some rows are in: the group buttons and Select all.
  const names = [];
  for (const group of groups) {
    const head = el("div", "mirror-group");
    head.append(el("h2", null, group.label));
    if (canBulk(group.rows)) {
      const press = rowButton(group.label, false, false, () => many(group.rows));
      press.dataset.focus = `kits:group:${group.id}`;
      names.push(() => {
        const on = allIn(group.rows);
        press.classList.toggle("on", on);
        press.setAttribute("aria-pressed", String(on));
        press.setAttribute("aria-label", `${on ? "Remove" : "Add"} ${group.label} ${on ? "from" : "to"} Kit`);
      });
      head.append(press);
    }
    grid.append(head);
    for (const row of group.rows) {
      const { nodes, set } = mirrorRow(row, shown.has(row.id), () => one(row));
      grid.append(...nodes);
      if (set) setters.set(row.id, [...(setters.get(row.id) || []), set]);
    }
  }

  const foot = el("div", "kit-build-foot");
  const every = groups.flatMap((group) => group.rows);
  if (canBulk(every)) {
    const all = button("", () => many(every), "btn ghost small");
    all.dataset.focus = "kits:all";
    names.push(() => { all.textContent = allIn(every) ? "Clear selection" : "Select all"; });
    foot.append(all);
  }
  foot.append(line);

  const name = () => names.forEach((fn) => fn());
  name();
  const update = () => {
    const was = shown;
    shown = new Set(session.picked);
    for (const [id, sets] of setters) {
      if (was.has(id) !== shown.has(id)) sets.forEach((set) => set(shown.has(id), true));
    }
    stackCue(stack, was.size, shown.size);
    name();
  };
  return { body: groups.length ? [grid, foot] : [el("p", "muted", NO_ITEMS)], update };
}

// Draw the build screen of `kit` in `main`; `instead`: nodes that stand in the place of the rows
// (a question, or why there are none).
export function drawBuilder(main, kit, instead = null) {
  if (!kit.built) kit.built = { head: headNodes(kit), rows: null, body: null, update: null };
  const { built } = kit;
  main.append(...built.head);
  if (instead) main.append(...instead);
  else if (!kit.groups) main.append(emptyRows());
  else {
    const rows = JSON.stringify(kit.groups);
    if (rows !== built.rows) Object.assign(built, { rows, ...bodyNodes(kit) });
    main.append(...built.body);
  }
}

// The picks changed: show it on the nodes that are there.
export function updateBuilder(kit) {
  if (kit.built && kit.built.update) kit.built.update();
}
