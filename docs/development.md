# Developing Kitden

## Develop

```bash
uv sync
uv run pytest -q
```

`uv tool install --reinstall .` gives you the `kitden` command from this folder. Contract tests
against the real clients run in sandbox homes: `uv run pytest -m contract`. Each client gets a
sandbox home, so your real settings files are never read or changed. But on a machine where you
are signed in, a real client can still find your account in the system's keychain and run as
you, and `ssh` still uses your real keys. The test keeps nothing of that: a saved copy holds only
the parts Kitden reads. Every night the contract tests also run against the newest Claude Code
and Codex, with no account (`.github/workflows/nightly.yml`, job `clients`);
`-m "contract and not signed_in"` is what runs there. The job installs the clients with the
vendors' own installers. Tests marked `signed_in` need a signed-in client. Tests can build a
sample home with `kitden.demo.build_demo_home(root, size)`. In the medium and large samples
`code-review` is a public copy (`examples/skills/code-review`), with the records a catalog add
keeps, so a Kit can name it.

Browser tests (`tests/browser/`) open the page on the demo sample in a real browser and do
its main features as a user does ([what they cover](test-cases.md)). An error in the browser
console fails them, so they catch a break of the page's Content-Security-Policy. Playwright is
not a project dependency, so these tests are not in the default run. Run them with:

```bash
uv run --with playwright==1.64.1 python -m playwright install chromium
uv run --with playwright==1.64.1 python -m pytest -m browser -q
```

Use `python -m pytest`, not `pytest`: `uv run --with` can start the project's own pytest,
which has no Playwright, and then every browser test skips. The tests run in Playwright's
Chromium; the nightly runs them in Chrome, the same engine. `KITDEN_BROWSER=firefox` or
`KITDEN_BROWSER=webkit` runs them in that engine (install it first, as above, with `firefox`
or `webkit`), and `KITDEN_BROWSER_CHANNEL=chrome` in the Google Chrome installed on the
computer. Another value stops the run. One engine per run, so a test's name is the same in every engine.

Built with Python 3.13+, uv, Starlette and the official MCP SDK. The page is plain ES modules
and one CSS file under `src/kitden/web/static/`, with a strict Content-Security-Policy: no
framework, no bundler, nothing loaded from another site. How it looks and moves:
[design.md](design.md).

| Folder | What |
| --- | --- |
| `src/kitden/clients/` | Reading and changing each client: Claude Code, Codex, Cursor |
| `src/kitden/changes/` | Preview, Apply with backup, verify, Undo |
| `src/kitden/views/` | What the page and the MCP server show |
| `src/kitden/local_gateway/` | The Kitden gateway: settings and rules, project finding, the proxy inside `kitden mcp` |
| `src/kitden/demo/` | Sample setups for `kitden demo` and the tests, and the demo's stand-ins |
| `src/kitden/web/` | The local page |
| `plugins/kitden/` | The plugin for Claude Code and Codex |

## Tests that fail by chance

When a test fails by chance, set it aside: add its line to `tests/set-aside.txt`, as pytest
names it in its FAILED line (with the `[…]` part of a parametrized test), then two spaces, `#`,
the date and the reason:

```text
tests/unit/test_watch.py::test_x  # 2026-11-20 gave up waiting on macos-15-intel
```

The normal run leaves it out. It runs only in the nightly run's last step
(`uv run pytest -q --set-aside=only`), which never fails the job. Delete the line to take the
test back. The desk shows how many tests are set aside. To run a set-aside test by hand, add
`--set-aside=run`; without it pytest leaves the test out and runs nothing.
A browser test that is set aside runs nowhere at night: that step leaves browser tests out.
Open an issue to bring it back when you set one aside.

Before you set a browser test aside, look at what happened: a failed browser test in the nightly
run leaves a Playwright trace of its tabs (the run's `traces-…` artifact, kept 7 days). Open it
with `uv run --with playwright==1.64.1 playwright show-trace <file>.zip`. Set
`KITDEN_TRACE_DIR=<folder>` to keep the traces of a local run too.
Contract tests are never listed there: fix them, or mark them `signed_in` when they need an
account.

## Browser tests

A browser test does a main feature of the page as a user does, on a sandbox sample, with no
network and no real client. Each starts from a fresh page and needs no other test.
[Test cases](test-cases.md) says what each test does, step by step, and marks what has no test
yet; give a new test its case there (a unit test checks that every browser test is named).

`test_catalog_search.py`, `test_add_source.py`, `test_catalog_skill.py` and `test_update.py`
use the `sample` fixture: the demo's sample, not in demo mode, with the stand-ins of
`tests/offline.py` and the network guard on, so a test that tries to go online from the test
process fails. The guard cannot see an MCP server's own program, so the sample starts none and
refuses a move into the gateway.

Before its pull request, a new browser test passes 10 runs in a row in every engine you have,
then the whole browser set passes once in each engine.

## Pull request screenshots

A visible change has before/after pictures in light and dark. Name them in table order
(`01-before-light.png`, `02-after-light.png`, `03-before-dark.png`, `04-after-dark.png`), put
them in one folder, then run:

```bash
uv run python scripts/pr_screenshots.py --upload <folder>
```

It attaches the pictures to the pull request's description, puts them in a Before/After table
above the checklist and ticks the screenshot box. A number after the command names another pull
request than the current branch's. Pictures dropped into the description by hand work too: then
run it without `--upload`.

## Commands

| Command | What it does |
| --- | --- |
| `kitden` / `kitden open` | Opens the page; it stops 10 minutes after its last tab closes |
| `kitden serve` | Runs the page in the terminal until Ctrl+C |
| `kitden demo [--size small\|medium\|large]` | Opens the page on a sample setup (medium if no size is given) in a temporary folder; it runs no client, starts no MCP server, uses no Keychain and stays offline; the folder is deleted when it stops |
| `kitden scan [--json]` | Prints, for each client, whether its skill list fit in the last chat and which skills did not, what it has on this computer in one line, and the findings in one line, then exits; `--json` prints what the page shows instead |
| `kitden show WHAT` | Prints one read-only answer as JSON and exits: `setup`, `findings`, `item NAME`, `projects` or `context`. The plugin's skills run it |
| `kitden mcp` | The "show my setup" server that clients start; it also offers the tools of servers moved into the Kitden gateway |

## Speed

`uv run python scripts/measure-start.py` builds the large sample setup
(`build_demo_home(root, "large")`: about 500 items, 17 projects and 12 servers in the Kitden
gateway) with fake `claude`, `codex` and `cursor` commands, then starts the page twice on a free
port. Then it starts the page on the medium sample, as `kitden demo` does. It prints four
numbers:

- **first usable**: time to the first answer of `/api/overview` while Codex's plugin list takes
  10 seconds. The start line must then say "Still checking Codex plugins". Budget: 2 s.
- **gateway view**: the time `/api/gateway-view`, the Gateway page's data, takes to answer once
  the page is up. It has no budget.
- **complete**: time until every step of the first scan is done, with the list answering at
  once. Budget: 5 s.
- **demo (medium)**: time from building the medium sample to the first answer of
  `/api/overview`. Budget: 2 s.

A missed budget gives exit code 1. The nightly's Intel Mac is slower and has twice the budgets
(`KITDEN_START_BUDGET_SCALE=2`). Times start with the page, and the demo's with building its
sample; Python's own start and a `uvx` cold start are not counted. The client versions are known
before each run, as on every start after the first: the page reads them from `versions.json` in
the data folder (`~/Library/Application Support/kitden`) and runs a client's version command
only in the background, when its binary is new or changed.

Measured: first usable 0.1 s, complete 0.1 to 0.2 s, demo under 0.1 s (checked 2026-10-23,
Apple M4 Max, macOS 26.6.2). With Python's own start, `uv run kitden demo` has its first overview
in about 0.3 s (checked 2026-10-22). On the large sample the gateway view took 5 and 7 ms in two
runs (checked 2026-10-24, Apple M4 Max, macOS 26.6.2).

The Gateway map has two marks and a layout test. `uv run python scripts/measure-start.py --probe`
builds the probe sample (the medium sample with direct servers added until the Gateway has 20
servers), starts the page on it, prints its links and waits for Ctrl+C. It opens no browser: open
the `#gateway?view=map` link in one and read the marks.

- `kitden:map-draw`, a `performance.measure`: building the map's blocks and links, not the
  browser's own layout and paint. Limit 50 ms.
- `kitden:gateway-drawn`, a `performance.mark`: the time from the start of the navigation until
  the Gateway is drawn.
- `tests/frontend/map.test.mjs` times the layout of 20 servers and of the large sample in node.
  Limit 16 ms.

The Context page's limit line has one mark:

- `kitden:limit-step`, a `performance.measure`: one step of a drag or an arrow key on the skill
  list's limit line, from the move to the line and its readout being updated (no server read and
  no redraw of the page). Aim 16 ms; `tests/browser/test_limit_line.py` fails above 50 ms on
  average over a drag across all steps. Measured 2026-11-23 (Apple M4 Max, Playwright Chromium,
  medium sample, 1280×800): 9 steps, 0.12 ms on average, 0.2 ms at most. Again 2026-11-24 with
the glide (a CSS transition on `left`, which runs after the step): five drags, 60 steps,
Chromium 0.12 ms on average and 0.2 ms at most, Firefox 0.08 ms and 1 ms.

Measured 2026-10-24 (Apple M4 Max, macOS 26.6.2):

- Browser pane of the Claude desktop app at 1440×900, probe sample (20 servers), 5 loads of
  `#gateway?view=map`, build c90b67f: `kitden:map-draw` 4.5, 2.8, 3.3, 2.8 and 3.1 ms (median
  3.1 ms, limit 50 ms); `kitden:gateway-drawn` 64.0, 54.9, 64.3, 58.3 and 64.2 ms from the
  start of the navigation (median 64.0 ms).
- Node, `map.test.mjs`, on the code as it is today, 3 runs: layout median 0.03 to 0.04 ms for 20
  servers and 0.11 to 0.12 ms for the large sample.

## CPU and memory

`scripts/measure-use.py` measures how much CPU and memory a `kitden` command uses. It starts
it as a child process and uses no Kitden code, so it can measure any release since 0.3.0. It
needs psutil, which is not a project dependency: run it with
`uv run --no-project --python 3.13 --with psutil==7.2.2`.

One run of the page scenario, on a sandbox home: start `kitden demo --no-browser --size large`,
wait until its first scan is done, wait 30 s, call `/api/items` 1,000 times, stop it with
SIGTERM. It notes:

- **peak memory**: the largest memory of the process (`ru_maxrss`);
- **CPU to ready**: CPU seconds (user and system) until the page says it is ready;
- **idle CPU**: CPU seconds used in the 30 s with nothing to do;
- **memory growth**: the memory after the last call minus the memory after the first 200;
- time to ready, which is not compared: it ran from 0.9 to 9.4 s for the same code on one Mac.

Nights also run the gateway scenario, after all the page's rounds. Its sandbox home has a
`gateway.json` with three test echo servers (`tests/fixtures/fake_mcp/echo_server.py`), run by
the checkout's own `.venv/bin/python`, which has `mcp`. One run starts `kitden mcp`, sends
`initialize` and `tools/list` (ready), waits 30 s, sends `tools/list` 1,000 times, then closes
its input. The gateway learns the servers' tools at the first `tools/list` and keeps them, so
the 1,000 calls measure `kitden mcp` answering from its own list. It notes CPU to ready, idle
CPU, CPU of the calls, memory growth and time to ready, of all four processes; on Linux the
CPU of a server that ended between two readings counts too. A run where not all three servers
started fails. The result keeps the echo servers' Python and packages (`gateway_python`). A
backfill measures the page only. The gateway has its own limits and its own series number.

The numbers are taken the same way for every version, so they can be compared:

- Versions compared run in one job on one machine, in turn, and each round starts one version
  later (A B, B A, A B …), so none always runs first. Same script and Python. Each gets one
  warm-up run, thrown away, then the same number of runs.
- Each number is a median, with the lowest and highest run. Every run is kept.
- Each result keeps the installed packages of each version, the size of its sample (items and
  bytes of `/api/items`), the order of every round (the gateway's in `gateway_rounds`), and
  the machine: runner image, system, CPU model, cores, Python and psutil. When A's and B's
  samples differ, or a version's sample changed between its runs, they are not compared, and
  the result says why.
- `SERIES` at the top of the script holds one number per scenario. A scenario's number is
  raised with any change to what or how it measures. Numbers of two series are never
  compared, and a new page series needs a new backfill. The measurement is
  `scripts/measure-use.py`, `.github/workflows/use.yml` and
  `tests/fixtures/fake_mcp/echo_server.py`: a pull request that changes any of them may not
  change `src/kitden/`, or the check "The measurement changes alone" fails.

Run it on this machine (it makes its own sandbox homes). It builds the working tree as it
is, so commit first, or the `main@<sha>` label names a commit that was not measured:

```bash
S=$(mktemp -d)
uv venv -q --python 3.13 "$S/a" && uv pip install -q --python "$S/a/bin/python" kitden==0.9.2
uv build --wheel --out-dir "$S/dist"
uv venv -q --python 3.13 "$S/b" && uv pip install -q --python "$S/b/bin/python" "$S"/dist/*.whl
uv run --no-project --python 3.13 --with psutil==7.2.2 python scripts/measure-use.py run \
  --out "$S/night.json" --runs 2 0.9.2="$S/a/bin/kitden" "main@$(git rev-parse --short HEAD)=$S/b/bin/kitden"
uv run --no-project python scripts/measure-use.py check "$S/night.json"
```

One page run takes about 45 s; this command makes six (a warm-up and 2 runs for each
version), so about 5 minutes. To measure the gateway too, run `uv sync` and add
`--gateway "$PWD/.venv/bin/python"`; with `--runs 1` that took 4.5 minutes on a Mac. macOS
takes memory back from an idle process, so the memory numbers that count come from Linux.
On GitHub a night takes about 14 runner minutes (14 nights to 2026-12-06: median 13.6, from
13.2 to 13.8), and the first backfill of the releases took 54.

Every night `.github/workflows/use.yml` measures the newest release (A) and `main` (B), 5 runs
each, and keeps the numbers on the branch `use-numbers`: `nights/<date>.json`,
`releases/<version>.json`, a README with tables, and `chart.json`, which the desk page draws
as two charts, CPU to ready and peak memory by release. A warning means that B's median
peak memory is more than 15% over A's, or its CPU to ready more than 25%: a `::warning::` line
and a line in the job summary; the job stays green. A night where B's median is over a limit
turns the job red, and the desk in kitden-sdlc opens a `ci-failure` issue for it. The limits
are `PAGE_LIMITS` and `GATEWAY_LIMITS` at the top of the script; `None` turns one off:

| | Page | Gateway |
|---|---|---|
| Peak memory | 116.7 MB | |
| CPU to ready | 0.88 s | |
| Idle CPU in 30 s | 0.3 s | 0.3 s |
| Memory growth over the calls | 10 MB | 10 MB |

They come from B's medians on the first 7 nights, 2026-11-21 to 2026-11-27 for the page and
a day later for the gateway: 2.5 × the median night for peak memory and CPU to ready; the
larger of 0.3 s and 3 × the highest night for idle CPU; a fixed 10 MB for growth. To change a
limit, change the constant in a pull request of its own and say which nights it comes from.

Started by hand with a list of versions, the workflow measures those releases instead (a
backfill), each with the dependencies of its release day, and this commit last; the charts
are redrawn from that run alone, so list every release. A second run on the same UTC date
(by hand, or a rerun) replaces that date's night file.

## What runs where

| Kind | Runs | Command |
| --- | --- | --- |
| Unit and other tests (everything but contract and browser) | Every pull request and push to `main` (`release.yml`, macOS and Ubuntu); every night on four systems and two Pythons (`nightly.yml`, `systems`); daily on the newest dependencies (`latest-deps.yml`) | `uv run pytest -q` |
| The page's Node tests | Every pull request; every night | `node --test tests/frontend/*.test.mjs` |
| Contract tests against the real clients, no account | Every night against the newest Claude Code and Codex, macOS and Ubuntu (`clients`) | `uv run pytest -m contract` |
| Browser tests | Every night in Chrome, Firefox and WebKit (`engines`) | `uv run --with playwright==1.64.1 python -m pytest -m browser -q` |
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
the rest ([hand cases](test-cases.md#by-hand)). A stand-in session is `kitden mcp` started as
the client starts it, with the client's signal, but not the client's own session.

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
| 12 | Add a skill and a plugin with a project picked; only that folder has them | test | A Claude Code plugin: `tests/contract/test_manage_items.py::test_add_to_this_project_shows_in_that_folder_only`. The skill goes into that project's folder, shows for it only, Undo removes it: `tests/unit/test_project_add.py::test_a_skill_goes_into_the_project_folder`. In a worktree the real Claude Code lists the skill once: `tests/contract/test_skill_in_worktrees.py::test_an_added_skill_is_listed_once`. Not tested: a new session (it reads the client's plugin list) |
| 13 | Add what a comparison of two clients finds missing, Apply, Undo | test | A plugin into Codex from the page, in the sample setup: `tests/browser/test_library_compare.py::test_mirror_previews_one_plugin_and_undo_restores_the_gap`. What a pair offers with a project picked: `tests/unit/test_align.py::test_a_pair_in_a_project_offers_only_what_goes_into_it`. The same request without a pair, which the page does not send, puts every file back on Undo: `tests/unit/test_align.py::test_add_missing_is_one_change_and_undo_takes_it_all_back`. Not tested: a comparison's add read by a real client |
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
| — | Cursor: **Add to Cursor…** a server with a `${VAR}` header from Claude Code | test | `tests/browser/test_add_server.py::test_a_server_added_to_cursor_keeps_its_variable`: the entry keeps the variable, as `${env:KITDEN_TEST_TOKEN}`. Not tested: a new chat in Cursor reaching the server, a comparison's adds into Cursor, and Undo (H5) |

Not covered by a test or a hand case yet:

- A new session after a plugin is removed, brought back or added to a project (checks 8, 12, 14,
  15).
- A new session after a server is put back (check 10).
- A real client reading what a comparison adds (check 13).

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

## Check before a release

Tests do most of the checks. [Test cases](test-cases.md) says what each browser test does step
by step, what has no test, and the hand cases with their steps; the
[checks against the real clients](#checks-against-the-real-clients) say what is left unproven
there. Do the hand cases a release
needs, once, on a test project. Release prep in kitden-sdlc reads the lines below and puts the
ones a release touches into its pull request.

Before a release that touches the Kitden gateway, do hand cases H1, H2, H3 and H4 in
`docs/test-cases.md`: a tool turned off, strict mode and an open session, in Cursor, Claude Code
and Codex.

Before a release that adds, removes or puts back items, also do hand cases H5 and H6 in
`docs/test-cases.md`: a server with a `${VAR}` header and a comparison's adds in Cursor,
and the server in Codex.

Before a release that touches adding a skill to a project, also do hand case H11 in
`docs/test-cases.md`: the skill runs in a session whose project is a worktree.

Before a release that touches secrets, also do hand case H7 in `docs/test-cases.md`: with Claude
Code open, **Put back in Claude Code…** a server that has a token.

Before a release that touches sign-in, also do hand case H9 in `docs/test-cases.md`: a real Slack
app with PKCE and the redirect `http://localhost:47800/sign-in/done`, signed in through the tray
and **Add access…**; a call works, and a new gateway refreshes the token once it has ended.

Before a release that touches sharing a Kit, also do hand case H10 in `docs/test-cases.md`: share,
list, update and delete one on GitHub. It was done once, on 2026-12-27.

Before a release that touches the skill list limit, also do hand case H8 in
`docs/test-cases.md`: a limit Kitden writes, checked on a real chat. It was never done.

## Release

A release is one pull request. You review it and merge it; the rest happens on its own.

1. In GitHub, open Actions → Release prep → Run workflow, on `main`. Keep the version on
   **Auto** and the agent picks the next minor or patch, or pick **Features (0.X.0)** for the
   next minor, **Fixes (0.0.X)** for the next patch or **Major (X.0.0)** for the next major
   (1.1.x gives 2.0.0; the agent never picks a major itself). The run opens one pull request,
   "Kitden X.Y.Z": the version in all seven places, `docs/releases/vX.Y.Z.md`, ROADMAP
   ("### Not yet released" becomes the version), README and policy edits, the guide and the
   plugin README when they change, and the checks from
   [Check before a release](#check-before-a-release) that this release touches. Every README
   picture is recorded again. A still (PNG) goes in when it differs; an animation (WebP) goes
   in only when a file of the page changed after it was last made. The pull request is a
   draft when a check still fails after the one fix, or a picture could not be made; "Fix
   before merge" lists what is left.
2. Review the pull request, do those checks, and fix anything with commits on its branch.
3. Merge it with a merge commit, not squash: the notes link the branch's commits.

Then, with no step from you:

- `release.yml` on `main` sees a version that has notes and no tag, and tags it with the
  release app, Kitden Beacon.
- The tag's run checks everything again, publishes to PyPI with trusted publishing and
  creates the GitHub release, named by the first heading of the notes file (without its `# `;
  "Kitden" and the version if it has none), with the notes file as its text.
- The same run signs a statement that the built files came from it, and GitHub keeps the
  statement. `gh attestation verify <file> --repo KonstantinStarovoytov/kitden` checks a wheel
  or sdist downloaded from PyPI or from the release. PyPI itself shows no provenance yet.
- kitden-sdlc's publish workflow then publishes `server.json` to the
  [MCP Registry](https://registry.modelcontextprotocol.io), moves the `release` branch to the
  tag, and opens the formula pull request in the
  [Homebrew tap](https://github.com/KonstantinStarovoytov/homebrew-tap), where `brew pr-pull`
  merges it and makes the bottles. When the dependencies changed, the tap's daily autobump
  opens that pull request the next day instead. The run's summary shows each store's version;
  the Claude plugin directory and Glama show as "check by hand".
- conda-forge follows by itself: its bot sees the new version on PyPI and opens a pull request
  in [kitden-feedstock](https://github.com/conda-forge/kitden-feedstock), usually within a day.
  Merge it when its checks pass. The bot changes only the version and the hash: when
  `pyproject.toml` got other dependencies or another Python floor, or `listing.toml` another
  `short`, change `recipe/recipe.yaml` in that pull request too.
- Both of Kitden's plugin marketplaces read the plugin from the `release` branch. The
  marketplace files are still read from `main`; their plugin entry is a `git-subdir` source
  with `"ref": "release"`, which Claude Code and Codex both support (checked 2026-11-12:
  Claude Code's "Create a marketplace" docs, Codex's "Build plugins" docs). The Claude plugin
  directory reads it from `release` once you set its tracked branch to `release`.
- Once a day, Release watch (`release-watch.yml`) opens an issue when a store is behind or
  different, and "Time for a release?" when merged changes wait for a release. When a job
  failed, its issue says which one to re-run.

Two steps stay by hand, only when you are told:

- **The Claude plugin directory:** when the release pull request or the run's summary says
  so, change the Listing tab or the "collects user data" switch in the directory's settings.
- **The GitHub description:** when Release watch says it differs, set the repository's
  description (the gear next to About) to `short` in `listing.toml`.

`listing.toml` holds each name and description once: PyPI, `server.json`, both `plugin.json`
files, the marketplace and the Homebrew `desc`. kitden-sdlc's release check fails a pull
request when a file differs from it or a text breaks a store's limit.

The notes, `docs/releases/vX.Y.Z.md`, are plain notes for users about everything since the
last tag, in this order: the title `# Kitden X.Y.Z — <theme>`, a short overview, the sections
New, Better, Fixed and Documentation (leave out empty ones; each item links its pull request
and author), "## Upgrade and limits", a `<details>` block with every other commit, and the
`**Full changelog:**` link.

On every push and pull request the workflow runs ruff, the type check (`pyright`), the
Python tests with a 94% coverage floor, the page's tests (`node --test
tests/frontend/*.test.mjs`; an error printed by a test that passes fails them too), the
start-time budget (`scripts/measure-start.py`), a dependency audit (`pip-audit`), a check of
the workflow files (`zizmor`), the release check and the package build. On a tag it also stops
if the version differs from the tag or the notes file is missing.
The Python tests run on the newest Python (`.python-version`); the Ubuntu job runs them again
on the oldest one Kitden supports. The release check and the stores job
take kitden-sdlc at one commit, written in three places in `release.yml`; to use a newer
kitden-sdlc, change all three in one pull request (a test keeps them the same).

The checks a pull request shows, and when:

| Check | When | What it guards |
|---|---|---|
| `Tests and build (macOS)` | always; main requires it | the checks above, and the package builds and runs |
| `Tests (Ubuntu, Python 3.14 and 3.13)` | always; main requires it | the same on Linux, with the real keyring, and the tests on the oldest Python |
| `Agent review` | a pull request to main | Claude and GPT-6 Luna read the change; one comment, never blocks |
| `README scenes` | Kitden's code or the README recorder changed | every README picture still records (`.github/workflows/scenes.yml`); the pictures are the artifact `scenes` |
| `Workflow safety` | a workflow file changed | zizmor, actionlint and kitden-sdlc's agent rules |
| `Client facts vs docs` | `docs/clients.md` changed | each changed row's words are on its doc page; only warns |
| `Plugin and skill files` | the plugin, a marketplace, a skill or `AGENTS.md` changed | agnix finds broken manifests and skill files; only warns for now |
| `CodeQL` | always | GitHub's scan for unsafe code |

Agent review, Workflow safety, Client facts vs docs and Plugin and skill files call
kitden-sdlc's workflows, which do the work.
Once a day the tests also run on the newest versions of the dependencies
(`.github/workflows/latest-deps.yml`): people who install Kitden get those, not the ones in
`uv.lock`.
Every night the tests also run on four systems and two Pythons
(`.github/workflows/nightly.yml`): macOS on ARM and on Intel, Ubuntu on x64 and on ARM, each
with Python 3.13 and 3.14. The `engines` job of the same workflow runs the browser tests in
Google Chrome and Firefox on Ubuntu and in WebKit on macOS.
When a part of the nightly run is red, the desk in kitden-sdlc opens a `ci-failure` issue
for it, rewrites it each day and closes it when the part is green again.
Once a week and after each push to `main`, OpenSSF Scorecard rates how the repository is kept
safe (`.github/workflows/scorecard.yml`): its findings go to the Security tab and its score to
scorecard.dev.
`README.md` is also the PyPI page. [README media](readme-media.md) says how its pictures are
made, how their addresses work on GitHub and PyPI, and what to check before promoting a release.

## Gateways

- **Kitden gateway** — four files in `~/Library/Application Support/kitden` (mode 700):
  `gateway.json` (mode 600) holds the servers and rules, `gateway-tools.json` the tool lists,
  `gateway-calls.json` the count and last time (UTC) of each tool's forwarded calls and, per
  server, the day counting began (`@since`), never what was sent, and `gateway-names.json` which server each bare tool name belongs to, so a server
  added later cannot take it. Only `gateway.json` changes through review and Undo; the other
  three are found data that the gateway and Rescan write. The gateway reads `gateway.json` again on each call, so a tool
  turned off is refused at once; if the file cannot be read, the rules it started with apply. It
  keeps references, not secrets: each non-empty env value or header that would be hidden is a Keychain item
  (service `kitden`, account `<server>/<key>`), and `gateway.json` holds `{"keychain": "<server>/<key>"}`.
  So is each argument that would be hidden, under the key `args.<n>` (its place in `args`); only
  the hidden part moves, so `--api-key=<value>` becomes
  `{"keychain": "<server>/args.<n>", "prefix": "--api-key="}`.
  The gateway reads the items when it starts a server. Kitden calls `/usr/bin/security`; the
  env variables `KITDEN_SECURITY` and `KITDEN_SECRET_TOOL` replace the paths only when Kitden
  runs from a source checkout (tests); a release, installed in site-packages, ignores them. `kitden mcp` finds the project once, at start: the `CLAUDE_PROJECT_DIR` variable, then
  the client's roots, then `WORKSPACE_FOLDER_PATHS`, then its start folder. Codex keeps a tool
  list for up to 30 minutes and ignores "list changed" (checked 2026-10-21), so the offered list
  is fixed for a session; a tool turned off is still refused at once.

## Linux and Windows

Linux runs as macOS does; `kitden/system.py` is the one place that knows where each system keeps
things, and secrets go to the keyring through `secret-tool`. To run the suite as Linux on a Mac:
`KITDEN_SYSTEM=linux uv run pytest -q`. The Ubuntu job in CI is the real check: it runs every
test there and one real keyring round trip (`tests/unit/test_real_keyring.py`). Tests that are
about macOS words or `security` command lines say so with `pytestmark =
pytest.mark.usefixtures("as_mac")`.

Windows is not supported yet.
