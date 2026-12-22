// Hover text for every button, switch and link that acts: one or two plain sentences on what it
// does and what changes. It shows 400 ms after the pointer rests on it, and at once when the
// keyboard moves focus there. An element's own words come first (`data-tip`, then its `title`,
// which moves to `data-tip` so the browser's own tooltip does not show too); else `tipFor` finds
// them from the label. Every change still goes through the preview, so the words say so.
import { el } from "./dom.js";

const WAIT_MS = 400;
const GAP = 8; // between the element and the tip
const EDGE = 8; // the tip keeps this far from the window's edge

// Label → words, first match wins. Only what the label leaves out: what else it touches, what
// stays, where the value goes. A label that says it all ("Close", "Details", "Map") has none.
// `m` is the match, for labels with a name in them.
const RULES = [
  [/^Turn (off|on) in some projects…$/, (m) => `You pick the projects. Every other project keeps the shared rule, and new projects follow it too.`],
  [/^Turn (off|on) for all projects…$/, () => "Sets the shared rule. A project with a rule of its own keeps it."],
  [/^Turn (off|on) (.+ )?in (this project|.+)…$/, (m) => `A rule for ${m[3] === "this project" ? "this project" : m[3]} only. The shared rule and other projects stay as they are.`],
  [/^Choose clients…$/, () => "Pick which clients Kitden reads. A client that is off is not read, and nothing in its own settings changes."],
  [/^Skill list limit$/, () => "Drag the line to set the limit for your next chats, or click it for details."],
  [/^Turn it on in (.+)…$/, (m) => `Only ${m[1]} changes. Other clients keep what they have.`],
  [/^Turn strict mode on…$/, () => "Tools without a rule of their own go off, and tools the server adds later start off too."],
  [/^Turn strict mode off…$/, () => "Tools without a rule of their own come back on, and tools the server adds later start on."],
  [/^Turn off every writing tool…$/, () => "Tools that can change things go off. Tools that only read stay on. The hints come from the server or the tool's name, so check the list."],
  [/^Follow .+…$/, () => "Drops this project's own rule, so it follows the shared setup again."],
  [/^Move out of the gateway…$/, () => "Each client gets its own entry for this server back, and Kitden stops turning its tools on or off."],
  [/^Move (into the gateway|in)…$/, () => "Each client's own entry for this server is replaced by the gateway. Then you turn its tools on or off once, for every client."],
  [/^Move all \d+…$/, () => "Moves every server outside the gateway that can move into it, in one change. Servers set up differently in two clients stay out until you keep one."],
  [/^Move secrets to the .+…$/, () => "The settings file keeps only a reference; the values go to a safe store on this computer."],
  [/^Add access…$/, () => "A token, a header or a browser sign-in this server needs. The value goes to a safe store on this computer, never to a file."],
  [/^Replace…$/, () => "The old value keeps working until you apply the new one."],
  [/^Sign out$/, () => "Kitden forgets this sign-in. The server's tools stop working until you sign in again."],
  [/^\+? ?Add (a server|servers)…?$/, () => "From a catalog or by its address. It joins the gateway, so every connected client gets it."],
  [/^Connect (.+ )?to the gateway…$|^Connect…$/, () => "Adds one entry to this client. Through it, the client reaches every server in the gateway."],
  [/^Disconnect (.+ )?from the gateway…$|^Disconnect…$/, () => "Takes the gateway's entry out of this client. The servers stay in the gateway for the other clients."],
  [/^Put back in (.+)…$/, (m) => `${m[1]} gets its own entry for this server again. The gateway keeps it too.`],
  [/^Remove from the Kitden gateway…$/, () => "Every client loses this server's tools. Its secrets stay in the safe store, so Undo brings it back."],
  [/^Remove from (.+)…$/, (m) => `Only ${m[1]}'s entry goes. A backup is kept, and Undo puts it back.`],
  // Let agents read this setup: the client's kitden entry.
  [/^Remove…$/, () => "Takes the kitden entry out of this client, so its agent no longer reads this setup. Undo puts it back."],
  [/^Remove (direct|old) entry…$/, () => "The client loads this server through the gateway already, so its own entry is a second copy."],
  [/^Keep one…$/, () => "More than one copy loads. You pick the one to keep; the others are taken out."],
  [/^Keep this one…$/, () => "The other copies are taken out; this one stays."],
  [/^Add for all projects…$/, () => "Goes to the user settings, so every project has it."],
  [/^Add to this project…$/, () => "Goes to this project's own settings. Other projects do not get it."],
  [/^Add missing plugins and skills…$/, () => "What one client has and another lacks, so every client has the same."],
  [/^Open a Kit…$/, () => "Compares a Kit file with one project. It only reads: nothing is added or kept."],
  [/^Open a Kit link…$/, () => "Compares the Kit a gist link holds with one project. Nothing is read before Open."],
  [/^Replace file…$/, () => "Compares another Kit file with the same project and client."],
  [/^Share setup…$/, () => "Makes a Kit file of the items you pick, saved on this computer. The file is not sent anywhere."],
  [/^Choose project and client…$/, () => "A Kit holds skills of one project and one client. Nothing is installed."],
  // The Kit builder's bulk action, in each of its words, Review Kit and Pick skills by task….
  [/^(Add \d+ to Kit|Add \d+ more|All added|No skills to add|Review Kit|Pick skills by task…)$/, () => "Gathers skills for a Kit file. Nothing is installed."],
  [/^Choose a public copy…$/, () => "Search a catalog for the public item this one is a copy of. Kitden checks that they match."],
  [/^Add a marketplace…$/, () => "A marketplace is a list of plugins at an address, such as a GitHub repository."],
  [/^Update (to Kitden|the Kitden entry|.+'s Kitden entry)…$/, () => "The client's entry still starts an older Kitden. This points it at the one you run now."],
  [/^Set up( in .+)?…$/, () => "Adds Kitden's own entry, so the agent can read this setup and use the gateway."],
  [/^Commands…$/, () => "The same change as terminal commands, if you would rather run it yourself."],
  [/^Redo…$/, () => "Makes the undone change again. It is checked against the files as they are now."],
  [/^Undo$/, () => "Puts back the files this change wrote, from their backups. A file changed since is not touched."],
  [/^Apply( all| \d+)?$/, () => "Each file is backed up before it is written and read back after. If anything fails, everything is put back."],
  [/^Compare with…$/, () => "Shows which skills appeared in another form in another chat of this project. Reads only this computer and changes nothing."],
  [/^Rescan$/, () => "Reads every client's settings again, for changes made outside Kitden."],
];

// The words for a label, or null.
export function tipFor(label) {
  const text = String(label || "").replace(/\s+/g, " ").trim();
  for (const [pattern, say] of RULES) {
    const m = text.match(pattern);
    if (m) return say(m);
  }
  return null;
}

// The element a tip belongs to, from where the pointer or focus is.
const ACTS = "button, [role=switch], a.btn, [data-tip], [title], [data-held]";

// Whether a part of `node` (or `node` itself) shows its words cut off with "…".
function cutOff(node) {
  const parts = [node, ...(node.querySelectorAll?.("*") || [])];
  return parts.some((part) => part.scrollWidth > part.clientWidth + 1 && getComputedStyle?.(part).textOverflow === "ellipsis");
}

// The words for `node`, or null. Words already on screen (a title that repeats a button's label
// or a block's name: "Kitden gateway") show only while they are cut off with "…"; else the
// label's own hover words, if it has any. An icon whose title is its name says the name first.
export function wordsOf(node, title = node.title) {
  const shown = String(node.textContent || "").replace(/\s+/g, " ").trim();
  const label = String(node.getAttribute?.("aria-label") || shown).trim();
  const own = (title || node.dataset.tip || "").trim();
  // An icon's name written beside it ("Kitden gateway" next to its tile) is on screen too.
  const beside = String(node.parentElement?.textContent || "").replace(/\s+/g, " ");
  const extra = node.disabled ? null : tipFor(label);
  if (own && !shown.includes(own) && !beside.includes(own)) {
    // An icon named by its title ("Share setup…"): its name, then the label's words.
    return !shown && own === label && extra ? `${own} ${extra}` : own;
  }
  if (extra) return extra;
  return own && cutOff(node) ? own : null;
}

// One tip on the page at a time.
export function startTips(root = document) {
  const tip = el("div", "tip");
  tip.id = "tip";
  tip.setAttribute("role", "tooltip");
  tip.hidden = true;
  document.body.append(tip);
  let owner = null;
  // The element whose tip shows or waits to, and where it stood then.
  let at = null; // { node, top, left }
  let timer = 0;
  // The title of the element under the pointer or focus, held aside so the browser's own tooltip
  // never shows; it is put back when the element is left (unless the page set a new one).
  let holder = null;
  let held = "";
  const hold = (node) => {
    if (holder === node) return;
    release();
    holder = node;
    held = node.title;
    node.removeAttribute("title");
    node.dataset.held = "";
  };
  const release = () => {
    if (holder) delete holder.dataset.held;
    if (holder && held && !holder.title) holder.title = held;
    holder = null;
    held = "";
  };
  const wordsHere = (node) => wordsOf(node, node.title || (node === holder ? held : ""));

  // The tip describes the element too, beside what already describes it (the funnel's kind on).
  const describe = (node, on) => {
    const ids = (node.getAttribute("aria-describedby") || "").split(/\s+/).filter((id) => id && id !== tip.id);
    if (on) ids.push(tip.id);
    if (ids.length) node.setAttribute("aria-describedby", ids.join(" "));
    else node.removeAttribute("aria-describedby");
  };
  const hide = () => {
    clearTimeout(timer);
    if (owner) describe(owner, false);
    owner = at = null;
    tip.hidden = true;
    tip.classList.remove("in");
  };
  const show = (node) => {
    // No tip over a button's open menu (an open group or section keeps its tip).
    const menuOpen = node.getAttribute("aria-haspopup") && node.getAttribute("aria-expanded") === "true";
    if (!node.isConnected || menuOpen) return;
    const words = wordsHere(node);
    if (!words) return;
    owner = node;
    // A tip that only says the spoken name is for the eye: it is not heard twice.
    if (words !== node.getAttribute("aria-label")) describe(node, true);
    tip.textContent = words;
    tip.hidden = false;
    // Under the element, or over it when there is no room; never past the window's edge.
    const box = node.getBoundingClientRect();
    const size = tip.getBoundingClientRect();
    const below = box.bottom + GAP + size.height <= innerHeight - EDGE;
    const top = below ? box.bottom + GAP : Math.max(EDGE, box.top - GAP - size.height);
    const left = Math.min(Math.max(EDGE, box.left + box.width / 2 - size.width / 2), innerWidth - EDGE - size.width);
    tip.style.top = `${Math.round(top)}px`;
    tip.style.left = `${Math.round(left)}px`;
    tip.classList.toggle("above", !below);
    // Measured above with opacity 0, so the fade runs from there.
    tip.classList.add("in");
  };
  // A control that says "quiettip" (the limit handle once a drag or a key moves it: its own readout
  // and tag take the place of the words) keeps them off until the pointer has left it and comes
  // back. A redraw replaces the node and gives it the pointer and focus again, so it is known by
  // its data-focus key. Focus does not show them again until it has gone to another control.
  let quiet = null; // { key, hovered }
  const isQuiet = (node) => quiet && node.dataset.focus === quiet.key;
  root.addEventListener("quiettip", (event) => {
    hide();
    const key = event.target.dataset?.focus;
    quiet = key ? { key, hovered: Boolean(event.target.matches?.(":hover")) } : null;
  });
  const wait = (node, ms) => {
    clearTimeout(timer);
    if (owner && owner !== node) hide();
    if (owner === node) return;
    const { top, left } = node.getBoundingClientRect();
    at = { node, top, left };
    timer = setTimeout(() => show(node), ms);
  };

  root.addEventListener("pointerover", (event) => {
    const node = event.target.closest?.(ACTS);
    if (!node || event.pointerType === "touch") return;
    if (isQuiet(node)) {
      if (quiet.hovered) return;
      quiet = null;
    }
    hold(node);
    wait(node, WAIT_MS);
  });
  root.addEventListener("pointerout", (event) => {
    const node = event.target.closest?.(ACTS);
    if (node && !node.contains(event.relatedTarget)) {
      if (isQuiet(node)) quiet.hovered = false;
      hide();
      release();
    }
  });
  // Keyboard focus shows it at once; focus from a press does not.
  root.addEventListener("focusin", (event) => {
    const node = event.target.closest?.(ACTS);
    if (node && !isQuiet(node)) quiet = null;
    if (node && !isQuiet(node) && node.matches(":focus-visible")) wait(node, 0);
  });
  root.addEventListener("focusout", hide);
  root.addEventListener("pointerdown", hide);
  root.addEventListener("keydown", (event) => { if (event.key === "Escape") hide(); });
  // A scroll that moves the element away takes its tip; one that leaves it in place (a button of
  // the top bar, which stays while the page under it scrolls) does not.
  addEventListener("scroll", () => {
    if (!at) return;
    const { top, left } = at.node.getBoundingClientRect();
    if (top !== at.top || left !== at.left) hide();
  }, true);
  return { hide };
}
