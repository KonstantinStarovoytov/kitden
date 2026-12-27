// The Kit as it is on GitHub, apart from what is being edited (kit-share.js shareSession), and the
// presses that reach GitHub: Share link, Update, Load from GitHub, Share as new and Delete, through
// the server's routes (kit_link.py). No page here.
//
// A press takes an attempt first: the exact text, the name and each item's row in it. The answer then
// changes only this Kit's saved state, never the name, and never another Kit. Nothing here is sent
// twice or by itself, and nothing is stored: a reload ends it. What an answer proves is held before the
// session hears of it: that may draw the page.
import { postJson } from "./api.js";
import { gistLink, LINK_COPIED, NOT_COPIED, OPEN_GITHUB } from "./kit-share.js";

export const UPDATE_UNSURE = "Could not tell whether the update was saved.";
export const DELETE_UNSURE = "Could not tell whether the Kit was deleted.";
export const GH_UNSURE = "Could not tell whether the link was made. Check your GitHub gists before sharing again.";
export const KIT_CHANGED_THERE = "Changed on GitHub. Not updated.";
export const GH_NO_ANSWER = "GitHub did not answer.";
export const BUSY = "Kitden is busy.";
export const CANNOT_SEND = "One item cannot be sent. Take it out.";
export const RUN_THIS = "Run this in your terminal, then try again.";
export const UPDATE = "Update";
export const COPY_LINK = "Copy link";
export const COPY_COMMAND = "Copy sign-in command";
export const LOAD = "Load from GitHub";
export const SHARE_NEW = "Share as new";
export const UPDATED = "Updated";
export const NEEDS_ITEM = "A Kit needs one item.";
export const CHANGES_LOST = "Your changes here will be lost.";

export const HISTORY = "GitHub keeps earlier versions: a file you take out can still be read there.";

const LINK = "/api/kits/link";
const CHANGE = "/api/kits/mine/update";
export const OPEN = "/api/kits/mine/open";
const REMOVE = "/api/kits/mine/delete";

// The gist's description for a Kit's name, as the server writes it (kit_link.py description_of).
const describe = (name) => (name ? `Kitden Kit: ${name}` : "Kitden Kit");

// The day of a saved Kit's date (`updated`) in the browser's language: "Dec 22", with the year when it
// is another one; "" when it is not known.
export function kitDate(updated, now = new Date()) {
  const date = new Date(updated ?? NaN);
  if (Number.isNaN(date.getTime())) return "";
  const year = date.getFullYear() === now.getFullYear() ? {} : { year: "numeric" };
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric", ...year });
}

// The run that is out on this page, across Kits: a promise that ends with it, or null.
let out = null;
export const running = () => out;
// The account of the last good share or load on this page, or null: for a Kit begun before any list was
// on screen.
let known = null;

const isText = (value) => typeof value === "string";
const isAccount = (value) => Number.isInteger(value) && value > 0;
// Every state a refusal can have (kit_link.py Refused).
const STATES = ["missing", "sign_in", "account", "not_ours", "changed", "unavailable", "busy", "blocked", "limit", "no_answer", "unsure", "race"];

const isGist = (got) => isText(got?.id) && gistLink(got.link) !== null && got.link.endsWith(`/${got.id}`);
// Whether `got` is a whole saved Kit with its rows: anything less proves nothing.
const isKit = (got) => isGist(got)
  && isAccount(got.account) && isText(got.name) && isText(got.description)
  && (got.revision === null ? got.updated === null : /^[0-9a-f]{40}$/.test(got.revision) && isText(got.updated))
  && Array.isArray(got.rows) && got.rows.every((row) => Number.isInteger(row?.row) && isText(row.name));

// Whether `got` is a whole page of the list. A name may be "".
const isList = (got) => isAccount(got.account) && typeof got.more === "boolean" && Number.isInteger(got.unread) && got.unread >= 0
  && Array.isArray(got.kits) && got.kits.every((row) => isGist(row) && isText(row.name) && isText(row.updated) && typeof row.ours === "boolean");
// Whether `got` is the gist `id` of `account`, read whole.
export const isOpened = (got, { id, account }) => isKit(got) && got.id === id && got.account === account && got.revision !== null && isText(got.text);

// What a route answered: `{ kit }`, `{ list }`, `{ deleted: true }`, `{ refused }`, or `{}` when the
// answer is lost. `link`: a gist that was made and is not the Kit's. A 4xx with words and no state is the
// server's own refusal of the request, before any gh run.
function readAnswer(answer) {
  const got = answer && answer.data;
  if (!got) return {};
  if (answer.ok) {
    if (isKit(got)) return { kit: got };
    if (isList(got)) return { list: got };
    return answer.status === 200 && got.deleted === true ? { deleted: true } : {};
  }
  const plain = got.state === undefined && answer.status >= 400 && answer.status < 500;
  if (!isText(got.detail) || !(plain || STATES.includes(got.state))) return {};
  return {
    refused: {
      state: got.state || null, message: got.detail, help: isText(got.help) ? got.help : null,
      now: isAccount(got.now) ? got.now : null, row: got.row, reason: got.reason, link: gistLink(got.link),
    },
  };
}

// Send one request that reaches GitHub, and give what was answered (readAnswer). Only one is out at a
// time: while there is one, nothing is sent.
export function reach(post, url, body) {
  if (out) return Promise.resolve({ refused: { state: "busy", message: BUSY } });
  out = (async () => {
    try {
      return readAnswer(await post(url, body));
    } catch {
      return {};
    }
  })().finally(() => {
    out = null;
  });
  return out;
}

// What was saved of the Kit in `session`, and its presses. `show(view)` hears viewOf's view when it
// may have changed; `ended()` that a run is over: the page then draws the Kit from the saver and asks
// for its file when it has none. `copy(text)` writes the clipboard. `heard(got, id)` gets each answer
// with a Kit or of a delete, also when this Kit went: `id` is the gist asked for, none for a share.
// The page calls `changed()` on each change the person makes, the name too. `account`: the one of the
// list on screen, or null.
export function savedKit({ session, show, ended, post = postJson, copy = (text) => navigator.clipboard.writeText(text), heard = () => {}, account: listed = null }) {
  let expected = listed ?? known; // the account a new Kit goes to: a later list of another one does not change it
  let saved = null;
  let unsure = false; // an update may be on GitHub that `saved` does not have
  let run = null; // the run that is out: { kind, left }
  let gone = false;
  let done = null;
  let failed = null; // the last refusal: { state, message, help, now, link }
  let unseen = false; // it is of a lost share or a delete that failed, and was not on screen yet
  let note = null; // what the last copy said
  let copies = 0;

  const kit = { session };
  const freeze = () => session.freeze(saver.paused, saver.holdsName);
  const tell = () => show(viewOf(saver));
  // Send one request, and `take(got)` its answer. Null when the Kit went.
  // Nothing in the Kit changes until it is over: the session is frozen before the request goes.
  async function send(kind, url, body, take) {
    const mine = { kind, left: false };
    run = mine;
    failed = null;
    unseen = false;
    done = null;
    note = null;
    copies += 1;
    freeze();
    const sent = reach(post, url, body);
    tell();
    const got = await sent;
    try {
      if (gone) return null;
      try {
        take(got);
      } finally {
        run = null;
        freeze();
        if (!mine.left) tell();
        ended();
      }
      return mine;
    } finally {
      if (got.kit || got.deleted) heard(got, body.id);
    }
  }
  const keep = ({ rows, ...got }, text) => {
    saved = { id: got.id, link: got.link, account: got.account, name: got.name, description: got.description, updated: got.updated, revision: got.revision, text };
    unsure = false;
  };
  // Whether `rows` has each row of the attempt.
  const whole = ({ at }, rows) => [...at.values()].every(({ row }) => rows.some((one) => one.row === row));
  // The answer of an update, about the saved gist itself.
  const ofSaved = (got) => got && got.id === saved.id && got.account === saved.account && got.revision !== null;
  // The row that a write refused is marked on its item.
  const block = ({ at }, { state, row, reason }) => {
    const item = state === "blocked" && [...at].find(([, one]) => one.row === row)?.[0];
    if (item && isText(reason)) session.block(item, reason);
  };
  // A read of the saved gist: `take(kit)` when it came whole, else why it did not.
  const read = (kind, take) => send(kind, OPEN, { id: saved.id, account: saved.account }, ({ kit: got, refused }) => {
    if (isOpened(got, saved)) take(got);
    else failed = refused || { state: "no_answer", message: GH_NO_ANSWER };
  });

  async function create(account) {
    const attempt = session.attempt();
    let made = false;
    const mine = await send("share", LINK, { text: attempt.text, name: attempt.name, ...(account === null ? {} : { account }) }, ({ kit: got, refused }) => {
      if (got && whole(attempt, got.rows)) {
        keep(got, attempt.text);
        known = saved.account;
        made = true;
        session.settle(attempt, got.rows);
      } else if (refused && !["unsure", "race"].includes(refused.state)) {
        block(attempt, refused);
        failed = refused;
      } else {
        failed = refused?.link ? refused : { state: "unsure", message: GH_UNSURE };
        unseen = true;
      }
    });
    if (made && !mine.left) await put(saved.link, LINK_COPIED);
  }

  // Copy `text`, then say `words`. True when it was copied. Only the newest copy speaks, and none
  // after a press or once the page was left.
  async function put(text, words) {
    const mine = ++copies;
    let worked = true;
    try {
      await copy(text);
    } catch {
      worked = false;
    }
    if (!gone && mine === copies) {
      note = worked ? words : NOT_COPIED;
      tell();
    }
    return worked;
  }

  const saver = {
    get saved() { return saved; },
    // null, "share", "update", "check" (the read before the first update), "load" or "delete".
    get busy() { return run ? run.kind : null; },
    // The name takes no letters: they would be lost with the answer.
    get holdsName() { return ["load", "delete"].includes(run?.kind); },
    // An update had no clear end, or met another change, and nothing ended well since.
    get unsure() { return unsure; },
    get paused() { return run !== null; },
    // "Updated" until the next change, for footWords; else null.
    get done() { return done; },
    // What viewOf reads besides.
    get said() { return { failed, note }; },
    // The last share left a gist to look for, or a delete failed, and the person was not told yet. The
    // page calls `seen()`.
    get unseen() { return unseen; },
    seen() { unseen = false; },

    // A Kit begun with no known account takes the one of the first list.
    expect(account) { expected ??= account; },
    // This Kit is the one just read from GitHub (`isOpened`): what was edited here goes.
    start(got) {
      keep(got, got.text);
      known = saved.account;
      session.adopt({ text: got.text, rows: got.rows, name: got.name });
    },

    // Share link, for a Kit that has no gist.
    async share() {
      if (!saved && canShareNew(kit)) await create(expected ?? known);
    },
    // It names the account the last refusal told of, else the Kit's own, else the one expected.
    async shareAsNew() {
      if (canShareNew(kit)) await create((failed?.state === "account" && failed.now) || saved?.account || (expected ?? known));
    },
    // With no known revision this press only reads.
    async update() {
      if (!canUpdate(kit)) return;
      const { account, id, revision, description, text } = saved;
      if (revision === null) {
        await read("check", (got) => {
          const same = got.text === text && got.description === description;
          if (same) keep(got, text);
          else failed = { state: "changed", message: KIT_CHANGED_THERE };
        });
        return;
      }
      const attempt = session.attempt();
      await send("update", CHANGE, { account, id, revision, description, text: attempt.text, name: attempt.name }, ({ kit: got, refused }) => {
        if (ofSaved(got) && whole(attempt, got.rows)) {
          keep(got, attempt.text);
          done = UPDATED;
          session.settle(attempt, got.rows);
          return;
        }
        // What may be there already is said on when this press did nothing.
        const nothing = unsure && ["busy", "limit", "no_answer"].includes(refused?.state);
        failed = refused && !nothing ? refused : { state: "unsure", message: UPDATE_UNSURE };
        if (["unsure", "race"].includes(failed.state)) unsure = true;
        block(attempt, failed);
      });
    },
    // Read the gist and start from it. A failure changes nothing.
    async load() {
      if (canLoad(kit)) await read("load", saver.start);
    },
    // Delete the gist: only after the page's question. True when it is gone; else the Kit stays.
    async remove() {
      if (!canDelete(kit)) return false;
      const { account, id, revision, description } = saved;
      let removed = false;
      await send("delete", REMOVE, { account, id, revision, description }, ({ deleted, refused }) => {
        if (deleted) removed = true;
        else {
          failed = refused || { state: "unsure", message: DELETE_UNSURE };
          unseen = true;
        }
      });
      return removed;
    },
    // True when it was copied.
    async copyLink() {
      return Boolean(saved) && put(saved.link, LINK_COPIED);
    },
    // The sign-in command. False: the page opens Details, which hold it.
    async copyCommand() {
      return failed?.state === "sign_in" && Boolean(failed.help) && put(failed.help, RUN_THIS);
    },
    // The person changed the Kit: what was only about the last press goes.
    changed() {
      done = null;
      note = null;
      if (["blocked", "busy", "limit"].includes(failed?.state)) failed = null;
      tell();
    },
    // The Kits page was left: a run goes on, but copies and says nothing. What it found stands here.
    leave() {
      if (run) run.left = true;
      copies += 1;
      note = null;
    },
    // The Kit went: its answer changes nothing.
    drop() {
      gone = true;
      saved = failed = note = done = run = null;
      freeze();
    },
  };
  kit.saver = saver;
  return saver;
}

// Of `kit` = { session, saver }. The bytes and the description are the saved ones.
const isSaved = ({ session, saver: { saved } }) => Boolean(saved) && session.kit === saved.text && session.named !== null && describe(session.named) === saved.description;
const allIn = ({ session }) => {
  const attempt = session.attempt();
  return attempt !== null && session.items.every((item) => attempt.at.has(item));
};
// A file that may go: ready, nothing blocked, a name that the rule allows, and no run.
const canSend = ({ session }) => !running() && session.kit !== null && session.items.length > 0 && session.blocked.size === 0 && session.named !== null;

// There is work here that GitHub does not have, or may not have.
export function hasUnsent(kit) {
  const { session, saver } = kit;
  if (!saver.saved) return session.items.length > 0;
  return saver.unsure || saver.busy === "update" || !isSaved(kit) || !allIn(kit);
}
export const canUpdate = (kit) => Boolean(kit.saver.saved) && canSend(kit) && (kit.saver.unsure || !isSaved(kit));
// Also for a Kit never shared.
export const canShareNew = canSend;
export const canLoad = ({ saver }) => Boolean(saver.saved) && !running();
// The server deletes only the revision held here. Load from GitHub gives one that is not known.
export const canDelete = (kit) => canLoad(kit) && kit.saver.saved.revision !== null;

// Ask which kept items of `kit`, also { project, client, differs }, have another copy on this computer
// (`differs`, a Set): the text of the base is compared here, and nothing is sent to GitHub. Only the
// answer to the newest ask counts, and none once `kit.comparing` was set to null (a scan began) or the
// Kit went. A failed one leaves no mark. True when the marks may have changed.
export async function compareKept(kit, post = postJson) {
  const { project, client, session, saver } = kit;
  const mine = {};
  kit.comparing = mine;
  if (!saver.saved || !session.kept.size) return false;
  let answer = null;
  try {
    answer = await post("/api/kits/compare", { project, client, text: saver.saved.text });
  } catch {
    answer = null;
  }
  if (kit.comparing !== mine || !saver.saved) return false;
  const rows = answer?.ok && Array.isArray(answer.data?.rows) ? answer.data.rows : [];
  const other = rows.filter(({ key }) => key === "edits" || key === "yours").map(({ ordinal }) => ordinal);
  kit.differs = new Set([...session.kept].filter(([, { row }]) => other.includes(row)).map(([item]) => item));
  return true;
}

// The foot's words beside the count.
export function footWords(kit) {
  const { session, saver } = kit;
  if (!session.items.length) return NEEDS_ITEM;
  if (session.blocked.size) return CANNOT_SEND;
  return saver.done && isSaved(kit) ? saver.done : "";
}

// The buttons for a refusal, by its state: each "cannot update" has the same two.
function actsFor({ state, link }) {
  if (link) return [OPEN_GITHUB];
  if (state === "sign_in") return [COPY_COMMAND];
  if (state === "account") return [SHARE_NEW];
  return ["changed", "race", "not_ours", "unavailable"].includes(state) ? [LOAD, SHARE_NEW] : [];
}

// What to say now and the buttons beside it, worked out from the saver, so it is the same when the
// page is shown again. `help`: a command, or cli.github.com's address, for Details.
export function viewOf({ said: { failed, note } }) {
  return { message: [failed?.message, note].filter(Boolean).join(" "), error: Boolean(failed), acts: failed ? actsFor(failed) : [], help: failed?.help || null };
}
