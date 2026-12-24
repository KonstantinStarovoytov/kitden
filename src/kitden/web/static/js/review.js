// Change review: a change in Details as it was previewed (a row of the tray, or Add missing's
// list before its row is added), what the page does after Apply all, and Undo.
import { notPrepared, postJson } from "./api.js";
import { backToDetails, clientName, KIND_WORDS } from "./details.js";
import { $, $$, button, el, joinWords, plural, reportError, secretsWord, shortPath, shortPaths } from "./dom.js";
import { loadLibrary, morphOnNextRender } from "./library.js";
import { fold, transition } from "./motion.js";
import { closePanel, drawQuietly, header, hideToast, isPanelOpen, openPanel, panelState, toast } from "./panel.js";
import { allPutBack, baseNames, byClientOrder, callout, changeTitle, checkBox, CLIENT_ORDER, diffCounts, mark, movedNames, notesSection, PLACE_IN_TITLE, possessive, ruleText, rulesText, skillRemoval, socket, strictText, targetWords } from "./parts.js";
import { afterPress } from "./press.js";
import { busy, data, gatewayShows, reload, render, setBusy, state } from "./store.js";
import { projectLabel } from "./tools.js";
import { addToTray, changeOutcome, checkTrayStale, onTray, ruleState, takeOut, tray, undone, writing } from "./tray.js";


const DONE_WORDS = {
  "plugin.disable": "Turned off", "plugin.enable": "Turned on", "mcp.remove_direct": "Removed", "plugin.remove": "Removed",
  "skill.remove": "Removed",
  "gateway.connect": "Connected the gateway", "setup_server.register": "Connected", "client.disconnect": "Disconnected",
  "setup_server.update": "Updated Kitden", "gateway.move": "Moved",
  "setup_server.enable": "Turned on the kitden entry",
  "gateway.switch": "Switched the gateway", "plugin.install": "Added", "marketplace.add": "Added the marketplace",
  "skill.install": "Added", "plugin.skills": "Added",
  "gateway.remove": "Removed", "gateway.put_back": "Put", "gateway.move_out": "Moved", "mcp.add": "Added",
  "gateway.keychain": "Moved", "gateway.add": "Added", "skill.rule": "Turned off", "skill.limit": "Set",
  "gateway.sign_in": "Signed in",
};

// Actions whose words say "from" a client.
const REMOVES = ["mcp.remove_direct", "plugin.remove", "skill.remove"];
// Actions that add an item: the review names where it goes before the click. A marketplace, a
// gateway's entry, a server put back and one added to the Kitden gateway always go to all
// projects. app.py's ADD_ACTIONS has four more: Add missing names its project in its title
// already, setup_server.update changes an entry where it is, setup_server.register says "to
// Kitden" and gateway.move_out names the client it goes into.
export const ADDS = ["mcp.add", "skill.install", "plugin.install", "plugin.skills", "marketplace.add", "gateway.put_back", "gateway.add"];
// No promise of Undo for every change: the server names the known limit (`undo_note`).
const LEDE = "Nothing is written until you press Apply. A backup is kept.";
// The twin of views/words.py UNCHANGED; said only when the server guarantees it.
const UNCHANGED = "Other projects are unchanged. ";

// Where an add goes, as its title ends: " in website" or " for all projects"; null for an
// action that is not an add. For a change from before the server named its target.
export function addScope(action, into) {
  if (!ADDS.includes(action)) return null;
  return into ? ` in ${projectLabel(into)}` : " for all projects";
}

// The review's lede. With All projects picked an add says it is for all projects (in a project
// the note above the result says where it goes); a change in one project says other projects
// are unchanged, only when the server guarantees it. Then the backup, and what Undo cannot bring
// back, when the server knows.
export function reviewLede(change, picked) {
  const target = change.target || null;
  const everywhere = !target || target.scope === "all";
  let first = "";
  if (ADDS.includes(change.action) && !picked && everywhere) first = "Adds for all projects. ";
  else if (target && target.others_unchanged) first = UNCHANGED;
  return `${first}${LEDE}${change.undo_note ? ` ${change.undo_note}` : ""}`;
}

// The review title names the exact entry; the toast uses the short name ("superpowers").
// `previewBody` is what the review asked for; Add skills names its plugin and a tool rule its
// tool and project from it.
// A held server's secret added, replaced or removed, or a sign-out (gateway.access).
function accessText({ server, field, name, value, added = false }) {
  if (field === "sign_in") return { title: `Sign out of ${server}`, done: `Signed out of ${server}` };
  if (value === null || value === undefined) return { title: `Remove ${name} from ${server}`, done: `Removed ${name} from ${server}` };
  // Add access… marks a new value (`added`); a token is the Authorization header.
  if (added) {
    const what = name === "Authorization" ? "a token" : name;
    return { title: `Add ${what} to ${server}`, done: `Added ${what} to ${server}` };
  }
  return { title: `Replace ${name} of ${server}`, done: `Replaced ${name} of ${server}` };
}

// The skill list limit in words: "the skill list limit of Claude Code to 1.5%" (a share) or "of
// Codex to 6,000 tokens", or "back to 1%" and "back to the default" when the row takes the key out.
// The value is the one the server offered.
const DEFAULT_SHARE = "1%";
export function limitWords(params, clients) {
  const given = params || {};
  if ("tokens" in given) {
    if (given.tokens === "default") return `the skill list limit of ${clients} back to the default`;
    if (typeof given.tokens !== "number") return `the skill list limit of ${clients}`;
    return `the skill list limit of ${clients} to ${given.tokens.toLocaleString("en-US")} tokens`;
  }
  const fraction = given.fraction;
  if (fraction === "default") return `the skill list limit of ${clients} back to ${DEFAULT_SHARE}`;
  if (typeof fraction !== "number") return `the skill list limit of ${clients}`;
  return `the skill list limit of ${clients} to ${Number((fraction * 100).toFixed(2))}%`;
}

export function changeWords(change, previewBody) {
  if (change.action === "gateway.access") return accessText((previewBody && previewBody.params) || {});
  if (change.action === "gateway.rule") {
    const params = (previewBody && previewBody.params) || {};
    return ruleText(params, params.project ? projectLabel(params.project) : null);
  }
  if (change.action === "gateway.strict") {
    const params = (previewBody && previewBody.params) || {};
    return strictText(params);
  }
  if (change.action === "gateway.rules") {
    const params = (previewBody && previewBody.params) || {};
    return rulesText({ ...params, tools: params.tools || [] }, params.project ? projectLabel(params.project) : null);
  }
  // A move names the servers it takes; the Kitden gateway's own steps are not a client.
  const steps = change.steps.filter((s) => s.client !== "kitden");
  const listed = change.action === "gateway.move" ? movedNames(change.steps) : [...new Set(steps.map((s) => s.name))];
  const names = joinWords(listed);
  const short = joinWords([...new Set(listed.map((name) => name.split("@")[0]))]);
  // A copied skill folder reaches every client that reads that folder, not only its owner.
  const reached = [...new Set(steps.flatMap((s) => s.reaches || [s.client]))];
  reached.sort(byClientOrder);
  const clients = joinWords(reached.map(clientName));
  const plugin = ((previewBody && previewBody.params && previewBody.params.plugin) || "the plugin").split("@")[0];
  const server = (previewBody && previewBody.params && previewBody.params.server) || (change.steps[0] && change.steps[0].name);
  // A skill rule turns a skill off; state "on" (or `off: false`) takes a project's own rule out.
  const off = ruleState(previewBody && previewBody.params) !== "on";
  // An add names the server, not its row in the Add panel ("<plugin>@<marketplace>/<name>").
  const added = change.steps[0] ? change.steps[0].name : String(server).split("/").pop();
  let title = {
    "gateway.move": `Move ${names} into the Kitden gateway`,
    // A plugin by the name the page shows ("superpowers", not "superpowers@market").
    "plugin.disable": `Turn off ${short} in ${clients}`,
    "plugin.enable": `Turn on ${short} in ${clients}`,
    "mcp.remove_direct": `Remove ${names} from ${clients}`,
    "plugin.remove": `Remove ${short} from ${clients}`,
    "gateway.connect": `Connect the gateway to ${clients}`,
    "plugin.install": `Add ${joinWords([...new Set(steps.filter((s) => s.name.includes("@")).map((s) => s.name.split("@")[0]))])} to ${clients}`,
    "marketplace.add": `Add the ${names} marketplace to ${clients}`,
    "skill.install": `Add ${names} to ${clients}`,
    "mcp.add": `Add ${names} to ${clients}`,
    "plugin.skills": `Add ${possessive(plugin)} skills to ${clients}`,
    // Each client's last step adds the new entry; it is named after the gateway.
    "gateway.switch": `Use ${steps.length ? steps[steps.length - 1].name : "the new gateway"} in ${clients}`,
    "setup_server.register": `Connect ${clients} to the gateway`,
    "client.disconnect": `Disconnect ${clients} from the gateway`,
    "setup_server.update": `Update Kitden in ${clients}`,
    "setup_server.enable": `Turn on the kitden entry in ${clients}`,
    "gateway.remove": `Remove ${server} from the Kitden gateway`,
    "gateway.put_back": `Put ${server} back in ${clients}`,
    "gateway.move_out": `Move ${server} out of the gateway into ${clients}`,
    "gateway.keychain": `Move the secrets of ${server} to the ${secretsWord()}`,
    "gateway.sign_in": `Sign in to ${server} again`,
    "gateway.add": `Add ${added} to the Kitden gateway`,
    "skill.rule": off ? `Turn off ${short}` : `Make ${short} follow all projects`,
    "skill.limit": `Set ${limitWords(previewBody && previewBody.params, clients)}`,
  }[change.action] || change.action;
  // A skill set to Name only is neither off nor back to the shared rule.
  const nameOnly = change.action === "skill.rule" && ruleState(previewBody && previewBody.params) === "name-only";
  if (nameOnly) title = `Set ${short} to Name only`;
  // On for all projects takes the user's own rule out: the skill is on again.
  const onForAll = change.action === "skill.rule" && !off && previewBody && (previewBody.params || {}).scope === "all";
  if (onForAll) title = `Turn on ${short}`;
  const verb = DONE_WORDS[change.action] || change.action;
  let what = `${verb} ${short} ${REMOVES.includes(change.action) ? "from" : "in"} ${clients}`;
  // Never "removed" alone for a client that still loads another copy of the skill.
  if (change.action === "skill.remove") {
    const { clients: lose, oneCopy } = skillRemoval(steps);
    const words = `${oneCopy ? "one copy of " : ""}${names} from ${joinWords(lose.map(clientName))}`;
    title = `Remove ${words}`;
    what = `${verb} ${words}`;
  }
  if (change.action === "plugin.install") {
    what = `${verb} ${joinWords([...new Set(steps.filter((s) => s.name.includes("@")).map((s) => s.name.split("@")[0]))])} to ${clients}`;
  } else if (["marketplace.add", "skill.install", "mcp.add"].includes(change.action)) {
    what = `${verb} ${short} to ${clients}`;
  } else if (["gateway.connect", "gateway.switch", "setup_server.update", "setup_server.enable"].includes(change.action)) {
    what = `${verb} ${["setup_server.update", "setup_server.enable", "gateway.switch"].includes(change.action) ? "in" : "to"} ${clients}`;
  } else if (change.action === "setup_server.register") {
    what = `${verb} ${clients} to the gateway`;
  } else if (change.action === "client.disconnect") {
    what = `${verb} ${clients} from the gateway`;
  } else if (change.action === "gateway.move") {
    what = `${verb} ${short} into the Kitden gateway`;
  } else if (change.action === "gateway.remove") {
    what = `${verb} ${server} from the Kitden gateway`;
  } else if (change.action === "gateway.put_back") {
    what = `${verb} ${server} back in ${clients}`;
  } else if (change.action === "gateway.move_out") {
    what = `${verb} ${server} into ${clients}`;
  } else if (change.action === "gateway.keychain") {
    what = `${verb} the secrets of ${server} to the ${secretsWord()}`;
  } else if (change.action === "gateway.sign_in") {
    what = `${verb} to ${server} again`;
  } else if (change.action === "gateway.add") {
    what = `${verb} ${added} to the Kitden gateway`;
  } else if (change.action === "skill.rule") {
    what = nameOnly ? `${short} is Name only` : off ? `${verb} ${short}` : onForAll ? `Turned on ${short}` : `${short} follows all projects`;
  } else if (change.action === "skill.limit") {
    what = `${verb} ${limitWords(previewBody && previewBody.params, clients)}`;
  } else if (change.action === "plugin.skills") {
    what = `${verb} ${plural(steps.length, "skill", "skills")} to ${clients}`;
  } else if (change.action === "project.align") {
    // In a project it names the folder; under All projects every add is for all projects.
    const project = previewBody && previewBody.params && previewBody.params.project;
    const folder = project ? projectLabel(project) : null;
    const chosen = ((change.align && change.align.candidates) || []).filter((c) => c.chosen);
    title = folder ? `Add what ${folder} is missing` : "Add what your clients are missing";
    what = `Added ${plural(chosen.length, "item", "items")} for ${folder || "all projects"}`;
  }
  // The title says where the steps go: into one project, or for all projects. A title that
  // names its place keeps it once; a change from before the server said so names an add's.
  const named = PLACE_IN_TITLE.includes(change.action);
  const target = change.target && !named ? change.target : null;
  const scope = target ? targetWords(target) : !named && addScope(change.action, previewBody && previewBody.params && previewBody.params.project);
  if (scope) {
    title = `${title}${scope}`;
    what = `${what}${scope}`;
  }
  const notes = [...new Set(change.steps.map((s) => s.restart_note).filter(Boolean))]
    .map((note) => note.replace(/(,? for this to take effect)?\.?$/, ""));
  const after = notes.length > 1 ? [`Restart or reload ${clients}`] : notes;
  return { title, done: [what, ...after].join(" · ") };
}

// Add missing: the candidates as checkboxes, one group per client that lacks them, in client
// order. Each label says what, from which client, and where it goes; `note` says when the
// client has the name in another case, or a client would load it twice. Those start unchecked.
const PLACE_WORDS = { project: "this project", all: "all projects" };
// A note that every item of a group has is the group's (`note`), said once under its legend.
export function alignGroups(align) {
  return CLIENT_ORDER.map((client) => {
    const items = align.candidates.filter((c) => c.to === client).map((c) => ({
      key: c.key,
      label: `${c.name} · ${KIND_WORDS[c.kind]} · from ${clientName(c.from)} · ${PLACE_WORDS[c.place]}`,
      note: c.note || null,
      chosen: c.chosen,
    }));
    const shared = items.length > 1 && items[0].note && items.every((i) => i.note === items[0].note) ? items[0].note : null;
    return { client, name: clientName(client), note: shared, items: shared ? items.map((i) => ({ ...i, note: null })) : items };
  }).filter((group) => group.items.length);
}

// The chosen keys once one box changes, in candidate order.
export function chosenKeys(align, key, checked) {
  return align.candidates.filter((c) => (c.key === key ? checked : c.chosen)).map((c) => c.key);
}

// The Add missing checklist, ticked as the change says. A changed tick calls `onChoose(keys)` with
// the keys ticked now, in candidate order; with none it says to choose one. The change itself is
// left as it is: the caller asks for the new one.
function alignSection(change, onChoose) {
  const section = el("section", "align");
  const align = { ...change.align, candidates: change.align.candidates.map((c) => ({ ...c })) };
  const none = () => {
    if (!section.querySelector(".none")) section.append(el("p", "note none", "Choose at least one item."));
  };
  for (const group of alignGroups(align)) {
    const set = el("fieldset", "checks list");
    set.append(el("legend", null, `Add to ${group.name}`));
    if (group.note) set.append(el("p", "muted", group.note));
    for (const item of group.items) {
      const label = el("label");
      const [box, tick] = checkBox();
      box.checked = item.chosen;
      box.dataset.key = item.key;
      box.addEventListener("change", async () => {
        const chosen = chosenKeys(align, item.key, box.checked);
        for (const c of align.candidates) c.chosen = chosen.includes(c.key);
        if (!chosen.length) none();
        await onChoose(chosen);
        const again = $$("#drawer input[type=checkbox]").find((b) => b.dataset.key === item.key);
        if (again) again.focus();
      });
      label.append(box, tick, el("span", null, item.label));
      if (item.note) label.append(el("span", "muted", ` · ${item.note}`));
      set.append(label);
    }
    section.append(set);
  }
  // Every add would make a duplicate, so none starts ticked.
  if (!align.candidates.some((c) => c.chosen)) none();
  const notSame = align.not_same || [];
  if (notSame.length) {
    const list = el("ul", "checklist");
    for (const n of notSame) list.append(el("li", null, `${n.name} · ${KIND_WORDS[n.kind]} · ${n.clients.map(clientName).join(", ")}`));
    section.append(el("h2", null, "Not the same; not touched"), list);
  }
  const leftOut = leftOutText(align.left_out);
  if (leftOut) section.append(el("p", "muted", leftOut));
  return section;
}

// What Add skills does not copy, as one plain line; empty when it copies every skill.
export function leftOutText(leftOut) {
  if (!leftOut || !leftOut.length) return "";
  return `Left out: ${leftOut.map((s) => `${s.name} (${s.why})`).join(", ")}.`;
}

// A preview answer the review can show: a change, or an Add missing list with nothing chosen
// (no change yet, so no id; "Add to preview" waits for a box).
export function canShowReview(result) {
  const data = result && result.ok ? result.data : null;
  return Boolean(data && (data.id || (data.align && Array.isArray(data.steps))));
}

// Every change waits in the tray: a press adds its row there and opens nothing (the tray's bar says
// why when the server refuses it). Add missing is the one change asked with nothing chosen yet, so
// its list opens in Details first. `note` goes with the row, shown above its review. `back`, from a
// tool list, hears how the add went: `{ queued: true }`, or `{ error }` with the reason.
// `goes`: what goes with the change, said on its row (a plugin's parts).
export async function review(previewBody, { note = null, back = null, goes = null } = {}) {
  const params = previewBody.params || {};
  if (previewBody.action === "project.align" && !params.chosen) {
    await chooseMissing(previewBody, note);
    return;
  }
  // A refusal of this add is a new `tray.refused`; an add that could not even be asked (a change
  // is being written) leaves the one before as it was, and says nothing of it.
  const before = tray.refused;
  const joined = await addToTray(previewBody, { note, goes });
  if (!back) return;
  if (joined) await back({ queued: true });
  else if (tray.refused && tray.refused !== before) await back({ error: baseNames(tray.refused.reason) });
}

// The server's words when no client lacks anything: "Nothing is missing." (All projects) or
// "Nothing is missing in website." (changes/align.py).
const NOTHING_MISSING = "Nothing is missing";

// Add missing's list: the server says what each client lacks and ticks what would not make a
// duplicate. The preview behind it is never applied (the tray is), so the server forgets it at once.
// The list shows in Details; a refusal goes back to the Details it was asked from, if still there.
async function chooseMissing(previewBody, note) {
  const asked = state.project;
  const from = panelState.from;
  const result = await postJson("/api/changes/preview", { ...previewBody, picked: asked || null });
  const id = result && result.data && result.data.id;
  if (id) postJson(`/api/changes/${encodeURIComponent(id)}/cancel`).catch(() => {});
  // Another project was picked while it was prepared: it opens nothing.
  if (state.project !== asked) return;
  if (!canShowReview(result)) {
    const reason = baseNames((result.data && result.data.detail) || notPrepared(result.status));
    // "Nothing is missing." is an answer, not a failure: it says so plainly, with only Close,
    // also when it was asked from open Details.
    const nothing = reason.startsWith(NOTHING_MISSING);
    if (!nothing && from && panelState.from === from) {
      backToDetails({ error: reason });
      return;
    }
    panelState.current = { type: nothing ? "info" : "error" };
    const footer = el("footer");
    footer.append(button("Close", () => closePanel(), "btn"));
    const body = el("div", "body");
    if (!nothing) body.append(callout(reason, "error"));
    openPanel([nothing ? header("Add missing", reason, null, null) : header("Review change", "Could not prepare this change", null, null), body, footer]);
    return;
  }
  showChooser(result.data, previewBody, note, from);
}

// The list in Details: the review of what is ticked now, the ticks, Cancel and "Add to preview".
// A changed tick asks for the list again with that choice. "Add to preview" adds the row with the
// ticks; it and Cancel go back to the Details the list was opened from, else the panel closes.
function showChooser(change, previewBody, note, from) {
  const leave = () => (from && panelState.from === from ? backToDetails() : closePanel());
  let chosen = change.align.candidates.filter((c) => c.chosen).map((c) => c.key);
  const add = button("Add to preview", () => {
    const body = { ...previewBody, params: { ...previewBody.params, chosen } };
    leave();
    return addToTray(body, { note });
  }, "btn primary");
  add.disabled = !chosen.length;
  const onChoose = (keys) => {
    chosen = keys;
    add.disabled = true;
    if (keys.length) return chooseMissing({ ...previewBody, params: { ...previewBody.params, chosen: keys } }, note);
    return null;
  };
  showReview(change, previewBody, note, {
    current: { type: "align", change, previewBody, note },
    picked: state.project,
    buttons: [button("Cancel", leave, "btn"), add],
    onChoose,
  });
}

// The after line's client chips, and its notes, each once. An entry may have only a note (a
// tool rule when no client uses the Kitden gateway yet).
export function afterParts(entries, action) {
  const rule = action === "gateway.rule" || action === "gateway.rules";
  const chips = entries.filter((e) => e.client).map((entry) => {
    // A project rule leaves a client's own route alone. Keep "Follows atlas" as it is.
    if (!rule || !["On", "Off"].includes(entry.word)) return entry;
    return { ...entry, word: `${entry.word} through Kitden` };
  });
  return { chips, notes: [...new Set(entries.map((e) => e.note).filter(Boolean))] };
}

// "After: [CC] Claude Code ● Off · [CU] Cursor ● Loads once", in the Library's sockets.
// An entry with a note (a client that would load a skill twice) gets its one line below.
function afterLine(entries, action) {
  const { chips, notes } = afterParts(entries, action);
  const box = el("div", "after-box");
  if (chips.length) {
    const line = el("div", "after");
    line.append(el("span", "note", "After:"));
    for (const entry of chips) {
      const who = el("span", "who");
      who.append(mark(entry.client), el("span", null, clientName(entry.client)), socket({ state: entry.state, word: entry.word }));
      line.append(who);
    }
    box.append(line);
  }
  for (const note of notes) box.append(callout(note));
  return box;
}

// Only the lines that change show; the diff's own header lines say nothing a person needs.
// Each line is a block, so removed and added lines carry their own tint.
function diffLines(text) {
  const pre = el("pre", "diff");
  for (const line of String(text || "").split("\n")) {
    if (line === "--- before" || line === "+++ after" || /^@@ /.test(line)) continue;
    let look = "line";
    if (line.startsWith("+")) look = "line add";
    else if (line.startsWith("-")) look = "line del";
    pre.append(el("span", look, line || " "));
  }
  return pre;
}

// What a review shows under its title: the note, the result, Add missing's ticks (with
// `onChoose`), the file changes behind one summary and what follows.
function reviewBody(change, previewBody, note, onChoose) {
  const body = el("div", "body");
  // The After line may say the same as the note (Disconnect's own words): it is shown once.
  const afterNotes = afterParts(change.after || []).notes;
  if (note && !afterNotes.includes(note)) body.append(callout(note));
  if (change.after && change.after.length) body.append(afterLine(change.after, change.action));
  if (change.shared_file_warning) body.append(callout("This edits a project file that is usually shared through git."));
  if (change.align && onChoose) body.append(alignSection(change, onChoose));
  // The result comes first; the file change and the command wait behind one summary.
  const files = el("details", "file-change");
  const summary = el("summary", null, change.steps.length > 1 ? "Show file changes" : "Show file change");
  const counts = change.steps.map((s) => diffCounts(s.diff)).reduce((a, b) => ({ added: a.added + b.added, removed: a.removed + b.removed }), { added: 0, removed: 0 });
  if (counts.added || counts.removed) {
    const count = el("span", "diff-count");
    count.setAttribute("aria-label", `${plural(counts.added, "line", "lines")} added, ${counts.removed} removed`);
    if (counts.added) count.append(el("span", "plus", `+${counts.added}`));
    if (counts.removed) count.append(el("span", "minus", `−${counts.removed}`));
    summary.append(count);
  }
  files.append(summary);
  for (const step of change.steps) {
    const box = el("div", "step");
    const head = el("div", "step-head");
    const file = el("span", "file mono", shortPath(step.path));
    file.title = step.path || "";
    head.append(mark(step.client), el("strong", null, clientName(step.client)), file);
    box.append(head, diffLines(step.diff));
    files.append(box);
    if (step.command) files.append(el("p", "muted", `Runs ${clientName(step.client)}'s own command: ${step.command}`));
  }
  body.append(fold(files));
  const leftOut = leftOutText(change.left_out);
  if (leftOut) body.append(el("p", "muted", leftOut));
  const after = notesSection("After you apply", change.steps);
  if (after) body.append(after);
  return body;
}

// A change in Details as it was previewed, with no Apply of its own: the tray's bar writes every
// change at once. `current` is what the panel shows (panelState), `picked` the project it was
// asked in (for the lede), `buttons` the footer's, and `onChoose` takes Add missing's ticks.
function showReview(change, previewBody, note, { current, picked, buttons, onChoose = null }) {
  panelState.current = current;
  const footer = el("footer");
  footer.append(...buttons);
  const words = changeWords(change, previewBody);
  openPanel([header("Review change", words.title, reviewLede(change, picked), null), reviewBody(change, previewBody, note, onChoose), footer]);
}

// "Show changes" on a row of the tray: that row's review, as it was asked. Closing it asks the
// server nothing; "Take it out" leaves the tray, Close leaves everything as it is. An Add missing
// row shows its ticks: a changed one adds the row again with the new choice.
export function showRowReview(row, back = null) {
  showReview(row.part, row.body, row.note, {
    current: { type: "row-review", row, ...(back ? { back } : {}) },
    picked: row.picked,
    buttons: [takeOutButton(row), back ? button("Back", () => back(), "btn") : button("Close", () => closePanel(), "btn")],
    onChoose: row.part.align ? (keys) => chooseAgain(row, keys) : null,
  });
  followRow(row, row.part, back);
}

// Whether the review of `row` is what Details shows now.
function reviewIsOpen(row) {
  const open = panelState.current;
  return Boolean(isPanelOpen() && open && open.type === "row-review" && open.row === row);
}

// While a row's review is open, a row added again under its key (a switch pressed again, a new
// choice in Add missing) is drawn in its place once it has words, quietly: focus stays where it is.
function followRow(row, part, back) {
  const stop = onTray((t) => {
    if (!reviewIsOpen(row)) {
      stop();
      return;
    }
    const now = t.rows.find((other) => other.key === row.key && other.part);
    if (!now || (now === row && now.part === part)) return;
    stop();
    drawQuietly(() => showRowReview(now, back)).catch(reportError);
  });
}

// "Take it out" of a row's review: the row leaves the tray, and the review closes with it (the dock
// hands focus on to the bar). While the tray is written it is off and does nothing, as the bar's ×:
// a change cannot stop halfway. It follows the tray while it is on the page.
function takeOutButton(row) {
  const node = button("Take it out", () => {
    if (writing()) return null;
    const taken = takeOut(row.key);
    closePanel();
    return taken;
  }, "btn");
  const follow = () => {
    if (writing()) node.setAttribute("aria-disabled", "true");
    else node.removeAttribute("aria-disabled");
  };
  follow();
  const stop = onTray(() => (node.isConnected && reviewIsOpen(row) ? follow() : stop()));
  return node;
}

// A changed tick in an Add missing row's review: the row is added again with the new choice (the
// same key, so it takes the old row's place), and the review follows the row the tray has now
// (followRow): the new one, or the old one when the server refused the choice (the bar says why).
// With nothing ticked there is nothing to add: the row stays as it is.
async function chooseAgain(row, keys) {
  if (!keys.length) return;
  await addToTray({ ...row.body, params: { ...row.body.params, chosen: keys } }, { note: row.note, goes: row.goes, icon: row.icon, picked: row.picked });
}

// The engine put back everything a change that did not check out wrote: its words then end "The
// original settings were restored.".
export function nothingChanged(after) {
  return after.state === "stale" || (after.state === "restored" && allPutBack(after.error));
}

// Everything the page shows, the Library's rows too, read again after a change.
export async function reloadAll() {
  await Promise.all([reload().catch(() => {}), loadLibrary()]);
}

// The page shows the effect where it happened: the Library morphs its cells, every other
// place cross-fades to its new state. Kits draws once a press under way is over: a skill may be
// picked while a change is written, and a cross-fade or a draw then would lose that press.
export function showEffect() {
  if (state.view === "library") morphOnNextRender();
  if (state.view === "kits") afterPress(render);
  else if (drawsInPlace()) render();
  else transition(render);
}

// The Library morphs its cells, the Gateway map lands its rows (gateway.js landRows), the
// Overview's card leaves or comes back, a Changes row draws its Undo (changes.js) and Context
// draws again in place: each is the one motion of the change, so none cross-fades the page too.
// Kits draws in its own time (showEffect). Other places cross-fade.
function drawsInPlace(view = state.view, mode = gatewayShows.mode) {
  return view === "library" || view === "overview" || view === "context" || view === "changes" || (view === "gateway" && mode === "map");
}

// After Apply all, an Undo or a rescan the page did by itself (app.js liveRefresh), the Details
// open now are drawn again from what the files say, by reading again. Focus in the dock or on the
// page stays there; focus in Details stays on its control, found again by its key (a control that
// is gone gives way, as backToDetails says). More and the folds open stay open, by their words,
// and the panel keeps its scroll place. Anything else in the panel (a row's review, Add missing's
// list) is left alone: a row's review closes with its row.
export async function detailsAgain() {
  // A review opened from a comparison returns to the updated pair after Apply.
  const current = panelState.current;
  if (current?.type === "row-review" && current.back && tray.phase === "applied") {
    return drawQuietly(current.back);
  }
  const from = panelState.from;
  if (!isPanelOpen() || !from || !from.shown()) return;
  const drawer = $("#drawer");
  const active = document.activeElement;
  const inside = drawer.contains(active);
  const held = inside && active.dataset ? active.dataset.focus || null : null;
  const more = Boolean($('.more[aria-expanded="true"]', drawer));
  const folds = $$("details[open] > summary", drawer).map((node) => node.textContent);
  const scrolled = drawer.scrollTop;
  const shows = JSON.stringify(panelState.current);
  await drawQuietly(async () => {
    if (held) from.focus = held;
    from.stale = true;
    await backToDetails({ refocus: inside });
  });
  // Closed (what they showed is gone), or other Details opened meanwhile: nothing to keep.
  if (!isPanelOpen() || JSON.stringify(panelState.current) !== shows) return;
  if (more) $('.more[aria-expanded="false"]', drawer)?.click();
  for (const node of $$("details > summary", drawer)) if (folds.includes(node.textContent)) node.parentElement.open = true;
  drawer.scrollTop = scrolled;
}

// Redo… (Changes, and the toast after an Undo): the change's request goes back into the tray as
// a fresh preview, one row per body, each in the project it was asked in. It writes nothing; the
// tray's Apply does.
export async function redoChange(entry) {
  for (const body of entry.redo || []) await addToTray(body, { picked: body.picked });
}

// Whether Redo… can still run: the change kept its request, and no later change that made the
// same request is applied (it is in place then, and a preview of it would be refused).
export function redoStands(entry, entries = data.changes || []) {
  if (!entry.redo) return false;
  const same = JSON.stringify(entry.redo);
  const later = entries.slice(0, Math.max(0, entries.findIndex((e) => e.id === entry.id)));
  return !later.some((e) => e.state === "verified" && JSON.stringify(e.redo) === same);
}

// The toast after a verified Undo names the change, as the Changes page has it after the reload,
// and offers Redo… while it can still run (redoStands). A change the page does not know yet gets the
// plain words.
function undidToast(id) {
  const entry = Array.isArray(data.changes) ? data.changes.find((e) => e.id === id) : null;
  if (!entry) {
    toast("Undone. The previous settings are back.", null, { ok: true });
    return;
  }
  const extra = redoStands(entry) ? { label: "Redo…", run: () => redoChange(entry) } : null;
  toast(`Undid “${changeTitle(entry.title_parts)}”. The previous settings are back.`, null, { ok: true, extra });
}

// Undo, from the toast or the Changes page. Whatever the answer, the page reloads first: the
// server may have put the files back even when its answer was lost. On the Gateway the map then
// plays the change's rows back (`undone`, tray.js). Details that cannot be read
// again never keep the toast from saying how it went. Then the tray asks whether its preview is
// stale: the Undo may have changed its files.
export async function undoChange(change) {
  if (busy.change) return;
  hideToast();
  setBusy(true);
  try {
    const { after, failure } = await changeOutcome(change.id, "undo");
    await reloadAll();
    // The Gateway map plays the change's rows back, the last one first.
    if (after && after.state === "undone" && state.view === "gateway") undone.id = change.id;
    showEffect();
    // Details open now show the files as they are after the Undo too.
    try {
      await detailsAgain();
    } catch (error) {
      reportError(error);
    }
    if (after && after.state === "undone") undidToast(change.id);
    else if (after && after.state === "undo_blocked") toast("Undo stopped: " + (after.error ? shortPaths(after.error) : "the file changed after the change was applied."));
    else toast(failure);
  } finally {
    setBusy(false);
  }
  await checkTrayStale();
}
