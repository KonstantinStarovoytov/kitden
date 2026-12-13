# Security

## Report a problem

Found a security problem in Kitden or its plugin? Please do not open a public issue. Report it
in private at https://github.com/KonstantinStarovoytov/kitden/security/advisories/new.

Say what you did, what happened and which version you run (`kitden --version`).

## Kit files

A Kit file (`kitden-kit.json`) comes from someone else. Kitden reads it on this computer with a
strict check: a file over 64 KiB, with a field it does not know, a repeated key or a value that
breaks a rule is refused whole, and the error never repeats a value from the file. Comparing a
Kit reads only this computer and changes nothing. A way around this check is a security
problem: report it as above.

Before a Kit skill can be added, Kitden reads it from GitHub at exactly the Kit's commit and
folder, with the same checks as a catalog add: GitHub's hosts only, no sign-in, size and file
limits, no symbolic links, nothing run. It never falls back to a branch or a newer commit. The
copy must have a `SKILL.md` whose name is the Kit's, use no files outside its folder and hold
no entry named `.git`; otherwise it is refused with a fixed reason. Each file of a folder must
have the size and git hash GitHub's file list gives for that commit, or nothing is kept. A copy
already in Kitden's cache, from a Kit check or a catalog add, is trusted as it is, as a catalog
add trusts it, and gets the same Kit checks. While Kitden runs, a copy whose files changed
after a check is refused; after a restart it is checked again as it is. A pinned commit fixes
which files you get, not whether they are safe: read them before you add them.

The check runs only when the page asks `POST /api/kits/resolve` with the Kit's text, the row
numbers picked (1 to 50, each once), one client that is on and one known project. It takes
nothing else: no path, command, address or change. Kitden reads the Kit again, compares it with
that project again and checks only a skill row that is **Missing** there and whose place is
free: no skill with that name for any client that reads the folder, nothing at that path, every
such client known, and for Codex a trusted project. Every other row gets a fixed reason.

A checked skill is added only as an ordinary skill add, through preview, Apply with a backup,
verify and Undo. Its id is kept in memory and holds the source, its files, the client and the
project. An add with that id must name the same project and client, or it is refused; it never
becomes an add for all projects. The preview checks the copy and the place against Kitden's
last read of the setup. Before Apply, Kitden reads the setup again and checks the place and the
clients that read the folder once more; if they changed, nothing is written and the preview
stays. The preview and Apply refuse a copy whose files are not the checked ones, and a folder
that appeared at the target is never overwritten. The check covers each file's name and bytes,
not its mode: a file in Kitden's copy that was made executable later is added that way.

## What happens next

Kitden has one maintainer. You get an answer within 7 days. A confirmed problem is fixed in a
new release, usually within 30 days, and the release notes say so. Please keep the problem
private until that release is out.

## Which version gets fixes

The latest release only. Update before you report.
