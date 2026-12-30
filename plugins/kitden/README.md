# Kitden plugin

For Claude Code and Codex. Six skills, so an agent can tell you what your coding tools load, why,
and whether your skills fit in the context.

The plugin has no MCP server and nothing that runs by itself: no hooks, and no commands but its
skills. They run `kitden show`, which changes none of your settings; `open` runs `kitden open`,
and `install` checks that Kitden is there. Kitden's MCP server gives the same answers as
tools: use the plugin or the server in a client, not both
([which to use](../../docs/guide.md#for-agents-the-plugin-or-the-mcp-server)).

The plugin does not hold the program. It needs [Kitden](https://pypi.org/project/kitden/) 1.0.0
or later on this computer, and you install it yourself. When Kitden is missing, the agent
installs nothing: it gives you the install steps. Install it with uv:

```bash
uv tool install --python 3.13 kitden
```

Or with Homebrew: `brew install konstantinstarovoytov/tap/kitden`. Kitden runs on macOS and
Linux. It is open source under Apache-2.0, and its code is in the same repository as this plugin.

## What the skills do

| Skill | What it does |
| --- | --- |
| `show-setup` | Answers what each client loads in a project, where an item comes from and why it loads twice. |
| `audit` | Compares what loads with the project you are in and lists what to turn off. It judges by what the project is, not by how often you used an item. |
| `context` | Says whether your skills fit in the client's skill list, and which ones lost their description. |
| `before-install` | Before you add a server, plugin or skill, looks whether a client already has it. |
| `open` | Opens the Kitden page and gives you the link. |
| `install` | When a skill needs Kitden and it is missing or too old, gives you the install steps. It installs nothing. |

The skills change nothing in your settings. To change something, the agent sends you to the
Kitden page, which previews, backs up and can undo every change.

In Claude Code each skill is also a command, such as `/kitden:audit`.

## Try it

- "What MCP servers and skills do you load in this project?"
- "Why does this skill load twice?"
- "Do my skills fit in the context?"
- "Is the github server already set up somewhere?"
- `/kitden:audit`
- `/kitden:context`

## What it reads

`kitden show` reads the settings files of Claude Code, Codex and Cursor on this computer. Claude
Code's files are read from `~/.claude`, or from the folders that `CLAUDE_CONFIG_DIR` and
`CLAUDE_CODE_PLUGIN_CACHE_DIR` name, which can be anywhere on this computer. This
includes the limits Claude Code's settings set for the skill list (`skillListingBudgetFraction`
and `skillListingMaxDescChars`); only the Kitden page, after your Apply, can raise the first,
and Codex's `[skills] max_context_tokens`, and for Codex each cached plugin's `plugin.json`,
for the plugin's name, Codex's own skills in `skills/.system` of the Codex home and
`[skills.bundled]` in its `config.toml`, to list those skills and tell whether they are off. It reads the `plugin.json` of each plugin in Claude Code's skills folder
and in `~/.cursor/plugins/local`, and the size of each `CLAUDE.md`. Of a project's skills, commands and agents and a plugin's skills it reads up to 65 KB, only to tell whether the frontmatter is over 64 KB. It also reads Claude Code's organization files, `managed-settings.json`,
the files in `managed-settings.d/`, `managed-mcp.json` and the `.claude/skills` folder, from `/Library/Application Support/ClaudeCode` on macOS or
`/etc/claude-code` on Linux. From them it lists the organization's MCP servers, skills and plugin
settings, and reads `strictPluginOnlyCustomization`, `syncClaudeAiPlugins` and the organization's `enabledPlugins`, to
tell what the organization turns off and why. It keeps none of it and never writes these files. For
the context check it also reads what the client sent in your last chats, from the client's own
chat files, the skills and plugins the Claude app gives Claude Code, from the app's own folder, and Codex's
model list (`models_cache.json`) and the window each turn of a Codex chat started with, for the
size of its context window. For Codex it also reads, when a skill file of the chat is gone, the
same file in the plugin version Codex uses now or the skill of that name it loads now, and whether a skill's `agents/openai.yaml` keeps it off the list.
For a skill built into Claude Code, which has no file, it reads the description an earlier chat
sent, from the newest chat files. To find the chat you wrote in last, it reads which turns of a chat a person typed (the mark, its time and folder), not what was typed. While it runs, it remembers in memory only which chats you typed in, so it need not search a chat file twice. On Context, and in an applied change's Details on Changes, the chat list shows the date and time, the model and the folder's name of up to ten recent chats per client, read from the same chat files; the page's address holds only the picked chat's log file name, never a path, and nothing is kept. To compare two of those chats, Kitden reads both chat files only when asked. The request holds the project's id and the two chats' log file names. The answer holds each chat's log file name, date, model, window and who started it, and each skill's name and how each list showed it, never a prompt or a description. The skill names and the model are as the chat log writes them; nothing is kept. To check one later chat after an applied skill change, Kitden reads that chat file only when asked. The request holds the change's id, the client, the project's id and the chat's log file name. The answer holds the chat's log file name, the time of the skill list read, model, window and who started it, and each skill the change named with how the list showed it, or for a limit change how many skills the list showed each way. The model is as the chat log writes it; nothing is kept.
For the MCP tools of your last Claude Code chat it reads the tools' names, the size of the tools sent in full (descriptions only for their length) and the servers that did not connect with their error code; it takes nothing from the system prompt in the same record.
For Claude Code it checks whether a `CLAUDE.md`, `CLAUDE.local.md` or `.claude/CLAUDE.md` is in
each folder above a project (only that the file is there), and reads the `instructionFiles`
setting under `pluginConfigs` in its user settings, to tell whether Claude Code reads the
project's `AGENTS.md`.
In a project or a chat's folder that is a git worktree, it reads the `.git` file there, which
names the main checkout, and for a picked project git's list of its worktrees
(`.git/worktrees/*/gitdir`); it runs no git command. On the page, with a project picked in the
Library, it also reads the names in each worktree's `.claude/skills`, not the files. It uses git's
files to show the worktree as part of that checkout, and its chats as the project's.
It uses them to size the skill list and keeps none of it on disk. It also reads each skill's description
from its `SKILL.md` (for Codex also its `metadata.short-description`, to compare it with what a chat sent), and its `when_to_use` only for its size, and
`kitden show context` prints the description, together with the names of the skills that did not fit in your
last chat; `kitden show setup` and `kitden show findings` name those skills too. When the folder you run it in has no chat, `kitden show context` reads your last chat
in any folder and also prints that folder's path (with `--project` it stays with that folder).
To tell whether Kitden runs from `uvx` and which `kitden` command to name in what it prints, it
looks at the `UV` environment variable and your `PATH`.
To learn versions and plugins it may run the clients' own
commands, such as `claude --version` and `codex plugin list`. A client you turned off on the
Kitden page is not read, and its commands are not run. The first run can wait up to
15 s for Codex and says so on stderr. The answer (each plugin's id and whether it is on) is kept
in one file in Kitden's own data folder, so a run within the next hour, while Codex's
`config.toml` is unchanged, does not wait. It changes no client settings and does not go
online. Secret values, such as tokens in a server's settings,
are replaced with `[secret]`.
A skill's description is printed as written, so keep secrets out of it. There is no account and
no telemetry.

The Library map filters skills by kind of work using the names and descriptions Kitden
already reads. Corrections stay in the browser. The plugin does not read them.
The page also compares two clients using the local inventory. You can preview missing
plugins and skills there. With a project picked, the page can also copy a plugin's skills into
that project. When the page adds a skill to a Claude Code project at a git repository's root, it
also links the skill in the project's `.claude/kitden-shared` and names that folder in the
project's `.claude/settings.local.json`; it reads both to do so. The plugin cannot apply those
changes.

What `kitden show` prints goes into the chat, so your agent and the company behind it see it,
under their own privacy terms. This includes the folder path above. A path in your home folder
starts with `~/`, so it leaves out the home folder's own path and your user name in it; a path
outside it is given whole. When `kitden show item` finds nothing, it names the files Kitden could
not read.

The page that `open` starts can also make and compare a Kit file (`kitden-kit-<name>.json`), a
list of public skills, plugins and servers (the page makes one from skills and plugins; servers
cannot be shared from it yet). With **Include files** on it also reads the text of your own
skills you pick and puts it in the file; **Use local** does so for one shared skill. You can read
the text on the page before you save or share.
**Share link** runs your own `gh` to put that file in a secret gist in your GitHub account;
**Update** changes the same gist and **Delete** removes it. Anyone with the link can read it.
**Show** lists the Kits you shared, also with your `gh`. Kitden never reads your GitHub token.
Opening a Kit link
reads that gist's one file from `gist.githubusercontent.com`, with no sign-in. `kitden show` and
the MCP server do not read Kits. The page compares a Kit on this computer, with only the project and client you choose,
and keeps nothing of it. It can add a Kit's missing skills to that project:
it checks them on GitHub at the Kit's commit only when you ask, then adds them through preview,
Apply and Undo. A Kit file
may also carry the text of someone's own skills; such a skill is checked on this computer only,
and one checked copy of its files stays in Kitden's folder, like a catalog add's copy.
Making a Kit with files reads every file in the folders of your own skills that you picked
for it. For a Codex
project it also looks for `.git` in each folder above the project, and reads the skill names in
`.agents/skills` there up to the repository root, never in the home folder or above.

`kitden show` does not go online. The page that `open` starts does, as
[PRIVACY.md](../../PRIVACY.md#when-kitden-goes-online) says. The plugin installs nothing and
runs no package from the internet: you install Kitden with the lines above.

## If something goes wrong

- **The agent says `kitden` is not found.** Run the install line above, then open a new
  terminal.
- **A skill says Kitden is too old.** Run `uv tool upgrade kitden` or `brew upgrade kitden`.
- **Anything else.** Open an issue: <https://github.com/KonstantinStarovoytov/kitden/issues>

## Install and remove

| Client | Install | Remove |
| --- | --- | --- |
| Claude Code | `/plugin install kitden --marketplace KonstantinStarovoytov/kitden` | `claude plugin uninstall kitden@kitden` |
| Codex | `codex plugin marketplace add KonstantinStarovoytov/kitden`, then `codex plugin add kitden@kitden` | `codex plugin remove kitden@kitden` |

The Claude Code line needs Claude Code 2.1.275 or later (checked 2026-11-05).

Removing the plugin leaves Kitden and every other setting as they are.
