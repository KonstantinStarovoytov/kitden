// The preview tray: every change waits here, and all its rows are previewed as one change, so
// Apply all and Undo all write everything or nothing. This module holds the state and talks to
// the server; the dock draws it.
import { getJson, notPrepared, postJson } from "./api.js";
import { WAITS } from "./dom.js";
import { CLIENT_ORDER, WAITING } from "./parts.js";
import { busy, setBusy, state } from "./store.js";

// The states a change can end in after each verb. Read back in any other state it has not
// ended, so the page cannot say how it went.
const ENDED = {
  apply: ["verified", "stale", "restored", "cancelled", "undone", "undo_blocked"],
  undo: ["undone", "undo_blocked"],
};
export const LOST = "Could not confirm the result. Check Changes before trying again.";
// The end of an Apply whose preview the server no longer has.
export const GONE = "gone";
// An Apply the server refused before writing: the change is still in preview.
export const PREVIEWED = "previewed";
// The end of an Apply the server refused for this tab's link (401: Kitden restarted with a new
// link, security.py), so nothing was written; and what an Undo then says.
export const EXPIRED = "expired";
export const EXPIRED_LINE = "This tab's link expired. Open the link Kitden printed in the terminal.";

// The change as the server holds it now, or null when it cannot be read.
async function readChange(id) {
  try {
    return await getJson(`/api/changes/${encodeURIComponent(id)}`);
  } catch {
    return null;
  }
}

// How the change ended, read back from the server, when the answer cannot say.
async function readOutcome(id, verb) {
  const read = await readChange(id);
  return { after: read && ENDED[verb].includes(read.state) ? read : null, failure: LOST };
}

// How an Apply or an Undo ("apply", "undo") ended: the change as the server holds it, or why
// it failed. `body` goes with the request (Apply all sends the rows' titles).
export async function changeOutcome(id, verb, body) {
  const name = verb === "undo" ? "Undo" : "Apply";
  let result;
  try {
    result = await postJson(`/api/changes/${encodeURIComponent(id)}/${verb}`, body);
    if (result.status === 401) return verb === "apply" ? { after: { id, state: EXPIRED }, failure: null } : { after: null, failure: `Nothing was changed. ${EXPIRED_LINE}` };
    if (!result.data) throw new Error(`The ${name} answer had no body (${result.status}).`);
  } catch (error) {
    // No answer, or one with no body, yet the change may have run: ask the server how it ended.
    console.error(error);
    return readOutcome(id, verb);
  }
  if (result.data.id) return { after: result.data, failure: null };
  // 404: the server does not have the preview (it lives in memory, and Kitden restarted), so
  // nothing was written.
  if (result.status === 404 && verb === "apply") return { after: { id, state: GONE }, failure: null };
  // 409 with no change: it had moved on already, for example by an Apply whose answer was lost.
  // One still in preview was refused before anything was written: the server's words say why.
  if (result.status === 409) {
    const read = await readChange(id);
    const said = typeof result.data.detail === "string" ? result.data.detail : "";
    if (verb === "apply" && said && read && read.state === PREVIEWED) return { after: { id, state: PREVIEWED, error: said }, failure: null };
    return { after: read && ENDED[verb].includes(read.state) ? read : null, failure: LOST };
  }
  return { after: null, failure: result.data.detail || `${name} failed (${result.status}).` };
}

// The one tray of the page. `phase`: "idle" (no rows), "asking" (a preview is on its way),
// "ready", "waiting" (every row waits for access, so there is no change), "applying",
// "applied" (verified; the page takes the result in, then calls endApplied) or "failed". A
// row: { id, key, body, note, icon, picked, title, detail, project, part, status, waits,
// works }; `status` is "", "busy" or "done". `waits` is null, or what a server needs before
// it can join the change: { server, kind, fields, reason, refused, checking } (a row that
// waits is left out of the change, so Apply writes the others). `works`: its token was
// checked and taken. `refused`: { reason } or null. `failure`:
// { state, error } of an Apply that was not verified, `state` null when its end is not known.
// `stale`: the files changed since the preview.
export const tray = { rows: [], change: null, phase: "idle", refused: null, failure: null, done: 0, total: 0, stale: false };

// The tray's change is being written or has just been: nothing can be added to it or taken out
// of it now.
export const writing = (t = tray) => t.phase === "applying" || t.phase === "applied";

// What the × of a row or link in preview says, and a link's × while the tray's own change is
// written. While any change is written (the tray's, or an Undo) a link's × waits and says why
// (map-view.js); false while nothing is written.
export const TAKE_OUT = "Take it out of the preview";
const OWN_WAITS = "Your change is being written.";
export const linksWait = () => (writing() ? OWN_WAITS : busy.change && WAITS);

// The title a row is sent with until its first answer gives it words.
export const PENDING_TITLE = "New change";

const listeners = new Set();
// Every ask for a preview (add, take out, Try again, Cancel all) takes the next number; an answer
// that is not for the latest one is dropped.
let asks = 0;
let rowCount = 0;
// Set once by dock.js: the words of a row, from its part of the change.
let wordsFor = () => ({ title: "", detail: "" });

export function setTrayWords(fn) { wordsFor = fn; }

// `fn(tray)` after every change of state. Returns the way to stop.
export function onTray(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

// A drawing that breaks must not stop the tray.
function notify() {
  for (const listener of [...listeners]) {
    try { listener(tray); } catch (error) { console.error(error); }
  }
}

// JSON with the keys of every object in order, so two bodies that differ only in key order match.
function sorted(value) {
  if (Array.isArray(value)) return value.map(sorted);
  if (value && typeof value === "object") return Object.fromEntries(Object.keys(value).sort().map((key) => [key, sorted(value[key])]));
  return value;
}

// What a change is about: a second press of the same switch or rule is the same row. A
// switch is named by what it switches, so on and off share a key. A server moves out of the
// gateway to one client: a pick of another client replaces the row. A marketplace server is
// named by its row in the Add panel.
export function keyFor(body) {
  const { action, targets = [], params = {} } = body;
  if (action === "plugin.enable" || action === "plugin.disable") return `switch:${(targets[0] || {}).item}`;
  if (action === "gateway.rule") return `rule:${params.server}/${params.tool}@${params.project || ""}`;
  if (action === "gateway.strict") return `strict:${params.server}`;
  if (action === "gateway.move_out") return `moveout:${params.server}`;
  if (action === "project.align") {
    const pair = targets.map((t) => t.client).sort().join(",");
    return `align:${params.project || ""}${pair ? ":" + pair : ""}`;
  }
  if (action === "gateway.add") return `add:${params.server}`;
  if (action === "gateway.sign_in") return `signin:${params.server}`;
  if (action === "gateway.access") return `access:${params.server}/${params.field}/${params.name}`;
  const one = targets[0] || {};
  if (action === "skill.rule") return `skill:${one.client}:${one.built_in || one.item}@${params.project || ""}`;
  // One skill list limit per client: another share replaces the row.
  if (action === "skill.limit") return `limit:${one.client}`;
  return JSON.stringify(sorted({ action, targets: inClientOrder(action, targets), params }));
}

// The note of each row the Context page adds: Apply's toast then says the next chat shows the
// new list (dock.js appliedToast).
export const CONTEXT_NOTE = "Start a new chat to see the new list.";

// The state a skill rule asks for: `state` when it has one, else "off" or, with `off: false`, "on".
export function ruleState(params = {}) {
  return params.state || (params.off === false ? "on" : "off");
}

// An add of a plugin or a skill is the same change whatever order its clients were picked in: the
// List's forms, the add panel and a drag give it one key.
const ADD_ORDER = ["plugin.install", "skill.install"];
function inClientOrder(action, targets) {
  if (!ADD_ORDER.includes(action)) return targets;
  const at = (target) => (CLIENT_ORDER.includes(target.client) ? CLIENT_ORDER.indexOf(target.client) : CLIENT_ORDER.length);
  return [...targets].sort((a, b) => at(a) - at(b));
}

const REMOVES = ["mcp.remove_direct", "plugin.remove", "skill.remove", "gateway.remove"];
const SWITCHES = ["gateway.rule", "gateway.rules", "gateway.strict", "plugin.enable", "plugin.disable", "setup_server.enable", "skill.rule", "skill.limit"];
const MOVES = ["gateway.move", "gateway.put_back", "gateway.keychain", "gateway.sign_in", "gateway.access"];
const PLUGS = ["setup_server.register", "setup_server.update", "client.disconnect"];
const ADDS = ["mcp.add", "plugin.install", "plugin.skills", "skill.install", "marketplace.add", "gateway.add"];

// The icon of a row in the bar.
export function iconFor(body) {
  const { action, params = {} } = body;
  if (params.project || action === "project.align") return "folder";
  if (REMOVES.includes(action)) return "x";
  if (action === "gateway.move_out") return "log-out";
  if (SWITCHES.includes(action)) return "toggle-right";
  if (MOVES.includes(action)) return "arrow-right";
  if (PLUGS.includes(action)) return "plug";
  return ADDS.includes(action) ? "plus" : "file-text";
}

// The rows the change covers, and the ones that wait for access.
export function readyRows(t = tray) { return t.rows.filter((row) => !row.waits); }
export function waitingRows(t = tray) { return t.rows.filter((row) => row.waits); }

// The rows of `rows` (those a page draws from the tray) about one thing: a change to one of its
// items (`items`, by id) or to its server in the Kitden gateway (`server`, by name: a gateway
// change, not one to a server of that name outside it). Every row and
// card that shows the thing reads it, so each marks a waiting change the same way: the dashed lamp
// and "in preview" (IN_PREVIEW_MARK).
export function rowsAbout(rows, { items = [], server = null } = {}) {
  const ids = new Set(items);
  return rows.filter((row) => {
    const body = row.body || {};
    const gateway = String(body.action || "").startsWith("gateway.");
    return (body.targets || []).some((t) => ids.has(t.item)) || (server !== null && gateway && (body.params || {}).server === server);
  });
}
// Whether a change in `rows` touches one client's cell of a thing (the List's cells, the one rule):
// a change to one of the thing's items (`items`, every client's) that reaches `client` (it targets
// that client or the cell's own items, `own`, or one of its steps or its review reaches the client),
// or an add of the
// thing (`add`: `{ skill }` or `{ plugin }`) to that client.
export function cellWaits(rows, { items = [], own = [], add = null, client }) {
  const ids = new Set([...items, ...own]);
  return rows.some((row) => {
    const body = row.body || {};
    const targets = body.targets || [];
    if (add && /\.install$/.test(body.action || "")) {
      const params = body.params || {};
      const same = add.skill ? params.skill === add.skill : params.plugin === add.plugin;
      return same && targets.some((t) => t.client === client);
    }
    if (!targets.some((t) => ids.has(t.item))) return false;
    const part = row.part || {};
    const reaches = (part.steps || []).some((step) => (step.reaches || []).includes(client)) || (part.after || []).some((one) => one.client === client);
    return targets.some((t) => t.client === client || own.includes(t.item)) || reaches;
  });
}
export const IN_PREVIEW_MARK = `\u00a0· ${WAITING}`;
// A removal: a map says Leaving for it, not "in preview".
export const LEAVES = /\.remove$/;
// The tray's rows a row or a card marks: those the preview took (or that wait for access), none
// once applied.
export function markedRows(t = tray) {
  return t.phase === "applied" ? [] : t.rows.filter((row) => row.part || row.waits);
}

// Whether leaving the page would drop changes that wait in the tray: the browser asks first then.
export const leaveWarns = (t = tray) => t.phase !== "applied" && t.rows.length > 0;

// The row with this key, if it is in the tray. Keys are unique there.
export const trayRow = (key) => tray.rows.find((row) => row.key === key);
export const inTray = (key) => Boolean(trayRow(key));
// A row the preview has taken (it has its part), or one that waits for access: a control shows
// "In preview" only then, so a change that is refused at once never flips it there and back.
export const shownInTray = (key) => {
  const row = trayRow(key);
  return Boolean(row && (row.part || row.waits));
};

// The row of `body` leaves the tray if it is there, else joins it (addToTray's `opts`).
export function toggleInTray(body, opts) {
  const key = keyFor(body);
  return inTray(key) ? takeOut(key) : addToTray(body, opts);
}

// One row of the combined change as a change of its own kind: only its steps, and the words the
// server worked out for it. A review reads it as it reads a change asked for alone.
export function partOf(change, answerRow) {
  const { kind, steps, target, after, undo_note, left_out, align } = answerRow;
  const part = { ...change, action: kind, steps: steps.map((index) => change.steps[index]), target, after, undo_note, left_out, align };
  delete part.rows;
  return part;
}

// The server forgets a preview nobody will apply. Sent once: the change is marked cancelled.
function cancelOnServer(change) {
  if (!change || change.state !== "previewed") return Promise.resolve();
  change.state = "cancelled";
  return postJson(`/api/changes/${encodeURIComponent(change.id)}/cancel`).catch(() => {});
}

function requestFor(row) {
  const { body } = row;
  return { id: row.id, kind: body.action, title: row.title || PENDING_TITLE, detail: row.detail || "", targets: body.targets || [], params: body.params || {}, picked: row.picked };
}

// The rows as one change, from the server: { change } or { reason } (a refusal, or no answer);
// a row that waits for access adds { row, needs }.
async function previewRows(rows) {
  let result;
  try {
    result = await postJson("/api/batch/preview", { requests: rows.map(requestFor) });
  } catch (error) {
    console.error(error);
    result = { ok: false, status: 0, data: null };
  }
  const data = result.data;
  if (result.ok && data && data.id && Array.isArray(data.rows)) return { change: data };
  const detail = data && typeof data.detail === "string" ? data.detail : "";
  const reason = detail || notPrepared(result.status);
  if (data && data.needs && data.row) return { reason, row: data.row, needs: data.needs };
  return data && typeof data.row === "string" ? { reason, row: data.row } : { reason };
}

// Ask for a preview of `rows` (the ones that do not wait, by default). An answer to an older
// ask is dropped and its change cancelled on the server: { dropped: true }. Else as
// previewRows answers.
async function ask(rows = readyRows()) {
  const mine = ++asks;
  tray.phase = "asking";
  tray.refused = null;
  notify();
  const answer = await previewRows(rows);
  if (mine === asks) return answer;
  if (answer.change) cancelOnServer(answer.change);
  return { dropped: true };
}

// The latest answer: its change replaces the old one (which the server then forgets) and each
// row takes its words from its own part. `refused` is the notice to keep, if any.
function accept(change, refused = null) {
  cancelOnServer(tray.change);
  const answers = new Map(change.rows.map((row) => [row.id, row]));
  for (const row of tray.rows) {
    const found = answers.get(row.id);
    if (!found) continue;
    row.part = partOf(change, found);
    const { title, detail } = wordsFor(row.part, row.body, row.note, row.goes);
    Object.assign(row, { title, detail, project: found.project || null, status: "" });
  }
  Object.assign(tray, { change, phase: "ready", refused, failure: null, done: 0, total: 0, stale: false });
  notify();
}

// A preview of the rows that were already there was refused: they stay, with no change. Cancel
// all or Try again follows.
function refuseRows(reason) {
  cancelOnServer(tray.change);
  Object.assign(tray, { change: null, phase: "failed", refused: { reason }, failure: null, done: 0, total: 0, stale: false });
  notify();
}

// A tray whose rows all wait has no change: "waiting", or "idle" with no rows.
function noChange() {
  cancelOnServer(tray.change);
  asks += 1;
  Object.assign(tray, { change: null, phase: tray.rows.length ? "waiting" : "idle", refused: null, failure: null, done: 0, total: 0, stale: false });
  notify();
}

// A row starts to wait for what `needs` says; its words are the server's name and the reason.
function startWaiting(row, needs) {
  Object.assign(row, { waits: { ...needs, checking: false }, works: false, title: needs.server, detail: needs.reason, part: null, status: "" });
}

// Ask for `rows` as one change. A row the answer says needs access starts to wait, and the rest
// are asked for again, until a change, a refusal, or no row left ({ none: true }).
async function askAll(rows) {
  let left = rows;
  for (;;) {
    const answer = await ask(left);
    const found = answer.needs && left.find((row) => row.id === answer.row);
    if (!found) return answer;
    startWaiting(found, answer.needs);
    left = left.filter((row) => row !== found);
    if (!left.length) return { none: true };
  }
}

// Ask again for the rows as they are, after a take-out, Try again, or a refused add that
// dropped an ask for the others.
async function repreview(refused = null) {
  if (!readyRows().length) return noChange();
  const answer = await askAll(readyRows());
  if (answer.dropped) return;
  if (answer.none) noChange();
  else if (answer.change) accept(answer.change, refused);
  else refuseRows(answer.reason);
}

function empty() {
  Object.assign(tray, { rows: [], change: null, phase: "idle", refused: null, failure: null, done: 0, total: 0, stale: false });
  notify();
}

// Add a change to the tray (a row with the same key is replaced and goes last; until its answer it
// keeps the old row's words, so the bar does not go and come back). True when it joined: false
// when the server refused it (`tray.refused` says why, with the `key` of the row the server
// named if it is one of these, and the tray is as it was), or when it
// cannot join now: a change is being written, or has just been applied. `picked` is the project
// it is asked in: the one picked now, or the old row's when a row's own review asks again.
// `goes`: what goes with the change, said on its row ("Turns off all of plug: 2 skills.").
export async function addToTray(body, { key = keyFor(body), note = null, icon = iconFor(body), picked = state.project || null, goes = null } = {}) {
  return joinTray([{ key, body, note, goes, icon, picked }]);
}

// Add several changes to the tray in one preview (`bodies`: one row each, by its own key and
// icon), as addToTray adds one. A refusal puts the tray back as it was, all rows at once.
// Nothing to add asks nothing.
export async function addRowsToTray(bodies, { note = null, picked = state.project || null } = {}) {
  if (!bodies.length) return true;
  // Two bodies with the same key: the last one counts.
  const rows = new Map(bodies.map((body) => [keyFor(body), { key: keyFor(body), body, note, goes: null, icon: iconFor(body), picked }]));
  return joinTray([...rows.values()]);
}

// The rows (`made`: key, body, note, goes, icon, picked) join the tray in one ask: each replaces
// a row with its key and goes last, keeping the old row's words until its answer.
async function joinTray(made) {
  if (writing() || busy.change) return false;
  const before = tray.rows;
  const was = tray.phase;
  const keys = new Set(made.map((each) => each.key));
  const rows = made.map((each) => {
    const old = before.find((row) => row.key === each.key) || { title: "", detail: "", project: null, part: null };
    return { id: `r${++rowCount}`, ...each, title: old.title, detail: old.detail, project: old.project, part: old.part, status: "", waits: null, works: false };
  });
  tray.rows = [...before.filter((other) => !keys.has(other.key)), ...rows];
  // A row that needs access joins as waiting; the others are then asked for again.
  const answer = await askAll(readyRows());
  if (answer.dropped) return rows.some((row) => tray.rows.includes(row));
  if (answer.none) {
    noChange();
    return true;
  }
  if (answer.change) {
    accept(answer.change);
    return true;
  }
  if (rows.some((row) => row.waits)) {
    // One waits, and the rows asked with it were refused: they stay, with the reason.
    refuseRows(answer.reason);
    return true;
  }
  tray.rows = before;
  if (was === "asking") {
    // The ask for these rows was dropped by this one: ask for them again.
    await repreview({ reason: answer.reason });
  } else {
    // The row the server named, by its key, when it is one of these.
    const named = rows.find((row) => row.id === answer.row);
    Object.assign(tray, { phase: was, refused: named ? { reason: answer.reason, key: named.key } : { reason: answer.reason } });
    notify();
  }
  return false;
}

// A row leaves (`keys`: its key, or the keys of several); the rest are previewed again, in one
// ask. The last one leaving cancels the change.
export async function takeOut(keys) {
  if (writing()) return;
  const gone = [].concat(keys);
  const rows = tray.rows.filter((row) => !gone.includes(row.key));
  if (rows.length === tray.rows.length) return;
  if (!rows.length) return cancelTray();
  // Rows that wait are in no change: taking only those out asks nothing, unless an ask is out
  // (a token check holds the row): then the rest are asked for again, and that answer dropped.
  const changed = tray.rows.some((row) => gone.includes(row.key) && !row.waits);
  tray.rows = rows;
  if (changed || tray.phase === "asking") return repreview();
  notify();
}

// A token (or other values, `{ headers?, env? }`) for a row that waits: the change is asked
// again with that row in it, which is the check. True when it joined; false when refused (the
// row waits as before, with the reason, and the others are asked for again); null when another
// ask dropped the check, which then said nothing.
export async function giveAccess(key, values) {
  const row = trayRow(key);
  if (!row || !row.waits || row.waits.checking || writing() || busy.change) return false;
  const { body } = row;
  row.body = { ...body, params: { ...(body.params || {}), ...values } };
  // While it is checked the row still waits (its `checking` shows); a needs answer for it gives
  // it new `waits`.
  const checked = { ...row.waits, checking: true };
  row.waits = checked;
  const answer = await askAll(tray.rows.filter((each) => !each.waits || each === row));
  const again = row.waits !== checked;
  if (answer.dropped) {
    if (!again) Object.assign(row, { body, waits: { ...checked, checking: false } });
    return null;
  }
  if (answer.change && !again) {
    row.waits = null;
    row.works = true;
    accept(answer.change);
    return true;
  }
  row.body = body;
  if (!again) {
    // Refused for another reason: said by the row when it names this row (or no row).
    const own = !answer.row || answer.row === row.id;
    const reason = own ? answer.reason : checked.reason;
    Object.assign(row, { waits: { ...checked, reason, refused: own, checking: false }, detail: reason });
  }
  if (answer.change) accept(answer.change);
  else if (answer.none) noChange();
  else await repreview();
  return false;
}

// Cancel all (also Close, after a refusal): the rows go and the server forgets the preview. A
// late answer for an ask still out is dropped. Nothing is cancelled while a change is written.
export async function cancelTray() {
  if (tray.phase === "applying") return;
  asks += 1;
  const { change } = tray;
  empty();
  await cancelOnServer(change);
}

// A fresh preview of the same rows, after a failed Apply or a refused preview, or when the
// files changed since the preview. The person presses Apply again.
export async function tryAgain() {
  if (!tray.rows.length || (tray.phase !== "ready" && tray.phase !== "failed")) return;
  cancelOnServer(tray.change);
  await repreview();
}

// Apply all: the first row spins at once, and each finished step names the row it belongs to.
// Only `verified` ends it well; the page then takes the result in and calls endApplied.
export async function applyTray() {
  if (tray.phase !== "ready" || busy.change || !readyRows().length) return;
  const { change } = tray;
  const ready = readyRows();
  for (const row of tray.rows) row.status = "";
  ready[0].status = "busy";
  Object.assign(tray, { phase: "applying", refused: null, failure: null, done: 0, total: 0 });
  setBusy(true);
  notify();
  const onProgress = (event) => {
    const { id, done, total, row } = event.detail || {};
    if (id !== change.id) return;
    const found = tray.rows.find((candidate) => candidate.id === row);
    if (found) found.status = "busy";
    Object.assign(tray, { done, total });
    notify();
  };
  document.addEventListener("kitden:progress", onProgress);
  try {
    // The titles shown now, which came after the preview was asked: Changes keeps these.
    const titles = ready.map((row) => row.title || PENDING_TITLE);
    const { after } = await changeOutcome(change.id, "apply", { titles });
    if (after && after.state === "verified") {
      for (const row of ready) row.status = "done";
      Object.assign(tray, { change: after, phase: "applied" });
    } else {
      // Kept as the server has it, so Try again knows whether it must cancel the preview.
      if (after) change.state = after.state;
      for (const row of tray.rows) row.status = "";
      Object.assign(tray, {
        phase: "failed",
        failure: {
          state: after ? after.state : null,
          error: (after && after.error) || null,
          ...(after && after.refused_by ? { refused_by: after.refused_by } : {}),
          ...(after && after.failed_row ? { failed_row: after.failed_row } : {}),
        },
      });
    }
    notify();
  } finally {
    document.removeEventListener("kitden:progress", onProgress);
    setBusy(false);
  }
}

// The page took the applied result in (it read everything again): the tray keeps only the
// rows that wait for access, for a later Apply.
export function endApplied() {
  const left = waitingRows();
  if (!left.length) return empty();
  Object.assign(tray, { rows: left, change: null, phase: "waiting", refused: null, failure: null, done: 0, total: 0, stale: false });
  notify();
}

// The change an Undo has just put back (its id), until the Gateway map draws what Kitden read
// after it: the map then plays that change's rows back (gateway.js). undoChange (review.js) sets it.
export const undone = { id: null };

// After a rescan, whether the files changed since the preview. Only a ready tray is asked, and
// never while a change is written; an answer that comes after the tray moved on is dropped.
export async function checkTrayStale() {
  const { change } = tray;
  if (tray.phase !== "ready" || !change || busy.change) return;
  const read = await readChange(change.id);
  if (!read || !read.stale || tray.stale || tray.change !== change || tray.phase !== "ready" || busy.change) return;
  tray.stale = true;
  notify();
}
