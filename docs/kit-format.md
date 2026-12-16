# The Kit file format

A Kit is one UTF-8 JSON file to share skills, plugins and MCP servers, in one of two shapes.
A Kit link is a secret GitHub gist that holds one such file, named `kitden-kit.json`.

## Version 1: references only

`kitden-kit.json` names public items by repository, commit and folder. See
[kitden-kit.json](kitden-kit.json) for a sample. Its top level has exactly `version` (the
number 1) and `items` (1 to 50 rows). Each row has `kind` (`skill`, `plugin` or `mcp`) and
only that kind's fields: a skill has `name`, `repo`, `commit` and `path`; a plugin has `name`
and `repo`; a server has `registry`. The file is at most 64 KiB.

## A Kit with files

A Kit with files also carries the text of the person's own skills. Its top level has exactly
these fields, and `name` may be left out:

| Field | Value |
|---|---|
| `format` | `"kitden-kit-with-files"` |
| `version` | the number `1` |
| `name` | the Kit's name (optional; never empty or `null`) |
| `kit` | a version 1 Kit object, or `null` |
| `skills` | 1 to 50 skills |

A skill is `{"name": ..., "files": [...]}` with 1 to 100 files. A file has exactly `path`,
`size`, `sha256` and `text`: `size` is the number of UTF-8 bytes of `text`, and `sha256` is
the lower-case hex SHA-256 of those bytes. Kitden writes two-space indents, skills sorted by
name, files by path, and a line break at the end. Example with one skill:

```json
{
  "format": "kitden-kit-with-files",
  "version": 1,
  "name": "Notes",
  "kit": null,
  "skills": [
    {
      "name": "notes",
      "files": [
        {
          "path": "SKILL.md",
          "size": 38,
          "sha256": "740e9d07a05ef8e60ad54b8195cc4786ff73cfffad16af21e0d3c20e08838d41",
          "text": "---\nname: notes\n---\nKeep short notes.\n"
        }
      ]
    }
  ]
}
```

## Rules

- At most 2 MiB, 100 files and 50 items (Kit rows and skills together). No field twice.
- `name`: 1 to 60 characters after trimming, at least one letter or decimal digit; no control
  characters, line breaks, text-direction controls or marks, byte order mark, private-use,
  unassigned or lone surrogate characters, and nothing that looks like a password or token.
- A skill's name: ASCII letters, digits 0-9, `.`, `_` and `-`, starting with a letter or digit,
  up to 100 characters, not ending in `.`. No two skills share a name, ignoring case, nor with
  a skill row of `kit`.
- A path: relative, `/` between parts, at most 512 characters and 12 parts. Each part follows
  the skill-name rule, may start with one `.`, is at most 100 characters, and is not `.git`.
- A file type is one of `.md`, `.markdown`, `.txt`, `.json`, `.yaml`, `.yml`, `.csv`.
- `text` holds no NUL character and no lone surrogate.
- Each skill has exactly one `SKILL.md`, at its top. No other file or folder is named
  `skill.md` in any case, and no part is `.claude-plugin`.
- Two paths may not differ only in case, at any level (`Docs/a.md` and `docs/b.md`), and a
  file may not also be a folder (`a.md` and `a.md/b.md`).
- `SKILL.md`'s front matter ends at the first line that is exactly `---`. A `name:` there is
  the only one, equals the skill's name, and reads the same to every Kitden reader (so
  `name: x # note`, or a `---` inside a value before it, is refused).

A file that breaks any rule is refused as a whole, with a short reason. Kitden does not share
a skill that may hold a secret: a token shape, a URL with a password, a private key, or a field
named like a password, secret, token, API, access or private key, or authorization whose own
value has a word of 8 or more characters with a letter and a digit, not a reference such as
`${NAME}`. Nor does it share a skill whose text names a path in a named home folder (like
`/Users/<name>/`). The secret check is a guess and can miss a secret.

## Opening a Kit with files

Only a **Missing** skill can be added; with **Yours differs** your copy stays. A carried skill
is never checked online (public references in the same Kit still are, on GitHub): Kitden
writes its files once into its own folder (modes `0644` and `0755` there; the copy added to a
project has the same modes), checks it, moves it into place, then adds it through preview,
Apply and Undo. Nothing runs while importing. Claude Code may run a skill's `hooks` or
`` !`command` `` lines once it loads it; Kitden guesses this from the text and says so.
