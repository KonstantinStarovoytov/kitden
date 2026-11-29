// Agents: add the Kitden "show my setup" MCP server to a client, or update an old entry.
import { button, el } from "./dom.js";
import { entrance } from "./motion.js";
import { review } from "./panel.js";
import { banner, CLIENT_NAMES, mark, skeleton, socket } from "./parts.js";
import { data, retry } from "./store.js";

// The old entry was made by the working version, called agentsetup (feature 002).
function update(item) {
  return review({ action: "setup_server.update", targets: [{ item }], params: {} });
}

// Add and Remove of the client's kitden entry. The entry is the gateway's too, so the change keeps
// the one name the tray, the review, the toast and Changes give it ("Connect Cursor to the
// gateway"); its row says what comes or goes with it (dock.js rowWords).
export function readAction(entry) {
  const targets = [{ client: entry.client }];
  if (entry.state === "added") return { label: "Remove…", body: { action: "client.disconnect", targets, params: {} } };
  return { label: "Add…", body: { action: "setup_server.register", targets, params: {} } };
}

function cell(entry) {
  const box = el("div", "cell");
  const top = el("div", "who");
  top.append(mark(entry.client), el("strong", null, CLIENT_NAMES[entry.client]));
  box.append(top);
  if (entry.state === "not_installed") {
    box.append(socket({ state: "missing" }));
  } else if (entry.state === "added") {
    box.append(entry.enabled === false ? socket({ state: "off", word: "Added, off" }) : socket({ state: "on", word: "Added" }));
    if (entry.item) box.append(el("span", "muted", "An old entry is still there."), button("Remove old entry…", () => update(entry.item)));
    else {
      const remove = readAction(entry);
      box.append(button(remove.label, () => review(remove.body)));
    }
  } else if (entry.state === "old") {
    box.append(socket({ state: "unk", word: "Old entry" }));
    const note = entry.moved
      ? "Its program is gone: Kitden was moved or removed."
      : entry.command_exists ? "Made by the working version, agentsetup." : "Made by the working version; its command is missing.";
    box.append(el("span", "muted", note), button("Update to Kitden…", () => update(entry.item)));
  } else {
    const add = readAction(entry);
    box.append(el("span", "muted", "Not added"), button(add.label, () => review(add.body)));
  }
  return box;
}

export function renderAgents(main) {
  main.append(el("h1", null, "Let agents read this setup"));
  main.append(el("p", "lede", "Adds the Kitden MCP server to a client. An agent can then answer “what do you load here?”. Its own tools only read. Servers moved into the gateway add their tools, which do what those servers do."));
  if (!data.setupServer) {
    if (data.errors.setupServer) main.append(banner("the clients", retry));
    else main.append(skeleton("card", 1));
    return;
  }
  const grid = el("div", "conn");
  for (const entry of data.setupServer) grid.append(cell(entry));
  main.append(grid);
  main.append(el("p", "muted", "Then ask the agent: “show my setup”."));
  entrance("agents", [grid]);
}
