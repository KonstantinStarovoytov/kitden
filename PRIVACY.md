# Privacy

Kitden runs on your computer. There is no account and no telemetry. Kitden's author receives
nothing from it.

## What Kitden reads

- The settings files of Claude Code, Codex and Cursor on this computer. Claude Code's files, its
  chats too, are read from `~/.claude`, or from the folders that `CLAUDE_CONFIG_DIR` and
  `CLAUDE_CODE_PLUGIN_CACHE_DIR` name, which can be anywhere on this computer. This includes the limits
  Claude Code's settings set for the skill list (`skillListingBudgetFraction`,
  `skillListingMaxDescChars`). Kitden uses them to size the skill list and keeps none of it.
  When you set the skill list limit on the Context page and press Apply, Kitden writes
  `skillListingBudgetFraction` in Claude Code's user settings (`~/.claude/settings.json`, or
  `settings.json` in the folder `CLAUDE_CONFIG_DIR` names), or for Codex
  `[skills] max_context_tokens` in its `config.toml`, with a backup you can undo. When you turn a
  Codex skill, plugin or MCP server on or off and press Apply, Kitden writes its `enabled` key in
  `config.toml`, or in a trusted project's `.codex/config.toml`, with a backup you can undo.
  When you add a skill to a git project for Claude Code and press Apply, Kitden also links it in the
  project's `.claude/kitden-shared` and names that folder in `permissions.additionalDirectories` of
  the project's `.claude/settings.local.json`, which lets Claude Code sessions of the project read
  that folder without asking, with an Undo.
  For Codex it also reads each cached plugin's `plugin.json`, for the plugin's name, Codex's own
  skills in `skills/.system` of the Codex home and `[skills.bundled]` in its `config.toml`, to list
  those skills and tell whether they are off. It reads the
  `plugin.json` of each plugin in Claude Code's skills folder and in `~/.cursor/plugins/local`,
  for the plugin's name and whether it is on by default, and the size of each `CLAUDE.md`. Of a
  project's skills, commands and agents and a plugin's skills it reads up to 65 KB, only to tell
  whether the frontmatter is over 64 KB.
- Claude Code's organization files, `managed-settings.json`, the files in `managed-settings.d/`,
  `managed-mcp.json` and the `.claude/skills` folder, from
  `/Library/Application Support/ClaudeCode` on macOS or `/etc/claude-code` on Linux. Kitden lists
  the organization's MCP servers, skills and plugin settings from them, and from the settings it
  reads `strictPluginOnlyCustomization`, `syncClaudeAiPlugins` and the organization's
  `enabledPlugins`, to show what the organization turns off and why. It keeps none of it and never writes these files.
- For the context check, what the client sent in your last chats, from the client's own chat
  files, and the skills the Claude app gives Claude Code, from the app's own folder. For Codex, also
  its model list (`models_cache.json`) and the window each turn of the chat started with, for the
  size of its context window, and, when a skill file of the chat is gone, the same file in the
  plugin version Codex uses now or the skill of that name it loads now, and whether a skill's
  `agents/openai.yaml` keeps it off the list. For a skill built into
  Claude Code, which has no file, the description an earlier chat sent, from the newest chat files. To find the chat you wrote in last, it reads which turns of a chat a person typed (the mark, its time and folder), not what was typed. While Kitden runs it remembers, in memory only, which chats you typed in, so it need not search a chat file twice. On Context, and in an applied change's Details on Changes, the chat list shows the date and time, the model and the folder's name of up to ten recent chats per client, read from the same chat files; the page's address holds only the picked chat's log file name, never a path, and nothing is kept. To compare two of those chats, Kitden reads both chat files only when asked. The request holds the project's id and the two chats' log file names. The answer holds each chat's log file name, date, model, window and who started it, and each skill's name and how each list showed it, never a prompt or a description. The skill names and the model are as the chat log writes them; nothing is kept. To check one later chat after an applied skill change, Kitden reads that chat file only when asked. The request holds the change's id, the client, the project's id and the chat's log file name. The answer holds the chat's log file name, the time of the skill list read, model, window and who started it, and each skill the change named with how the list showed it, or for a limit change how many skills the list showed each way. The model is as the chat log writes it; nothing is kept.
  For the MCP tools of your last Claude Code chat: the names of the tools the chat listed, the size of the tools it sent in full (their descriptions are read only to count their length), and the servers that did not connect with the client's error code. Kitden takes nothing from the system prompt in the same record. Context and `kitden show context` show the counts, the sizes and the servers' names, not the tools' names.
  Kitden uses them to size the skill list and the MCP tools and keeps none of it on disk. The page, `kitden show context`,
  `kitden show setup` and `findings`, the MCP server's `show_setup` and `list_findings`, and
  `kitden scan` all do this check. `kitden scan` prints in your terminal one line about each
  skill list, the names of the first five skills that did not fit, and nothing else from the chats. When the folder you run
  it in has no chat, it reads the client's last chat in any folder and also prints that folder's
  path. `kitden show context` does the same, unless you give `--project`.
- A skill's description, from its `SKILL.md`. For Codex, also its `metadata.short-description`,
  which Codex sends in place of the description when it has one, to compare it with what a chat
  sent. The page shows the description in the skill's Details, and
  `kitden show context` prints it (see "The plugin, the MCP server and your agent"). Its
  `when_to_use` is read only for its size. Kitden keeps none of it.
- The plugins the Claude app gives Claude Code from your Claude account, from the app's own
  folder: its list of them, each plugin's `plugin.json`, the names of what it holds, and whether
  the app gives it. When you turn one off on the page and press Apply, Kitden writes its key in
  `enabledPlugins` of Claude Code's settings, with a backup you can undo. Nothing goes to your
  account.
- For Claude Code, whether a `CLAUDE.md`, `CLAUDE.local.md` or `.claude/CLAUDE.md` is in each
  folder above a project (only that the file is there, not what it holds), and the
  `instructionFiles` setting under `pluginConfigs` in its user settings. Kitden uses them to tell
  whether Claude Code reads the project's `AGENTS.md`, and keeps none of it.
- In a project or a chat's folder that is a git worktree, the `.git` file there, which names the main
  checkout; in a project picked on Context or in the Library, git's list of its worktrees
  (`.git/worktrees/*/gitdir`). In the Library it also reads the names in each worktree's
  `.claude/skills`, not the files, to tell whether a skill of the project is there. Kitden uses
  git's files to tell which plugins and servers serve that project, to show the worktree as part of
  its main checkout and to count its chats as the project's, and runs no git command.
- Versions and plugin lists, from the clients' own commands.
- The `UV` environment variable and your `PATH`, to tell whether Kitden runs from `uvx` and which
  `kitden` command to name in the lines it prints and in the entry it adds to a client. It also
  looks at the folder Kitden's own program sits in, to tell a conda or pixi copy, and so which
  update command to show.
- A client you turned off in Kitden is not read, and none of its commands are run.
- A Kit file (`kitden-kit.json`) you open on the page, from a file or a Kit link. Kitden checks
  it on this computer and compares it with the one project and client you choose: the skills
  with the Kit's names, Kitden's own change records and the public copies it downloaded before.
  Comparing does not go online and writes nothing; the page asks for it again, on this computer,
  after each read of the setup. The file as you opened it, the Kit link and the comparison's
  result are not written to disk, logged or added to Changes; the page holds the file and the
  link until you leave the opened Kit, and the link only until another file takes its place.
  **Replace file…** takes the old rows and actions away at once. The old
  text stays in memory while the new file is read: it comes back, without your
  picks, if the project or client changes meanwhile, and is dropped when the read ends, when you
  edit the link or when you leave. The same holds while a link is read. Only the last file held
  can come back, never its old check or preview. Cancelling the file chooser changes nothing. A
  Kit with files also holds the text of the skills it carries, and may hold a name for the Kit.
  Checking one of those skills keeps one copy of its files in `discovery/skills/<id>/` in
  Kitden's folder, like the copy a catalog add makes: it stays there even if you add nothing.
  For a Codex project, Kitden also looks for `.git` in each folder above the project, and reads
  the skill names in `.agents/skills` there up to the repository root, never in the home folder
  or above, so a Kit skill is not added twice. It keeps none of it.
- To make a Kit, the items you choose in one project and client, Kitden's change records and its
  catalog files. On the **Kits** page the picked items' ids go to Kitden on this computer after
  each change of the picks, of a public copy you chose, of **Include files** or of **Use local**,
  and each time Kitden reads the setup again (a rescan, a change you apply). A rename can send them
  again. **Try again** sends them again, and **Download from GitHub** sends them with your yes to
  contact GitHub. Made without files, the file lists only public references: a skill's name, GitHub
  repository, commit and folder, a plugin's name and repository, and an Official MCP Registry
  name. It holds no local path, address, command, secret, setting or private name; an item without
  a public reference is left out, with the reason. The request also holds the Kit's name and
  whether **Include files** is on and which skills **Use local** took; when skills were packed, the
  file also holds the name and their text, and you can read that text on the page before you save.
  Those texts can hold local paths and other private material: Kitden leaves out a skill that looks
  like it holds a secret or names a path in a named home folder (like `/Users/<name>/`), but the
  secret check is a guess, so read the files before you share. The name, if any, is also in the
  saved file's name. A Kit you build on the **Kits** page stays in that tab's memory only: it
  is not written or logged, and a reload ends it. The Kit file is saved only when you press
  **Download**, and sent only when you press **Share link**, **Update** or **Share as new**.

## What stays on your computer

- The page runs at `127.0.0.1` behind a private link.
- Secrets you type or sign in with are kept in the macOS Keychain or the Linux keyring, and so
  are the secrets in a moved server's env, headers and arguments. The page shows no more than
  their first and last characters. A sign-in's item holds the tokens, the client Kitden signed in
  with (with your own OAuth app, its Client ID and its secret, if you gave one) and the three
  addresses of the server's sign-in service. Moving a server out of the gateway writes its
  secrets into that client's settings file as plain text; the review says so first.
- Kitden does not look for tokens that already sit in plain text in a client's own settings
  files, and does not move them unless you move that server into the gateway.
- Backups of changed files stay in Kitden's own data folder, readable only by you. A backup keeps
  the file as it was, with any secrets it held. Backups stay for 30 days, and the newest 100
  changes always keep theirs.
- The servers in the Kitden gateway and their rules are kept in `gateway.json` in the same
  folder; their secrets are in the Keychain or keyring, not in that file. Each change and its
  backups are kept in the `changes` folder, with `changes.log`. `gateway.json`, `clients.json` and
  each change record say their format (`"version": 1`).
- What each server in the Kitden gateway says it does, in its own words (its description, else
  its instructions), is kept in `gateway-about.json` in the same folder. What a catalog or the
  Official MCP Registry says of a gateway server (its description and the keys it requires) is
  kept in `gateway-catalog.json`. Only their owner can read them.
- `gateway-calls.json` in the same folder keeps, for each tool of a gateway server, how many
  times it was called through the gateway and when last, and for each server the day counting
  began; never what was sent or answered.
- The versions Kitden finds for each client are kept in one small file, `versions.json`, in
  Kitden's own data folder. The page and `kitden scan` write it. `kitden scan` changes no
  client settings.
- Which clients you turned off is kept in one small file, `clients.json`, in the same folder
  (for example `{"version": 1, "off": ["codex"]}`). It is Kitden's own choice, not a client's settings, and it
  changes nothing in any client's files.
- The answer of `codex plugin list` is kept in `codex-plugins.json` in the same folder, so a
  repeat `kitden scan` does not wait for Codex. It holds only each plugin's id and whether it is
  on, and it is used again only for one hour and only while Codex's `config.toml` is unchanged (a plugin
  switched in Codex on another computer does not change that file). Kitden writes it when the
  page, `kitden scan` or `kitden show` asks Codex, and only when Codex answered.
- `gateway-tools.json` keeps the tools each gateway server lists (name, description, inputs,
  and its title and hints when it has them), `gateway-names.json` which server each tool name
  belongs to, and `gateway-refused.json` the remote servers that turned down a call, with the time.
- `update.json` keeps when Kitden last asked for a newer version, how it was installed, and the
  latest version found. After an update, `updated.json` holds the new version, the path of its
  program and the time, so a running gateway can move to it.
- The page's own files: `page.lock` while it runs, `page.json` with its port, private link,
  process number and start time, and `page.log` with what a background page prints.
- The `discovery` folder keeps the GitHub sources you added (`sources.json`), the search results
  you looked at, and the skill and plugin files Kitden downloaded to show or add them.
- The page keeps a few small choices in your browser's own storage for `127.0.0.1`: the theme,
  which hints you have seen and which restart notes you dismissed, and, while an update runs, the
  old version number. They never leave your browser.
  Tasks you set for a skill in the Library are kept the same way: the task ids under a short code
  made from the skill's name and, for a project's own skill, from the project too. The name
  itself, a path or a description is not kept. Library columns hidden in an older version stay
  there too, but Kitden no longer reads them. The Library map keeps the active filter and the
  two clients you compare in the part of the page address after `#`, as a task id such as
  `task=testing` (or `task=other`) and the clients' ids such as `compare=claude_code,codex`.
  Your browser's history may keep that address. Neither holds a path or a skill's name; with
  neither on, the address can hold the name of the item you opened (`sel=`). It can also hold your
  search words (`q=`) and the picked project's id (`project=`), a code made from its path, not the
  path itself.

- Comparing two clients uses the local inventory. Preview sends the chosen item keys,
  client ids and project choice to Kitden on this computer. The page keeps no saved
  selection. Applied changes use the usual history and backups. Adding a plugin's skills
  sends the plugin's id, the client id and the project choice the same way.

## When Kitden goes online

- To reach the remote servers you add. In a server's Add access… form, Kitden asks that server,
  with no value, what access it takes.
- To sign in to a remote server, when you press Sign in, and later to keep the sign-in alive.
  Kitden asks the server where its sign-in service is, and uses the addresses the server gives,
  which can be on another host (Slack's is on `slack.com`). Kitden registers there as a client
  named Kitden with a local redirect address, or uses your own OAuth app when you give one. With
  your own app, your browser opens the service's page with the app's Client ID, and the Client ID
  and the secret, if you gave one, go to the service with the token request. The gateway sends
  them again when it refreshes the token. They go nowhere else.
- To read the catalogs you open and the GitHub sources you add. A search in skills.sh whose words
  are typed apart is asked twice: once as typed, and once with the words joined by `-`. Both
  requests carry only your search words.
- When you make a Kit and agree to it, to download from GitHub the public copy of a skill you
  matched to a catalog result, so its files can be compared with yours. It is kept in the
  `discovery` folder, as for an add. Never in the demo.
- To check a public skill reference from a Kit before it is added (a skill the Kit file
  carries is never checked online), only when you ask for the rows you picked
  (**Check selected sources**, then **Check**), and only for a picked skill that is missing in
  the project: one request for the repository's file list at the Kit's commit, then one for
  each file in the skill's folder, or one archive for a skill at the repository's root. A copy
  Kitden already keeps is compared with the file list instead, once while Kitden runs, and
  fetched again only if it differs. Every address carries the Kit's repository, folder and
  commit, nothing from this computer; no sign-in is used. The copy is kept in the
  `discovery` folder, as for an add, and survives a restart; so does the copy an add is made
  from. The Kit file, the chosen project and the check's result are kept in memory only, so
  after a restart the check runs again on the kept copy. An add made from it is an ordinary
  change: its record keeps the check's id and the project, as any add keeps its request. Never
  in the demo.
- When you press **Share link**, Kitden runs your `gh`, as you: it says the number and login of
  the account that is signed in, then sends this Kit file to GitHub as a secret gist in that
  account. The Kit's name goes with it as the gist's description, also for a Kit without files; a
  Kit with no name is called "Kitden Kit" there. Anyone with the gist's address can read both.
  Kitden does not read or keep your GitHub token, and turns off `gh`'s usage reports for these
  runs. The file is sent as the page shows it, after Kitden checks it and the name again for
  anything that looks like a secret (a guess). Then Kitden asks `gh` for the gist's facts (its
  owner, whether it is public, its description, date, files and revisions), and
  `gist.githubusercontent.com` for its file, with no sign-in, to see that the gist is the one it
  sent. The page gets the gist's address, the account's number, the description, the date and the
  revision, and holds them in memory while it is open; nothing else `gh` prints is shown, and
  none of it is written to disk or logged. The link names no revision: it shows the gist's newest
  version. Your clipboard holds it after the copy. **Share as new** does the same with a new
  gist, in the account that `gh` is signed in to now. Never in the demo.
- When you press **Update** on a Kit you shared, Kitden runs your `gh`, as you, to put the Kit file
  and its name in the same gist. Before and after, it asks `gh` for the gist's facts and
  `gist.githubusercontent.com` for its file, with no sign-in.
  **Load from GitHub** only reads the same. GitHub keeps the earlier versions. Nothing of it is written to
  disk or logged. Never in the demo.
- **Delete…** on a Kit you shared only asks. When you press **Delete** in its question, Kitden makes
  the same reads, then runs your `gh`, as you, to remove the gist.
- The list of the Kits you shared asks GitHub nothing before you press **Show**. **Show**,
  **Refresh**, **Load more** and the card of a Kit that Kitden may change run your `gh`, as you. For
  the list Kitden reads the number and login of the account that is signed in; how many gists came; of
  each gist with a Kit file its address, owner, description, date, whether it is public and its number
  of files; and the names of the sign-in's scopes. Such a card asks `gh` for that gist's facts, then
  `gist.githubusercontent.com` for its file, with no sign-in. An **On GitHub** card only opens the gist
  in your browser. The page holds the list in memory while it is open; none of it is written to disk
  or logged. Never in the demo.
- When you open a Kit link, Kitden asks `gist.githubusercontent.com` for that gist's
  `kitden-kit.json`, with no sign-in. The request carries the gist's user name, id and revision
  only. If you open it with `kitden open <link>`, your shell history keeps that command, and
  your browser's history may keep the address it opened. Never in the demo.
- When you choose a public copy for a Kit item, to search a catalog with the words in the box.
  The item's name is put in the box; nothing is sent until you first press Search. After that
  the search follows what you type, as in **+ Add**.
- When you press **Rescan**, to ask the Official MCP Registry about each server in the Kitden
  gateway: one search per server, which carries the server's name. Kitden keeps what the
  registry says of it (its description and the keys it requires). Automatic rescans do not ask.
- To install or update Kitden, after your yes.
- At most once a day, when the page opens, to ask PyPI (or, for a Homebrew install, the Homebrew
  tap on GitHub; for a conda or pixi package, conda-forge on anaconda.org) for the latest version
  number. The request carries the Kitden version; as with any web request, PyPI, GitHub or
  Anaconda also see your IP address.
  This also happens when Kitden cannot update itself, and then the page shows the command to run.

## The plugin, the MCP server and your agent

The plugin's skills ask your agent to run `kitden show`, and the MCP server (`kitden mcp`) gives
the same answers to an agent's tool calls. The answer goes into the chat, so your agent and the
company behind it see it, under their own privacy terms. It holds the paths of the files it
names: a path in your home folder starts with `~/`, so it leaves out the home folder's own path
and your user name in it; a path outside it is given whole. When `explain_item` finds nothing, it
names the files Kitden could not read. `show_setup` and `list_findings` (and
`kitden show setup` and `findings`) also name the skills that did not fit in your last chat. Secret values, such as
tokens in a server's settings, are replaced with `[secret]` first. The one exception is
`kitden show context`: it prints each skill's description as written in its `SKILL.md`, and
Kitden does not replace anything in it. Keep secrets out of a skill's description. It also prints
the names of the skills that did not fit in your last chat. When the folder you run it in has no
chat, it also prints the path of the folder of your last chat, which is often a project name.
`kitden show` changes no client settings and does not go online.

The MCP server also tells your agent, in its instructions when the agent connects, the names of
the MCP servers the gateway holds, so it knows whose tools Kitden has. Only plain names go in
(letters, digits, `.`, `_` and `-`, up to 64 characters each, 160 characters in all); other names
are only counted. With `kitden mcp --read-only` they are left out.

## Questions

Open an issue at https://github.com/KonstantinStarovoytov/kitden/issues.
