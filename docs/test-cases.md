# Test cases

What on the page tests cover, what runs where, and what to check by hand before a release.
How to write and run tests: [Developing Kitden](development.md).

Each row says what covers it:

- **A test file** (`test_flows.py`): a browser test in `tests/browser/` that does it as a user
  does, on a sandbox sample, with no network and no real client. Browser tests run every night,
  not on pull requests. A path such as `tests/unit/…` or `tests/contract/…` is a unit or contract
  test where that is the real proof.
- **Check N**: one of the [checks against the real clients](#checks-against-the-real-clients).
- **By hand: H\<n\>**: no runner can do it; the [hand case](#by-hand) gives the steps.
- **No test**: no browser test found. Unit tests or the page's Node tests may cover a part of it.

## Overview

| What the page does | Covered by |
| --- | --- |
| The page opens on the sample and shows the setup | `test_flows.py` |
| The most costly card comes first: the skill list card with its fix; four or more copy cards fold into one row; the unreadable-file card names its project and has **Copy path** | `test_worst_first.py` |
| The first line counts the cards it shows | `test_context_counts.py` |
| **Keep one…** opens the skill with its copies named; **Keep this one…** goes through preview, Apply and Undo; the Library counts the copies as the Overview does | `test_numbers.py` |
| **Keep this one…** shows only in the plain case: not for a plugin's or a project's copy, nor where a Codex `[[skills.config]]` names a copy; the review names projects left without the skill | `test_keep_plain.py`, `test_last_tails.py` |
| A copies card for a skill a plugin also has opens the skill's own Details | `test_context_counts.py` |
| After Apply, the skill list card says a new chat shows the new list | `test_context_numbers.py` |
| Codex at its top limit: the card says Context's own sentence | `test_codex_top_limit.py` |
| An agent's chat is said on the Overview too; picking another chat on Context leaves the Overview on the default | `test_chat_choice.py`, `test_chat_menu.py` |
| The browser's Back to the first page opens the Overview | `test_back.py` |
| **Can improve**: the "servers can move" card and **Open in Gateway** | No test |
| **Connect** on a card for a client the gateway does not reach | No test |
| **Show N notes (nothing to fix)** | No test |
| **Your setup** map: pointing at a card shows it there | No test |

## Every page

| What the page does | Covered by |
| --- | --- |
| The top bar: search box and project switch keep their room, also at 800 px | `test_top_bar.py` |
| The menu as a row at 800 px: the mark stays on its link when the Overview count changes; the icons are spaced evenly | `test_rail_row.py` |
| One search box finds a server from the Overview and opens the Gateway | `test_worst_first.py` |
| A page change fades the old page at its own size; with reduced motion it draws at once | `test_page_change.py` |
| Open Details survive a rescan the page did by itself: a moved copy, a gone item, focus and scroll, a waiting change, open folds | `test_live_details.py` |
| Escape gives focus back to the right row in the Library List | `test_lighter_page.py` |
| One state on every tab: Library, Gateway and Context say the same of one thing; a waiting change is marked **in preview** wherever it shows | `test_one_state.py` |
| The Project menu: worktrees under their checkout, gone folders left out, **Other folders** | No test |
| **Clients**: turn a client off and on | No test |

## Library

| What the page does | Covered by |
| --- | --- |
| A skill has one Details panel, the same on Context and in the Library | `test_one_panel.py` |
| The same switch for a skill, a plugin and a server in the Library, on Context and on the Gateway; where a client has no switch, the page says so; hooks are only shown | `test_same_actions.py` |
| **Name only** set in a project's local file says so in the Library | `test_one_state.py` |
| Plugins of the Claude account: their group, Details, switch with Apply and Undo | `test_account_plugins.py` |
| A Codex skill inside another skill's folder has a row of its own | `test_codex_nested.py` |
| Map stacks: a selected or pointed client lights only its own cards; stacks beside a page stay apart | `test_map_stacks.py` |
| Add a skill from a catalog to Claude Code, then remove it | `test_catalog_skill.py` |
| Add a plugin (Apply, Undo); remove one Claude Code has | `test_plugins.py` |
| A plugin's Details say what it takes of the skill list and open its group on Context | `test_context_groups.py` |
| **List → Differences** | No test |
| **+** in a client's column, and **Add missing plugins and skills…** | Page: No test. The change: check 13 |
| **Add to this project…** | Page: No test. The change: check 12 |
| **+ Add → On this computer → Add a marketplace…** | No test |
| The map link's **×** | No test |
| Unknown cells and the faint **—** say why | No test |
| What your organization turns off in Claude Code shows **Off** with its reason and no switch | No test |

## Context

| What the page does | Covered by |
| --- | --- |
| The last chat: what it loaded on a 200K window and which skills were cut; Codex had room | `test_context.py` |
| A project with no chat of its own shows the last chat there is, with that project's states | `test_context.py`, `test_last_tails.py` |
| An agent's chat is said so; **All projects** still shows yours | `test_chat_choice.py` |
| The chat menu: pick a chat, go back; Escape, Back and reload keep the pick; client or project change drops it; a stale id shows the default | `test_chat_menu.py` |
| The window card's label: a worktree's chat is its project's; a long label ends in "…" | `test_chat_label.py` |
| The right numbers: removed skills leave the count, two skills of one name stay apart, a large setup gets the largest share, Codex reasons | `test_context_numbers.py` |
| **Off** names a project only when that project set it; a skill with no record of use says **not used** | `test_context_counts.py` |
| Groups by source: a plugin turned off from its header counts at once; headers open with mouse and keyboard | `test_context_groups.py` |
| The verdict's count opens the groups of its skills and focuses the first | `test_verdict_link.py` |
| Pick several skills (Cmd/Ctrl-click, Shift-click, drag, Shift+Space); **Turn off** is one Apply and one Undo | `test_context_pick.py` |
| A plugin turned off from Context counts in the verdict and on the limit line; after Apply its skills are off at once | `test_context_off.py` |
| Skills changed after the chat: the estimate in words, bar and boxes, in Claude Code and Codex | `test_context_now.py` |
| The limit line: flag, Details, **Set to …**, drag, keys, reduced motion, 800 px, Apply and Undo; Codex by 500 tokens | `test_limit_line.py` |
| The limit line counts the changes waiting in the preview | `test_context_now.py`, `test_context_off.py` |
| Codex's top limit (10,000 tokens): one window, one sentence | `test_codex_top_limit.py` |
| A Codex skill inside another skill's folder has a switch | `test_codex_nested.py` |
| Cursor says why its plugins' skills are not listed | `test_one_state.py` |
| Claude Code and Codex follow the limit Kitden writes | By hand: H8 |
| **How this is counted** | No test |

## Gateway

| What the page does | Covered by |
| --- | --- |
| **Set up…** on a home with no gateway adds Kitden's entry to Claude Code | `test_gateway_setup.py` |
| Drag a server onto the gateway, Apply, Undo from the toast | `test_map_drag.py` (check 24) |
| **Move all N…** moves every server that can move | `test_move_all.py` |
| **Move in…** on the Gateway List is marked in preview | `test_one_state.py` |
| Remove a server's direct entry | `test_remove_server.py` |
| **Add to Cursor…** and **Add to Codex…** keep a `${VAR}` header as a variable | `test_add_server.py` (part of check 11) |
| Pick tools in a server's Details (Cmd/Ctrl-click, drag); no row moves | `test_gateway_pick.py` |
| A Codex server that is off shows **Off** and turns on | `test_same_actions.py` |
| A client lights only its own servers on the outside stack | `test_map_stacks.py` |
| A tool turned off for a project; strict mode; an open session refused | Checks 2 to 7. A new session: By hand: H1, H2, H3, H4 |
| A token goes to the Keychain or keyring; **Move secrets to the Keychain…** | Checks 17 to 21 |
| Pick several servers with a band or Shift-click and drag them in | No test |
| A tool's call count in its Details | No test |
| **Sign in** for a server | No test |
| **Needs key** and **Add access…** | No test |
| A different server of the same name is refused | No test |

## Catalog and sources

| What the page does | Covered by |
| --- | --- |
| Search a catalog, **Show 5 more**, open an item's details; the network guard is on | `test_catalog_search.py` |
| **Read more** shows a long description once | `test_catalog_skill.py` |
| Add a GitHub source: listed, searched, kept | `test_add_source.py` |

## The tray, Apply and Undo

| What the page does | Covered by |
| --- | --- |
| A preview writes nothing; Apply writes and says so; Undo puts the file back | `test_flows.py` |
| Two changes in the tray, **Apply all** | `test_apply_all.py` |
| Undo, then **Redo…** from Changes | `test_redo.py` |
| Settings changed under a preview: **Preview again**, Cancel writes nothing | `test_preview_drift.py` (check 23) |
| After a restart: Apply on a gone preview changes nothing; a new link says the old one expired | `test_gone_preview.py` |
| The restart strip: **Done** hides it; one got before stays hidden | `test_restart_strip.py` |
| Removing a skill's folder names the projects left without it and the skills inside it | `test_keep_plain.py`, `test_codex_nested.py` |
| **Apply all** fails: the tray names the change and every file is put back | No test |
| Undo stops when it would overwrite newer edits | No test |
| **See it on the map** from Changes | No test |
| An app writes a removed server back: the review warns | No test |
| Reload or close with a waiting preview: the browser asks first | No test |

## Update and agents

| What the page does | Covered by |
| --- | --- |
| Update to a new version: asks first, shows the steps, reloads on the new version | `test_update.py`. The real hand-over to a new process: unit tests only (see the test's docstring) |
| **Let agents read this setup**: Add and Remove say all they do; an added entry can be removed | `test_agents_page.py` |

Not about the page: `test_recorder.py` checks how the README recorder films the page.

## What runs where

| Kind | Runs | Command |
| --- | --- | --- |
| Unit and other tests (everything but contract and browser) | Every pull request and push to `main` (`release.yml`, macOS and Ubuntu); every night on four systems and two Pythons (`nightly.yml`, `systems`); daily on the newest dependencies (`latest-deps.yml`) | `uv run pytest -q` |
| The page's Node tests | Every pull request; every night | `node --test tests/frontend/*.test.mjs` |
| Contract tests against the real clients, no account | Every night against the newest Claude Code and Codex, macOS and Ubuntu (`clients`) | `uv run pytest -m contract` |
| Browser tests | Every night: Chromium (`browser`), then Chrome, Firefox and WebKit (`engines`) | `uv run --with playwright==1.64.1 python -m pytest -m browser -q` |
| The real keyring round trip (`tests/unit/test_real_keyring.py`) | Every pull request and every night, Ubuntu only | CI only |
| The real Keychain and keyring, checks 17 to 21 (`tests/unit/test_real_secrets.py`) | Every night only (`systems`), with a keychain made for the run | CI only; skipped on your computer |

### Not run by itself

- **Tests marked `signed_in`** need a signed-in client. The nightly leaves them out. None are
  marked today. Run: `uv run pytest -m signed_in`.
- **Tests set aside** in `tests/set-aside.txt` (none today). The normal run leaves them out;
  the nightly runs them last and never fails on them. A set-aside browser test runs nowhere.
  Run: `uv run pytest -q --set-aside=run <test>`.
- **Browser tests** never run on a pull request. Run them before a pull request that changes
  the page.

## Checks against the real clients

"Test" means tests do the check; where they prove only part of it, the row says what is left.
"Signed-in client" needs a client that is signed in, which no runner has, so a hand case does
the rest. A stand-in session is `kitden mcp` started as the client starts it, with the client's
signal, but not the client's own session.

| # | Check | Done by | Proof |
|---|---|---|---|
| 1 | Move a server into the gateway; set up the `kitden` entry | test | `tests/contract/test_gateway_session.py::test_a_moved_server_is_what_each_client_lists_and_its_tools_come_through`, with the real `claude` and `codex` |
| 2 | Turn one tool off for the test project | test | `tests/contract/test_gateway_session.py::test_a_tool_off_for_the_project_is_gone_there_and_stays_elsewhere` |
| 3 | A new session there: the tool is gone, the others stay | signed-in client | By hand: H1, H2. Kitden's side: `tests/contract/test_gateway_session.py::test_a_tool_off_for_the_project_is_gone_there_and_stays_elsewhere`, with a stand-in session for each client |
| 4 | Undo the switch and the move; the server is direct again | test | The move: `tests/contract/test_gateway_session.py::test_undo_puts_every_file_back_and_the_clients_list_the_server_again`. A tool off for one project, `gateway.json` as before: `tests/unit/test_local_gateway_views.py::test_a_rule_change_previews_applies_and_undoes` |
| 5 | Strict mode (**Turn strict mode on…**): a new session offers only the tools that are on | signed-in client | By hand: H3. Kitden's side: `tests/contract/test_gateway_session.py::test_strict_mode_offers_only_the_tools_set_on`, with a stand-in session for each client |
| 6 | An open session is refused a tool turned off, and gets it back | signed-in client | By hand: H4. Kitden's side: `tests/contract/test_gateway_session.py::test_an_open_session_is_refused_a_tool_turned_off_and_gets_it_back`, with a stand-in session for Claude Code |
| 7 | Undo the switches and the move | test | The move: `tests/contract/test_gateway_session.py::test_undo_puts_every_file_back_and_the_clients_list_the_server_again`. A tool off for all projects: `tests/contract/test_gateway_session.py::test_an_open_session_is_refused_a_tool_turned_off_and_gets_it_back`. Strict mode: `tests/unit/test_api_changes.py::test_gateway_strict_previews_applies_and_undoes` |
| 8 | Remove a plugin in Claude Code, then in Codex; Undo | test | `tests/contract/test_manage_items.py::test_a_removed_plugin_leaves_the_clients_list_and_undo_brings_it_back`, in both. Not tested: a new session (it reads the client's plugin list) |
| 9 | Remove a skill; Undo: its folder is back | test | `tests/unit/test_remove_skill.py::test_removing_a_skill_backs_it_up_and_undo_copies_it_back`; a client loads a skill only from its folder |
| 10 | **Put back in \<client\>…** a held server, remove it from the gateway | test | `tests/contract/test_gateway_session.py::test_a_server_put_back_and_removed_from_the_gateway`: it reads `claude mcp get` and an open session's refused call. Not tested: a new session reaching the server directly |
| 11 | **+ Add** a server with a `${VAR}` header into Cursor and Codex; a new session reaches it | signed-in client | By hand: H5, H6. Codex lists the entry with the variable, not its value: `tests/contract/test_manage_items.py::test_a_server_with_a_variable_header_is_listed_by_codex_with_the_variable`. The page writes the variable: `tests/browser/test_add_server.py::test_a_server_added_to_codex_keeps_its_variable`. Cursor: the Cursor row below. Not tested: a session reaching the server |
| 12 | **Add to this project…** a skill and a plugin; only that folder has them | test | A Claude Code plugin: `tests/contract/test_manage_items.py::test_add_to_this_project_shows_in_that_folder_only`. The skill goes into that project's folder, shows for it only, Undo removes it: `tests/unit/test_project_add.py::test_a_skill_goes_into_the_project_folder`. Not tested: a new session (it reads the client's plugin list) |
| 13 | **Add missing plugins and skills…**, Apply, Undo | test | A plugin and a server into Codex: `tests/contract/test_manage_items.py::test_add_missing_adds_a_plugin_and_a_server_together_and_undo_removes_both`. A skill into Codex's project folder and a server into Claude Code, Undo puts every file back: `tests/unit/test_align.py::test_add_missing_is_one_change_and_undo_takes_it_all_back`. Not tested: a plugin or a skill added into Claude Code |
| 14 | Remove a plugin that is off; Undo: back and still off | test | `tests/contract/test_manage_items.py::test_a_removed_off_plugin_comes_back_off`, in Claude Code and Codex. Not tested: a new session (it reads the client's plugin list) |
| 15 | Remove a plugin that is on for one project only | test | `tests/contract/test_manage_items.py::test_a_project_only_plugin_is_uninstalled_in_its_project`. Not tested: a new session (it reads the client's plugin list) |
| 16 | Codex: remove a plugin, Undo; add a plugin and a server together, Undo | test | `tests/contract/test_manage_items.py::test_codex_remove_deletes_the_plugins_table_and_add_writes_it_back`; `tests/contract/test_manage_items.py::test_add_missing_adds_a_plugin_and_a_server_together_and_undo_removes_both` |
| 17 | A token moved in becomes a Keychain item; `gateway.json` holds a reference | test | `tests/unit/test_real_secrets.py::test_a_move_stores_the_token_and_leaves_a_reference`, real Keychain and real keyring |
| 18 | A new session: the server's tools work | test | `tests/unit/test_real_secrets.py::test_a_session_gets_the_secret_from_the_real_store`, a stand-in session with the real Keychain and keyring |
| 19 | Undo the move: the Keychain item is gone | test | `tests/unit/test_real_secrets.py::test_undo_of_the_move_removes_the_item` |
| 20 | **Move secrets to the Keychain…** moves a plain token | test | `tests/unit/test_real_secrets.py::test_a_plain_token_in_gateway_json_moves_to_the_keychain` |
| 21 | `security` facts: any value comes back whole, a long one is refused | test | On macOS runners: `tests/unit/test_real_secrets.py::test_a_missing_item_ends_with_44`, `tests/unit/test_real_secrets.py::test_a_value_with_quotes_and_spaces_comes_back_unchanged`, `tests/unit/test_real_secrets.py::test_a_value_with_a_quote_comes_back_unchanged` (`a"b`), `tests/unit/test_real_secrets.py::test_a_value_with_a_backslash_comes_back_unchanged` (`a\b`), `tests/unit/test_real_secrets.py::test_an_account_with_a_space_is_quoted_on_the_security_line`, `tests/unit/test_real_secrets.py::test_a_value_in_other_alphabets_comes_back_unchanged`, `tests/unit/test_real_secrets.py::test_a_value_with_no_ascii_letter_comes_back_unchanged`, `tests/unit/test_real_secrets.py::test_a_4_kb_value_comes_back_unchanged` (it checks the refusal). The edge: `tests/unit/test_real_secrets.py::test_the_longest_value_that_fits_comes_back_whole`, `tests/unit/test_real_secrets.py::test_one_byte_more_is_refused_and_nothing_is_stored`. With a stand-in `security`, the move is refused at preview and the files are unchanged: `tests/unit/test_local_gateway_move.py::test_a_secret_too_long_for_the_keychain_is_refused_at_preview`. On Linux the same values, 4 KB too, come back whole |
| 22 | With Claude Code open, put back a server with a token; the entry stays | signed-in client | By hand: H7. Part of it: `tests/contract/test_manage_items.py::test_an_entry_kitden_wrote_itself_survives_the_clients_own_write`: **+ Add** of a server with a token into Claude Code writes `~/.claude.json`, the entry outlives `claude mcp add-json` rewriting the file, and Undo keeps the rest. Not tested: **Put back** with Claude Code open |
| 23 | Settings change under an open preview: **Preview again**, Cancel | test | `tests/browser/test_preview_drift.py::test_settings_changed_under_a_preview_ask_for_a_new_one_and_cancel_writes_nothing`; it writes the settings file as Claude Code would, and does not run Claude Code |
| 24 | Drag a server onto the gateway on the map, Apply, Undo from the toast | test | `tests/browser/test_map_drag.py::test_a_server_dragged_onto_the_gateway_is_moved_and_undo_from_the_toast_moves_it_back`. Not tested: a new session reaching the server through the gateway (check 3) |
| — | Linux: 17 to 19 on an Ubuntu desktop | test | The tests of 17 to 19 on Ubuntu x64 and ARM, nightly job `systems`. A keyring that is down: `tests/unit/test_local_gateway_move.py::test_on_linux_a_keyring_that_is_down_refuses_the_review`, with a stand-in `secret-tool`: the move is refused at preview with "Kitden could not reach the keyring." and the files are unchanged. Not tested against Ubuntu's own keyring |
| — | Cursor: **+ Add to Cursor…** a server with a `${VAR}` header from Claude Code | test | `tests/browser/test_add_server.py::test_a_server_added_to_cursor_keeps_its_variable`: the entry keeps the variable, as `${env:KITDEN_TEST_TOKEN}`. Not tested: a new chat in Cursor reaching the server, **Add missing plugins and skills…** into Cursor, and Undo (H5) |

Not covered by a test or a hand case yet:

- A new session after a plugin is removed, brought back or added to a project (checks 8, 12, 14,
  15).
- A new session after a server is put back (check 10).
- A plugin or a skill that **Add missing plugins and skills…** adds into Claude Code (check 13).

The Keychain is not fully proven. On macOS a secret longer than about 1,970 bytes cannot be
stored, because `security` cuts a `-i` line longer than 4,095 bytes (seen 2026-11-15 on a GitHub
macOS runner). Kitden refuses it before it writes anything, with "The secret \<server\>/\<key\> is
too long for the Keychain: …", and the item that was there stays as it was. Kitden reads
`find-generic-password -g`, whose `0x` form tells a value's hex from the value, so a secret in any
characters comes back whole. The limit holds for an OAuth sign-in too, which keeps its tokens and
its client in one item; a token in a header is the way out where the server takes one. Linux has
no such limit. Check 18 runs with a stand-in session and a keychain made for the run, which never
asks for a password: a gateway started by a real client and reading the login Keychain is not
tested.

## By hand

Do each case on a test project: a throwaway folder, never your own project. Open it once in the
client first, so that it shows in the page's project list. For Cursor, use the Cursor IDE: it
names the project to the gateway, and Cursor's command line does not (checked 2026-10-21).
H1 and H5 stay by hand for good: Cursor needs its window and an account, which no runner has
(checked 2026-11-14). The others wait for a planned nightly run with a signed-in client.

Which cases a release needs is in
[Check before a release](development.md#check-before-a-release).

### H1. A tool turned off, in Cursor

Needs: the Cursor IDE, signed in; the test project; a server with a few tools.

1. On the Gateway, move the server into the gateway. Apply.
2. In the server's Details, turn one tool off for the test project. Apply.
3. In the Cursor IDE, open the test project and start a new chat.
4. Ask the agent which tools it has from that server.
5. Undo the switch and the move from Changes.

Expected: the new chat has no turned-off tool and has the others. After Undo the server is
direct again.

### H2. A tool turned off, in a new session

Needs: Claude Code and Codex, signed in; the test project; a server with a few tools.

1. Move the server into the gateway. Apply.
2. Turn one tool off for the test project. Apply.
3. In the test project, start a new session in Claude Code, then in Codex.
4. Ask each agent which tools it has from that server.

Expected: in each, the turned-off tool is gone and the others are there.

### H3. Strict mode

Needs: as H2, with the server in the gateway from H2. Do H2, H3 and H4 in a row.

1. In the server's Details, **More → Turn strict mode on…**. Apply.
2. Turn one tool off. Apply.
3. Start a new session in Claude Code, then in Codex, in the test project.

Expected: each session offers only the tools that are on.

### H4. An open session

Needs: as H3.

1. Open a session in Claude Code in the test project and call a tool of the server once.
2. On the page, turn that tool off. Apply.
3. In the same session, call the tool again.
4. Turn the tool on again. Apply.
5. Call it again in the same session.
6. Repeat 1 to 5 in Codex.
7. Undo the switches and the move.

Expected: step 3 is refused with "\<name\> is turned off in Kitden."; step 5 works. After Undo the
server is direct again.

### H5. A server and missing items, in Cursor

Needs: the Cursor IDE, signed in; Claude Code with a server whose header reads a `${VAR}`; that
variable set where Cursor starts; the test project.

1. **+ Add to Cursor…** that server. Apply.
2. In the Cursor IDE, start a new chat in the test project and call the server.
3. In the Library List, **Add missing plugins and skills…** into Cursor. Apply.
4. Start a new chat in Cursor.
5. Undo both from Changes.

Expected: step 2 reaches the server. Step 4 shows the added plugins and skills. After Undo they
are gone.

### H6. A server with a variable, in Codex

Needs: Codex, signed in; Claude Code with a server whose header reads a `${VAR}`; that variable
set where Codex starts.

1. **+ Add** the server into Codex. Apply.
2. Start a new Codex session and call the server.
3. Undo.

Expected: the session reaches the server.

### H7. Put back with Claude Code open

Needs: Claude Code, signed in and open; a server in the gateway that has a token.

1. In the server's Details, **Put back in Claude Code…**. Apply.
2. Use Claude Code for a minute.
3. Check the entry is still in `~/.claude.json`.
4. Start a new session and call the server.
5. Undo.

Expected: the entry stays, and the new session has the server. After Undo the entry is gone and
the rest of `~/.claude.json` is kept.

### H8. The skill list limit on a real chat

Needs: Claude Code and Codex, signed in; a setup whose last chat on Context shows some skills
with only a name, or cut short.

1. On Context, pick Claude Code and set the limit on the limit line (or **Set to …**). Apply.
2. Start a new Claude Code chat and send one message.
3. Open Context again and read that chat.
4. Undo the limit from Changes.
5. Do 1 to 4 for Codex (restart Codex after Apply).

Expected: the new chat's list on Context matches Kitden's estimate from step 1 (how many skills
show only a name, or are cut). Kitden writes `skillListingBudgetFraction` for Claude Code and
`[skills] max_context_tokens` for Codex; this case has never been done. After Undo the key is
gone.
