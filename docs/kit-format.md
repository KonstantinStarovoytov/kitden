# The Kit file format

A Kit is one UTF-8 JSON file that lets a person share skills, plugins and MCP servers.
There are two shapes. Kitden reads both with one reader.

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
the lower-case hex SHA-256 of those bytes.

Example with one skill:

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

Kitden writes the file with two-space indents, skills sorted by name, files by path, and a
line break at the end.

## Rules

- The whole file is at most 2 MiB, holds at most 100 files, and at most 50 items: Kit rows and
  skills together.
- No field appears twice in any object.
- `name`: 1 to 60 characters after trimming spaces, with at least one letter or digit; no
  control characters, line breaks, text-direction marks, byte order mark, or private-use,
  unassigned or lone surrogate characters; nothing that looks like a password or token. That
  check is a guess and can miss a secret.
- A skill's name: letters, digits, `.`, `_` and `-`, starting with a letter or digit, up to 100
  characters, not ending in `.`. No two skills share a name, ignoring case, and a skill does not
  share a name with a skill row of `kit`.
- A path: relative, with `/` between parts, at most 512 characters and 12 parts. Each part
  follows the skill-name rule, may start with one `.`, and is not `.git`.
- A file type is one of `.md`, `.markdown`, `.txt`, `.json`, `.yaml`, `.yml`, `.csv`.
- `text` holds no NUL character and no lone surrogate.
- Each skill has exactly one `SKILL.md`, at its top. No other file or folder is named
  `skill.md` in any case, and no part is `.claude-plugin`.
- Two paths may not differ only in case, at any level (`Docs/a.md` and `docs/b.md`), and a
  file may not also be a folder (`a.md` and `a.md/b.md`).
- If `SKILL.md` has a `name:` in its front matter, it has exactly one, equal to the skill's name,
  and every Kitden reader reads it the same way (so `name: x # note` is refused).

A file that breaks any rule is refused as a whole, with a short reason.

## Opening a Kit with files

Only a **Missing** skill can be added; with **Yours differs** your copy stays and is never
replaced. The check never goes online: Kitden writes the files once into its own folder (modes
`0644` and `0755`), checks the copy and moves it into place, then adds it through preview,
Apply and Undo. Kitden does not run the files while importing them; Claude Code may run a
skill's `hooks` or `` !`command` `` lines once it loads it, and the check says so.
