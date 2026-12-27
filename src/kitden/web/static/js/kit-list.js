// The Kits you shared, as GitHub listed them: held here while the page is open, and stored nowhere.
//
// Nothing is asked before a press. `read` (Show, Refresh) starts over with whoever is signed in;
// `loadMore` adds the next page of the same account. What is shared, updated or deleted here changes
// the list with no new read (`heard`, from kit-saved.js). A read that fails keeps the cards.
import { postJson } from "./api.js";
import { BUSY, GH_NO_ANSWER, isOpened, learn, OPEN, reach, RUN_THIS } from "./kit-saved.js";
import { NOT_COPIED } from "./kit-share.js";

const LIST = "/api/kits/mine";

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
  // about another gist than the one asked for. True when the list changed.
  function put({ kit, deleted }, id) {
    const others = kits.filter((row) => row.id !== (kit ? kit.id : id));
    if (kit) {
      if (kit.account !== account || (id !== undefined && kit.id !== id)) return false;
      hold([{ id: kit.id, link: kit.link, name: kit.name, updated: kit.updated, ours: true }, ...others]);
    } else {
      if (!deleted || others.length === kits.length) return false;
      hold(others);
    }
    // A new or a deleted gist moves the pages: Load more reads them again from the first.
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
      failed = refused;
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
