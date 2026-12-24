// Pick missing plugins and skills in the comparison. The map supplies the names and
// icons. Only the server's offer for that exact item can put a plus in the other cell.
import { button, el, icon } from "./dom.js";
import { followTray } from "./details.js";
import { D } from "./motion.js";
import { CLIENT_NAMES, mark } from "./parts.js";
import { review, showRowReview } from "./review.js";
import { state } from "./store.js";
import { keyFor, trayRow } from "./tray.js";

// Shorten the shaft and bend the arrowhead into the same check in either direction.
// A second press starts from the shape on screen.
export function arrow(right) {
  const node = icon("arrow-right", 22, "mirror-arrow");
  const [shaft, head] = node.children;
  const x = (n) => 12 + (right ? n : -n);
  const start = [[x(2), 7], [x(7), 12], [x(2), 17]];
  const end = [[4, 12], [9, 17], [19, 7]];
  if (right) end.reverse();
  let progress = 0;
  let frame;
  function paint(t) {
    progress = t;
    shaft.style.opacity = String(Math.max(0, 1 - 2.8 * t));
    shaft.setAttribute("d", `M${x(-7 + 13 * t)} 12H${x(7)}`);
    const point = ([a, b], i) => `${a + (end[i][0] - a) * t} ${b + (end[i][1] - b) * t}`;
    head.setAttribute("d", "M" + start.map(point).join("L"));
  }
  paint(0);
  function set(on, animate) {
    if (frame !== undefined) cancelAnimationFrame(frame);
    node.classList.toggle("checked", on);
    const from = progress;
    const to = Number(on);
    const duration = animate && D(on ? 510 : 220);
    if (!duration || from === to) return paint(to);
    const began = performance.now();
    function step(now) {
      // Off the page: it comes back, if it does, as it would have ended.
      if (!node.isConnected) return paint(to);
      const t = Math.min(1, Math.max(0, (now - began) / duration));
      const ease = 1 - (1 - t) ** 3 * (1 + 2.3 * t);
      paint(from + (to - from) * ease);
      frame = t < 1 ? requestAnimationFrame(step) : undefined;
    }
    frame = requestAnimationFrame(step);
  }
  return { node, set };
}

export function cell(item, glyph, tag = "span") {
  const node = el(tag, "mirror-cell");
  node.append(icon(glyph, 14), el("span", "cut", item.name));
  node.title = item.name;
  return node;
}

export function mirrorTitle(clients) {
  const heads = clients.map((id) => {
    const node = el("span", "mirror-client");
    node.append(mark(id), CLIENT_NAMES[id] || id);
    return node;
  });
  return [heads[0], el("span", "arrow", " ↔ "), heads[1]];
}

export function comparing() {
  const grid = el("div", "mirror");
  for (let row = 0; row < 3; row++) {
    grid.append(el("span", "sk"), el("span"), el("span", "sk"));
  }
  const status = el("div", "mirror-status");
  status.setAttribute("role", "status");
  status.append(el("span", "spinner late"), "Comparing plugins and skills…");
  grid.append(status);
  return grid;
}

export function mirrorCard(clients, title, blocks, diff, project, icons, back) {
  const heads = [title[0], title[2]];
  const options = [];
  const grid = el("div", "mirror");
  const targets = clients.map((client) => ({ client }));
  const body = { action: "project.align", targets, params: { project } };
  const key = keyFor(body);
  const chosen = new Set();
  for (const { item } of blocks) {
    const entry = diff.get(item.id);
    if (!entry || !["skill", "plugin"].includes(item.kind)) continue;
    const offer = entry.mirror;
    const states = clients.map((id) => entry.cells[id]?.state);
    const off = states.includes("off") && states.includes("on");
    if (!offer && !off) continue;
    const right = offer ? offer.to === clients[1] : states[1] === "off";
    const source = cell(item, icons[item.kind]);
    const target = offer ? cell(item, icons[item.kind], "button") : el("span", "mirror-off", "Off");
    const link = offer ? arrow(right) : null;
    grid.append(right ? source : target, link ? link.node : el("span"), right ? target : source);
    if (!offer) continue;
    target.type = "button";
    target.dataset.focus = `mirror:${item.id}`;
    target.setAttribute("aria-label", `Add ${item.name} to ${CLIENT_NAMES[offer.to]}`);
    target.append(icon("plus", 15, "mirror-plus"));
    const note = el("p", "note mirror-note", offer.note);
    if (offer.note) grid.append(note);
    function set(on, animate = true) {
      if (on) chosen.add(offer.key);
      else chosen.delete(offer.key);
      target.setAttribute("aria-pressed", String(on));
      note.hidden = !on;
      link.set(on, animate);
    }
    target.addEventListener("click", () => {
      set(!chosen.has(offer.key));
      update();
    });
    options.push({ offer, set, target });
  }
  if (!options.length) return null;

  const actions = el("div", "mirror-actions");
  const all = button("Select all", () => {
    const on = chosen.size !== options.length;
    for (const { set, offer } of options) if (chosen.has(offer.key) !== on) set(on);
    update();
  }, "btn ghost small");
  const preview = button("Preview", async () => {
    // The gaps are only for the project they were read for, while this card shows.
    if (!preview.isConnected || project !== (state.project || null)) return;
    const row = trayRow(key);
    if (row?.part) return showRowReview(row, back);
    if (!chosen.size) return;
    const params = { project, chosen: [...chosen] };
    await review({ ...body, params }, { back: ({ queued }) => {
      const added = trayRow(key);
      if (queued && added?.part && preview.isConnected) showRowReview(added, back);
    } });
  }, "btn small primary");
  actions.append(all, preview);
  function update() {
    all.textContent = chosen.size === options.length ? "Clear selection" : "Select all";
    preview.disabled = !chosen.size;
    preview.textContent = chosen.size ? `Preview (${chosen.size})` : "Preview";
    heads.forEach((head, i) => {
      const count = options.filter(({ offer }) => offer.to === clients[i] && chosen.has(offer.key)).length;
      head.dataset.count = count ? "+" + count : "";
    });
  }
  // Unrelated tray changes must not clear a selection still being made.
  let synced;
  followTray(actions, key, (waiting) => {
    const current = waiting ? trayRow(key).body.params.chosen : null;
    if (synced === current) return;
    synced = current;
    const queued = current || [];
    for (const { offer, set, target } of options) {
      target.disabled = waiting;
      set(queued.includes(offer.key), false);
    }
    update();
    all.hidden = waiting;
    if (waiting) {
      preview.disabled = false;
      preview.textContent = "Show changes";
    }
  });
  return { list: grid, after: actions };
}
