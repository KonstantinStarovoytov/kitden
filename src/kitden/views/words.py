"""The words the pages say, in one place. `STATE_WORDS` is the twin of parts.js STATE_WORDS."""

from pathlib import Path


def join_words(words: list[str]) -> str:
    """ "a", "a and b", "a, b and c"; "" for none."""
    return " and ".join([", ".join(words[:-1]), words[-1]] if len(words) > 1 else words)


def possessive(name: str) -> str:
    """A name with its 's: "Codex's", but "superpowers'" for a name that ends in s."""
    return f"{name}'" if name.endswith("s") else f"{name}'s"


def percent(share: float) -> str:
    """0.02 as "2%", 0.015 as "1.5%"."""
    return f"{share * 100:g}%"


# A cell's state, as the Library, Details and the After chips say it.
STATE_WORDS: dict[str, str] = {
    "on": "On",
    "off": "Off",
    "unk": "Unknown",
    "review": "Needs review",
    "gw": "Via gateway",
    "via": "Via Claude Code",
    "done": "Has its skills",
    "unread": "Could not read",
    "missing": "Not installed",
}

# A skill's own state besides On and Off (`Item.skill_state`), as Details says it.
SKILL_STATE_WORDS: dict[str, str] = {
    "name-only": "Name only",
    "user-invocable-only": "Only when you ask",
    "only-asked": "Only when you ask",
}

# A row of a shared Kit compared with this computer (kits.py).
KIT_STATUS: dict[str, str] = {
    "here": "Already here",
    "same": "Same files",
    "source": "Different source",
    "edits": "Local edits",
    "copies": "Multiple copies",
    "unsure": "Cannot verify",
    "off": "Off",
    "missing": "Missing",
    "review": "Review separately",
    "access": "Check access",
    "unavailable": "Unavailable",
    "yours": "Yours differs",
}
# Why a Kit row has its status: one short sentence each.
KIT_REASON: dict[str, str] = {
    "here": "The same public version is here.",
    "same": "Same files. Where they came from is not known.",
    "source": "Same name, another source.",
    "edits": "Added from this public copy, then changed.",
    "differs": "Other files. Where they came from is not known.",
    "copies": "More than one skill here has this name.",
    "unread": "Its files could not be read.",
    "unchecked": "Its files could not be checked.",
    "incomplete": "Part of this project could not be read.",
    "off": "A skill with this name is off.",
    "missing": "No skill with this name here.",
    "review": "Plugins are not checked here.",
    "access": "Servers are not checked here.",
    "sign-in": "Needs sign-in.",
    "yours": "Your copy has other files. It stays as it is.",
    "files-same": "The same files are here.",
}

# What Kitden could not read: a whole client, or one file on its first read. An add or a change
# into such a file is refused, in words that follow the action.
CLIENT_UNREAD = "Could not read {}."
# A client has it, but Kitden can't read its state and has no other reason to give.
UNKNOWN_STATE = "Kitden can't read whether {} has it on or off."
NOT_SHOWN = "Could not read {}; its items are not shown."
NO_ADD_UNREAD = "Can't add while {} can't be read."
CHANGE_UNREAD = "Can't change this while {} can't be read."
# A cell whose items were kept from the last good read of a file that now fails; the time is
# this Mac's clock, "14:02".
STALE = "From the last good read at {}"
# A change to a definition kept from the last good read: its file must read well first.
KEPT_UNREAD = "Kitden can't change this until it reads {} again."
# A client whose item has the name of another client's but another command, address or skill
# files. No add in such a row: it would copy one side without asking.
NOT_SAME = "Same name, another source."
NO_ADD_REVIEW = "Same name, another source: decide first."

# The Project menu's label over the folders with nothing of their own, and gone folders. The twin
# of words.js OTHER_FOLDERS.
OTHER_FOLDERS = "Other folders"

# What only one project has. Its skill adds into that project; its MCP server has no add (a
# project MCP write needs each client's project file, checked with a date: Later).
NO_PROJECT_SERVER = "Kitden adds MCP servers for all projects only."
ONLY_IN_PROJECT = "This skill is in one project only. Pick that project to add it."
# Hooks: Kitden shows them and changes none (no switch, no add); it reads no Codex hooks.
HOOKS_ONLY_SHOWN = "Kitden only shows hooks; it does not add or turn them off."
HOOKS_NOT_READ = "Kitden does not read Codex's hooks."
# A server outside the gateway that is off in every client that has it: a move would turn it on.
OFF_STAYS = "{0} is off. Turn it on first to move it into the gateway."
# A server in an untrusted project's `.codex/config.toml`: Codex does not read that file.
UNTRUSTED = "Codex skips {0}'s own settings until you trust {0} in Codex."
PROJECT_TRUST = "To add it to {name}, trust {name} in Codex first."

# Socket state and word per action, as the Library shows them after the change. "Removed",
# "Added" and "Updated" say what the change did, not a state.
AFTER_WORDS: dict[str, tuple[str, str]] = {
    "plugin.enable": ("on", STATE_WORDS["on"]),
    "plugin.disable": ("off", STATE_WORDS["off"]),
    "mcp.remove_direct": ("off", "Removed"),
    "plugin.remove": ("off", "Removed"),
    "skill.remove": ("off", "Removed"),
    "gateway.move": ("gw", STATE_WORDS["gw"]),
    "plugin.install": ("on", STATE_WORDS["on"]),
    "marketplace.add": ("on", "Added"),
    "setup_server.register": ("on", "Added"),
    "setup_server.update": ("on", "Updated"),
    "setup_server.enable": ("on", STATE_WORDS["on"]),
    "client.disconnect": ("off", "Removed"),
    "gateway.add": ("gw", STATE_WORDS["gw"]),
    "skill.rule": ("off", STATE_WORDS["off"]),
}

# A change to the Kitden gateway when no client has its `kitden` entry on.
NO_GATEWAY_CLIENT = "No client uses the Kitden gateway yet."

# A server that runs from a Mac app (clients/entries.py app_of): the app may write its entries
# again when it starts, so a change to them may not last. The Gateway says why a move refuses
# it, and the review says it before a removal or a move.
APP_SET_UP = "{name} is set up differently for each client by the {app} app; change it in {app}."
APP_WRITES_BACK = (
    "{name} runs from the {app} app, which may write it back. If it comes back, change it in {app}."
)
# A server a change took out of a client that is back there now: an Overview card's name and
# line. The twins of changes.js cameBackWords, which says them as two sentences.
BACK_IN = "{name} is back in {client}"
BACK_BY_APP = "The {app} app wrote it again; change it there."
BACK_BY_OTHER = "Something else on this computer wrote it again."

# The Overview card for a client whose last chat did not fit its skill list: its name and its
# line, by what happened ("name": descriptions showed only a name, "cut", "out": left out).
SKILL_LIST_IN = "Skill list in {client}"
# After the card's line, before the suggested limit's cost.
OFFER_FITS = "fits them"
OFFER_LEAVES = "leaves {n} with only a name"
OFFER_LEAVES_ABOUT = "leaves about {n} with only a name"
CONTEXT_CARD_LINES = {
    "name": "{skills} showed only a name in your last {client} chat",
    "cut": "{skills} {were} cut short in your last {client} chat",
    "out": "{skills} {were} left out of your last {client} chat",
}
# The same card's line on the Overview page, which names the client in its title and leads to
# the skills ("See 4 skills"); the MCP answers and the scan keep CONTEXT_CARD_LINES. "{cut}": how
# many more Codex sent with no description ("both") or part of one ("both_cut") when it also left
# some out.
OVERVIEW_CARD_LINES = {
    "name": "{skills} appeared by name only in the last chat.",
    "cut": "{skills} {were} shortened in the last chat.",
    "out": "{skills} {were} left out of the last chat.",
    "both": "{skills} {were} left out of the last chat and {cut} appeared by name only.",
    "both_cut": "{skills} {were} left out of the last chat and {cut} shortened.",
}
SEE_SKILLS = ("See 1 skill", "See {n} skills")

# The Overview card for MCP servers that did not connect in a client's last chat: its name (one
# server, more), its line, each server's reason, and the tail after the first three servers.
TOOLS_FAILED_TITLE = ("1 server did not connect", "{n} servers did not connect")
TOOLS_FAILED_LINE = "In your last {client} chat: {servers}."
TOOLS_FAILED_WHY = {
    "sign_in": "needs sign-in",
    "key": "had its key refused",
    "no_answer": "did not answer",
    "closed": "closed the connection",
    "other": "failed",
}
TOOLS_FAILED_MORE = "{servers} and {n} more"

# The Overview card for a client's last chat that had tool search off and sent every MCP tool in
# full: its name (one tool, more) and its line.
TOOLS_FULL_TITLE = ("1 MCP tool was sent in full", "{n} MCP tools were sent in full")
TOOLS_FULL_LINE = "Tool search was off in your last {client} chat: {chars} characters."

# The tag a cell carries in a project view: "This project" when the project's own settings
# decide it (a project item that wins over a shared one), "Only this project" for an item only
# that project has. A cell that follows the shared setup carries none, and so does every cell
# with All projects picked. The twin of parts.js ORIGIN_WORDS.
ORIGIN_WORDS: dict[str, str] = {
    "override": "This project",
    "project": "Only this project",
}

# Why a change to one client's definition reaches another client too: Details says it before
# any action, and the After chips say the plugin one.
READS_FOLDER = "{reader} reads {owner}'s folder"
LOADS_PLUGINS = "Cursor loads Claude Code's plugins"

# The review of a removed skill folder that holds other skills: they go with it.
INSIDE_GOES = "This also removes {names}, which is inside this folder."
INSIDE_GO = "This also removes {names}, which are inside this folder."
# The review of a removal after which a client still loads the item, but not in some projects
# (views/effective.py `left_without`): the After chip and its warning.
NONE_IN = "None in {places}"
BUT_NONE_IN = "{client} still loads another copy of {name}, but none in {places}."
# A removal after which a client loads the item only where a project keeps its own copy
# (views/effective.py `still_in`).
REMOVED_EXCEPT = "Removed, except in {places}"
STILL_IN = "{client} still loads another copy of {name} in {places}."


def places_words(places: list[str]) -> str:
    """The projects a removal leaves without an item, by folder name: "atlas and website", or
    "5 projects" when there are more than three."""
    names = [Path(place).name for place in places]
    return join_words(names) if len(names) <= 3 else f"{len(names)} projects"


# What Undo of a removed Claude Code plugin cannot bring back: uninstall keeps the data folder
# (--keep-data) but not the plugin's saved options. The review's lede says it once.
REMOVE_NOTE = "Undo installs it again; its saved options are not brought back."
# The review's lede, when every step is in one project and no other known project lies inside
# or around it (views/review.py `others_unchanged`). The twin of review.js UNCHANGED.
UNCHANGED = "Other projects are unchanged."
# What Undo of a change that replaced a Keychain item's value cannot bring back: the old value is
# recorded nowhere (engine.py undo). "{}" names the item, "github/TOKEN", or the items.
KEYCHAIN_UNDO = "After Undo, {} in your {store} keeps its new value."
KEYCHAIN_UNDO_MANY = "After Undo, {} in your {store} keep their new values."

# How a client gets an item: the hover text and Details say it, never the cell's word slot.
ROUTE_WORDS: dict[str, str] = {
    "desktop": "from the Desktop app",
    "kitden": "through the Kitden gateway",
    "plugin": "from a plugin",
    "folder": "through {}'s folder",
}

# A skill or a plugin turned off by a settings rule (`skill.rule`, spec 5.5). A refusal says why
# there is no switch; the review's note names a project whose own rule wins.
CURSOR_NO_SKILL_SWITCH = "Cursor has no switch to turn off one skill."
# Why Keep this one… is not offered on a Cursor skill: each removal would take the skill from the
# client whose folder Cursor reads (docs/clients.md, the third-party setting, 2026-11-27).
CURSOR_READS_OTHERS = (
    "Cursor also reads Claude Code's and Codex's skill folders. To load each skill once, turn off "
    "Include Third-Party Plugins, Skills, and Other Configs in Cursor Settings → Agents → "
    "Third-Party Imports."
)
# Why Keep this one… is not offered elsewhere: each removal would take a skill from a client (the
# skill itself, or one inside its folder).
KEEP_COSTS = "Keeping one copy would take a skill from {clients}."
# docs/clients.md (Cursor, 2026-11-09): `disable-model-invocation` keeps the description out.
CURSOR_NO_SWITCH_NOTE = (
    f"{CURSOR_NO_SKILL_SWITCH} To keep its description out of the list, add "
    "disable-model-invocation: true to its SKILL.md; then the agent uses it only when you ask."
)
CODEX_NO_PROJECT = "Codex has no switch for one project; turn it off for all projects."
CODEX_NO_NAME_ONLY = "Codex has no Name only setting."
PLUGIN_NO_NAME_ONLY = "A plugin is On or Off; it has no Name only setting."
CODEX_SKILLS_NOT_TABLES = "Codex's skills settings are not a list of tables; Kitden leaves them."
PROJECT_BUILT_IN = "Kitden turns a built-in skill off for all projects, not for one."
# checked 2026-10-27 (code.claude.com/docs/en/settings): Claude Code adds
# `**/.claude/settings.local.json` to the global git excludes the first time it writes the file;
# a file made another way must be added to .gitignore by hand.
NEW_LOCAL_FILE = (
    "Kitden creates .claude/settings.local.json in {folder}. If git lists it, add it to .gitignore."
)
# A project in a subfolder of a repository: its rule goes in the root's local file, which Claude
# Code reads in every folder of that repository (checked 2026-10-27, same page).
REPO_RULE = (
    "Claude Code keeps this rule in {folder}'s local settings, so it holds in all of {folder}."
)
REPO_RULE_OUT = (
    "Claude Code takes this rule out of {folder}'s local settings, so it changes all of {folder}."
)
# A project whose own skill rule keeps the skill on, named by an all-projects change.
KEEPS_ITS_RULE = "It stays on in {folders}, which has its own rule."
KEEP_THEIR_RULES = "It stays on in {folders}, which have their own rules."
PLUGIN_SKILL = "A plugin's skill follows its plugin; turn the plugin off instead."
PLUGIN_ALL_PROJECTS = "Turn a plugin off for all projects with its own switch."
PROJECT_SKILL_ALL = "This skill is only in one project; turn it off in that project."
NO_CLAUDE_FOLDER = "{folder} has no Claude Code settings yet; start Claude Code there once first."
# A project's own rule removed: the skill or the plugin then follows the shared setup.
FOLLOWS_SHARED = "Follows all projects"

# The Context screen (spec 2026-11-09 "Do your skills fit?", "States"). Facts say "was";
# estimates say "would" and start with "Estimate:".
CONTEXT_LEDE = (
    "Every chat starts with a list of your skills. The agent reads it to choose the right skill."
)
# After CONTEXT_LEDE, only where the page draws no limit line for the last chat: the line says
# the limit and its share (a window card's `share`), and the card where it is set.
CONTEXT_LIMITS = {
    "claude_code": "Claude Code lets this list use 1% of the context window.",
    "codex": "Codex lets this list use 2% of the context window.",
    "cursor": "Cursor does not publish a limit for this list.",
}
# In place of CONTEXT_LIMITS when skillListingBudgetFraction sets another share.
CLAUDE_SHARE_SET = "Your Claude Code settings let this list use {share} of the context window."
# In place of CONTEXT_LIMITS when the user's own setting is the limit.
CONTEXT_LIMIT_SET = {
    "claude_code": "Your Claude Code settings limit this list to {n} characters.",
    "codex": "Your Codex settings limit this list to {n} tokens.",
}
# A config.toml value above the most Codex allows.
CODEX_MOST = "Codex lets this list use {n} tokens at most."
NO_CHAT = "No {client} chat yet. Open one chat, and Kitden will show what {client} sent."
# Context only, over the verdict: a picked project with no chat of its own shows another folder's.
NO_CHAT_HERE = "No chat in this project yet. This chat was in {folder}."
# "{client}" is "Claude Code 2.2.0", or "this version of Claude Code" when the log names none.
CANNOT_READ_LOG = (
    "Kitden cannot read chat logs of {client} yet, so it shows no result and no estimate."
)
THIS_VERSION = "this version of {client}"
NOTHING_TO_FIT = "There is nothing to fit."
CURSOR_CANNOT_SEE = "Kitden cannot see what Cursor sends, so it cannot tell if your skills fit."
TWO_LIMITS = "Two limits give the list of your last chat, so Kitden shows no estimate."
# After the model's name, when the window comes from the list and not from the model.
WORKED_OUT = "worked out from the list"
# The fact of the last chat, on its window card. "{lead}" is one of the three below; "{when}" is
# " on Nov 6", or "" when the log's time does not parse; the words in () are the forms for one.
ON_DATE = " on {date}"
# Your last chat; a chat picked from the chat menu; a last chat nobody typed in.
LEAD_YOURS = "In your last chat"
LEAD_THIS = "In this chat"
LEAD_LAST_HERE = "In the last chat here"
CLAUDE_ALL_SENT = "{lead}{when}, all {n} skills were sent with their descriptions."
CLAUDE_ONE_SENT = "{lead}{when}, your one skill was sent with its description."
# A "{count}" is the counting words, which the page makes a link to the skills they count.
CLAUDE_NAMES_ONLY = "{lead}{when}, {count}. The agent may not have used {them}."
CLAUDE_NAMES_COUNT = "{bad} of {n} {skills} showed only a name"
# Skills that showed only a name because they were set to Name only: a choice, not a misfit.
# "{rest}" is CLAUDE_CHOSEN or CLAUDE_SET_NOW.
CLAUDE_ALL_SENT_BUT = "{lead}{when}, all {n} skills were sent; {rest}"
CLAUDE_ONE_SENT_BUT = "{lead}{when}, your one skill was sent; {rest}"
CLAUDE_MORE = "{n} more"
# Kitden can tell it was the setting at that chat (see context_view._chosen).
CLAUDE_CHOSEN = "{count}, as you chose."
CLAUDE_CHOSEN_COUNT = "{chosen} showed only a name"
# Kitden cannot tell: it says only what the setting is today.
CLAUDE_SET_NOW = "{count} and {are} set to Name only now."
CODEX_ALL_SENT = "{lead}{when}, all {n} skills were sent with full descriptions."
CODEX_ONE_SENT = "{lead}{when}, your one skill was sent with its full description."
CODEX_CUT = "{lead}{when}, {count}. The agent saw only {their} start."
CODEX_CUT_COUNT = "{bad} of {n} {descriptions} {were} cut to {cut} characters"
CODEX_LEFT_OUT = (
    "{lead}{when}, Codex removed every description and {count}. "
    "The agent did not see {them} at all."
)
CODEX_LEFT_OUT_COUNT = "left {out} of {n} {skills} out of the list"
CODEX_NAMES = "{lead}{when}, Codex removed every description. The agent saw only the names."
# A Codex list of names only that the limit did not empty (Codex 0.176.0 and later send no
# descriptions by default), here and in the other CODEX_LISTED and CODEX_BARE words: nothing was
# cut, and a skill can only be left out. "{why}" is CODEX_LISTED_WHY where the list tells it.
CODEX_LISTED_ALL = "{lead}{when}, Codex listed all {n} skills by name only{why}."
CODEX_LISTED_ONE = "{lead}{when}, Codex listed your one skill by name only{why}."
CODEX_LISTED_WHY = ", its default now"
CODEX_BARE_LEFT_OUT = "{lead}{when}, Codex {count}. The agent did not see {them} at all."
# A Codex list where Kitden cannot tell for any skill if it was cut: their files are gone or
# changed, and Codex's rule does not show it. "{count}" is "2 skills".
CODEX_SENT_UNKNOWN = (
    "{lead}{when}, Codex sent {count}. Kitden cannot tell if {they} cut: {their} {files} gone "
    "or changed."
)
# Some skills went whole, and Kitden cannot tell for the rest.
CODEX_SOME_SENT = "{lead}{when}, {whole} of {n} skills {were} sent in full. {unknown}"
# After CODEX_SOME_SENT ("the other one", "the other 3") and CODEX_CUT ("1 more", "2 more").
CODEX_UNKNOWN = "Kitden cannot tell for {count}: {their} {files} gone or changed."
CODEX_UNKNOWN_OTHER = ("the other one", "the other {n}")
CODEX_UNKNOWN_MORE = "{n} more"
ROOM_LEFT = "Estimate: about {left} {unit} left before the limit."
# The short result on a card's face.
CLAUDE_SHORT_ALL = "All {n} sent"
CLAUDE_SHORT_NAMES = "{bad} of {n} showed only a name"
CODEX_SHORT_ALL = "All {n} sent in full"
CODEX_SHORT_CUT = "{bad} of {n} cut short"
CODEX_SHORT_OUT = "{out} left out, the rest name only"
CODEX_SHORT_SENT = "{n} sent"
CODEX_BARE_SHORT_ALL = "All {n} listed by name"
CODEX_BARE_SHORT_ONE = "1 listed by name"
CODEX_BARE_SHORT_OUT = "{out} left out"
WOULD_FIT = "All {n} would fit"
CLAUDE_WOULD_SHORT = "{bad} of {n} would show only a name"
CODEX_WOULD_SHORT = "{bad} of {n} would be cut short"
CODEX_BARE_WOULD_SHORT = "{bad} of {n} would be left out"
# An estimate's sentence. "{on}" is ON_WINDOW, or WITH_LIMIT when the window is not known.
ESTIMATE = "Estimate: {}"
# A Claude Code skill's use, from Claude Code's own count, in its Details on Context.
USED_ONE = "Once, last on {date}"
USED_MANY = "{n} times, last on {date}"
USED_NONE = "Claude Code has no record of its use"
USED_ONE_NO_DATE = "Once"
USED_MANY_NO_DATE = "{n} times"
AFTER_APPLY = "After Apply, estimate: {}"
BEFORE_APPLY = "Without the change, estimate: {}"
ON_WINDOW = "On a {size} window"
WITH_LIMIT = "With this limit"
CLAUDE_WOULD_DROP = "{on}, {count}. The agent may not use {them}."
CLAUDE_WOULD_DROP_COUNT = "{bad} of {n} {skills} would show only a name"
CLAUDE_WOULD_KEEP = "{on}, every skill would keep its description."
# By a count, when the rule cannot say which descriptions a limit keeps: only about how many.
CLAUDE_WOULD_DROP_ABOUT = (
    "{on}, about {bad} of {n} {skills} would show only a name. Kitden counted them and cannot "
    "tell which."
)
CLAUDE_WOULD_KEEP_CHOSEN = "{on}, everything would fit. {count}, as you chose."
CLAUDE_WOULD_CHOSEN_COUNT = "{chosen} only a name"
CODEX_WOULD_LEAVE_OUT = "{on}, {count} and no description sent."
CODEX_WOULD_LEAVE_OUT_COUNT = "{out} of {n} {skills} would be left out"
CODEX_WOULD_CUT = "{on}, {count}."
CODEX_WOULD_CUT_COUNT = "{bad} of {n} {descriptions} would be cut to about {cap} {characters}"
CODEX_WOULD_NAMES = (
    "{on}, Codex would remove every description. The agent would see only the names."
)
CODEX_WOULD_KEEP = "{on}, every skill would keep its full description."
CODEX_BARE_WOULD_LEAVE_OUT = "{on}, {count}."
CODEX_BARE_WOULD_KEEP = "{on}, every skill would be listed."
# Both sides of a swap after Apply: (one, many). "codex_bare": a Codex list of names only.
GAINS = {
    "claude_code": ("{} gets a description.", "{} get descriptions."),
    "codex": ("{} gets its full description.", "{} get their full descriptions."),
    "codex_bare": ("{} is listed.", "{} are listed."),
}
LOSES = {
    "claude_code": ("{} loses its description.", "{} lose their descriptions."),
    "codex": ("{} is cut short.", "{} are cut short."),
    "codex_bare": ("{} is left out.", "{} are left out."),
}
# Window cards.
LAST_CHAT_TAG = "Last chat · {date}"
LAST_CHAT = "Last chat"
# The chat menu's rows: the line under a row's date, model and folder. The default chat says
# so; another chat says who started it when that was not the user.
CHAT_SUB_YOURS = "you wrote here last"
CHAT_SUB_LAST_HERE = "last chat here · {kind}"
CHATS_ONLY = "Kitden lists chats of Claude Code and Codex only."
# A chat picked from the chat menu, not the default one.
CHAT_TAG = "Chat · {date}"
CHAT = "Chat"
# The line under the window cards on a picked chat, and its button back to the default: where
# the default is the user's chat, and where it is not.
OTHER_CHAT = {
    "you": ("Another chat, not your last one.", "Back to your last chat"),
    "other": ("Another chat, not the last one here.", "Back to the last chat"),
}
# With All projects picked, the last chat's folder: its list holds that project's skills.
IN_FOLDER = " · in {folder}"
# A chat nobody typed in: how its window tag ends, and the line the Overview's card and the scan
# add. A chat of the user's gets neither.
CHAT_KIND_TAG = {
    "agent": " · started by an agent",
    "scheduled": " · a scheduled task",
    "sdk": " · run by a script",
    "script": " · run by a script",
}
CHAT_KIND_LINE = {
    "agent": "That chat was started by an agent.",
    "scheduled": "That chat was a scheduled task.",
    "sdk": "That chat was run by a script.",
    "script": "That chat was run by a script.",
}
CHAT_KIND_SUB = {kind: tag.removeprefix(" · ") for kind, tag in CHAT_KIND_TAG.items()}
ESTIMATE_TAG = "Estimate"
WINDOW_TITLE = "{size} window"
UNKNOWN_WINDOW = "Unknown window"
LIMIT_TITLE = "{n} {unit}"
CLAUDE_SETTING = "Set in Claude Code settings"
CODEX_SETTING = "Set in config.toml"
CODEX_ABOVE_MOST = "config.toml says {said}; Codex allows {most} at most"
# The two sides of the picture, and the first side's name when there is no list to read.
CONTEXT_SIDES = {
    "claude_code": ("Description sent", "Name only"),
    "codex": ("Full description", "Cut short"),
    "cursor": ("The agent can pick it", "Only when you ask"),
}
CODEX_BARE_SIDES = ("Name only", "Left out")
SKILLS_FOUND = "Skills found"
# Where a skill comes from, in its Details.
SOURCE_BUILT_IN = "Built into Claude Code"
SOURCE_PLUGIN = "Plugin {}"
SOURCE_ACCOUNT_PLUGIN = "Plugin {} from your Claude account"
# The Library's group, and the source, of a plugin of the Claude account.
ACCOUNT_GROUP = "From your Claude account"
ACCOUNT_SOURCE = "Claude account"
ACCOUNT_ONLY_CLAUDE = "Only Claude Code gets the plugins of your Claude account."
SOURCE_PROJECT = "Project {}"
SOURCE_OWN = "Your skills"
# The groups that plugins and skills are put in by where they come from: one table for the
# Library and the Context page (a plugin's group there is named after the plugin).
GROUP_WORDS = {
    "own": SOURCE_OWN,
    "account": ACCOUNT_GROUP,
    "other": "Other plugins",
    "built_in": SOURCE_BUILT_IN,
    "app": "The Claude app or your Claude account",
    "unknown": "Skills Kitden cannot place",
}
# Why a group on the Context page has no switch: a fact of the setup only, never how to use the
# page (no "its switch is in Details"; the owner, 2026-12-03).
# A Codex plugin that is off and that the last list did not hold.
CODEX_OFF_PLUGIN = (
    "Codex does not list the skills of a plugin that is off, so they are not counted here. They "
    "come back after you turn it on and start a new chat."
)
GROUP_WHY_PROJECT = (
    "{project}'s own settings set this plugin, so it has no switch here: one for all projects "
    "would leave {project} as its settings say."
)


def why_project(folder: str) -> str:
    """Why a plugin a project's own settings set has no switch, with the project's name: the same
    words on Context and in the Library."""
    return GROUP_WHY_PROJECT.format(project=folder.rstrip("/").rpartition("/")[2] or folder)


# The Library with All projects: a plugin a project's own settings turn off.


# A Codex plugin that is on and that the last list did not hold.
CODEX_ON_PLUGIN = "Codex lists its skills after your next Codex chat."
# One skill's Details line.
NOTE_BUILT_IN = (
    "Kitden has not checked that Claude Code can turn this skill off, so it has no switch here."
)
# Codex's own skills, under its `skills/.system` folder: On/Off only, by `[[skills.config]]`.
SOURCE_BUILT_IN_CODEX = "Built into Codex"
# docs/clients.md (2026-12-07): `[skills.bundled] enabled = false` in the user's config.toml
# turns off all of Codex's own skills; Kitden reads it and never writes it.
CODEX_BUNDLED_OFF = "`[skills.bundled]` in config.toml turns these off."
# A skill of Claude Code's list that is no item here.
SOURCE_APP = GROUP_WORDS["app"]
NOTE_APP = "The Claude app or your Claude account adds this skill. Kitden has no switch for it."
NOTE_OTHER_PLUGIN = (
    "{} is not a plugin Claude Code installed, so it has no switch here. "
    "The Claude app or your Claude account can add plugins of their own."
)
NOTE_NO_ITEM = "Kitden did not find this skill's file, so it has no switch here."
# The switch of a skill's plugin, in the skill's Details.
PLUGIN_TURN_OFF = "Turn off {}"
PLUGIN_TURN_ON = "Turn on {}"
PLUGIN_GOES = "Turns off all of {plugin}: {parts}."
PLUGIN_COMES = "Turns on all of {plugin}: {parts}."
PLUGIN_FREES = "About {n} fewer characters in the list."
PLUGIN_PARTS = (
    ("skills", "skill", "skills"),
    ("commands", "command", "commands"),
    ("agents", "agent", "agents"),
    ("hooks", "hook", "hooks"),
    ("mcp_servers", "MCP server", "MCP servers"),
)
# A rule in a project's own settings wins over the user's file, which the switch here writes.
NOTE_PROJECT_RULE = "{}'s own settings set this skill, so it has no switch here."
NOTE_OFF = "Off: your next chat does not list it."
NOTE_PLUGIN = "A plugin's skill follows its plugin. Turn the plugin off in the Library."
# The same, when its Details offer the plugin's own switch.
NOTE_PLUGIN_SWITCH = "A plugin's skill follows its plugin: it has no switch of its own."
NOTE_FREES = "Name only frees {n} characters. The agent no longer sees when to use it."
NOTE_NO_ROOM = "No room for its description."
# After NOTE_NO_ROOM, when a skill with a description has a switch.
NOTE_FREE_ROOM = "Set a skill with a description to Name only or Off to free room."
# After NOTE_NO_ROOM, when Context suggests a limit: the same fix, by its button's words.
NOTE_ROOM_ALL = "{label} gives it room."
NOTE_ROOM_MORE = "{label} gives more skills room."
# The limit does not explain the list, so Kitden does not blame it.
NOTE_NOT_SENT = "Its description was not sent in your last chat."
NOTE_NAME_ONLY = "The agent sees the name, not when to use it."
NOTE_ONLY_ASKED = "The agent uses it only when you type its name."
NOTE_CODEX_OFF = "Off frees room, so long descriptions get cut less."
NOTE_CODEX_LONG = "Codex sends only the first 1,024 characters of a description."
NOTE_NOT_LISTED = "It was not in the list of your last chat."
# On a chat picked from the chat menu, these say "this chat".
THIS_CHAT = {
    NOTE_NOT_SENT: "Its description was not sent in this chat.",
    NOTE_NOT_LISTED: "It was not in the list of this chat.",
    TWO_LIMITS: "Two limits give the list of this chat, so Kitden shows no estimate.",
}
NOTE_NO_FILE = "Kitden cannot find its file, so it cannot tell if it was cut."
NOTE_NEWER = "Its plugin was updated after the chat; Kitden reads the new version."
NOTE_CHANGED = (
    "Its plugin was updated after the chat and its description changed, so Kitden cannot tell "
    "if it was cut."
)
# A Codex skill whose file in the chat is gone, read from the skill of its name Codex loads now.
NOTE_MOVED = "Its file moved after the chat; Kitden reads the new one."
NOTE_MOVED_CHANGED = (
    "Its file moved after the chat and its description changed, so Kitden cannot tell if it was "
    "cut."
)
# Codex's rule shows that a skill Kitden has no description of from the chat went whole.
NOTE_NO_FILE_WHOLE = "Kitden cannot find its file, but it was sent in full."
NOTE_CHANGED_WHOLE = "Its description changed after the chat; it was sent in full."
# "How this is counted".
# "{version}", "{when}" and "{surface}" each start with a space, or are "" when the log does not
# say.
HOW_CLAUDE_LIST = (
    "Last chat: the list Claude Code{version} sent{when}{surface}, read from its chat log."
)
HOW_CLAUDE_RULE = (
    "Estimates use the rule Kitden found in Claude Code 2.1.311: 1% of the window, at 3 "
    "characters per token for new models and 4 for older ones. Built-in skills always keep their "
    "description; of the rest, the most used in the last weeks go first. A newer Claude Code may "
    "count differently."
)
HOW_CLAUDE_CHECK = (
    "Before it shows an estimate, Kitden checks that the rule gives the same list as your last "
    "chat."
)
HOW_CLAUDE_CHECKED = "On Nov 7 the rule also matched two test chats with a smaller limit."
HOW_NOT_MATCHED = "This time it does not, so Kitden shows no estimate."
# The rule could not run: no limit known, or a size not known.
HOW_NOT_RUN = "This time Kitden could not run the check, so it shows no estimate."
HOW_TWO_LIMITS = "This time two limits give it, so the check cannot pick one."
HOW_CLAUDE_WINDOW = (
    "The chat log does not say the window. Only a {size} window gives this list, so Kitden "
    "shows it."
)
HOW_CLAUDE_SETTING = (
    "The limit is SLASH_COMMAND_TOOL_CHAR_BUDGET from your Claude Code settings. "
    "Kitden cannot see a value set in the shell."
)
HOW_CLAUDE_FRACTION = (
    "The limit is skillListingBudgetFraction in Claude Code's settings: {share} of the context "
    "window."
)
HOW_CLAUDE_CAP = (
    "A description is cut at skillListingMaxDescChars in Claude Code's settings: {n} characters."
)
HOW_CLAUDE_SHELL = "Kitden cannot see a limit set in the shell (SLASH_COMMAND_TOOL_CHAR_BUDGET)."
HOW_CLAUDE_SURFACE = "The list in the terminal can differ from the Claude app."

# Details' "Skill list limit" on the Context page (spec skill-list-limit, 2026-11-23): Claude
# Code's skillListingBudgetFraction, written in the user settings only. "Now" says where today's
# limit comes from: the default, or CLAUDE_SETTING / CODEX_SETTING. The bar says its size and share.
LIMIT_NOW_DEFAULT = "The default"
LIMIT_FITS_ALL = "{share}: all {n} skills fit"
# The largest share when none fits everything: what it still leaves with only a name.
LIMIT_FITS_SOME = "{share}: {short} of {n} skills still show only a name"
# The same by a count, which knows about how many and not which.
LIMIT_FITS_ABOUT = "{share}: about {short} of {n} skills still show only a name"
# Under the verdict, when no share fits everything and the built-in skills fill most of the list.
LIMIT_BUILT_IN_CAUSE = (
    "Claude Code's built-in skills always keep their description: they take {used} of the "
    "{limit} characters."
)
LIMIT_FITS_ONE = "{share}: the skill gets its description"
LIMIT_COST = "About {chars} more characters in every chat (about {tokens} tokens)"
LIMIT_SET = "Set to {share}"
LIMIT_BACK = "Back to {share}"
LIMIT_NOTE = (
    "Kitden writes it in your Claude Code user settings, for all projects. Start a new chat to "
    "see the new list."
)
# Quiet lines in Details when the suggestion is a count, not a rebuild of the chat's list.
LIMIT_COUNTED = (
    "Kitden could not rebuild this chat's list exactly, so it counts what all descriptions need."
)
LIMIT_COUNTED_ONE = (
    "{n} skill has no description Kitden can find; it is counted at the longest, {cap} characters."
)
LIMIT_COUNTED_MANY = (
    "{n} skills have no description Kitden can find; they are counted at the longest, {cap} "
    "characters."
)
LIMIT_EARLIER_ONE = (
    "{n} built-in skill has no file; its description is counted as an earlier chat sent it."
)
LIMIT_EARLIER_MANY = (
    "{n} built-in skills have no file; their descriptions are counted as an earlier chat sent them."
)
# Skills the next chat lists and the last chat did not: the limit has to hold them too.
LIMIT_ADDED_ONE = "{n} skill was not in this chat's list; it is counted too."
LIMIT_ADDED_MANY = "{n} skills were not in this chat's list; they are counted too."
LIMIT_KEEPS_CHOSEN = "Skills set to Name only stay as they are."
# Under the last chat's verdict when the share changed after that chat; an estimate follows.
LIMIT_CHANGED = (
    "The limit was changed after this chat: it is {share} now. Start a new chat to see the new "
    "list."
)
# The same when the skills now are not the ones that list was sent with; an estimate follows.
# By a count, when a settings file changed after the chat and the chat's own limit is not known.
SETTINGS_CHANGED = (
    "Your settings changed after this chat: the limit is {share} now. Start a new chat to see the "
    "new list."
)
SKILLS_CHANGED = (
    "Your skills changed after this list was sent. Start a new chat to see the new list."
)
# After SKILLS_CHANGED or LIMIT_CHANGED, when Kitden has no estimate for the setup now.
NOW_NO_LIMIT = "Kitden cannot estimate your next chat's list: it does not know its limit."
NOW_NO_RULE = (
    "Kitden cannot estimate your next chat's list: its copy of {client}'s rule does not give "
    "your last list, so it cannot tell what changes."
)
LIMIT_AND_SKILLS_CHANGED = (
    "The limit and your skills changed after this list was sent: the limit is {share} now. Start "
    "a new chat to see the new list."
)
# Codex: skills added after that list whose line Kitden cannot work out; said beside the estimates.
CODEX_NOT_COUNTED_ONE = (
    "Kitden cannot tell how Codex will list {names}, so its estimates leave this skill out."
)
CODEX_NOT_COUNTED_MANY = (
    "Kitden cannot tell how Codex will list {names}, so its estimates leave these skills out."
)
# Why Kitden does not offer a new limit; the sentence goes under "How this is counted".
LIMIT_NOT_FIXED = (
    "Kitden does not offer a new skill list limit: SLASH_COMMAND_TOOL_CHAR_BUDGET is set, and it "
    "wins. Kitden does not change env."
)
LIMIT_NOT_PROJECT = (
    "Kitden does not offer a new skill list limit: {file} sets it for this project, and that "
    "file wins."
)
LIMIT_NOT_ESTIMATED = (
    "Kitden does not offer a new skill list limit: there is no estimate for this chat, so it "
    "cannot tell what would fit."
)
# By a count: everything fits, yet the chat did not send it all.
LIMIT_NOT_WHY = (
    "Kitden does not offer a new skill list limit: by its count every description fits, so a "
    "higher limit may not help."
)
# The guide's reasons (docs/guide.md, "Check that your skills fit").
LIMIT_NOT_MORE = (
    "Kitden does not offer a new skill list limit: {top} gives no more skills a description than "
    "{now}. Set some skills to Name only or Off."
)
LIMIT_AT_MOST = (
    "Kitden does not offer a new skill list limit: it offers up to {most}, and {share} is set "
    "already. Set some skills to Name only or Off."
)
LIMIT_NAMES_FILL = (
    "Kitden does not offer a new skill list limit: even at {share} the names alone fill the "
    "list. Turn some skills off."
)
# The readout by the limit line while it is dragged: one place, its parts joined by " · "
# (spec limit-line-control), for example "1.5% · all 20 fit · about 650 more characters per chat".
LIMIT_STEP_NOW = "{share} now"
LIMIT_STEP_DEFAULT = "{share}, the default"
LIMIT_STEP_ALL = "all {n} fit"
LIMIT_STEP_SHORT = "{short} of {n} show only a name"
# A place a count cannot say more of: which descriptions it keeps is not known.
LIMIT_STEP_NOT_ALL = "not all fit"
# The same where a count expects about how many.
LIMIT_STEP_ABOUT = "about {short} of {n} show only a name"
LIMIT_STEP_MORE = "about {n} more {unit} per chat"
LIMIT_STEP_LESS = "about {n} fewer {unit} per chat"
# The same for Codex (`[skills] max_context_tokens` in config.toml), in tokens, its own unit.
CODEX_LIMIT_FITS = "{limit}: no description is cut and no skill is left out"
# The most Codex allows, when no limit fits every description but it leaves fewer skills out.
CODEX_LIMIT_SOME = "{limit}: {out} of {n} skills left out and {cut} cut short"
CODEX_LIMIT_NONE_OUT = "{limit}: no skill is left out, {cut} of {n} cut short"
CODEX_BARE_LIMIT_FITS = "{limit}: no skill is left out"
CODEX_BARE_LIMIT_SOME = "{limit}: {out} of {n} skills left out"
CODEX_LIMIT_COST = "About {tokens} more tokens in every chat"
CODEX_LIMIT_NOTE = (
    "Kitden writes it in your Codex settings, for all projects. Start a new chat to see the new "
    "list."
)
CODEX_LIMIT_BACK = "Back to the default"
CODEX_LIMIT_NOT_ENOUGH = (
    "Kitden does not offer a new skill list limit: even {n} tokens, the most Codex allows, would "
    "not fit every description. Turn some skills off."
)
CODEX_BARE_LIMIT_NOT_ENOUGH = (
    "Kitden does not offer a new skill list limit: even {n} tokens, the most Codex allows, would "
    "not fit every name. Turn some skills off."
)
CODEX_LIMIT_STEP_SHORT = "{short} of {n} cut short or left out"
CODEX_BARE_LIMIT_STEP_SHORT = "{short} of {n} left out"
TOKENS = "{n} tokens"
# A `skill.limit` row the server refuses.
LIMIT_CLAUDE_ONLY = "Kitden changes the skill list limit for Claude Code and Codex only."
CODEX_LIMIT_BAD = "Codex's skill list limit must be in steps of 500 tokens, up to 10,000."
LIMIT_BAD_SHARE = "The skill list limit must be one of the shares Kitden offers, or the default."
# The review's line for Claude Code after a `skill.limit` change.
LIMIT_AFTER = "Limit {share}"
LIMIT_AFTER_DEFAULT = "Limit {share}, the default"
CODEX_AFTER_DEFAULT = "Limit 2% of the window, the default"
HOW_CODEX_LIST = "Last chat: the list Codex{version} sent{when}, read from its chat log."
HOW_CODEX_RULE = (
    "Estimates follow Codex's source code: 2% of the window, at most 1,024 characters per "
    "description, about 4 bytes per token. Each entry also pays for its name and file path. When "
    "the list does not fit, Codex shares the room one character at a time across the skills."
)
HOW_CODEX_BARE_RULE = (
    "Estimates follow Codex's source code: 2% of the window, about 4 bytes per token. Each entry "
    "pays for its name and file path. When the list does not fit, Codex leaves skills out."
)
HOW_CODEX_CHECK = (
    "Before it shows an estimate, Kitden checks that the rule cuts the same skills as your last "
    "chat."
)
HOW_CODEX_BARE_CHECK = (
    "Before it shows an estimate, Kitden checks that the rule lists the same skills as your last "
    "chat."
)
HOW_CODEX_SAME = "It does: the same {n}."
HOW_CODEX_DOES = "It does."
HOW_CODEX_COUNTED = (
    "This time it does not, so Kitden counts your next chat with your skills as they are now."
)
# Codex, when the rule does not rebuild the last chat: the estimates are Kitden's count.
CODEX_COUNTED = (
    "Kitden could not rebuild your last Codex list, so this is its own count for your next chat, "
    "not checked against that list."
)
CODEX_LIMIT_COUNTED = (
    "Kitden could not rebuild this chat's list, so it counts with your skills as they are now, "
    "each description as its file has it. A skill whose file is gone counts as the chat sent it."
)
CODEX_BARE_LIMIT_COUNTED = (
    "Kitden could not rebuild this chat's list, so it counts with your skills as they are now."
)
# Codex with no window known and no limit set: no estimate and no limit line, said beside the bar.
CODEX_NO_WINDOW = (
    "Kitden cannot draw the limit line: it does not know the window of this chat's model. Start "
    "one new Codex chat and Kitden reads it."
)
HOW_CODEX_SETTING = "The limit is skills.max_context_tokens in Codex's config.toml."
HOW_CODEX_SIZES = (
    "Full sizes come from your skill files today. They may have changed since the chat{when}."
)
HOW_CODEX_BARE_SIZES = "Description sizes come from your skill files today."
HOW_CODEX_TOKENS = "Tokens here are Codex's own count, not exact model tokens."
HOW_CURSOR = (
    "Cursor does not publish a limit for this list, and Kitden found no log that shows what it "
    "sends. Checked 2026-11-06.",
    "Sizes and the Only when you ask setting come from your skill files.",
    "Cursor's own built-in skills are not counted.",
)
# Cursor loads plugins (Claude Code's too), but Kitden does not read their skills for Cursor.
CURSOR_PLUGINS = (
    "The skills inside its {n} plugin are not listed: Kitden does not read them for Cursor.",
    "The skills inside its {n} plugins are not listed: Kitden does not read them for Cursor.",
)
HOW_NO_CHAT = (
    "Kitden shows a result only after it reads a real chat log. Before that it shows the skills it "
    "finds on disk."
)
HOW_UNREADABLE = (
    "When the log format changes, Kitden stops showing results until it is updated. It never "
    "shows an old result as new."
)
HOW_NO_SKILLS = "Kitden looks in the same folders and plugins as {client}."

# `kitden scan`: each kind a client has, as "one" and "many", in the order the scan prints it.
SCAN_KINDS = {
    "plugin": ("plugin", "plugins"),
    "skill": ("skill", "skills"),
    "mcp_server": ("MCP server", "MCP servers"),
    "hook": ("hook", "hooks"),
    "instructions": ("instruction file", "instruction files"),
    "marketplace": ("marketplace", "marketplaces"),
}
# A found client's first line: its name and version. The version may not be known yet.
SCAN_FOUND = "{name} {version}"
SCAN_FOUND_NO_VERSION = "{name} (version unknown)"
# What a client has on this computer: the kinds that are not zero, or "nothing yet".
SCAN_HAVE = "On this computer: {have}"
SCAN_NONE = "nothing yet"
# Under that line when a chat's skill count is shown too. The two numbers differ: this one
# counts each skill Kitden finds for the client once by name, on or off, in the user's folders
# and in each project, as the Library lists them (a plugin's skills are in its plugin); the
# chat's list is the client's own, for one project, with skills Kitden does not count here
# (built into the client, or from a plugin, the Claude app or a Codex plugin).
SCAN_COUNT_NOTE = "A chat lists only one project's skills, and {client}'s own too."
# A client's status after its name, when it has no version line: plain words, not the ids of
# `scan --json`.
SCAN_STATUS = {
    "not_found": STATE_WORDS["missing"].lower(),
    "unreadable": "could not be read",
    "off": "turned off in Kitden",
}
# The Claude Desktop Code tab, under Claude Code: it loads what Claude Code loads, and the MCP
# servers of the Claude Desktop app's own settings file.
SCAN_DESKTOP = "Only in the Claude Desktop app (Code tab, {version}): MCP servers: {n}"
# After the clients: the skills the last chat cut, the findings, and where to go next. Lines
# wrap at 80 columns; "+N more" and a command to copy stay on one line.
SCAN_MORE = "+{n} more"
# Under the names of the skills that did not fit, when the last chat was in another folder than
# the one scanned.
SCAN_CHAT_FOLDER = "That chat was in {folder}."
SCAN_LOADS = "{client} loads {kind} '{name}' {times}"


def times(n: int) -> str:
    """How many times a client loads one thing, the same words wherever copies are counted."""
    return "twice" if n == 2 else f"{n} times"


# The warnings, the first few in words: the page folds them into its cards, so no count here.
SCAN_WARNINGS = "Needs attention: {said}."
# The notes are the findings that need no fix (severity info).
SCAN_NOTES = "{n} {notes} (nothing to fix): {command}"
# After a line that names a fix for the skills: "4 other notes (nothing to fix)".
SCAN_OTHER = "other {notes}"
SCAN_SEE = "See: {command}"
SCAN_FINDINGS = "{kitden} show findings"
# The notes are listed on the page; `kitden show findings` gives a summary of them.
SCAN_PAGE = "{kitden} open"
SCAN_READ_ONLY = "Your agents' settings were not changed: scan only reads them."
# The last line: skills that did not fit; else a warning or a file that could not be read; else
# nothing wrong.
# The fix Context names: its suggested limit ("Set to 1.1% for Claude Code"); else what its
# reason says.
SCAN_FIX_LIMIT = "To make the skills fit, open Context and press {fixes}: {kitden} open"
SCAN_FIX_ONE = "{label} for {client}"
SCAN_FIX_SKILLS = "To make the skills fit, set some skills to Name only or Off: {kitden} open"
# A limit that leaves some skills with only a name, or no room even for more: no promise of "fit".
SCAN_FIX_MORE = "To give more skills a description, open Context and press {fixes}: {kitden} open"
SCAN_FIX_OFF = "To make room in the skill list, turn some skills off: {kitden} open"
SCAN_FIX = "To fix the warnings: {kitden} open"
SCAN_FIX_UNREAD = (
    "To fix the file Kitden could not read: {kitden} open",
    "To fix the files Kitden could not read: {kitden} open",
)
SCAN_OPEN = "To see or change it: {kitden} open"
# `{kitden}` above: how to run Kitden again. Under uvx no `kitden` command is left, so the line
# that ran it (README).
UVX_KITDEN = "uvx --python 3.13 kitden"
# Add on "Let agents read this setup" with no installed `kitden` (after uvx alone): a client
# could not start a copy in uv's cache once uv cleans it, so nothing is written.
INSTALL_FIRST = (
    "A client needs an installed kitden command. Install Kitden first: "
    "uv tool install --python 3.13 kitden"
)

# Two chats compared (views/chat_compare.py). How a chat's list showed a skill: the five words of
# plan E's evidence table.
SEEN_FULL = "Full description"
SEEN_NAME_ONLY = "Name only"
SEEN_SHORTENED = "Shortened"
SEEN_NOT_LISTED = "Not listed"
SEEN_UNKNOWN = "Unknown"
# Why a skill's side is Unknown. Fixed words: no id, path or log text goes in them.
UNKNOWN_NO_FILE = "No file to check"
UNKNOWN_FILE_CHANGED = "File changed since"
UNKNOWN_SHORTER = "Shorter than the file"
UNKNOWN_OTHER_TEXT = "Not the file's text"
UNKNOWN_NO_DESCRIPTION = "No description in the file"
UNKNOWN_LIST_INCOMPLETE = "List may be incomplete"
UNKNOWN_REPEATED = "Listed more than once"
UNKNOWN_NO_MATCH = "Cannot be matched"
UNKNOWN_SOURCE_CHANGED = "Other file"
# Why two chats cannot be compared.
PAIR_SAME_CHAT = "Same chat twice"
PAIR_NOT_READ = "Kitden does not read this client's chats"
PAIR_CLIENT_OFF = "Client off or not found"
PAIR_UNKNOWN_PROJECT = "Unknown project"
PAIR_NO_CHAT = "Chat not found in this project"
PAIR_FOLDERS = "Chat ran in more than one folder"
# A compare request with a field missing, repeated, empty or not an id.
COMPARE_REFUSED = "Kitden cannot read this request."
# Why one later chat cannot be checked for a change (Check a new chat, plan F); with the
# `PAIR_*` words above where they are true.
CHECK_NOT_IN_PLACE = "Change not in place"
CHECK_NOT_OFFERED = "No chat check for this change"
CHECK_OTHER_CLIENT = "Change does not reach this client"
CHECK_NOT_THIS_PROJECT = "Change does not reach this project"
CHECK_OTHER_PROJECT = "Change made in another project"
CHECK_NO_LIST = "No skill list Kitden can read"
CHECK_NO_NEW_LIST = "No skill list since the change"
