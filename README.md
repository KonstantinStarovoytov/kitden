<h1 align="center">
  <img src="docs/images/hero.svg#gh-light-mode-only" width="640" alt="Kitden">
  <img src="docs/images/hero-dark.svg#gh-dark-mode-only" width="640" alt="Kitden">
</h1>

<p align="center"><strong>Did your skill description reach the chat?</strong><br>Check which descriptions appeared in a Claude Code or Codex chat.</p>

```bash
uvx --python 3.13 kitden scan
```

Requires [uv](https://docs.astral.sh/uv/getting-started/installation/). Reads local settings and chat data. Leaves agent settings unchanged.

Prefer sample data? Run `uvx --python 3.13 kitden demo` and open Context.

Part of what `scan` prints for Claude Code on the sample home (an excerpt):

```text
  In your last chat on Oct 1, 4 of 20 skills showed only a name. The agent may
  not have used them.
    brandkit, release-notes, shared-style, superpowers:planning
…
To make the skills fit, open Context and press Set to 1.1% for Claude Code:
uvx --python 3.13 kitden open
…
Your agents' settings were not changed: scan only reads them.
```

<p align="center">See what Claude Code, Codex and Cursor really load, and fix it in one place. Use more than one? Make them match.<br>
One local page for their MCP servers, plugins, skills and hooks.<br>
It changes nothing until you press Apply, and every change can be undone.</p>

<p align="center">
  <a href="https://github.com/KonstantinStarovoytov/kitden/actions/workflows/release.yml"><img src="https://github.com/KonstantinStarovoytov/kitden/actions/workflows/release.yml/badge.svg?branch=main" alt="Checks on main"></a>
  <a href="https://github.com/KonstantinStarovoytov/kitden/releases/latest"><img src="https://img.shields.io/github/v/release/KonstantinStarovoytov/kitden?label=latest%20release" alt="Latest release"></a>
  <a href="https://github.com/KonstantinStarovoytov/kitden/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="License: Apache-2.0"></a>
</p>

### See which skills got cut

Every chat starts with the list of your skills, and that list has a small budget: 1% of the
context window in Claude Code (or the share you set), 2% in Codex. Past it, some skills go by
name only or are left out, and the agent rarely reaches for them: [in one test](https://greyngs.github.io/skill-dose-bench/posts/skill-listing-truncation/)
of 306 runs, a skill with its description cut got used in 19% of runs, not 100%. Kitden reads
your last chat's log, or another you pick, and shows which skills went in whole. Turn off skills
you do not use, several at once; a skill's Details say how often you used it (Claude Code). Or
take a larger limit: the page shows what it costs. Codex 0.176.0 and later lists names only by default, so there Kitden checks that no skill is left out. For Claude Code it also shows the MCP tools that chat sent, and says when tool search was off. Cursor gets no verdict: Kitden cannot see what it sends.

<img src="docs/images/readme/context-light.png#gh-light-mode-only" width="860" alt="Context for Claude Code on the sample. In the last chat, in a 200K window, 4 of 20 skills showed only a name; in a 1M window all 20 would fit. A bar shows the skill list against its limit of 8,000 characters, 1% of the window. Under it the skills stand in groups by source: Built into Claude Code, 15 skills, 7,604 characters; the plugin superpowers, 2 skills, 1 showed only a name, with its Turn off switch; Your skills, 3 skills, all 3 showed only a name.">
<img src="docs/images/readme/context-dark.png#gh-dark-mode-only" width="860" alt="Context for Claude Code on the sample. In the last chat, in a 200K window, 4 of 20 skills showed only a name; in a 1M window all 20 would fit. A bar shows the skill list against its limit of 8,000 characters, 1% of the window. Under it the skills stand in groups by source: Built into Claude Code, 15 skills, 7,604 characters; the plugin superpowers, 2 skills, 1 showed only a name, with its Turn off switch; Your skills, 3 skills, all 3 showed only a name.">

### Every MCP server, plugin and skill your agents load, on one map

Claude Code, Codex and Cursor each keep their own settings. Kitden puts their plugins, skills,
MCP servers and hooks on one map, so what one agent has and another lacks shows
at a glance. Press two clients to keep only what they do not have the same, then copy what one
lacks from the other. Add a plugin, skill or server an agent is missing, turn one off or remove
it, on the same page. Hooks are shown, not changed.

<img src="docs/images/readme/library-light.png#gh-light-mode-only" width="470" alt="The Library map: Claude Code and Cursor load the superpowers plugin. Codex and Cursor load four skills, folded as a stack: frontend-design, pdf, skill-creator and one more.">
<img src="docs/images/readme/library-dark.png#gh-dark-mode-only" width="470" alt="The Library map: Claude Code and Cursor load the superpowers plugin. Codex and Cursor load four skills, folded as a stack: frontend-design, pdf, skill-creator and one more.">

### Add what is missing

Search the official MCP Registry, skills.sh, the Claude plugins marketplace and any public
GitHub repository without leaving the page. Tick the agents a plugin or skill goes to. An MCP
server goes to the gateway, and says first whether it needs a sign-in or a token.

<img src="docs/images/readme/find-light.png#gh-light-mode-only" width="860" alt="Two add panels side by side. A search for mcp in skills.sh lists six skills with their installs; mcp-builder is open, with Claude Code and Codex ticked under Add to. A search for linear in the MCP Registry lists six servers; Linear's own is open with a Sign in button, and others say Needs token or Unavailable.">
<img src="docs/images/readme/find-dark.png#gh-dark-mode-only" width="860" alt="Two add panels side by side. A search for mcp in skills.sh lists six skills with their installs; mcp-builder is open, with Claude Code and Codex ticked under Add to. A search for linear in the MCP Registry lists six servers; Linear's own is open with a Sign in button, and others say Needs token or Unavailable.">

### One gateway for your MCP servers

Move a server into the Kitden gateway and every agent you use gets it: set it up once, not
once per agent. Every tool has a switch, for all projects or one, and a tool that is off is
refused, not just hidden. A token or sign-in is given once and checked before Apply; a server such as Slack's can sign in with your own OAuth app.

<img src="docs/images/readme/tools-light.webp#gh-light-mode-only" width="860" alt="memory in the Kitden gateway shows its nine tools; its three delete tools are turned off on the map and applied for every agent.">
<img src="docs/images/readme/tools-dark.webp#gh-dark-mode-only" width="860" alt="memory in the Kitden gateway shows its nine tools; its three delete tools are turned off on the map and applied for every agent.">

### Every change can be undone

- **Nothing is written until you press Apply.** Every change shows a preview first, with
  the exact edit under Show changes.
- **Apply keeps a backup, and Undo puts it back.** Changes keeps the history of what you
  did. If a file changed since, Kitden stops instead of overwriting it.
- **Everything stays on your computer.** No account, no telemetry. Kitden goes online only for
  the catalogs you open, the remote servers you add and the sign-in service each names, the
  MCP Registry on Rescan, a Kit's missing skills you ask it to check on GitHub, **Share link**
  (your `gh` sends the Kit to GitHub), a Kit link you open (one file from
  `gist.githubusercontent.com`), an update you accept, and a check for a newer Kitden, at most
  once a day. [Privacy](https://github.com/KonstantinStarovoytov/kitden/blob/main/PRIVACY.md).
- **Secrets Kitden keeps go to the macOS Keychain or your Linux keyring:** tokens you type,
  sign-ins, and the secrets of a server you move into the gateway. Kitden does not look for
  tokens already in plain text in a client's own settings, and moving a server out of the
  gateway writes its secrets into that client's file (the review says so).
- **Leaving is easy.** Plugins and skills you add live in each agent's own settings, and a server
  in the gateway moves back out. [How to stop using Kitden](https://github.com/KonstantinStarovoytov/kitden/blob/main/docs/guide.md#stop-using-kitden).

Add only servers and plugins you trust: they run with your permissions.

## And more

| Feature | What it does |
| --- | --- |
| **Per project** | Turn a gateway server or tool, or a Claude Code skill or plugin, on or off for one project only. |
| **See what runs** | For tools in the gateway: how often each is called, which only read, and which nobody calls, to turn off together. |
| **Share a Kit** | On the **Kits** page, make a small `kitden-kit.json` from your skills and plugins, picking skills by task if you like, and share it as a file or a link. Open someone else's Kit there to see what you lack and add it, with a preview and Undo. [How](https://github.com/KonstantinStarovoytov/kitden/blob/main/docs/guide.md#share-a-kit) |
| **For agents** | Your agent can ask Kitden what each client loads, its CLAUDE.md, AGENTS.md and rules too, and which skills your last chat cut. Both ways only read; use one per client. The **plugin**, for Claude Code and Codex: `/plugin install kitden --marketplace KonstantinStarovoytov/kitden` adds six skills and no server, such as `/kitden:audit` and `/kitden:context`. The **MCP server** `kitden mcp`, for Claude Code, Codex and Cursor: add it on the page, **Let agents read this setup**. [Which to use, and how to remove each](https://github.com/KonstantinStarovoytov/kitden/blob/main/docs/guide.md#for-agents-the-plugin-or-the-mcp-server). <!-- Checked 2026-11-05: https://code.claude.com/docs/en/discover-plugins --> |

## Get started

Needs **macOS or Linux**, [uv](https://docs.astral.sh/uv/getting-started/installation/) and at
least one of **Claude Code, Codex or Cursor**. To try the page on a sample, with your own
settings not read or changed:

<!-- Release checklist: docs/readme-media.md -->
```bash
uvx --python 3.13 kitden demo
```

Install it and open it for your own setup (on Linux, first see the keyring line in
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

[Guide](https://github.com/KonstantinStarovoytov/kitden/blob/main/docs/guide.md) ·
[Roadmap](https://github.com/KonstantinStarovoytov/kitden/blob/main/ROADMAP.md) ·
[Releases](https://github.com/KonstantinStarovoytov/kitden/releases) ·
[Issues](https://github.com/KonstantinStarovoytov/kitden/issues) ·
[Contributing](https://github.com/KonstantinStarovoytov/kitden/blob/main/CONTRIBUTING.md) ·
[Apache-2.0](https://github.com/KonstantinStarovoytov/kitden/blob/main/LICENSE)

<p align="center"><sub>Install</sub><br><a href="https://pypi.org/project/kitden/"><img src="https://img.shields.io/pypi/v/kitden?label=PyPI" alt="Kitden on PyPI"></a> <a href="https://anaconda.org/conda-forge/kitden"><img src="https://img.shields.io/conda/vn/conda-forge/kitden?label=conda-forge" alt="Kitden on conda-forge"></a> <a href="https://github.com/KonstantinStarovoytov/homebrew-tap"><img src="https://img.shields.io/badge/Homebrew-konstantinstarovoytov%2Ftap-FBB040" alt="Kitden in a Homebrew tap"></a><br><br><sub>MCP server</sub><br><a href="https://mcpservers.org/servers/konstantinstarovoytov/kitden"><img src="https://mcpservers.org/badge.svg" alt="Listed on mcpservers.org"></a> <a href="https://registry.modelcontextprotocol.io/v0/servers?search=io.github.KonstantinStarovoytov/kitden"><img src="https://img.shields.io/badge/MCP_Registry-kitden-1F6FEB" alt="Kitden in the MCP Registry"></a> <a href="https://glama.ai/mcp/servers/KonstantinStarovoytov/kitden"><img src="https://glama.ai/mcp/servers/KonstantinStarovoytov/kitden/badges/score.svg" alt="Kitden on Glama"></a> <a href="https://mcprush.com/to/kitden-mcp?ref=badge"><img src="https://mcprush.com/badge/kitden-mcp/score.svg" alt="Kitden MCP on mcprush"></a> <a href="https://m8ven.ai/mcp/konstantinstarovoytov-kitden-14dddz?s=readme"><img src="https://m8ven.ai/badge/mcp/konstantinstarovoytov-kitden-14dddz" alt="M8ven Score"></a> <a href="https://github.com/punkpeye/awesome-mcp-servers"><img src="https://awesome.re/mentioned-badge.svg" alt="Mentioned in awesome-mcp-servers"></a></p>

<!-- mcp-name: io.github.KonstantinStarovoytov/kitden -->
