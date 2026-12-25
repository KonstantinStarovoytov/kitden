import re
from pathlib import Path

ROOT = Path(__file__).parents[2]


def test_the_start_link_is_not_called_one_time():
    text = (ROOT / "src/kitden/web/security.py").read_text()
    assert "one-time" not in text and "The link works while the page runs" in text


def test_guide_says_where_secrets_go_and_what_the_agents_server_does():
    readme = " ".join((ROOT / "docs/guide.md").read_text().split())
    assert (
        "Credentials go to the server they belong to, or to a gateway you move that server into."
    ) in readme
    assert (
        "Servers moved into the gateway add their tools, which do what those servers do." in readme
    )


def test_docs_promise_no_undo_they_cannot_keep():
    # Undo can be blocked (a file changed after Apply), and backups stay for 30 days.
    guide = " ".join((ROOT / "docs/guide.md").read_text().split())
    assert "Look at each change first. Apply keeps a backup for Undo." in guide
    for name in ("README.md", "docs/guide.md"):
        # As words of their own: "how many times" is not the promise.
        assert not re.search(r"\bany time\b", (ROOT / name).read_text()), name


def test_readme_is_short_and_the_guide_names_the_page_words():
    text = (ROOT / "README.md").read_text()
    # The README has five parts, the part for agents and three commands; the details live in
    # the guide. The limit grew with the page up to 170 lines on 2026-12-10 (every way to
    # install, folded under "Other ways to install"); the page of 2026-12-24 is shorter.
    assert len(text.splitlines()) <= 170
    assert "docs/images/readme/context-light.png" in text
    assert "docs/guide.md" in text
    guide = " ".join((ROOT / "docs/guide.md").read_text().split())
    assert guide.count("Compare two clients to fill the gaps between them.") == 1
    for words in ("Show changes", "Redo…", "See it on the map"):
        assert words in guide, words


def test_the_check_before_a_release_names_the_management_actions():
    check = (ROOT / "docs/test-cases.md").read_text()
    for words in ("Remove", "Put back", "a comparison's adds", "an add into a project"):
        assert words in check, words


def test_docs_name_the_demo_and_the_write_boundary():
    readme = " ".join((ROOT / "README.md").read_text().split())
    assert "kitden demo" in readme
    assert "uvx --python 3.13 kitden demo" in readme
    assert "uv tool install --python 3.13 kitden" in readme
    guide = " ".join((ROOT / "docs/guide.md").read_text().split())
    assert (
        "Kitden writes to your home folder, its own data folder, known projects "
        "and detected client settings folders."
    ) in guide
    development = (ROOT / "docs/development.md").read_text()
    assert "kitden demo" in development and "build_demo_home" in development


def test_the_check_before_a_release_turns_strict_mode_on_in_the_servers_details():
    cases = " ".join((ROOT / "docs/test-cases.md").read_text().split())
    assert "Turn strict mode on…" in cases
    assert "Strict: only tools you turned on" not in cases


IMAGES = "https://raw.githubusercontent.com/KonstantinStarovoytov/kitden/main/docs/images/"


def test_every_readme_image_is_a_local_file_or_a_link():
    readme = (ROOT / "README.md").read_text()
    images = re.findall(r'src="([^"]+)"', readme)
    assert images
    marked = re.findall(r"!\[[^\]]*\]\(([^)\s]+)\)", readme)
    for image in images + marked:
        image = image.removesuffix("#gh-light-mode-only").removesuffix("#gh-dark-mode-only")
        if image.startswith("docs/images/"):
            assert (ROOT / image).is_file(), image
        else:
            assert image.startswith("https://"), image


def test_each_readme_picture_has_a_light_and_a_dark_copy():
    # GitHub hides the copy for the other theme by its chosen theme, also when it is switched
    # on an open page; <picture> followed the switch only after a reload (2026-11-16).
    readme = (ROOT / "README.md").read_text()
    assert "<picture" not in readme
    pairs = re.findall(
        r'<img src="([^"#]+)#gh-light-mode-only"([^>]*)>\n *'
        r'<img src="([^"#]+)#gh-dark-mode-only"([^>]*)>',
        readme,
    )
    assert len(pairs) == readme.count("#gh-light-mode-only") == readme.count("#gh-dark-mode-only")
    assert len(pairs) == 5
    for light, light_rest, dark, dark_rest in pairs:
        assert light_rest == dark_rest, light
        stem, kind = light.rsplit(".", 1)
        assert dark in (f"{stem.removesuffix('-light')}-dark.{kind}", f"{stem}-dark.{kind}"), dark


def test_the_readme_names_no_old_review():
    readme = " ".join((ROOT / "README.md").read_text().split())
    assert "Every change opens a review first" not in readme
    assert "review.jpg" not in readme


def test_the_readme_has_five_parts_and_four_pictures_in_both_themes():
    readme = (ROOT / "README.md").read_text()
    # What the chat got, two clients side by side, a Kit for a teammate, the gateway's tools,
    # and what Kitden changes, in this order: what Kitden shows comes before what it changes
    # (2026-11-14). Each heading says the task in the words people search with (2026-12-24).
    parts = (
        "See which skills reached the chat",
        "See what Claude Code has and Codex lacks",
        "Send your skills to a teammate",
        "Turn off the MCP tools you do not want called",
        "What Kitden changes",
    )
    places = [readme.index(f"### {part}") for part in parts]
    assert places == sorted(places)
    for scene, kind in (("context", "png"), ("compare", "webp"), ("kit", "png"), ("tools", "webp")):
        for theme in ("light", "dark"):
            image = ROOT / f"docs/images/readme/{scene}-{theme}.{kind}"
            assert f"docs/images/readme/{scene}-{theme}.{kind}" in readme, image.name
            # Small enough for a phone on a slow line.
            assert image.stat().st_size <= 1_600_000, image.name
    # These are kept for posts, not shown here.
    for scene in ("pick-", "library-", "find-"):
        assert scene not in readme, scene


def test_the_readme_promises_no_more_than_the_code():
    readme = " ".join((ROOT / "README.md").read_text().split())
    # Servers are on the Gateway map, Kitden writes its own cache and goes online for catalogs,
    # backups stay 30 days, and Undo of a removed plugin does not bring its saved options back.
    for wide in (
        "Every change can be undone",
        "Everything stays on your computer",
        "on one map",
        "Nothing is written",
    ):
        assert wide not in readme, wide
    # A gateway rule covers calls through Kitden only, and so does the count of calls. A server
    # moved in reaches the clients connected to the gateway, not every client there is.
    assert "for calls that go through Kitden" in readme
    assert "every connected agent gets it" in readme
    assert "every agent you use gets it" not in readme
    assert "called through the gateway" in readme
    assert "Backups stay 30 days" in readme
    # The newest 100 changes keep their backups past 30 days (PRIVACY.md), and Undo of a removed
    # plugin installs it again without its saved options (docs/guide.md).
    assert "the newest 100 changes always keep theirs" in readme
    assert "without its saved options" in readme
    # `kitden scan` writes Kitden's own versions.json (PRIVACY.md): it changes no client's
    # settings, which is less than "read-only".
    assert "read-only" not in readme
    assert "changes none of their settings" in readme
    # Only a repository the reader adds is searched, and a remote server is reached on every
    # call once it is added.
    assert "any public GitHub repository you add" in readme
    assert "the remote servers you add" in readme
    # The MCP entry is the gateway's too, so it can bring tools that write.
    assert "Both ways only read" not in readme
    # `kitden demo` hides the controls that add a Kit's skills: the Kit part sends nobody there.
    kit = readme[readme.index("### Send your skills to a teammate") :]
    kit = kit[: kit.index("### Turn off")]
    assert "demo" not in kit and "sample" not in kit
    # A Kit does not carry everything picked: an item with no public reference is left out
    # unless Include files takes it as text, and a skill with a script never travels.
    assert "**Include files**" in kit and "left out" in kit
    assert "No account and no Kitden server" not in readme


def test_the_security_page_says_how_to_report_in_private():
    text = " ".join((ROOT / "SECURITY.md").read_text().split())
    assert "https://github.com/KonstantinStarovoytov/kitden/security/advisories/new" in text
    assert "do not open a public issue" in text.lower()


def test_guide_names_the_search_words_and_what_a_move_in_gives():
    # Lantern on #231: the page's new words are in the guide too.
    guide = " ".join((ROOT / "docs/guide.md").read_text().split())
    assert '"Search skills, plugins, servers and tools…"' in guide
    assert "can move into the gateway" in guide


def test_privacy_says_what_a_skills_stored_task_code_is_made_of():
    # The code is a hash of the skill's name (and a project's, for its own skill): a guessed name
    # can be checked against it, so the policy does not say "no skill name".
    text = " ".join((ROOT / "PRIVACY.md").read_text().split())
    assert (
        "the task ids under a short code made from the skill's name and, for a project's own"
        " skill, from the project too."
    ) in text


def test_design_says_the_filters_counts_follow_corrections():
    text = (ROOT / "docs/design.md").read_text()
    assert "The filter's counts and the map's cards follow with no request." in text
    assert "as the server answered" not in text
