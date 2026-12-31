# Security

## Report a problem

Found a security problem in Kitden or its plugin? Please do not open a public issue. Report it
in private at https://github.com/KonstantinStarovoytov/kitden/security/advisories/new.

Say what you did, what happened and which version you run (`kitden --version`).

## Library comparisons

The local server checks that both clients are available and rebuilds the choices for
that pair at preview time. It refuses the whole selection if a chosen item is no longer
available. A shared folder can affect another client. The preview includes its readers.
Apply uses the same backup, verification and Undo as other Library changes.

## Adds into one project

A skill or plugin added into one project must go to a place inside that project, with links
followed. A client Kitden reads must not also read that place for the user (such a
folder can lie inside a project), and the project must not be the home folder. Otherwise Kitden
refuses that add. Apply checks the place again: if it changed since the preview, nothing in the
preview is written. A marketplace the plugin needs is still added for the user. Kitden does not
look for links from other projects into this one.

## Skills in a project's worktrees

A skill added into a Claude Code project at a git repository's root also reaches the project's
git worktrees. Kitden links the skill in the project's `.claude/kitden-shared` and adds that
folder to `permissions.additionalDirectories` in the project's `.claude/settings.local.json`.
This is a permission: Claude Code sessions of the project may read that folder without asking.
The review says so the first time. It is one change with the add, with a backup and an Undo,
and Remove takes the link and the setting away. Kitden does not do it when the project is not a
repository's root or is the home folder, when `.claude` is a link, or when the settings file is
not strict JSON; the add is then the ordinary one. A link is never made to a skill folder that
is gone. Codex and Cursor are not covered.

## Library filters

The map accepts only known task ids from the page address. Filtering skills and correcting
their tasks change only what the page shows. Neither can change a client's settings.

## Kit files

A Kit file (`kitden-kit.json`) comes from someone else. Kitden reads it on this computer with a
strict check: a file over its size limit (64 KiB, or 2 MiB for a Kit with files), with a field
it does not know, a repeated key or a value that breaks a rule is refused whole, and the error
never repeats a value from the file. The rules are in [docs/kit-format.md](docs/kit-format.md).
Comparing a Kit reads only this computer and changes nothing. A way around this check is a security
problem: report it as above.

Before a Kit's public skill reference can be added, Kitden reads it from GitHub at exactly the
Kit's commit and folder, with the same checks as a catalog add: GitHub's hosts only, also for every redirect, no
sign-in, size and file limits, no symbolic links, nothing run. It never falls back to a branch
or a newer commit. The copy must have a `SKILL.md` whose name is the Kit's, use no files
outside its folder, and hold no entry named `.git`, no other `SKILL.md` below its top folder
and no `.claude-plugin` entry, in any case (Codex would load a second skill, Claude Code a
plugin); otherwise it is refused with a fixed reason. A skill in a folder and one at the
repository's root follow one rule: the copy must hold exactly the files GitHub's file list
gives for that commit, each with that size and git hash, or nothing is kept. A submodule or a
link in that list, two names that differ only by case, or a list GitHub cut short is refused.
A copy already in Kitden's cache, from a Kit check or a catalog add, is compared with that list
at its first Kit check while Kitden runs; one that differs is not used and is fetched again into
a new folder. While Kitden runs, a copy whose files changed after a check is refused; after a
restart it is compared again. A pinned commit fixes which files you get, not whether they are
safe: read them before you add them.

The check runs only when the page asks `POST /api/kits/resolve` with the Kit's text, the row
numbers picked (1 to 50, each once), one client that is on and one known project. It takes
nothing else: no path, command, address or change. Kitden reads the Kit again, compares it with
that project again and checks only a skill row that is **Missing** there and whose place is
free: no skill with that name for any client that reads the folder, nothing at that path, every
such client known, and for Codex a trusted project. The place must be inside the project: none
for a project that is the home folder, a skills folder that is the client's own for all
projects, or a link anywhere from the project folder down to the skills folder. Every other row
gets a fixed reason.

A checked skill is added only as an ordinary skill add, through preview, Apply with a backup,
verify and Undo. Its id is kept in memory and holds the source, its files, the client and the
project. An add with that id must name the same project and client, or it is refused; it never
becomes an add for all projects. The preview checks the copy and the place against Kitden's
last read of the setup. Before Apply, Kitden reads the setup again and checks the place and
the clients that read it once more. The folder's real path saved at preview must still be its
real path, and the one Kitden would add to now, so a link put in at or above the project after
the preview stops Apply. If any of this changed, nothing is written and the preview stays. A
folder replaced by another real folder at the same path is not caught. The preview and Apply
refuse a copy whose files are not the checked ones, and a folder that appeared at the target is
never overwritten. The check covers each file's name and bytes, not its mode: a file in
Kitden's copy that was made executable later is added that way.

A Kit file may also carry the text of someone's own skills (a Kit with files). Such a skill is
never read online; the GitHub check above is only for the public references in the same Kit.
Only when the whole file passes the check, and only for a skill that is
**Missing** here with a free place, does Kitden write its files: once, into a private folder in
its own `discovery/skills` folder, with modes `0644` for files and `0755` for folders whatever
the file says (the copy added to a project has the same modes), then check that copy and move it into place with one rename. A copy already
there that differs is refused and left as it is. A skill you already have under that name is
never replaced. The add then follows the same preview, Apply and Undo steps as above, and a
copy whose files or modes changed since the check is refused. The page shows a Kit's name and
each file's text as plain text, never as markup. Kitden does not run the files while importing
them. Claude Code may run a skill's `hooks` or `` !`command` `` lines once it loads the skill.
Kitden guesses this from the text and the check says so: read the files before you add one.

## Share link, Update and Delete

**Share link** and **Update** are the two steps where Kitden sends a person's text to another
company. On a press of **Share link**, `POST /api/kits/link` takes the Kit file on the page and the
Kit's name, and checks them again before anything runs. Every text that leaves passes the same four
checks, also a file made by hand:

1. It is a Kit, by the same strict check as an opened one.
2. The name is one Kitden allows, does not look like a secret, and is the file's own when the file
   has one.
3. No name, path or text in it looks like a secret.
4. No skill in it uses files outside its own folder.

**Use local** puts this computer's text of one shared skill in the Kit file. It leaves only with
**Update** or **Share as new**, after the same checks.

The secret check is a guess: it misses secrets it does not know the shape of, so read the files
first. Only then does Kitden ask the person's own `gh` which account is signed in, and run
`gh gist create` once: the exact bytes on standard input, a secret gist, the Kit's name in its
description. After it, `gh` says what the gist is now, and Kitden reads its file back with no
sign-in. When one of these reads fails, the page still gets the link, and nothing is made twice.
When GitHub says that the gist is public or another account's, the page does not copy the link: it
says "This gist is public or in another account." and offers **Open on GitHub**.

Each `gh` run is bound to github.com, without any GitHub token or debug switch from Kitden's
environment, with `gh`'s usage reports off (`GH_TELEMETRY=false`), in a process group of its own
that is stopped with its helpers after a time limit (60 seconds for a write). Kitden never reads or
keeps a token and never tries a write again by itself. Of what `gh` prints it uses only values of a
checked shape. **Share link**, **Update** and **Load from GitHub** give the page the gist's
address, which holds your login, and the account's number, the description, the date and the
revision. Nothing else `gh` prints is shown, kept or logged. An outcome that does not prove nothing
was sent (an unknown failure, an output cut at its limit, a file not taken whole, a lost answer)
says to check your gists before sharing again. One run at a time, and the page sends no other
press while one is out, also for another Kit; never in the demo.

**Update** sends the new text and name into the gist you already shared (`POST
/api/kits/mine/update`). `POST /api/kits/mine/open` is for a press of its own: it only reads the
gist and its text. An update goes in this order, and stops at the first thing that is not right:

1. The new text and name pass the four checks above. No `gh` has run yet.
2. `gh` says which account is signed in. It must be the one the Kit was shared from.
3. `gh` says what the gist is now. It must be yours, secret, with one Kit file and nothing else.
4. Kitden reads its newest text, with no sign-in. When that and the description are already the ones
   to send, nothing is written. If not, the version and the description must be the ones the page
   holds, and the text a Kit with the name in the description.
5. `gh` changes the gist, once. Kitden then checks the answer and reads the new text back. If
   anything does not match, it does not say that the update was saved.

Each `gh` run uses the account that is active at that moment. Kitden compares the account in step
2; if you switch it in a terminal after that, only GitHub's own rights on the gist stand in the
way.

A change made on another computer after Kitden's check can be overwritten by Update, and Kitden
cannot prevent it. The lock is only on this computer.

**Delete** (`POST /api/kits/mine/delete`) runs after a question, and only when steps 2 to 4 find the
gist exactly as the page holds it. `gh` then deletes it, once. A change made elsewhere between the
check and the delete goes with the gist. When the end is not clear, Kitden cannot tell whether the
gist is gone, and says so.

**Show**, **Refresh** and **Load more** list the Kits you shared (`POST /api/kits/mine`). Each press
makes two reads: `gh` says which account is signed in, then gives one page of its gists. The page
gets the account's number and, of each gist with a Kit file, its address, name or description, and
date, and whether it looks like one Kitden can open. Of the answer's headers Kitden uses only the
names of the sign-in's scopes, to tell "no Kits" from "may not see gists"; none is kept or shown. The
list only reads. A Kit that a card opens in Kitden is checked again by its id; an **On GitHub** card
only opens the gist in the browser.

## Open a Kit link

Here the person's text never becomes the address Kitden reads: Kitden builds one fixed address
from three checked parts. `POST /api/kits/fetch` takes the link as a JSON string and accepts
only the whole shape `https://gist.github.com/<user>/<id>` with an optional 40-character
revision; anything else is refused before any request. That address is
`https://gist.githubusercontent.com/<user>/<id>/raw/[<revision>/]kitden-kit.json`, so no other
host, scheme, port, path or query can be reached, whatever is pasted, put in the page's address
or sent to the route. It sends one GET with no cookie, sign-in or token, follows no redirect,
keeps the certificate check, reads at most 2 MiB and one byte, and refuses a body cut short of its
declared length, a length that is not a number, or two lengths that differ. Kitden's server waits
up to 20 seconds for the read, then answers that it failed; a read that hangs longer keeps the
one slot until it ends, and links opened meanwhile are refused. The page sets no time limit of its
own: it waits for that answer, and sends no other link while one is out. Never in the demo. The
text goes through the same checks as a Kit file opened from disk and is shown only as text. When
the gist cannot be read, the page shows Kitden's own fixed words, never what the gist service said.

Kitden writes the link nowhere on disk and logs it nowhere; the page holds it and the Kit's
text until the opened Kit is left or a file takes its place. [PRIVACY.md](PRIVACY.md) says what
it holds while another file or link is read. `kitden open <link>` passes it in the address's `#` part, which the
browser does not send to the page's server; the page removes it from the address, also when it
is put there later. Your shell history keeps the `kitden open <link>` command, and your
browser's history may keep the address it opened. After **Share link**, your clipboard holds
the link until you copy something else.

## What happens next

Kitden has one maintainer. You get an answer within 7 days. A confirmed problem is fixed in a
new release, usually within 30 days, and the release notes say so. Please keep the problem
private until that release is out.

## Which version gets fixes

The latest release only. Update before you report.
