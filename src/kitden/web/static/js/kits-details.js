// A picked row's Details on the Kits page (kits-builder.js), in the app's panel beside the page:
// what the answer says of the picked copy, the text of its files, Choose a public copy…, and under
// Technical details the fields the Kit's file holds for it and the file's name. They follow the
// session: with no answer for the Kit as it is now a wait stands there, so a text on screen is
// always the text of the file Download would save. After a failed scan none is on its way: they say
// that it failed. Details of an item that left the Kit close. The row's own Choose a public copy…
// opens the catalog with no Details (chooseCopy). A kept item's show its own files or fields, as they
// were shared, also while no answer is there.
//
// `kit.shown`: { id (the item's: a picked inventory id, or a kept item), from (the focus key of what
// opened it), kind, name, head, body, redraw(), away (the
// catalog is in the panel's place), panel (that catalog's panelState.current) }, or null. A catalog
// opened from the row has only `id`, `away` and `panel`.
import { CHOOSE_COPY, fieldRow, FILE_NAME, FILES_CAN, filesBlock, kitFields, kitFileName, NOT_MATCHED, pickCopy, progress, usableName } from "./kit-share.js";
import { $, button, el } from "./dom.js";
import { technical } from "./details.js";
import { current, noFile, waits } from "./kit-build.js";
import { SCAN_FAILED } from "./kits.js";
import { closePanel, header, isPanelOpen, openPanel, panelState, whenGone } from "./panel.js";

// The file's fields for one item. A skill's have a commit, a plugin's none. The file names a plugin
// by its id (`plugin`, "name@market"), which the name on screen may not be; of two plugins with one
// name, the repository of its marketplace (`market`) tells which. When nothing tells, none is shown.
export function itemFields(text, { kind, name, plugin, market }) {
  const id = plugin || name;
  const found = kitFields(text).filter(({ title, key }) => (kind === "skill" ? Boolean(key) && title === name : !key && (title === id || id.startsWith(`${title}@`))));
  const own = found.filter(({ path }) => market?.toLowerCase() === `github.com/${path}`.toLowerCase());
  return [own, found].find((fields) => fields.length === 1) || [];
}

// Show `kit.shown` in the panel, and hear when it leaves it.
function show(kit) {
  const { shown } = kit;
  shown.away = false;
  shown.redraw();
  openPanel([shown.head, shown.body], { float: true });
  panelState.current = { type: "kit-row", item: shown.id };
  whenGone(shown.head, () => {
    if (kit.shown === shown && !shown.away) kit.shown = null;
  });
}

// Open the Details of `item` ({ id, kind, name }, a plugin's also `plugin` and `market`:
// kit-build.js Row). `choose(id, result)` puts a public copy in the Kit for it; `look(view)` is what
// `view` says of it (kits-builder.js viewOf).
export function openRow(kit, item, { choose, look }) {
  const { session } = kit;
  const said = el("p", "muted kit-say");
  said.setAttribute("aria-live", "polite");
  const wait = progress("Making the Kit");
  const part = el("div", "kit-row-part");
  const body = el("div", "body add-body kit-body");
  body.append(said, wait, part);
  const pick = () => {
    if (kit.saver.paused) return undefined;
    shown.away = true;
    const back = (took) => {
      show(kit);
      if (!took) part.querySelector("button")?.focus({ preventScroll: true });
    };
    const opened = pickCopy({ item, session: { get picked() { return session.picked; }, choose }, back });
    shown.panel = panelState.current;
    return opened;
  };
  let drawn = null;
  const redraw = () => {
    const view = waits(kit) ? null : kit.view;
    const { paused } = kit.saver; // no file is being made
    const now = look(view);
    const kept = session.kept.get(item.id);
    const failed = view && view.state === "failed" ? view.message : "";
    const scanFailed = kit.view?.scanFailed ? SCAN_FAILED : "";
    // A pick's words come from the file; a kept item has its own with no file too.
    const inFile = ["ready", "files"].includes(now.state) || (now.state === "kept" && current(view) && !noFile(view));
    let fields = now.state === "ready" ? itemFields(session.kit, item) : [];
    if (kept?.fields) fields = [fieldRow(kept.fields)];
    const facts = now.unknown ? [NOT_MATCHED, ...(item.kind === "skill" && !session.files ? [FILES_CAN] : [])] : [];
    const file = kitFileName(usableName(session.name));
    const next = JSON.stringify([now, failed, scanFailed, fields, facts, inFile, paused]);
    if (next === drawn) {
      // A new name changes the file's name only: Technical details stay as open as they are.
      if (inFile) [...part.querySelectorAll(".tech-row .mono")].at(-1).textContent = file;
      return;
    }
    drawn = next;
    const had = part.contains(document.activeElement);
    said.textContent = failed || scanFailed || now.words;
    said.hidden = !said.textContent;
    said.classList.toggle("error", Boolean(failed));
    wait.hidden = now.state !== "in" || Boolean(failed || scanFailed || paused);
    part.replaceChildren(
      ...facts.map((fact) => el("p", "muted", fact)),
      ...(now.files.length ? [filesBlock(now.files)] : []),
      ...(now.pick ? [button(CHOOSE_COPY, pick, "btn small")] : []),
      ...(inFile || fields.length ? [technical([...fields, ...(inFile ? [{ title: FILE_NAME, key: file }] : [])])] : []),
    );
    if (now.pick && paused) part.querySelector(".btn").setAttribute("aria-disabled", "true");
    part.hidden = !part.children.length;
    if (had) body.parentElement?.focus({ preventScroll: true });
  };
  const shown = { ...item, head: header("Kits", item.name, null), body, redraw, away: false, panel: null };
  kit.shown = shown;
  show(kit);
}

// Choose a public copy… from the row of the picked `item`: the catalog at once. Back and Close go to
// what opened it. `stands()`: a row still stands for this copy; when none does, Use takes nothing.
// `closed()` runs as the catalog goes, before the focus goes back.
export function chooseCopy(kit, item, { choose, stands, closed }) {
  const { session } = kit;
  const shown = { id: item.id, away: true, panel: null };
  kit.shown = shown;
  pickCopy({ item, session: { get picked() { return stands() ? session.picked : []; }, choose }, back: () => closePanel() });
  shown.panel = panelState.current;
  whenGone($("#drawer").firstElementChild, () => {
    if (kit.shown === shown) kit.shown = null;
    closed();
  });
}

// The items or the answer changed.
export function updateRow(kit) {
  if (!kit.shown) return;
  if (!kit.session.items.includes(kit.shown.id)) closeRow(kit);
  else if (!kit.shown.away) kit.shown.redraw();
}

// A press that reaches GitHub is out: a catalog takes no choice now, so it closes. The button pressed
// has the focus (kits-builder.js begins).
export function closeCatalog(kit) {
  if (kit.shown?.away) closeRow(kit);
}

// The item, the Kit or its screen went: its Details close, and so does the catalog opened from them.
// Focus goes back to the page only when it was in the panel.
export function closeRow(kit) {
  const { shown } = kit;
  if (!shown) return;
  kit.shown = null;
  if (!isPanelOpen() || (shown.away ? panelState.current !== shown.panel : !shown.head.isConnected)) return;
  closePanel({ focus: Boolean(document.activeElement?.closest("#drawer")) });
}
