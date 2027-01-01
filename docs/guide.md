# Kitden guide

What Kitden does, step by step, and where its limits are. The [README](../README.md) shows
the short version.

Kitden can change your client settings. Only add plugins and MCP servers you trust:
they can run code with your permissions. Undo does not reverse actions a tool already ran.

## Start on the Overview

The page opens on **Overview**. Its first line says how many cards need your attention, and in
which clients. Under it stand cards in two groups:

- **Needs attention:** something that costs you now. The most costly comes first: a skill list
  that did not fit in the last chat, then a change that came undone, then other problems such as
  a file or a skills folder Kitden could not read (its **Copy path** gives the path), and last
  a plugin or skill a client loads more than once, when Kitden can keep one copy for you.
- **Can improve:** something you may want. A plugin or skill that loads more than once and has no
  **Keep one…** stands here, with no button. One card says how many servers can move into the
  gateway, as many as the **Move in…** buttons on the Gateway's List, and its **Open in Gateway**
  opens that List; a server outside the gateway is
  a normal setup, not a fault. A client the gateway does not reach yet has a card with
  **Connect**, which adds that change to the preview.

Each card has at most one button. Most add a change to the preview, which you review and
**Apply**; some open the page where you fix it. The skill list card says how many skills the last
chat cut, and its **See 4 skills** opens Context on them: their groups open and the first gets
focus. It changes nothing; the suggested limit and its cost are on Context. When Codex removed
every description, the card says the skills appeared by name only and opens Context.
**Keep one…** on a copies card opens the item in the
Library with its **Details**, which list each copy with its folder; **Keep this one…** beside a
copy removes the others. It shows only in the plain case: every copy is a skill in your own
folders that the client reads, not a plugin's or a project's copy, it is on and no settings file
sets it for any client (not Off, not Name only, no project's or local file, no Codex
`[[skills.config]]` entry in any `config.toml`), no folder it removes
holds another skill, and every client still has the skill afterwards in every project. Keeping
Cursor's own copy would delete Claude Code's folder, so only Claude Code's copy has the button.
Anywhere else the Details list the copies and where each comes from, with no button, and the card
has none either; it says "keep one" only when each client it names has a copy to keep. Where
turning a Cursor setting off would leave Cursor exactly one copy, the card says so: Cursor also
reads Claude Code's and Codex's skill folders; turn off **Include Third-Party Plugins, Skills, and
Other Configs** in Cursor Settings → Agents → Third-Party Imports. With a project picked, a
project's own copy is named as that project's, and where the Details have no button, one line says
to pick **All projects** to remove the copy all projects load. A card leaves once its change is applied, and comes back if you undo it.
The skill list card moves to **Can improve** instead: it says the limit is set and that a new chat
shows the new list. With no limit to suggest, its line gives the reason Context gives.
Four or more cards of one kind in one group fold into one row ("35 skills load more than once");
**Show** opens them. Copies with **Keep one…** fold under **Needs attention**; copies with no button fold
on their own under **Can improve**.

**Show 5 notes (nothing to fix)** under the cards opens the notes: facts worth knowing that need
no change. **Your setup**, beside the cards, is a small map of your clients and the Kitden
gateway; point at a card to see on it what the card is about.

**In a narrow window** no words are cut. A card's client tiles and its button stand under its
words. A row on **Changes** puts its time, its state and **Undo** under its title. A map wider
than the window scrolls sideways and fades at the edge where it goes on. The line of tips at the
foot of a map is for a mouse, so a narrow window or a touch screen does not show it. In a window
under 560 px wide the search is a loupe at the right of the project: press it, or **/**, and it
opens in the same row. In a window
under 1400 px wide **Details** are a little narrower, so the Library's map shows whole beside
them.

## See what each agent loads

The Project menu lists each project once: a git worktree is part of its main checkout, and a
folder that is gone leaves the list. Projects with servers, skills, plugins, hooks or gateway
rules come first and the rest are under **Other folders**; two folders with one name show their
parent folder. A worktree or a gone folder with a setting of its own stays on the list.
`kitden show projects`, `kitden scan` and `list_projects` give the same list.

Open **Library** and choose **All projects** or one project. The map joins each client to the
plugins, skills and hooks it loads. Click an item for its **Details**.
The search box at the top, "Search skills, plugins, servers and tools…", searches your whole
setup from any tab: a server or a tool opens the Gateway with the matches, anything else the
Library.

**Filter skills by kind of work.** On the Library map, the funnel at the end of the search box lists
the kinds your skills have, such as **UI & design** or **Testing**, with how many skills each, and
**Other** for skills with none. Choose one kind at a time; its name shows in the search box, and its
**×** clears the filter. With two clients selected, the map shows just their differences of that kind.

Kitden guesses the kinds from each skill's name and description. Open the skill's **Details →
Tasks** to correct a guess or press **Use automatic** to restore it. Your correction stays in this
browser and changes no file.

On the map, a group of two or more starts folded as a stack of cards. Press a stack to open it;
a big group shows five at a time, with the rest in the stack below. **Collapse** folds it again.
When you select a client, a stack that holds some of its items shows those in front and says how
many are that client's ("3 of 55"). The Gateway's groups work the same way.
Press one client and then another to keep only what those two do not have the same; a line shows
which of them has each item. Press one of the two again, or press Escape, to go back.

An amber dot on a card means that a client loads that item more than once, or that it needs a
review: a client has another skill with the same name. On a client, it means that Kitden could
not read a file or a skills folder, and the card names it. **Details** say more. A card with an
amber dot comes to the front of its stack. A skill that two plugins hold has no mark on the map;
the **Overview** says it. In a window under 1024 px a press on one client opens no
**Details**, but its card still says what could not be read; two clients do, over the map, and
**Close** there ends the comparison.

A search on the Library map counts every match, and a stack of plugins or skills says how many it
holds ("115 matches"). The stacks inside an open plugin do not.

The page's address keeps the item you opened, so a reload, Back or a copied link opens it again.
While you compare two clients or use the filter, it keeps those instead.

**Add missing plugins and skills to a pair.** Clear the kind filter and compare two clients.
**Details** shows **Comparing plugins and skills…** while it checks the pair. Press **+** in the
empty cell to choose a copy for that client. The copy has an orange border and the arrow turns into
a check. Press the copy to clear it, or use **Select all** to choose every available copy. An item
marked **Off** stays off. If a skill has the same name as a built-in skill, only your copy can show
**+**. With a project picked, the copies go into that project. An item it cannot take has no **+**,
and **Details** say why.

**Preview** adds your choices to the tray. Check where each copy goes and which clients will see
it. You can change the checks in the review. **Back** keeps the preview. **Apply** saves a backup,
makes the changes and checks them. **Undo** restores the previous settings.

| What | How to manage it |
| --- | --- |
| **Plugins and skills** | Use **+ Add**, or drag an item onto another client. It goes into the project picked at the top, or to all projects with **All projects**. Turn it on or off, choose its scope, or remove a copy in **Details**, where the client supports it. A Claude Code skill can also be off in one project only. A plugin that a project turns on, but that is not installed on this computer, shows as unknown. Compare two clients to fill the gaps between them. |
| **Marketplaces** | Browse their plugins and skills. **+ Add → On this computer → Add a marketplace…** adds one from a GitHub repository or a folder. **Details → More → Commands…** has update and remove commands to copy. |
| **Hooks** | See which client loads them and where they come from, in the Library. Kitden only reads hooks; edit them in your editor. Instruction files (CLAUDE.md, AGENTS.md, rules) are not on the page: `kitden scan` counts them, and your agent can ask Kitden about one through `kitden mcp`. An AGENTS.md counts for Claude Code only when Claude Code reads it. |

**Add into one project.** Pick the project at the top first. A Codex plugin is for all projects
only, and Codex takes a skill into a project only when it trusts that project. To give
Codex one skill of such a plugin, open the plugin on the map, press the skill and use **Add to
Codex…**, if it has that button. A plugin added to Claude Code for one project reaches Cursor in
that project. A client that can never install a plugin can still get the plugin's skills that work
alone: **Add skills to …** in the plugin's **Details**. With Claude Code 2.1.349 or
later, a skill added to Claude Code in a project at a git repository's root also reaches the
project's worktrees: Kitden keeps a link to it in `.claude/kitden-shared` and names that folder in
`.claude/settings.local.json`. Sessions of the project may read that folder without asking. For a
skill that was in the project before, **Add to worktrees…** is in its **Details** when a worktree
lacks the skill. When every worktree has the skill from git as well, **Remove duplicate…** takes the
link away; the skill stays.

Kitden refuses an add that would not be for that project alone:

- the project is your home folder;
- the skills folder or settings file it goes to is a link to outside the project;
- a client also reads that place for all projects.

Only that add is refused: pick **All projects** instead, or copy the skill by hand. For example,
when the skills folder is such a link, a plugin can still go into the project.

A thing has the same switch wherever it shows, with a line that says where it holds ("Claude
Code · all projects"). A skill has **On**, **Name only** (Claude Code) and **Off**. A plugin has
**Turn off for all projects…** or **Turn on for all projects…**, and with a project picked **Turn
off in this project…** or **Follow all projects…**. Where a client has no switch, the place where
it would be says why: Codex has no **Name only**, Cursor has no switch for one skill (add
`disable-model-invocation: true` to its `SKILL.md` to keep its description out), and hooks are
only shown. **Details** say why a plugin or a skill is **Unknown** or **Off**, when Kitden knows. A
Codex plugin shows its own name; its id is in **Details**.
A skill set to **Name only** says **Name only** in its **Details**, not **On**.
With **All projects** picked, a state that a project's own settings change names that project:
**On · Off in atlas**, and "Claude Code loads this skill in every project except atlas". A Codex
skill that only one project has has one control, for that copy: **Turn off this copy in Codex…**
in the Library, and "Codex · this copy in atlas" on Context. Codex's own skills, from
`~/.codex/skills/.system`, show as **Built into Codex** with only **On** and **Off** (none when
`[skills.bundled]` turns them off), since Codex writes that folder again.

On the Library map, point at a link: its **×** removes a plugin from that client, or turns a skill
off there, and its hover says which.

When a client loads one plugin or skill more than once, its **Details** count the copies ("Cursor
loads it 3 times"), the same number as the Overview's card. Removing one copy says how many stay
("Cursor: Loads twice"), and adding one says how many there will be ("Cursor: Loads 3 times").

**From your Claude account** holds the plugins you or your organization turned on for your Claude
account, which the Claude app gives to Claude Code. **Turn off** changes Claude Code's own
setting, so the plugin stays in your account; to remove it from your account, use the Claude app
or claude.ai. A plugin your organization requires is on and has no switch. Plugins the terminal
gets from your account show **Off** when `syncClaudeAiPlugins` is `false`. On the map, Claude
Code's **Details** list the account's plugins that have no card. In a narrow window, open a note
about one on the **Overview**, or reload the page with Claude Code selected.

Your organization can set Claude Code for you, in files on this computer. What it turns off shows
**Off** with the reason "Off: your organization's settings." and has no switch. A plugin it turns
on has no switch either. Its MCP servers and skills are listed too.

Claude Code skips some items of its own: a `CLAUDE.md` over 4 MiB, a skill or command named
`anthropic-skills`, a project's skill, command or agent or a plugin's skill whose frontmatter is
over 64 KB, and a server with a `url` but no `type`. Kitden shows them **Off** with the reason. A
project's hooks show as unknown until you trust its folder in Claude Code.

A Codex server with `enabled = false` shows on the **Gateway** as **Off in Codex**, with **Turn on
in Codex for all projects…** in its **Details**.

The preview names the clients and projects affected. While a change waits in the preview, the map
shows it: an add or a move into the gateway says **Preview** with a dashed line, a switch says **in
preview**, and the line a removal takes out is dashed (Cursor's too, when it gets a plugin through
Claude Code). On the map and in **+ Add**, an add shows this only in the project it is for, or with
**All projects** when it is for all of them. If one item waits for a project and for
**All projects**, Apply adds both copies. On **Context**, what the preview adds to a client waits
under **Added · in preview**.
Start a new client session to load a change.

## Choose your clients

If you use only some of Claude Code, Codex and Cursor, press **Clients** at the bottom of the left
bar (while a client is not installed, **Choose clients…** also stands at the top right of each page). A client that is not on this
computer says **Not installed**. Turn a client off and Kitden stops reading it: it runs none of
the client's commands, and the client leaves the Overview, the Library, Kits, the Gateway, **Let
agents read this setup** and `kitden scan`. Turn it on and it comes back. Kitden keeps at least one client on.

Nothing in a client's own settings changes. A change you made to a client that is now off stays
in **Changes**, but its Undo waits until you turn the client on again. Kitden keeps your choice in
`clients.json` in its data folder.

## Check that your skills fit

Every chat starts with the list of your skills, and that list has a small limit: 1% of the
context window in Claude Code (or the share your settings set), 2% in Codex. Past it, Claude Code
sends some skills by name only, and Codex shortens descriptions and then leaves skills out. The
agent may never reach for those skills.

Open **Context**. For Claude Code and Codex it reads the log of a chat and says how many skills
went in whole: your last chat in the picked project, else the latest chat there that an agent, a
scheduled task or a script started (the window card says so: "Last chat · Nov 29 · in atlas ·
started by an agent"), then the same two in any folder. With **All projects**, the window card
names the folder of that chat. With a
project picked that has no chat of its own, Context shows your last chat in any folder, the
window card names its folder ("Last chat · Nov 6 · in atlas"), and a line above the verdict says
"No chat in this project yet. This chat was in atlas."; each skill's state is the picked
project's, as in the Library. The list is still that chat's: a skill only the picked project has
is not on it, so the estimate can be a little short until you start a chat there. Kitden keeps
none of the log and sends nothing. Cursor gets no verdict, because Kitden cannot see what Cursor
sends.

When a Codex skill's file is gone or changed since the chat, Kitden reads the skill of that name
Codex loads now, or works out from Codex's own rule that the skill went whole: one sent clearly
shorter than the longest, or in a list under its limit, was not cut. For the rest, the verdict
counts them ("Kitden cannot tell for the other 2"), and the count opens them. When Codex left
skills out, it also removed every other description: those words open the skills it cut to
nothing, so the page names the same skills as the Overview's card.

**To look at another chat,** press the window card's label ("Last chat · Nov 29 · in kitden"). It
opens a list of your recent chats for that client: the chat you wrote in last first, then up to ten
others, newest first, each with its date and time, model and folder ("Oct 1, 14:00 · Sonnet 4.6 ·
atlas"), and who started it when it was not you.
A chat in a git worktree of a project is that project's chat, named by it with All projects.
Pick one to see it on Context: the label then starts "Chat", and a line under the cards says it is
another chat, with a button back to your last chat. The pick stays in the page's address, so Back
and a reload keep it; another client or project goes back to its own last chat. The Overview,
`kitden scan`, `kitden show` and the MCP answers still read your last chat.

**Compare two chats.** **Compare with…** under the chat menu lists the other chats of that client
in the project the shown chat belongs to, also with All projects. Pick one to see, skill by skill, how each chat's list
showed it: Full description, Name only, Shortened, Not listed or Unknown. The earlier chat is on the
left ("Earlier"); when Kitden cannot tell which came first, both are named by their dates. At first
only the skills that changed show; **Show all** adds the rest. **Unknown** means Kitden cannot prove
what that chat showed, for example the skill's file changed since or Codex's list may be
incomplete; those rows are counted apart, never as a change. A chat is compared only when Kitden read every skill list of it cleanly, in one folder; otherwise the page gives a short reason, such as "Chat not found in this project". The comparison reads only the two chat
logs on this computer, when you pick, and changes nothing. With one chat in the project the menu
says so; the comparison needs two.

**The verdict is always the chat's own result.** An estimate never takes its place: picking
another window's card, or a change waiting in the preview ("After Apply, estimate: …"), adds a
line under it, and the card, the line and the bar's name ("Skill list, estimate") say
**Estimate**. In a narrow window the chat's card, its verdict and the fix come first, then the
other window's card.

**The fix is under the verdict:** the suggested limit, what it costs in every chat, that it is
for all projects, and its **Set to …** button. When no share up to 4% of the window fits every
description, Kitden suggests 4% and says how many skills would still show only a name ("about"
how many, when your last chat does not match Kitden's copy of Claude Code's rule and Kitden only
counts); when Claude Code's built-in skills take most of the list, the line under it says how
much. When Kitden offers no new limit (4% gives no more skills a description than your limit
now, or 4% is set already), the same place says why: then set some
skills to **Name only** or **Off**. Where even at 4% the names alone fill the list, it says so:
then turn some skills off. Codex gets the same help: when no limit up to 10,000 tokens, the most
Codex allows, fits every description but 10,000 leaves fewer skills out, Kitden suggests it and
says how many it still leaves out and cuts short. A skill's
**Details** name the same fix, and so does `kitden scan`.
The strip at the top is the whole context window. Kitden measures the skill list in it, not
the system prompt, instruction files, hooks or the chat.

**MCP tools in your last chat.** For Claude Code, a second grey piece on the strip is the MCP
tools the chat sent, and the line beside **Context window** sums them up ("MCP tools: 369 names ·
33 in full · 63,700 characters"). **Names** are tools sent by name only, for the agent to look up
when it needs one; **in full** are tools sent with their description and input schema, which take
most of the room. Press the line to see each server's share. Servers under **Not in your
settings** are ones Kitden finds in none of your Claude Code settings or plugins: they come from
the Claude app, a claude.ai connector, or a plugin Kitden cannot see. A server that did not
connect shows why, such as **Needs sign-in**, and the Overview has a card for it. The piece stays
when your skills changed after the chat. When the chat sent no MCP tools, the strip has no such
piece. Codex and Cursor are not measured.

When the piece and the line turn amber and the line ends in **tool search off**, Claude Code had
tool search off in that chat: it sent every MCP tool in full at the start, and the Overview has a
card for that too. Tool search is on by default, so tools go by name and load when a task needs
them. It is off when the `ENABLE_TOOL_SEARCH` environment variable is `false` (it can be set
under `env` in a Claude Code settings file); when it is `auto` and your tools are small (under
10% of the context window by default); when the `ToolSearch` tool is denied in your permissions;
and on some older models and hosts. Kitden says that it was off, not why, and does not change it.
To turn it back on, remove `ENABLE_TOOL_SEARCH=false` or stop denying `ToolSearch`
([Claude Code: tool search](https://code.claude.com/docs/en/mcp)).

**The groups** sort the skills by where they come from, with the Library's names: each plugin,
**Your skills**, a project's skills, the plugins from your Claude account, and **Built into Claude
Code** or **Built into Codex**. A skill removed since the last chat is not on the page and no longer
counts. Each header says how many skills the group has, how much of the list they take, and how
many showed only a name; press the count in the verdict to open the groups of the skills it counts.
The largest groups come first, then the built-in skills, then the groups that are off. A
plugin's header has its **Turn off** switch; the bar and the estimate count it at once, before
you apply it. Your skills,
a project's and the built-in ones have no switch for the whole group. Each of your skills has its
own, in its Details, and so do most built-in ones. Where something else decides, such as a
project's own settings, the open group says so.

**To turn several skills off at once,** Cmd- or Ctrl-click them, Shift-click a run, drag across
them, or press Shift+Space on one. A picked skill has a check
mark, and a bar takes the place of the line above the groups, with how many are picked, **Turn
off**, **Turn on** and **Clear**: each skill gets its own row in the preview, and one **Apply all**
applies them with one backup and one Undo. A plugin's skill, or one Kitden has no switch for, cannot
be picked; Escape lets the pick go.

**A skill's Details** are the Library's own, with the same actions in the same order, and Context
adds its facts: the size, the description, with the part the agent did not get in grey, and for
Claude Code how often you used the skill and when you last did. A Claude Code skill it has no
record of using says **not used** on its pill (not a built-in skill, as Kitden does not know
whether Claude Code records their use, and not one your last chat did not list), so you can pick the ones you do not use and turn
them off in one pass. The switch there is the Library's: **On**, **Name only** (Claude Code) or
**Off**. A skill of a plugin follows its plugin. A skill you turned off stays in its group, struck
through, so you can turn it on again, in Claude Code and in Codex. With **All projects** picked and
the last chat in atlas, a skill that atlas's own settings turned off says where: **Off in atlas**.
Off for all projects, or in the project picked, is plain **Off**.

**The limit line** marks the limit of your last chat and its share of the window ("Limit: 8,000
characters · 1%"); a limit your settings set in characters or tokens has no share. The line says
it, so the top paragraph does not, except where there is no line: no chat, or Cursor. When skills
showed only a name, the line on the bar has a handle. Drag it to
the right, from 1% up to 4% of the window; a note says what each step gives ("1.1% · all 20 fit ·
about 650 more characters per chat"), and it snaps to the step where every description fits.
Claude Code's rule can leave more skills with only a name at a larger share (long descriptions in,
short ones out); the line skips such a step. Let
go to add the change to the preview, or press Esc. With the keyboard: Tab to the handle, then the
arrow keys, Home or End, and Enter. Click the line's label for the details: where the limit now
comes from (the default, or your settings), and **Set to …**;
**Back to 1%** takes a higher share out again. For Codex the line moves in steps of 500 tokens, up
to 10,000, and **Back to the default** takes it out.

Kitden writes `skillListingBudgetFraction` in your Claude Code user settings
(`~/.claude/settings.json`, or the folder `CLAUDE_CONFIG_DIR` names), or `[skills]
max_context_tokens` in Codex's `config.toml`, for all projects, with a backup and Undo. Restart
Codex after it. Kitden has not yet checked on a real chat that Claude Code and Codex follow the
value it writes: your next chat's list on Context shows whether they did. Kitden does not offer a
limit when `SLASH_COMMAND_TOOL_CHAR_BUDGET` is set, when a project's own settings set the share,
or when the last chat's limit is not known; the page says which.

**When your setup changed after the last chat,** the last chat stays as it was, and two lines
under it say what Kitden expects now:

> Your skills changed after this list was sent. Start a new chat to see the new list.
>
> **Estimate:** On a 1M window, 23 of 96 skills would show only a name. The agent may not use them.

The bar, then named **Skill list now, estimate**, shows that estimate. When Kitden can only count
the descriptions, not rebuild the list, it says "about 3 of 92" and cannot name them; when your
settings changed after that chat, for example after **Set to 4%**, the first line says so ("The
limit was changed after this chat: it is 4% now.") and the count is at the new limit. When it
cannot estimate at all, it says why. On Codex there is then no card for another model's window,
and none once `config.toml` sets a limit: one estimate, on the last chat's window. **How this is
counted** has the details.

`kitden show context`, which the plugin's `context` skill runs, prints the same verdict and each
skill's description, so your agent sees it too. Add `--client codex` to print one client's card.

## Add from the catalogs

**+ Add** (the plus icon in the Library's head) and **+ Add servers** in Gateway open one
catalog: **skills.sh**, the **official MCP Registry**, the Claude plugins marketplace, any public
GitHub repository you add, and what is already **On this computer**. Click a result to preview it,
or drag it onto a client or the gateway. Skills come from a pinned GitHub commit, plugins use the
client's own installer, and MCP servers go to the Kitden gateway, so every connected client gets
them. Words typed apart find a name written with hyphens: `design review` finds
`design-review`. In a GitHub source, a name with a small typing mistake is found too, after the
exact results. The Claude app's Code tab loads what Claude Code loads, so it is not in the **Add to**
list: add to Claude Code. See [online sources](discovery.md) for formats and limits.

- **Tokens:** a server asks for exactly the value it needs. Kitden checks it against the server
  before Apply and keeps it in the **macOS Keychain** or the **Linux keyring**. A secret
  longer than about 1,970 bytes does not fit the macOS Keychain: Kitden says so and changes
  nothing.
- **Browser sign-in:** **Sign in** opens the server's page; Kitden catches the answer itself
  and refreshes it later.
- **Your own app:** some servers, such as Slack's, sign in only with an app registered with
  them. Make one there, then give its Client ID and, if it has one, its secret under **Sign in
  with your app** or in **Add access…**. In the app, register the **Redirect URL** Kitden shows
  and allow the scopes the server asks for. The URL holds while the page runs on port 47800, its
  usual one. Or give an API key, where the server takes one.
- **Not ready yet:** it waits in the preview; Apply writes the rest. **Details** show each secret
  by name, only its first and last characters, with **Replace** and **Remove**.
- **A key added later:** when a catalog says a server in the gateway now needs a key it does not
  have, the map shows **Needs key** and **Add access…** comes with the key's name filled in.

## Share a Kit

A Kit is a small JSON file that names public skills, plugins and MCP servers, so a teammate can
see what they already have. It can also carry your own skills as text files. The **Kits** page
makes one from the skills and plugins of one project and one client; servers cannot be shared
from the page yet. Open **Kits**, then choose a project and a client.

- **Start a Kit** has a card for each kind of work. Its number is the skills eligible for
  group selection. A card starts a Kit with those skills in it. **New Kit** starts an empty one,
  and so does a card with more than 50 skills, the most items a Kit holds.
- On the left are the client's plugins and skills, on the right the Kit. A row's plus puts the
  item in; a second press takes it out. The button beside a group's name does the same for the
  group, and **Select all** for every group; both pass by your copy of a skill whose shared copy is
  in. A row that cannot go in says why.
- Choosing an item does not yet put it in the file. After each change the picked rows say what the
  file holds: **Public source**, **Files included**, or **Left out** with the reason and an amber
  mark between the cells. The line at the bottom counts it: "5 of 6 included · 2 as files". Press
  a row's words for the item's **Details**. For an item in the file, **Technical details** there show
  the file's name, and for a public skill its repository, commit and folder; for a plugin, its
  repository. A skill in a hidden folder such as `.claude/skills` can be shared; a path through
  `.git` cannot.
- **Source unknown** means that Kitden hasn't matched the item to a public source. It says nothing
  about whether the item is public, and a name alone proves no source.
- **Choose a public copy…**, on such a row and in its Details, puts the item's name in a catalog
  search; nothing is sent until you press **Search**. Pick the public item that yours is a copy of,
  and Kitden checks that the files match. When that public copy is not on this computer yet,
  **Download from GitHub** gets it; nothing is downloaded before that press. Some other left-out
  items have **Choose a public copy…** in their Details only.
- The title is the Kit's name. It starts as the kind of work, or empty. It names the file, for
  example `kitden-kit-code-review.json`. A Kit with files also holds it.
- **Include files** (off at first) puts your own skills in the file as text: ones you wrote or
  changed, from this client's own skills folder. They say **Files included**, and their Details
  show each file's name, size and exact text. Read what you send. A skill is left out whole, with
  the reason, when a file cannot travel (a script, a link, another type), when it may hold a
  secret, or when the Kit would be too large. The secret check is a guess. If you pick two copies
  of the same skill, the first one that can go is in the Kit.
- **Download** saves the file in your browser and sends it nowhere. It, **Share link** and
  **Update** wait while Kitden scans your setup. When a scan fails, each open page of Kitden says so
  and shows the setup from before; they then stay off until a scan works. When the file changes
  while you hold the mouse button down on one of them, nothing is saved or sent: press again.
- **Kits** holds one Kit at a time. It stays when you go to another page of Kitden. Another
  project, client or card asks before it clears changes you have not shared; a shared Kit with none
  goes with no question. A shared Kit you leave (for a new Kit, another card, client or project, by
  **Clear**, or by a reload) stays on GitHub.
- **Your Kits** has the Kits you shared. **Show** reads them from GitHub with your `gh`. A card opens
  one to update or delete it, on any computer where `gh` is signed in to the same account.
  **On GitHub** marks a gist that Kitden may not change; its card opens it there. Not in the demo.
- **Share link** puts the file in a secret gist in your own GitHub account, with your GitHub CLI
  (`gh`), and copies its address. The Kit's name goes too, as the gist's description. Anyone with
  the link can read both. Kitden checks them for secrets again first; that check is a guess. Not
  in the demo.
- **Update** puts the Kit as it is now in the same gist, so the link stays the same; **Copy link**
  copies it again. The link may show the earlier version for a while. Items left out are not sent.
  GitHub keeps the earlier versions.
- **Delete…**, in the **…** menu by **Copy link**, removes the gist from GitHub and the Kit from the
  page, after a question. It cannot be undone, and GitHub may still show the text for a while.
- **Changed on GitHub. Not updated.** means that the gist is not as you left it. **Load
  from GitHub** puts that Kit in place of yours. **Share as new** makes a new gist of yours and
  leaves the old one.
- **Shared copy** holds the items that go in the file as they were shared, not as they are on this
  computer. When yours differs and is the only copy of the skill here, **Use local** takes yours,
  with its files; **Update** sends it. Before **Update**, the plus on the shared item brings it back.
- When `gh` is not signed in or cannot make gists, **Show** and **Share link** say so, and **Copy
  sign-in command** copies the command to run in your terminal. It gives the GitHub CLI wider
  access to your account than gists, and the CLI stores that sign-in. Without `gh` the page links
  to its site.

[docs/kitden-kit.json](kitden-kit.json) is a sample Kit with one skill, one plugin and one
server.

To try both halves with no network, make a Kit from your own setup without **Download from
GitHub**, then run `kitden demo` and open the file there: on **Kits**, choose a project, press
**Open a Kit…** and pick the file. Your setup and the demo stay as they were. The demo has
one public skill of its own, `code-review`, so a Kit made in the demo names it; the rest are left
out, each with the reason.

## Compare a Kit

Someone sent you a Kit file: a list of public skills, plugins and MCP servers, and maybe skills
as files. On **Kits**, choose a project, press **Open a Kit…** and pick the file. The Kit is on
the left, your client on the right, in the file's order. The title is the Kit's name, if it has
one. Another client or project compares again; a Kit you are building keeps its picks.

- **Equal sign:** you have it, or a skill with the same files.
- **Not-equal sign:** a skill with that name is here, but not the same one: **Different source**,
  **Local edits**, or **Yours differs** when the Kit carries the skill as files. Yours is never
  replaced.
- **Warning mark:** **Multiple copies**, **Off** or **Cannot verify**, with the reason.
- **Plus:** the skill is missing and can be added (below).
- **Words only:** plugins say **Review separately** and servers **Check access**: Kitden does not
  check them.

When the project or client cannot be compared at all, the page says why instead of rows.

Comparing only reads this computer. Kitden compares again by itself after each read of your setup,
such as a rescan or a change you apply; **Compare again** does it at once. After a failed scan the
rows stay, faded: press **Rescan** in the top bar. **Replace file…** opens another file. Nothing
about the Kit is kept: go back to the cards or to another page and it is gone.

**Open a Kit link.** For a link that **Share link** made, press **Open a Kit link…** on **Kits**,
paste it and press **Open**. Kitden reads the gist's one file, `kitden-kit.json`, from GitHub with
no sign-in, and compares it as a file. A link with a revision always reads that revision; one
without reads the newest, and may show an older version for a while after an edit.
`kitden open <link>` opens the page with the link in the field; nothing is read until **Open**.
The command stays in your shell history; pasting the link on the page does not. Not in the demo.

## Add a Kit's missing skills

In an opened Kit, press the plus of each skill you want, or **Select all**, then **Check selected
sources**. Kitden says how many sources it will check and that it will contact GitHub;
**Technical details** list each repository, commit and folder. Nothing goes online before you
press **Check**; **Cancel** sends nothing. The demo has no plus.

- Each checked skill says **Checked**, or why not. Its **Details** show where it would be added,
  which clients read that folder, the source and commit (**Open on GitHub** opens it), the files
  and its `SKILL.md`. A check shows which files would be added, not whether they are safe: read
  them first.
- A skill the file carries needs no GitHub check: **Check selected sources** checks it offline. When
  a public skill is picked too, both are checked after **Check**. The file skill's **Details** say
  "Kit file" and show each file's text. When the skill can make Claude Code run commands by itself,
  they say so.
- If a skill failed, take it out and check again, or check them all again.
- When every picked skill passed, **Preview (2)**, with their number, puts them in the preview
  tray, for the chosen project only. Apply, Undo and Changes work as for any other change.
- If the tray already holds other changes, apply or cancel them first: the Kit's skills are not
  mixed in.
- Another pick, project or client, **Compare again**, or a read of your setup drops the check:
  check again. Picks that are still missing stay. Another file drops the picks too.

## Share a server between your agents

Open **Gateway** to share MCP servers and turn individual tools on or off for each project.
Rules apply only to calls through Kitden. In the preview, **Off through Kitden** leaves
direct connections alone. A call through the gateway to a tool that is off gets
"<name> is turned off in Kitden."

Lines to **Outside the gateway** go around the house. Open the group and select a line
to see the direct entry. **Off** means the entry is disabled in that client. **Not known**
means Kitden could not tell if it is on. The entry alone cannot tell you which tools it
allows, even if a server with the same name is in the gateway. To move several servers into
the gateway, select them with a band or Shift-click and drag them in together.

- **Strict mode:** in a server's **Details → More**, **Turn strict mode on…** turns off every tool
  without a rule of its own, and the tools the server adds later start off. Then turn on only the
  tools you want.
- **Calls:** a tool's **Details** say how often agents called it through the gateway and when last
  ("12 calls · last today 10:02"). Kitden counts only calls that go through the gateway.
  A server's **Details** say since when Kitden counts its calls (from today again when the
  server adds a tool); after 14 days, a tool that is on and that no client called through the
  gateway since then is marked **not used**.
  **Turn off … not used** turns those off together.

A server outside the gateway has an on/off switch only in Codex. Kitden has no switch for one in
Claude Code (its `/mcp` panel turns one on or off per project) or Cursor, and the **Details** say
so. In the gateway every server gets a switch.

If the gateway already has a server of that name, moving another one in works only when it is
the same server. A different server of that name is refused until you keep one. A server that
signs in with its own client ID stays direct, because the gateway cannot use that ID. A server's
secrets, in its env, headers or arguments such as `--api-key=…`, go to the macOS Keychain or the
Linux keyring; the gateway's settings keep a reference. If a server moved in by an earlier Kitden
still has one in plain text, its **Details** offer **Move secrets to the Keychain…**.

## Review a change. Apply it. Undo it.

Look at each change first. Apply keeps a backup for Undo. **Show changes** shows the exact
edit; Apply writes it and checks the result. Open **Changes → Undo** to restore it.
Kitden cannot see a `/reload-plugins`, so after one, press **Done** on the strip at the top.
If Undo would overwrite newer edits, Kitden stops. When a newer change to the same setting is
still applied, undo the newer one first. When **Apply all** fails, the tray names the change that
did not go through, and why; Kitden puts every file back. Changes also offers **Redo…** and
**See it on the map**.
If an app such as Pen writes a removed server back, the review warns you first and Changes
says it is back. Reloading or closing the page drops what waits in the preview, so the browser
asks first. A preview lives only while Kitden runs: after a restart, **Apply** says the preview
is gone and nothing was changed, and **Preview again** makes a new one. When the restart gave a
new link, this tab's link has expired: **Apply** says nothing was changed, and you open the link
Kitden printed in the terminal.

**Check a new chat.** After a skill change is applied, its Details on Changes offer **Check a new
chat**: pick a chat, and Kitden reads its skill list sent after the change and says how that list
showed each changed skill; the answer gives the list's time. Like the comparison, it reads only a chat whose skill lists Kitden read
cleanly, in one folder. This is evidence from one chat log. "Applied and checked" means Kitden read the
settings again; the chat's answer never changes that.

**Removing a skill's folder.** The review says, for each client that reads the folder, whether it
still loads another copy, and names the projects where it would have none: "Claude Code: None in
atlas and website" when those projects turn off the plugin that brings the other copy. The same
for a plugin installed twice. When only a project's own copy is left, it names that project:
"Codex: Removed, except in atlas". It names the other skills inside the folder, which go with it.
Before it shows, Kitden reads your skill folders again, so a folder you just moved out counts as
gone; the page also reads them again when you move a skill's folder in or out, and open
Details show it.

## Look first, from the terminal

```bash
uvx --python 3.13 kitden scan
```

Nothing is installed and no page opens. `scan` reads your agents' settings and, for the folder you
run it in, the last chat you wrote in; with no chat there, your last chat in any folder, and it
names that folder. With no chat of yours at all, it reads an agent's or a script's chat and says
so. It changes none of your settings.

It prints one block for each agent, with the problem first: whether the skill list fit, and the
skills that did not. Under it one line says what the agent has on this computer, such as `On this
computer: 2 plugins, 4 skills`. The last lines name the first warnings, count the notes as the
page does and say what to do next, in a line you can run: after `uvx`, which installs nothing,
the line starts with `uvx`. When skills did not fit, the line with their fix comes before the
notes, which it then calls the other notes ("4 other notes (nothing to fix)"); it says to open
Context and press the suggested **Set to …** there. The page lists
the notes.
`kitden show findings --client CLIENT` prints every finding of one client, and `kitden scan
--json` prints everything the page shows.

When Kitden has to ask Codex for its plugins, `scan` says so and waits up to 15 seconds.

## Try the sample

```bash
uvx --python 3.13 kitden demo
```

Kitden opens in your browser on temporary sample files. If it does not, open the link printed
in Terminal. Your settings and secrets are not read or changed, even when you press Apply.
The demo starts no real clients or MCP servers. The first run downloads Kitden, so it needs a
connection; the demo itself stays offline.

First, see which skills a chat cut:

1. Open **Context → Claude Code**. In the sample's last chat, four skills showed only a name:
   brandkit, release-notes, shared-style and superpowers:planning.
2. Open **release-notes**. Its description is grey: the chat got only its name.
3. Press the label on the bar, **Limit: 8,000 characters · 1%**. Details show the suggested
   limit, 1.1%, what it costs in every chat, and that it is for all projects. Press **Set to
   1.1%**: it waits in the preview.
4. Press **Cancel** in the preview. Nothing was written; the sample is as it was.

Then add something, and take it back:

1. In **Library**, press **Claude Code**, then **Codex**. In **Details**, press **+** beside
   **superpowers**, then **Preview (1)**.
2. Review and **Apply**. Codex now has a copy in the sample setup.
3. Open **Changes → Undo** to remove that copy again.

Press **Ctrl+C** in Terminal to stop and delete the sample.

## Install

Requires **macOS or Linux**, **[uv](https://docs.astral.sh/uv/)** and at least one of
**Claude Code, Codex or Cursor**. uv gets Python 3.13 if needed. On Linux, also install
`libsecret-tools` (Debian, Ubuntu) or `libsecret` (Fedora, Arch): Kitden keeps server secrets
in your desktop keyring through it. Install uv with its official installer, then open a new
Terminal window:

<!-- Checked 2026-10-28: https://docs.astral.sh/uv/getting-started/installation/ -->
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Install Kitden once, then run `kitden` whenever you need it:

```bash
uv tool install --python 3.13 kitden
```

If the command is not found, run `uv tool update-shell` and open a new Terminal window.
To update, use the Update button on the page. Or run `uv tool upgrade kitden` and restart your clients.

With [Homebrew](https://brew.sh) instead, uv is not needed:

```bash
brew install konstantinstarovoytov/tap/kitden
```

To update, use the Update button on the page, or run `brew upgrade kitden`. Homebrew installs a
ready build where the tap has one for your system, and else builds from source, which takes a few
minutes the first time.

With conda, from [conda-forge](https://anaconda.org/conda-forge/kitden), in an environment with
Python 3.13 or newer:

```bash
conda install -c conda-forge kitden
```

To update, run `conda update -c conda-forge kitden` and restart your clients: the page shows
this command instead of the Update button. conda-forge gets a new version later than PyPI.

mamba and pixi install the same package: `mamba install -c conda-forge kitden`, or
`pixi global install kitden` for the whole computer. After pixi, update with
`pixi global update kitden`; the page shows that command.

## Open the page again, and how it stops

Closing the tab does not end Kitden. Run `kitden` or `kitden open` to open the same page
again: if a page is already running for your home folder, Kitden opens that one, and if not,
it starts one in the background and opens it. A page started that way stops by itself 10
minutes after its last tab closes, unless a change is still being written.

`kitden serve` runs the page in the terminal instead. It stays until you press **Ctrl+C**.

### If Claude Code uses another folder

With `CLAUDE_CONFIG_DIR` set, Kitden reads and writes Claude Code's files in that folder instead of
`~/.claude`. With `CLAUDE_CODE_PLUGIN_CACHE_DIR` set, it reads plugins from there. Start Kitden with
the same variable as Claude Code:

```bash
CLAUDE_CONFIG_DIR=~/.claude-work kitden
```

Kitden does not see a variable set in the `env` of a settings file.

## Stop using Kitden

What you add with Kitden lives in each agent's own settings, in that agent's own format.
Plugins, skills and servers outside the gateway keep working without Kitden.

1. Open **Gateway** and drag each server out of the Kitden gateway onto the agents that
   should have it. Review and **Apply**. **Changes → Undo** of the move does the same.
2. Still in **Gateway**, open each agent's **Details** and press **Disconnect from the
   gateway…**. Review and **Apply**. This takes the `kitden` entry out of that agent.
3. Uninstall: `uv tool uninstall kitden`, `brew uninstall kitden`, `conda remove kitden` or
   `pixi global uninstall kitden`. The plugin has its own
   [uninstall commands](../plugins/kitden/README.md).

Kitden's own data folder, with its backups, stays until you delete it:
`~/Library/Application Support/kitden` on macOS, `~/.local/share/kitden` on Linux.

## Privacy and limits

What Kitden reads, keeps and sends is in [Privacy](../PRIVACY.md). In short:

- Credentials go to the server they belong to, or to a gateway you move that server into.
- Secrets Kitden keeps are in the macOS Keychain or the Linux keyring: tokens you type, sign-ins,
  and the secrets of a server you move into the gateway. The page shows no more than their first
  and last characters. Moving a server out of the gateway writes its secrets into that client's
  file as plain text, and the review says so.
- Kitden does not look for tokens that sit in plain text in a client's own settings. A server
  you move into the gateway takes its secrets to the Keychain or keyring.
- A backup keeps a changed file as it was, secrets too, in Kitden's data folder, readable only
  by you. Backups stay for 30 days, and the newest 100 changes always keep theirs.
- Undo of plugin removal installs the plugin again, but does not restore its saved options.
- Kitden writes to your home folder, its own data folder, known projects and detected client
  settings folders. The preview shows which files will change.

## What stays the same from 1.0

From 1.0, these change only in a new major version:

- **The commands:** `kitden` (the same as `kitden open`), `kitden serve`, `kitden demo`,
  `kitden scan`, `kitden show` with `setup`, `findings`, `item`, `projects` and `context`, and
  `kitden mcp`, with the options `kitden <command> --help` lists.
- **The tools of `kitden mcp`:** `show_setup`, `list_findings`, `explain_item` and
  `list_projects`. A gateway tool offered under its own name keeps that name while its server
  stays in the gateway, so a server added later cannot take it.
- **Where Kitden keeps its data:** `~/Library/Application Support/kitden` on macOS,
  `~/.local/share/kitden` on Linux. There `gateway.json` holds the gateway's servers and rules,
  `clients.json` the clients you turned off, and `changes` with `changes.log` each change and its
  backups. Secrets are Keychain or keyring items of the service `kitden`.
- **What Kitden writes in a client:** only that client's own settings, in its own format. The
  gateway entry is named `kitden` and runs `kitden mcp`.
- **Undo after an update:** `gateway.json`, `clients.json` and each change record say their
  format (`"version": 1`), and files from an earlier Kitden, which have none, read the same. A
  change made by one 1.x version can be undone by a later 1.x while its backup is kept: 30 days,
  and the newest 100 changes always.

What may still change in 1.x: the page, its tabs and words; the text `kitden scan` prints; the
JSON of `kitden scan --json` and `kitden show`, which can get new fields; the other files in
Kitden's data folder, which it keeps for itself; and how Kitden reads a client when that client
changes its own files ([what Kitden relies on](clients.md)).

## For agents: the plugin or the MCP server

Your agent can ask Kitden what each client loads, where an item comes from, what loads twice,
and which skills your last chat cut, why, and what to do. Two ways give the same answers, and
both only read. Use one of them in each client: with both, the agent has two ways to the same
answer.

- **The plugin**, for Claude Code and Codex: six skills (four run `kitden show` in the terminal,
  one opens the page, one gives the install steps when Kitden is missing), and commands such as
  `/kitden:audit` and `/kitden:context`. Nothing runs by itself.
  [More](../plugins/kitden/README.md).
- **The MCP server**, for Claude Code, Codex and Cursor: four tools the agent calls
  (`show_setup`, `list_findings`, `explain_item`, `list_projects`). It is the `kitden` entry the
  gateway uses too. Servers moved into the gateway add their tools, which do what those servers do.
  Its instructions start by naming those servers, because Codex shows a model only their first
  line; a server moved in is named from the next chat. Take it for Cursor, or when you use the gateway.

The agent calls `show_setup` first. By default `show_setup` and `list_findings` give a short
summary, at most 4,000 characters on the large sample: what each client loads, by kind, as the
Library counts it (a plugin's skills count with the plugin), what needs attention, and the
notes, as many as the page shows. The agent asks for one client, one kind or one name to get
the long lists; one client's whole answer is at most 50,000 characters on the large sample.
Answers are compact JSON, with paths in your home folder written `~/…`. Each skill names the
switch the page offers it (`switch`: On, Name only, Off). When `explain_item` finds nothing and
Kitden could not read a file, it names that file. The tools tell an agent to send you to the
page for a change, by a line that works: after `uvx`, the `uvx` line.

On the page, **Add…** and **Remove…** are the gateway's Connect and Disconnect: the review says
"Connect Cursor to the gateway", and its line says what comes or goes with the entry, such as
"Cursor gets the Kitden gateway's 2 servers and Kitden's own read of your setup." A page started
with `uvx` writes nothing: a client cannot start a copy in uv's cache once uv cleans it, so the
review gives the install line.

| Client | Add | Remove |
| --- | --- | --- |
| Claude Code | Plugin: `/plugin install kitden --marketplace KonstantinStarovoytov/kitden`. MCP server: on the page, **Let agents read this setup → Add…** | Plugin: `claude plugin uninstall kitden@kitden`. MCP server: the same page, **Remove…** |
| Codex | Plugin: `codex plugin marketplace add KonstantinStarovoytov/kitden`, then `codex plugin add kitden@kitden`. MCP server: the page, **Add…** | Plugin: `codex plugin remove kitden@kitden`. MCP server: the page, **Remove…** |
| Cursor | MCP server: the page, **Add…**; or, with the `kitden` command installed, [Add to Cursor](https://cursor.com/en/install-mcp?name=kitden&config=eyJjb21tYW5kIjoia2l0ZGVuIiwiYXJncyI6WyJtY3AiXX0=) | The page, **Remove…** |

The plain Cursor link is `cursor://anysphere.cursor-deeplink/mcp/install?name=kitden&config=eyJjb21tYW5kIjoia2l0ZGVuIiwiYXJncyI6WyJtY3AiXX0=`.
Then ask your agent **"show my setup"**.

## Report a bug

On GitHub, choose **New issue**, then the **Bug** form. It asks for your Kitden and client
versions, the steps to reproduce it, and what you expected. Remove secrets and private paths
from screenshots and logs. See [Contributing](../CONTRIBUTING.md).
