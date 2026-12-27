// The Kits you shared, as GitHub listed them: held here while the page is open, and stored nowhere.
//
// Nothing is asked before a press. `read` (Show, Refresh) starts over with whoever is signed in;
// `loadMore` adds the next page of the same account. What is shared, updated or deleted here changes
// the list with no new read (`heard`, from kit-saved.js). A read that fails keeps the cards.
// `listNodes` draws it: Your Kits, on the shelf (kits-page.js).
import { postJson } from "./api.js";
import { button, el, plural, reportError } from "./dom.js";
import { BUSY, COPY_COMMAND, GH_NO_ANSWER, isOpened, kitDate, learn, OPEN, reach, RUN_THIS } from "./kit-saved.js";
import { NO_NAME, NOT_COPIED } from "./kit-share.js";
import { away, GH_HELP } from "./kits-builder.js";
import { pressesOnce } from "./press.js";

const LIST = "/api/kits/mine";
// Said of a card of another account. The server adds that a new Kit will use it: not one started here.
export const ACCOUNT_OTHER = "Another GitHub account is signed in.";

// Newest first. One with no date was made just now.
const byDate = ({ updated: a }, { updated: b }) => {
  if (a === b) return 0;
  return a === null || (b !== null && a > b) ? -1 : 1;
};

// `show()` hears that something here may have changed; `copy(text)` writes the clipboard.
export function kitList({ show, post = postJson, copy = (text) => navigator.clipboard.writeText(text) }) {
  let account = null; // null: never read
  let kits = [];
  let next = 1; // the page Load more asks for
  let more = false;
  let unread = 0;
  let busy = null; // "read", "more" or a card's id
  let failed = null; // the last refusal: { state, message, help, now }
  let note = null; // what the last copy said

  const hold = (rows) => { kits = [...rows].sort(byDate); };
  const unanswered = () => ({ state: "no_answer", message: GH_NO_ANSWER });
  // Send one request; `what` is busy from now on.
  function start(what, url, body) {
    busy = what;
    failed = null;
    note = null;
    const sent = reach(post, url, body);
    show();
    return sent;
  }
  // Read `page`, for `of` or for whoever is signed in, and `take(list)` a good answer.
  async function ask(what, page, of, take) {
    if (busy !== null) failed = { state: "busy", message: BUSY };
    else {
      const { list, refused } = await start(what, LIST, { page, ...(of === null ? {} : { account: of }) });
      busy = null;
      failed = null;
      if (list && (of === null || list.account === of)) {
        take(list);
        unread = list.unread + (page === 1 ? 0 : unread);
        more = list.more;
        next = page + 1;
      } else failed = refused || unanswered();
    }
    show();
  }
  // Put the Kit in, or take it out. Another account's changes nothing, and neither does an answer
  // about another gist than the one asked for. True when the list may have changed.
  function put({ kit, deleted }, id) {
    const others = kits.filter((row) => row.id !== (kit ? kit.id : id));
    if (kit) {
      if (kit.account !== account || (id !== undefined && kit.id !== id)) return false;
      hold([{ id: kit.id, link: kit.link, name: kit.name, updated: kit.updated, ours: true }, ...others]);
    } else {
      if (!deleted || account === null) return false;
      hold(others);
    }
    // A new or a deleted gist, also one with no card, moves the pages: Load more reads them again from
    // the first.
    if (deleted || id === undefined) next = 1;
    return true;
  }

  return {
    get account() { return account; },
    get kits() { return kits; },
    get more() { return more; },
    get unread() { return unread; },
    get busy() { return busy; },
    get failed() { return failed; },
    get note() { return note; },

    async read() {
      await ask("read", 1, null, (list) => {
        account = list.account;
        learn(account);
        hold(list.kits);
      });
    },
    async loadMore() {
      if (!more) return;
      await ask("more", next, account, (list) => {
        hold([...kits, ...list.kits.filter(({ id }) => !kits.some((row) => row.id === id))]);
      });
    },
    // Read the gist of a card: `{ kit }` or `{ refused }`. The card stays busy, and nothing more is
    // shown, until the page says what became of it (`ended`).
    async open({ id }) {
      if (busy !== null) return { refused: { state: "busy", message: BUSY } };
      const { kit, refused } = await start(id, OPEN, { id, account });
      return isOpened(kit, { id, account }) ? { kit } : { refused: refused || unanswered() };
    },
    ended({ kit = null, refused = null } = {}) {
      busy = null;
      failed = refused?.state === "account" ? { ...refused, message: ACCOUNT_OTHER } : refused;
      if (kit) put({ kit }, kit.id);
      show();
    },
    // An answer of a press on a Kit here (kit-saved.js savedKit).
    heard(got, id) {
      if (put(got, id)) show();
    },
    // The sign-in command. False: the page opens Details, which hold it.
    async copyCommand() {
      const about = failed;
      if (about?.state !== "sign_in" || !about.help) return false;
      let worked = true;
      try {
        await copy(about.help);
      } catch {
        worked = false;
      }
      if (failed === about) {
        note = worked ? RUN_THIS : NOT_COPIED;
        show();
      }
      return worked;
    },
  };
}

// What each refusal says, with its button, its link and its Details: made once, so Details stay as the
// person left them.
const refusals = new WeakMap();
function refusalNode(list) {
  const { failed, note } = list;
  if (!refusals.has(failed)) {
    const words = el("p", "kit-say error");
    words.setAttribute("role", "alert");
    const node = el("div", "kit-check");
    node.append(words);
    if (failed.help === GH_HELP) {
      const acts = el("div", "kit-acts");
      acts.append(away("cli.github.com", "kits:mine:gh", GH_HELP));
      node.append(acts);
    } else if (failed.state === "sign_in" && failed.help) {
      const more = el("details", "kit-more");
      const summary = el("summary", null, "Details");
      summary.dataset.focus = "kits:mine:details";
      more.append(summary, el("div", "mono", failed.help));
      const command = button(COPY_COMMAND, () => {
        list.copyCommand().then((copied) => { if (!copied) more.open = true; }).catch(reportError);
      });
      command.dataset.focus = "kits:mine:command";
      const acts = el("div", "kit-acts");
      acts.append(command);
      node.append(acts, more);
    }
    refusals.set(failed, { node, words });
  }
  const { node, words } = refusals.get(failed);
  const said = [failed.message, note].filter(Boolean).join(" ");
  if (words.textContent !== said) words.textContent = said;
  return node;
}

// The section Your Kits. `hidden`: the id of the Kit in work, which has a card of its own, or null.
// `card(options)`: the shelf's card. `open(row)`: a press on a Kit to open. While a read is out nothing
// here takes a press, and the pressed control says so. Nodes drawn then never do: the mouse may go down
// on one before the answer, and up after it.
export function listNodes(list, { hidden, card, open }) {
  const { account, kits, more, unread, busy, failed } = list;
  const takes = () => busy === null && list.busy === null;
  const turn = (node, what) => {
    if (busy !== null) node.setAttribute("aria-disabled", "true");
    if (busy === what) node.setAttribute("aria-busy", "true");
    pressesOnce(node);
    return node;
  };
  const control = (label, key, className, what, read) => {
    const node = button(label, ({ detail }) => {
      if (detail > 1 || !takes()) return; // the second click of a double click
      read().catch(reportError);
    }, className);
    node.dataset.focus = key;
    node.classList.toggle("busy", busy === what);
    return turn(node, what);
  };
  const cardOf = (row) => {
    const label = row.name.trim() ? row.name : NO_NAME;
    const press = ({ detail }) => {
      // Not the second click of a double click, maybe on what stood here before, nor a card that went.
      if (!takes() || detail > 1 || !list.kits.includes(row)) return;
      if (row.ours) open(row);
      else window.open(row.link, "_blank", "noopener,noreferrer");
    };
    const look = row.ours ? { mark: "layers", note: kitDate(row.updated) } : { mark: "globe", note: "On GitHub" };
    return turn(card({ key: `kits:mine:${row.id}`, label, title: label, starts: row.ours, press, ...look }), row.id);
  };

  const head = el("div", "kits-mine-head");
  head.append(el("h2", null, "Your Kits"), control(account === null ? "Show" : "Refresh", "kits:mine:read", "btn ghost small", "read", list.read));
  const nodes = [head];
  if (failed) nodes.push(refusalNode(list));
  const shown = kits.filter(({ id }) => id !== hidden);
  if (shown.length) {
    const grid = el("div", "kit-shelf");
    grid.append(...shown.map(cardOf));
    nodes.push(grid);
  } else if (account !== null && !kits.length && hidden === null && !more && !unread && !failed) nodes.push(el("p", "muted", "Nothing shared yet."));
  if (unread) nodes.push(el("p", "muted", `${plural(unread, "Kit", "Kits")} could not be read.`));
  if (more) nodes.push(control("Load more", "kits:mine:more", "btn small", "more", list.loadMore));
  return nodes;
}
