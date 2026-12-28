<h1 align="center">
  <img src="docs/images/hero.svg#gh-light-mode-only" width="640" alt="Kitden: see which skills reached your Claude Code or Codex chat">
  <img src="docs/images/hero-dark.svg#gh-dark-mode-only" width="640" alt="Kitden: see which skills reached your Claude Code or Codex chat">
</h1>

<p align="center"><strong>Skills not triggering?</strong><br>See which skills reached your Claude Code or Codex chat, copy the ones another agent has, and send your set to a teammate.</p>

<!-- Release checklist: docs/readme-media.md -->
```bash
uvx --python 3.13 kitden demo
```

Opens a local page on sample data. Your own settings are not read. Requires
[uv](https://docs.astral.sh/uv/getting-started/installation/), on macOS or Linux.

On your own setup: `uvx --python 3.13 kitden scan` prints what each agent loads and changes
none of their settings.

<p align="center">
  <a href="https://github.com/KonstantinStarovoytov/kitden/actions/workflows/release.yml"><img src="https://github.com/KonstantinStarovoytov/kitden/actions/workflows/release.yml/badge.svg?branch=main" alt="Checks on main"></a>
  <a href="https://github.com/KonstantinStarovoytov/kitden/releases/latest"><img src="https://img.shields.io/github/v/release/KonstantinStarovoytov/kitden?label=latest%20release" alt="Latest release"></a>
  <a href="https://github.com/KonstantinStarovoytov/kitden/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="License: Apache-2.0"></a>
</p>

### See which skills reached the chat

Every chat starts with a list of your skills, and the list has a limit: 1% of the context
window in Claude Code (or the share you set), 2% in Codex. Past it, some skills go by name only
or are left out, and the agent rarely picks them: [in one test](https://greyngs.github.io/skill-dose-bench/posts/skill-listing-truncation/)
of 306 runs, a skill with its description cut was used in 19% of runs, not 100%. Kitden reads
the log of your last chat, or another you pick, and shows how each skill went in. Compare two
chats to see what changed. Turn off skills you do not use, several at once, or take a larger
limit: the page shows what it costs. For Claude Code it also shows the MCP tools that chat
sent. Cursor gets no verdict: Kitden cannot see what it sends.

<img src="docs/images/readme/context-light.png#gh-light-mode-only" width="860" alt="Context for Claude Code on the sample. In the last chat, in a 200K window, 4 of 20 skills showed only a name; in a 1M window all 20 would fit. A bar shows the skill list against its limit of 8,000 characters, 1% of the window, and the part over the limit that was not sent. Under it the skills stand in groups by source: the plugin superpowers, 2 skills, 1 showed only a name, with its Turn off switch; Your skills, 3 skills, all 3 showed only a name.">
<img src="docs/images/readme/context-dark.png#gh-dark-mode-only" width="860" alt="Context for Claude Code on the sample. In the last chat, in a 200K window, 4 of 20 skills showed only a name; in a 1M window all 20 would fit. A bar shows the skill list against its limit of 8,000 characters, 1% of the window, and the part over the limit that was not sent. Under it the skills stand in groups by source: the plugin superpowers, 2 skills, 1 showed only a name, with its Turn off switch; Your skills, 3 skills, all 3 showed only a name.">

### See what Claude Code has and Codex lacks

Claude Code, Codex and Cursor each keep their own settings. The Library map shows which agent
loads which plugin and skill, and marks what loads twice or needs a look. Press two agents, and
only what they do not share stays. A plus in an empty cell copies a missing plugin or skill to
the other agent, through a preview. With a project picked, it goes into that project only.
Filter the map by kind of work. Search skills.sh, the Claude plugins marketplace and any public
GitHub repository you add, from the same page. Hooks are shown, not changed.

<img src="docs/images/readme/compare-light.webp#gh-light-mode-only" width="860" alt="The Library map with Claude Code and Codex pressed. It keeps only what the two do not share: the superpowers plugin, which only Claude Code has, and four skills, which only Codex has. In the Comparison panel a plus in Codex's empty cell has picked superpowers, and the button reads Preview (1).">
<img src="docs/images/readme/compare-dark.webp#gh-dark-mode-only" width="860" alt="The Library map with Claude Code and Codex pressed. It keeps only what the two do not share: the superpowers plugin, which only Claude Code has, and four skills, which only Codex has. In the Comparison panel a plus in Codex's empty cell has picked superpowers, and the button reads Preview (1).">

### Send your skills to a teammate

On the Kits page, pick a project's skills and plugins, starting from a kind of work, and save
them as a Kit. It is a small file, or a link: your own `gh` saves it to your GitHub account,
and anyone with the link can read it. You can update or delete it later, also from another
computer. A Kit names public skills and plugins by their
repository; an item with no public source is left out, with the reason. **Include files** also
puts skills you wrote in the file as text, unless one has a script or may hold a secret.
Whoever opens a Kit sees it beside their own agent, row by row: what they have, what differs,
what is missing. A missing skill is checked first, then added like any other change. A plugin
is only named: review it yourself. [How](https://github.com/KonstantinStarovoytov/kitden/blob/main/docs/guide.md#share-a-kit)

<img src="docs/images/readme/kit-light.png#gh-light-mode-only" width="860" alt="A Kit named Atlas starter kit on the Kits page, ready to send. Codex's four skills stand by kind of work and all are picked: frontend-design, webapp-testing, pdf and skill-creator, each with Files included, 1 file. Include files is on. Under the Share link and Download buttons: Sends the Kit name and contents to GitHub. Anyone with the link can read them.">
<img src="docs/images/readme/kit-dark.png#gh-dark-mode-only" width="860" alt="A Kit named Atlas starter kit on the Kits page, ready to send. Codex's four skills stand by kind of work and all are picked: frontend-design, webapp-testing, pdf and skill-creator, each with Files included, 1 file. Include files is on. Under the Share link and Download buttons: Sends the Kit name and contents to GitHub. Anyone with the link can read them.">

### Turn off the MCP tools you do not want called

Move a server into the Kitden gateway and every connected agent gets it: set it up once, not
once per agent. Every tool has a switch, for all projects or one. A tool that is off is
refused, not just hidden, for calls that go through Kitden. The page shows how often each tool
is called through the gateway, and marks one with no call in 14 days. Search the official MCP
Registry from the page; a server says first whether it needs a sign-in or a token.

<img src="docs/images/readme/tools-light.webp#gh-light-mode-only" width="860" alt="memory in the Kitden gateway shows its nine tools; its three delete tools are turned off on the map and applied for every agent.">
<img src="docs/images/readme/tools-dark.webp#gh-dark-mode-only" width="860" alt="memory in the Kitden gateway shows its nine tools; its three delete tools are turned off on the map and applied for every agent.">

### What Kitden changes

- **Your agents' settings change only when you press Apply.** Every change shows a preview
  first, with the exact edit under Show changes.
- **Apply keeps a backup, and Undo puts the file back.** Backups stay 30 days, and the newest
  100 changes always keep theirs. If a file changed since, Kitden stops instead of overwriting
  it. Undo of a removed plugin installs it again without its saved options.
- **No account, no telemetry.** Kitden goes online for the catalogs you open, the remote servers
  you add, the MCP Registry on Rescan, a Kit you share, update, delete, open or check, the list of
  Kits you shared when you press **Show**, and a check for a newer Kitden, at most once a day.
  [Privacy](https://github.com/KonstantinStarovoytov/kitden/blob/main/PRIVACY.md) has the full list.
- **Secrets Kitden keeps go to the macOS Keychain or your Linux keyring:** tokens you type,
  sign-ins, and the secrets of a server you move into the gateway. Moving a server back out
  writes its secrets into that client's file; the review says so first.
- **Leaving is easy.** Plugins and skills you add live in each agent's own settings, and a server
  in the gateway moves back out. [How to stop using Kitden](https://github.com/KonstantinStarovoytov/kitden/blob/main/docs/guide.md#stop-using-kitden).

Add only servers and plugins you trust: they run with your permissions. Kitden is still alpha.

## For agents

Your agent can ask Kitden what each client loads, its CLAUDE.md, AGENTS.md and rules too, and
how your last chat listed your skills. Kitden's own answers only read. Use one way per client.

- **The plugin**, for Claude Code and Codex: six skills and no server, such as `/kitden:audit`
  and `/kitden:context`. In Claude Code: `/plugin install kitden --marketplace KonstantinStarovoytov/kitden`. <!-- Checked 2026-11-05: https://code.claude.com/docs/en/discover-plugins -->
  The link below has the commands for Codex.
- **The MCP server** `kitden mcp`, for Claude Code, Codex and Cursor: add it on the page,
  **Let agents read this setup**. It is the gateway's entry too, so a server in the gateway
  brings its tools with it.

[Which to use, and how to remove each](https://github.com/KonstantinStarovoytov/kitden/blob/main/docs/guide.md#for-agents-the-plugin-or-the-mcp-server).

## Get started

Needs at least one of **Claude Code, Codex or Cursor**. Install Kitden and open it for your
own setup (on Linux, first see the keyring line in
[Install](https://github.com/KonstantinStarovoytov/kitden/blob/main/docs/guide.md#install)):

```bash
uv tool install --python 3.13 kitden && kitden
```

<details>
<summary>Other ways to install</summary>

```bash
brew install konstantinstarovoytov/tap/kitden   # Homebrew
conda install -c conda-forge kitden             # conda
mamba install -c conda-forge kitden             # mamba
pixi global install kitden                      # pixi
```

Then run `kitden`.

</details>

See also [what stays the same from 1.0](https://github.com/KonstantinStarovoytov/kitden/blob/main/docs/guide.md#what-stays-the-same-from-10).

## Help build Kitden

<p align="center">
  <a href="https://konstantinstarovoytov.github.io/kitden-sdlc/desk/"><img src="https://img.shields.io/badge/Open_the_desk-C85835?style=for-the-badge" alt="Open the desk"></a>
</p>

<p align="center">Reviews, tests and releases for Kitden run from
<a href="https://github.com/KonstantinStarovoytov/kitden-sdlc">kitden-sdlc</a>.</p>

Want to help? [Pick a good first issue](https://github.com/KonstantinStarovoytov/kitden/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22good%20first%20issue%22).
If Kitden helped you, a star on GitHub helps others find it.

[Guide](https://github.com/KonstantinStarovoytov/kitden/blob/main/docs/guide.md) ·
[Roadmap](https://github.com/KonstantinStarovoytov/kitden/blob/main/ROADMAP.md) ·
[Releases](https://github.com/KonstantinStarovoytov/kitden/releases) ·
[Issues](https://github.com/KonstantinStarovoytov/kitden/issues) ·
[Contributing](https://github.com/KonstantinStarovoytov/kitden/blob/main/CONTRIBUTING.md) ·
[Apache-2.0](https://github.com/KonstantinStarovoytov/kitden/blob/main/LICENSE)

<p align="center"><sub>Install</sub><br><a href="https://pypi.org/project/kitden/"><img src="https://img.shields.io/pypi/v/kitden?label=PyPI" alt="Kitden on PyPI"></a> <a href="https://anaconda.org/conda-forge/kitden"><img src="https://img.shields.io/conda/vn/conda-forge/kitden?label=conda-forge" alt="Kitden on conda-forge"></a> <a href="https://github.com/KonstantinStarovoytov/homebrew-tap"><img src="https://img.shields.io/badge/Homebrew-konstantinstarovoytov%2Ftap-FBB040" alt="Kitden in a Homebrew tap"></a><br><br><sub>MCP server</sub><br><a href="https://mcpservers.org/servers/konstantinstarovoytov/kitden"><img src="https://mcpservers.org/badge.svg" alt="Listed on mcpservers.org"></a> <a href="https://registry.modelcontextprotocol.io/v0/servers?search=io.github.KonstantinStarovoytov/kitden"><img src="https://img.shields.io/badge/MCP_Registry-kitden-1F6FEB" alt="Kitden in the MCP Registry"></a> <a href="https://glama.ai/mcp/servers/KonstantinStarovoytov/kitden"><img src="https://glama.ai/mcp/servers/KonstantinStarovoytov/kitden/badges/score.svg" alt="Kitden on Glama"></a> <a href="https://mcprush.com/to/kitden-mcp?ref=badge"><img src="https://mcprush.com/badge/kitden-mcp/score.svg" alt="Kitden MCP on mcprush"></a> <a href="https://m8ven.ai/mcp/konstantinstarovoytov-kitden-14dddz?s=readme"><img src="https://m8ven.ai/badge/mcp/konstantinstarovoytov-kitden-14dddz" alt="M8ven Score"></a> <a href="https://github.com/punkpeye/awesome-mcp-servers"><img src="https://awesome.re/mentioned-badge.svg" alt="Mentioned in awesome-mcp-servers"></a></p>

<!-- mcp-name: io.github.KonstantinStarovoytov/kitden -->
