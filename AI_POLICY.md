# AI policy

## Contributions made with AI

They are welcome. Say in the pull request that AI helped. You must understand the code you
send and answer questions about it yourself.

## Library comparisons

Kitden uses the local inventory to find plugins and skills missing from one of two
clients. You choose the copies. You also choose when a plugin's skills are copied into a
project. No model sees the comparison or chooses what to add.

## Library filters

Kitden matches words in skill names and descriptions to a fixed list on your computer.
No AI model sees the text or your corrections.

## Kits

A Kit file lists skills, plugins and MCP servers for coding agents. Kitden checks and
compares it with fixed rules on your computer; no AI model reads it, and Kitden does not
run the files while importing them. A skill from it is added only after its source is checked
and you review and apply the change. **Share link** and **Update** put a Kit file in a secret
GitHub gist with your own `gh`, **Delete** removes the gist, **Show** lists the Kits you shared,
and opening a Kit link reads the file back; no AI model reads or writes it on the way. **Use
local** takes your copy of a skill into that file; no AI model reads it.

## Automated reviewers

Two bots review pull requests: `claude` and `luna`. They look for bugs and check the change
against [PRINCIPLES.md](PRINCIPLES.md).

- They only comment. They never approve, request changes, push or merge.
- They share one comment per pull request, posted by the `kitden-lantern` bot. It starts
  with the title "Agent review" and ends with "👍 useful · 👎 wrong".
- Pull requests from forks get no automatic review for now.

Only the maintainer's 👍 or 👎 on a comment is counted. To reach the maintainer, mention
`@KonstantinStarovoytov` in a comment.

## Automated issues

`kitden-lantern` also opens issues. They carry the label `automated` and one that says
where they come from: `client-change`, `release`, `desk` or `ci-failure` (a nightly test job
is red; it closes itself when the job is green). An issue without `automated` is
from a person; the bot never edits, labels or closes it. The maintainer marks a bot issue
that reports a problem `confirmed` (real, open until fixed) or `false-alarm`; wait for
`confirmed` before you work on it. The
[Kitden desk](https://konstantinstarovoytov.github.io/kitden-sdlc/desk/) page shows what the
automation did and what waits for the maintainer. A script writes it, not an AI model.
