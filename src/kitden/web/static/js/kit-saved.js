// The Kit as it is on GitHub, apart from what is being edited (kit-share.js shareSession), and the
// presses that reach GitHub: Share link, Update, Check on GitHub, Open again and Share as new Kit,
// through the server's routes (kit_link.py). No page here.
//
// A press takes an attempt first: the exact text, the name and each item's row in it. The answer then
// changes only this Kit's saved state, never the name, and never another Kit. Nothing here is sent
// twice or by itself, and nothing is stored: a reload ends it. What an answer proves is held before the
// session hears of it: that may draw the page.
import { postJson } from "./api.js";
import { differsWords } from "./kit-build.js";
import { COPY_AGAIN, gistLink, likelySecret, LINK_COPIED, NOT_COPIED, OPEN_GITHUB } from "./kit-share.js";

export const UPDATE_UNSURE = "Could not tell whether the update was saved.";
export const GH_UNSURE = "Could not tell whether the link was made. Check your GitHub gists before sharing again.";
export const KIT_CHANGED_THERE = "Changed on GitHub since you opened it.";
export const NO_CHANGES = "No changes made.";
export const GH_NO_ANSWER = "GitHub did not answer.";
export const cannotSend = (name) => `${name} cannot be sent. Take it out.`;
export const rowCannotSend = (row) => `Item ${row} cannot be sent. Take it out.`;
export const ACCOUNT_NOW = "A new Kit will use the current GitHub account.";
export const RUN_THIS = "Run this in your terminal, then try again.";
export const SHARED_COPIED = "Link to shared version copied";
export const UPDATE = "Update";
export const COPY_LINK = "Copy link";
export const CHECK = "Check on GitHub";
export const COPY_COMMAND = "Copy sign-in command";
export const KEEP_EDITING = "Keep editing";
export const OPEN_AGAIN = "Open again";
export const SHARE_NEW = "Share as new Kit";
export const TRY_AGAIN = "Try again";
export const SHARED = "Shared";
export const UPDATED = "Updated";
export const NO_LOCAL = "No local changes";
export const OTHER_FORM = "Same items, saved in another form";
export const NEEDS_ITEM = "A Kit needs one item.";
export const CHANGES_LOST = "Your changes here will be lost.";

export const HISTORY = "GitHub keeps earlier versions: a file you take out can still be read there until you delete the Kit. Update replaces what is on GitHub, including a change made while it runs.";

const LINK = "/api/kits/link";
const CHANGE = "/api/kits/mine/update";
const OPEN = "/api/kits/mine/open";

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
// The account of the last good share or open on this page, or null.
let known = null;
export const knownAccount = () => known;

const isText = (value) => typeof value === "string";
const isAccount = (value) => Number.isInteger(value) && value > 0;
// Every state a refusal can have (kit_link.py Refused).
const STATES = ["missing", "sign_in", "account", "not_ours", "changed", "unavailable", "busy", "blocked", "limit", "no_answer", "unsure", "race"];

// Whether `got` is a whole saved Kit with its rows: anything less proves nothing.
const isKit = (got) => Boolean(got)
  && isText(got.id) && gistLink(got.link) !== null && got.link.endsWith(`/${got.id}`)
  && isAccount(got.account) && isText(got.name) && isText(got.description)
  && (got.revision === null ? got.updated === null : /^[0-9a-f]{40}$/.test(got.revision) && isText(got.updated))
  && Array.isArray(got.rows) && got.rows.every((row) => Number.isInteger(row?.row) && isText(row.name));

// What a route answered: `{ kit }`, `{ refused }`, or neither when the answer is lost. A 4xx with words
// and no state is the server's own refusal of the request, before any gh run.
function readAnswer(answer) {
  const got = answer && answer.data;
  if (!got) return {};
  if (answer.ok) return isKit(got) ? { kit: got } : { link: gistLink(got.link) };
  const plain = got.state === undefined && answer.status >= 400 && answer.status < 500;
  if (!isText(got.detail) || !(plain || STATES.includes(got.state))) return {};
  return {
    refused: {
      state: got.state || null, message: got.detail, help: isText(got.help) ? got.help : null,
      now: isAccount(got.now) ? got.now : null, row: got.row, reason: got.reason,
    },
    link: gistLink(got.link),
  };
}

// What was saved of the Kit in `session`, and its presses. `show(view)` hears viewOf's view when it
// may have changed; `ended()` that a run is over or a pause ended: the page then draws the Kit from
// the saver and asks for its file when it has none. `copy(text)` writes the clipboard. The page calls
// `changed()` on each change the person makes, the name too.
export function savedKit({ session, show, ended, post = postJson, copy = (text) => navigator.clipboard.writeText(text) }) {
  let saved = null;
  let pending = null;
  let checkFailed = false;
  let adrift = null; // the sentence that led there
  let now = null;
  let run = null; // the run whose answer counts: { kind, left }
  let gone = false;
  let done = null;
  let failed = null; // the last refusal: { kind, state, message, help }
  let note = null; // { words, again }: what the last copy or check said
  let copies = 0;
  // A gist that was made, or may have been, but is not this Kit's: { message, link }. Its line stays
  // until a later run works: with no link, a share. It was on screen before that press.
  let stray = null;

  const kit = { session };
  const freeze = () => session.freeze(saver.paused, run?.kind === "open");
  const tell = () => show(viewOf(saver));
  const fail = (kind, { state, message, help, now: other }) => {
    if (state === "account") now = other;
    failed = { kind, state, message, help };
  };
  // Send one request, and `take(got)` its answer: true when the run worked. Null when the answer does not count any more.
  // Nothing in the Kit changes until it is over: the session is frozen before the request goes.
  async function send(kind, url, body, take) {
    const mine = { kind, left: false };
    run = mine;
    failed = null;
    note = null;
    copies += 1;
    freeze();
    const sent = (async () => {
      try {
        return await post(url, body);
      } catch {
        return null;
      }
    })().finally(() => {
      out = null;
    });
    out = sent;
    tell();
    const got = readAnswer(await sent);
    // The Kit went, or Keep editing gave the run up.
    if (gone || run !== mine) return null;
    try {
      if (take(got)) {
        now = null;
        if (stray?.link || kind === "share") stray = null;
      }
    } finally {
      run = null;
      freeze();
      if (!mine.left) tell();
      ended();
    }
    return mine;
  }
  const attemptNow = () => {
    const attempt = session.attempt();
    return { ...attempt, description: describe(attempt.name), account: saved?.account ?? null, gist: saved?.id ?? null, revision: saved?.revision ?? null };
  };
  const keep = ({ rows, ...got }, text) => {
    saved = { id: got.id, link: got.link, account: got.account, name: got.name, description: got.description, updated: got.updated, revision: got.revision, text };
    pending = null;
    checkFailed = false;
  };
  // Whether `rows` has each row of the attempt.
  const whole = ({ at }, rows) => [...at.values()].every(({ row }) => rows.some((one) => one.row === row));
  // An answer about the saved gist itself, as it is now.
  const ofSaved = (got) => got && got.id === saved.id && got.account === saved.account && got.revision !== null;
  // The row that a write refused is marked on its item.
  const block = ({ at }, { state, row, reason }) => {
    const item = state === "blocked" && [...at].find(([, one]) => one.row === row)?.[0];
    if (item && isText(reason)) session.block(item, reason);
  };

  async function create(account) {
    const attempt = attemptNow();
    let made = false;
    const mine = await send("share", LINK, { text: attempt.text, name: attempt.name, ...(account === null ? {} : { account }) }, ({ kit: got, refused, link }) => {
      if (got && whole(attempt, got.rows)) {
        keep(got, attempt.text);
        if (saved.revision === null) pending = { kind: "create", attempt };
        known = saved.account;
        adrift = null;
        done = SHARED;
        made = true;
        session.settle(attempt, got.rows);
      } else if (refused && !["unsure", "race"].includes(refused.state)) {
        block(attempt, refused);
        fail("share", refused);
      } else {
        const message = refused?.state === "race" ? refused.message : GH_UNSURE;
        // One with a link may be public: another with none does not take its place.
        if (stray?.link && !link && !got) failed = { kind: "share", state: "unsure", message, help: null };
        else stray = { message, link: link || got?.link || null };
      }
      return made;
    });
    if (!made || mine.left) return;
    const items = session.items.join();
    await put(saved.link, () => (session.named === attempt.name && session.items.join() === items ? LINK_COPIED : SHARED_COPIED), true);
  }

  // Copy `text`, then say `words()`. True when it was copied. Only the newest copy speaks, and none
  // after a press or once the page was left.
  async function put(text, words, again) {
    const mine = ++copies;
    let worked = true;
    try {
      await copy(text);
    } catch {
      worked = false;
    }
    if (!gone && mine === copies) {
      note = worked ? { words: words(), again: false } : { words: NOT_COPIED, again };
      tell();
    }
    return worked;
  }

  const saver = {
    get saved() { return saved; },
    // null, "share", "update", "check" or "open".
    get busy() { return run ? run.kind : null; },
    // null, or `{ kind: "create" | "update", attempt }`: a press whose end is not known.
    get pending() { return pending; },
    get checkFailed() { return checkFailed; },
    get adrift() { return adrift !== null; },
    // The account that gh had at the last `account` refusal, or null.
    get now() { return now; },
    get paused() { return run !== null || pending?.kind === "update"; },
    // "Shared" or "Updated" until the next change, for footWords; else null.
    get done() { return done; },
    // What viewOf reads besides.
    get said() { return { adrift, failed, note, stray }; },
    // Where Open on GitHub goes: the Kit's own gist when a refusal is about it, else the one that came
    // out wrong.
    get openLink() {
      const own = !adrift && ["not_ours", "race"].includes(failed?.state);
      return (!own && stray?.link) || saved?.link || null;
    },

    // Share link, for a Kit that has no gist.
    async share() {
      if (!saved && canShareNew(kit)) await create(known);
    },
    async shareAsNew() {
      if (canShareNew(kit)) await create(now ?? known);
    },
    // With something pending or no known revision this press only reads.
    async update() {
      if (pending || (saved && saved.revision === null)) return saver.check();
      if (!canUpdate(kit)) return;
      const attempt = attemptNow();
      const { account, id, revision, description } = saved;
      await send("update", CHANGE, { account, id, revision, description, text: attempt.text, name: attempt.name }, ({ kit: got, refused }) => {
        if (ofSaved(got) && whole(attempt, got.rows)) {
          keep(got, attempt.text);
          done = UPDATED;
          session.settle(attempt, got.rows);
          return true;
        }
        if (refused && refused.state !== "unsure") {
          block(attempt, refused);
          fail("update", refused);
        } else pending = { kind: "update", attempt };
        return false;
      });
    },
    // Read the gist once and say what became of the pending press. Nothing is written.
    async check() {
      if (!canCheck(kit)) return;
      const asked = pending;
      await read("check", (got) => {
        const has = (one) => got.text === one.text && got.description === one.description;
        if (asked?.kind === "update" && has(asked.attempt)) {
          if (!whole(asked.attempt, got.rows)) return false;
          keep(got, got.text);
          done = UPDATED;
          session.settle(asked.attempt, got.rows);
        } else if (asked?.kind === "update" && has(saved) && got.revision === saved.revision) {
          pending = null;
          checkFailed = false;
          note = { words: NO_CHANGES, again: false };
        } else if (asked?.kind !== "update" && has(saved)) {
          // Settled at the share: what was edited since stays.
          keep(got, got.text);
        } else {
          pending = null;
          checkFailed = false;
          adrift = KIT_CHANGED_THERE;
        }
        return true;
      });
    },
    // Read the gist and start from it: what was edited here goes. A failure changes nothing.
    async openAgain() {
      if (!canOpenAgain(kit)) return;
      await read("open", (got) => {
        keep(got, got.text);
        known = saved.account;
        adrift = null;
        done = null;
        session.adopt({ text: got.text, rows: got.rows, name: got.name });
        return true;
      });
    },
    // The read that failed, again. Never a write.
    async tryAgain() {
      if (failed?.kind === "check") return saver.check();
      if (failed?.kind === "open") return saver.openAgain();
    },
    // Give the uncertain update up for good and keep the draft. Asks nobody; an answer still out
    // changes nothing then.
    keepEditing() {
      if (pending?.kind !== "update" || !checkFailed) return;
      pending = null;
      checkFailed = false;
      adrift = UPDATE_UNSURE;
      failed = null;
      note = null;
      run = null;
      freeze();
      tell();
      ended();
    },
    // True when it was copied.
    async copyLink() {
      return Boolean(saved) && put(saved.link, () => (hasUnsent(kit) ? SHARED_COPIED : LINK_COPIED), true);
    },
    // The sign-in command. False: the page opens Details, which hold it.
    async copyCommand() {
      return failed?.state === "sign_in" && Boolean(failed.help) && put(failed.help, () => RUN_THIS, false);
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
      saved = pending = adrift = failed = note = stray = done = run = null;
      freeze();
    },
  };
  kit.saver = saver;

  // A read of the saved gist: `take(kit)` when it came whole, else why it did not. `take` gives false
  // for one that lacks a row.
  const read = (kind, take) => send(kind, OPEN, { id: saved.id, account: saved.account }, ({ kit: got, refused }) => {
    if (ofSaved(got) && isText(got.text) && take(got)) return true;
    fail(kind, refused || { state: "no_answer", message: GH_NO_ANSWER, help: null });
    if (kind === "check") checkFailed = true;
    return false;
  });
  return saver;
}

// Of `kit` = { session, saver }. The bytes and the description are the saved ones.
const isSaved = ({ session, saver: { saved } }) => Boolean(saved) && session.kit === saved.text && session.named !== null && describe(session.named) === saved.description;
const allIn = ({ session }) => {
  const attempt = session.attempt();
  return attempt !== null && session.items.every((item) => attempt.at.has(item));
};
// A file that may go: ready, nothing blocked, a name that the rule allows, and no run or uncertain
// update.
const canSend = ({ session, saver }) => !running() && saver.pending?.kind !== "update" && session.kit !== null && session.items.length > 0 && session.blocked.size === 0 && session.named !== null;

// An update is out, or its end is not known.
const updating = (saver) => saver.busy === "update" || saver.pending?.kind === "update";
// There is work here that GitHub does not have, or may not have.
export function hasUnsent(kit) {
  const { session, saver } = kit;
  if (!saver.saved) return session.items.length > 0;
  return saver.adrift || updating(saver) || !isSaved(kit) || !allIn(kit);
}
export const canUpdate = (kit) => Boolean(kit.saver.saved) && !kit.saver.adrift && canSend(kit) && !isSaved(kit);
// Also for a Kit never shared.
export const canShareNew = canSend;
export const canCheck = ({ saver }) => Boolean(saver.saved) && !running() && !saver.adrift && (saver.pending !== null || saver.saved.revision === null);
export const canOpenAgain = ({ saver }) => Boolean(saver.saved) && !running();

// Ask how this computer's copies differ from the kept items of `kit`, also { project, client, differs }
// (item -> differsWords): the text of the base is compared here, and nothing is sent to GitHub. The
// marks of an older base go at once. Only the answer to the newest ask counts, and none once
// `kit.comparing` was set to null (a scan began) or the Kit went. A failed one leaves no mark. True
// when the marks may have changed.
export async function compareKept(kit, post = postJson) {
  const { project, client, session, saver } = kit;
  const mine = {};
  kit.comparing = mine;
  kit.differs = new Map([...kit.differs].filter(([item]) => session.kept.has(item)));
  if (!saver.saved || !session.kept.size) return false;
  let answer = null;
  try {
    answer = await post("/api/kits/compare", { project, client, text: saver.saved.text });
  } catch {
    answer = null;
  }
  if (kit.comparing !== mine || !saver.saved) return false;
  const rows = answer?.ok && Array.isArray(answer.data?.rows) ? answer.data.rows : [];
  const words = new Map(rows.map(({ ordinal, key }) => [ordinal, differsWords(key)]));
  kit.differs = new Map([...session.kept].map(([item, { row }]) => [item, words.get(row)]).filter(([, differs]) => differs));
  return true;
}

// The foot's words beside the count. `done`: the saver's.
export function footWords(kit, done) {
  const { session, saver } = kit;
  if (!session.items.length) return NEEDS_ITEM;
  const [blocked] = session.blocked.keys();
  if (blocked) {
    const name = session.nameOf(blocked);
    if (!likelySecret(name)) return cannotSend(name);
    // Never the name. With no file now, its number is not known.
    const row = session.attempt()?.at.get(blocked)?.row;
    return row ? rowCannotSend(row) : "";
  }
  // GitHub may have another one while an update is out, and after one that is not certain.
  if (saver.adrift || updating(saver) || !saver.saved || session.kit === null) return "";
  if (isSaved(kit)) return done || (allIn(kit) ? NO_LOCAL : SHARED);
  const sameName = session.named !== null && describe(session.named) === saver.saved.description;
  return session.asShared && sameName ? OTHER_FORM : "";
}

// The buttons for a refusal, by its state. The words of `ACCOUNT_NOW` are added below.
function actsFor({ kind, state }, saved) {
  if (state === "sign_in") return [COPY_COMMAND];
  if (["account", "unavailable"].includes(state)) return [SHARE_NEW];
  if (state === "not_ours") return [OPEN_GITHUB, SHARE_NEW];
  if (state === "changed") return [OPEN_AGAIN, SHARE_NEW];
  if (state === "race") return [OPEN_GITHUB, OPEN_AGAIN];
  if (state === "no_answer") return [...(["check", "open"].includes(kind) ? [TRY_AGAIN] : []), ...(saved ? [OPEN_AGAIN] : [])];
  return [];
}

// What to say now and the buttons beside it, worked out from the saver, so it is the same when the
// page is shown again. An uncertain update goes before all else, then a draft that is adrift: only
// their own buttons stand then. `acts` holds ACCOUNT_NOW, a line and no button, before Share as new
// Kit while that press goes to `now`. `help`: a command, or cli.github.com's address, for Details.
export function viewOf(saver) {
  const { saved, pending, checkFailed, now, said: { adrift, failed, note, stray } } = saver;
  const words = [];
  const acts = [];
  const signIn = failed?.state === "sign_in" ? [COPY_COMMAND] : [];
  if (pending?.kind === "update") {
    words.push(UPDATE_UNSURE);
    acts.push(CHECK, ...(checkFailed ? [KEEP_EDITING] : []), ...signIn);
  } else {
    if (stray) words.push(stray.message);
    if (stray?.link) acts.push(OPEN_GITHUB, ...(saved ? [OPEN_AGAIN] : []));
    if (adrift) words.push(adrift);
    if (adrift) acts.push(OPEN_AGAIN, SHARE_NEW, ...signIn);
    else if (failed) acts.push(...actsFor(failed, saved));
  }
  if (failed) words.push(failed.message);
  const error = words.length > 0;
  if (note) words.push(note.words);
  if (note?.again) acts.push(COPY_AGAIN);
  const shown = [...new Set(acts)].flatMap((act) => (act === SHARE_NEW && now !== null ? [ACCOUNT_NOW, act] : [act]));
  return { message: words.join(" "), error, acts: shown, help: failed?.help || null };
}
