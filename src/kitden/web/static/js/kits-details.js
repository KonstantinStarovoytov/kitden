// A picked row's Details on the Kits page (kits-builder.js), in the app's panel beside the page:
// what the answer says of the picked copy, the text of its files, Choose a public copy…, and under
// Technical details the fields the Kit's file holds for it. They follow the session: with no answer
// for the Kit as it is now a wait stands there, so a text on screen is always the text of the file
// Download would save. Details of an item that left the Kit close.
//
// `kit.shown`: { id (the picked inventory id), kind, name, head, body, redraw(), away (the
// catalog is in the panel's place), panel (that catalog's panelState.current) }, or null.
import { CHOOSE_COPY, filesBlock, kitFields, pickCopy, progress } from "./kit-share.js";
import { button, el } from "./dom.js";
import { technical } from "./details.js";
import { rowView } from "./kit-build.js";
import { closePanel, header, isPanelOpen, openPanel, panelState, whenGone } from "./panel.js";

// The file's fields for one item. A Kit names an item of a kind once; a skill's fields have a
// commit, a plugin's none, and a plugin here may carry its marketplace ("name@market").
export function itemFields(text, { kind, name }) {
  return kitFields(text).filter(({ title, key }) => (kind === "skill" ? Boolean(key) && title === name : !key && (title === name || name.startsWith(`${title}@`))));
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

// Open the Details of the picked `item` ({ id, kind, name }). `choose(id, result)` puts a public
// copy in the Kit for it.
export function openRow(kit, item, choose) {
  const { session, quiet } = kit;
  const said = el("p", "muted kit-say");
  said.setAttribute("aria-live", "polite");
  const wait = progress("Making the Kit");
  const part = el("div", "kit-row-part");
  const body = el("div", "body add-body kit-body");
  body.append(said, wait, part);
  const pick = () => {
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
    const view = quiet.waiting ? null : kit.view;
    const now = rowView(item.id, session.picked, view);
    const failed = view && view.state === "failed" ? view.message : "";
    const fields = now.state === "ready" ? itemFields(session.kit, item) : [];
    const next = JSON.stringify([now, failed, fields]);
    if (next === drawn) return;
    drawn = next;
    const had = part.contains(document.activeElement);
    said.textContent = failed || now.words;
    said.hidden = !said.textContent;
    said.classList.toggle("error", Boolean(failed));
    wait.hidden = now.state !== "in" || Boolean(failed);
    part.replaceChildren(
      ...(now.files.length ? [filesBlock(now.files)] : []),
      ...(now.pick ? [button(CHOOSE_COPY, pick, "btn small")] : []),
      ...(fields.length ? [technical(fields)] : []),
    );
    part.hidden = !part.children.length;
    if (had) body.parentElement?.focus({ preventScroll: true });
  };
  const shown = { ...item, head: header("Kits", item.name, null), body, redraw, away: false, panel: null };
  kit.shown = shown;
  show(kit);
}

// The picks or the answer changed.
export function updateRow(kit) {
  if (!kit.shown) return;
  if (!kit.session.picked.includes(kit.shown.id)) closeRow(kit);
  else if (!kit.shown.away) kit.shown.redraw();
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
