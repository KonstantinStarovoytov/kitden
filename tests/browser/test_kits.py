"""A Kit between homes: the file the Kits page saves (test_kits_page.py) is opened in another home
(test_kits_opened.py), and its skills are added and taken away. The Library's + Add names no Kit.
What the Kit tests share is here: the Kit files, the sandbox homes and GitHub's table."""

import contextlib
import json
import re
import shutil
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from playwright.sync_api import expect

from kitden import cli, discovery, kit_link
from kitden.gateways import data_dir
from kitden.update.check import cached_latest
from kitden.views.inventory import build_inventory
from kitden.web.app import create_app
from tests.browser.conftest import START, new_tab, open_tab, serving, wait_until
from tests.conftest import guarded_lookups
from tests.fake_gist import FakeGitHub
from tests.offline import STAND_INS, canned_download
from tests.unit.test_kit_sources import (
    PRIVATE_SKILL,
    edit_json,
    make_sandbox_a,
    make_sandbox_b,
    write_skill,
)

pytestmark = pytest.mark.browser

ADD = "Add plugins, skills or servers from the catalogs"
COMPARE = "/api/kits/compare"
NAMES = ["release-notes", "brandkit", "code-review", "format"]


def skill(name: str) -> dict:
    return {
        "kind": "skill",
        "name": name,
        "repo": "demo-owner/review-skills",
        "commit": "a" * 40,
        "path": f"skills/{name}",
    }


KIT = {
    "version": 1,
    "items": [
        *map(skill, NAMES),
        {"kind": "plugin", "name": "team-tools", "repo": "demo-owner/team-tools"},
        {"kind": "mcp", "registry": "org.example/reviews"},
    ],
}
ROWS = [*NAMES, "team-tools", "org.example/reviews"]


@pytest.fixture
def before_start():
    """A second brandkit in atlas: Claude Code there has two skills of that name."""

    def write(home):
        folder = home / "work/atlas/.claude/skills/brandkit"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text("---\nname: brandkit\ndescription: A copy.\n---\nCopy.\n")

    return write


@pytest.fixture
def kit_file(tmp_path):
    """The Kit as a sender's download: outside the sample's home."""
    path = tmp_path / "download" / "kitden-kit.json"
    path.parent.mkdir()
    path.write_text(json.dumps(KIT, indent=2))
    return path


def asked(page) -> list:
    """Every compare request the page sends, as it goes."""
    requests: list = []
    page.on("request", lambda r: r.url.endswith(COMPARE) and requests.append(r))
    return requests


def open_add(page):
    page.get_by_role("link", name="Library", exact=True).click()
    drawn(page)
    page.get_by_role("button", name=ADD).click()
    panel = page.locator("#drawer")
    panel.get_by_role("button", name="On this computer").click()
    expect(panel.get_by_role("heading", name="Add a plugin or skill")).to_be_visible()
    return panel


def drawn(page) -> None:
    """Wait until the Library has stopped drawing. Each late read puts new buttons in its head,
    and a press during which its button is replaced is no click (seen in WebKit)."""
    add = page.locator('#main [data-focus="add:plugins"]')
    expect(add).to_be_visible()
    deadline = time.monotonic() + 15
    while True:
        add.evaluate("n => { n.dataset.seen = '1'; }")
        page.wait_for_timeout(700)
        if add.get_attribute("data-seen"):
            return
        assert time.monotonic() < deadline, "the page kept drawing"


def test_the_add_panel_has_no_kit_entry(browser, kit_site):
    # Not the demo: only here the old panel had both entries.
    with kit_tab(browser, kit_site) as page:
        panel = open_add(page)
        expect(panel.get_by_role("button", name="Add a marketplace…")).to_be_visible()
        expect(panel.get_by_role("button", name=re.compile("Open a Kit"))).to_have_count(0)
        expect(panel.locator('input[type="file"]')).to_have_count(0)


def tab_to(page, test: str, limit: int = 80) -> None:
    """Tab until `test` (a script on document.activeElement, `a`) is true. WebKit on a Mac, as
    Safari, moves to buttons with Option+Tab (test_context_groups.py)."""
    key = "Alt+Tab" if page.context.browser.browser_type.name == "webkit" else "Tab"
    for _ in range(limit):
        page.keyboard.press(key)
        if page.evaluate(
            f"(() => {{ const a = document.activeElement; return Boolean({test}); }})()"
        ):
            return
    raise AssertionError(f"Tab never reached: {test}")


@contextlib.contextmanager
def refusing_tab(browser, demo):
    """A tab as open_tab's, for a test where the route refuses a file on purpose: Chromium and
    WebKit log a refused request in the console (test_gone_preview.py own_errors), so only the
    page's own errors fail it, and every refusal is listed as (path, status)."""
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    page, errors = new_tab(context, demo.url)
    refused: list = []
    page.on(
        "response", lambda r: r.status >= 400 and refused.append((r.url.split("?")[0], r.status))
    )
    yield page, refused
    context.close()
    own = [e for e in errors if not e.startswith("Failed to load resource:")]
    if own:
        pytest.fail("The page had errors:\n" + "\n".join(own))


def held_first(held: list):
    """A route handler that holds the first request in `held` and lets the others through."""

    def handle(route):
        if held:
            route.continue_()
        else:
            held.append(route)

    return handle


# --- Two homes: one shares, one compares ----------------------------------------------------------
# Sandbox A shares and sandbox B compares (tests/unit/test_kit_sources.py): homes from the test
# fixtures with an offline catalog, served as `kitden open` serves a home, with the network guard
# on. In A, review was added through Kitden (a proven public copy), lint is a hand copy of the
# public lint, a private skill has no public reference, and team-tools is a public plugin.

EXPORT = "/api/kits/export"


def answering(real, urls: list):
    """The sandbox's catalog, and an empty answer from the other catalogs the search panel reads
    first (skills.sh, Claude plugins), so a search there is no error. Each address asked goes in
    `urls`."""

    def read(url):
        urls.append(url)
        try:
            return real(url)
        except AssertionError:
            if url.startswith("https://skills.sh/"):
                return {"skills": []}
            if url.endswith("/commits/HEAD"):
                return {"sha": "0" * 40}
            if "/git/trees/" in url:
                return {"tree": []}
            raise

    return read


@contextlib.contextmanager
def sandbox_page(make, root, monkeypatch, **options):
    """A sandbox home made by `make` and served on a free port, until the block ends. `options`
    go to create_app (`find`: a fake `gh`)."""
    guard = guarded_lookups(monkeypatch)
    next(guard)
    for module, name, value in STAND_INS:
        if name != "download":
            monkeypatch.setattr(module, name, value)
    made_home = make(root, monkeypatch)
    home, project = made_home[0], made_home[1]
    urls: list[str] = []
    monkeypatch.setattr(discovery, "read_json", answering(discovery.read_json, urls))
    # No update check, client version or process list from outside the sandbox. Today's version
    # check is done before the page starts, so the page writes no file of its own for it.
    cached_latest(home, "uv", datetime.now(UTC), canned_download)
    quiet = {"fetch": canned_download, "version_refresh": dict, "processes": list, **options}
    made = cli._page(create_app, lambda **more: build_inventory(home, **more), home, START, **quiet)
    assert made is not None, f"no free port from {START}"
    app, port, _, url = made
    try:
        with serving(app, port):
            yield SimpleNamespace(home=home, project=project, url=url, urls=urls, app=app)
    finally:
        next(guard, None)  # fails the test when it tried to connect outside


@pytest.fixture
def sender(tmp_path, monkeypatch):
    with sandbox_page(make_sandbox_a, tmp_path / "a", monkeypatch) as served:
        yield served


@pytest.fixture
def recipient(tmp_path, monkeypatch):
    with sandbox_page(make_sandbox_b, tmp_path / "b", monkeypatch) as served:
        yield served


def files_of(home: Path) -> dict:
    """Every file under a home, with its bytes."""
    return {
        str(p.relative_to(home)): p.read_bytes()
        for p in sorted(home.rglob("*"))
        if p.is_file() and not p.is_symlink()
    }


def client_files(home: Path) -> dict:
    """Every file under the home but Kitden's own folder: the clients' files."""
    own = data_dir(home).relative_to(home).as_posix()
    return {k: v for k, v in files_of(home).items() if not k.startswith(f"{own}/")}


def exports(page) -> list:
    """Every export request the page sends, as it goes."""
    requests: list = []
    page.on("request", lambda r: r.url.endswith(EXPORT) and requests.append(r))
    return requests


def save_kit(page, path: Path, *names: str, files: bool = False) -> None:
    """The sender's half: a New Kit of website's `names` on the Kits page, saved at `path`. One
    with files is called Team Kit."""
    from tests.browser.test_kits_page import build, key, room, saved

    build(page, *names)
    count = f"{len(names) - 1} of {len(names)} included"
    if files:
        key(page, "kits:name").fill("Team Kit")
        page.get_by_role("switch", name="Include files").click()
        count += " · 2 as files"
    expect(room(page)).to_have_text(count)
    saved(page, path)


def listed(panel, name: str):
    return panel.get_by_role("list", name=name).get_by_role("listitem")


def test_a_kit_shared_in_one_home_is_all_here_in_another_and_both_stay_the_same(
    browser, sender, recipient, tmp_path
):
    from tests.browser.test_kits_opened import item, open_for, rows

    a_before, b_before = files_of(sender.home), files_of(recipient.home)
    saved = tmp_path / "download" / "kitden-kit.json"
    saved.parent.mkdir()
    with open_tab(browser, sender.url) as page:
        save_kit(page, saved, "review", PRIVATE_SKILL)
    with open_tab(browser, recipient.url) as page:
        open_for(page, saved, "api")
        expect(rows(page)).to_have_count(1)
        expect(item(page, "review").get_by_role("img", name="Already here")).to_be_visible()
    # Sharing and comparing read only: both homes are as they were, byte for byte.
    assert files_of(sender.home) == a_before
    assert files_of(recipient.home) == b_before
    assert not any(PRIVATE_SKILL in url for url in sender.urls + recipient.urls)


# --- A Kit with files -----------------------------------------------------------------------------
# A as above, with lint changed by hand and a skill `tok` whose notes hold a token: lint and the
# private skill go as files, tok is left out. B as it is: its lint is its own.

LINT_TEXT = "---\nname: lint\ndescription: Lint the code.\n---\nRun lint, then fix it.\n"
TOKEN_NOTE = "ghp_" + "b" * 36 + "\n"


def make_mixed(root: Path, monkeypatch):
    made = make_sandbox_a(root, monkeypatch)
    skills = made[0] / ".claude/skills"
    (skills / "lint/SKILL.md").write_text(LINT_TEXT)
    write_skill(skills / "tok", {"SKILL.md": "---\nname: tok\n---\nHi.\n", "notes.md": TOKEN_NOTE})
    return made


@pytest.fixture
def mixed(tmp_path, monkeypatch):
    with sandbox_page(make_mixed, tmp_path / "a", monkeypatch) as served:
        yield served


LINK = "/api/kits/link"
GIST_LINK = "https://gist.github.com/someone/0123456789abcdef0123"
REVISION = "a" * 40
PRIVATE_FOLDER = "acme-merger"


def make_private_folder(root: Path, monkeypatch):
    """Sandbox A with one more project, whose folder has a private name."""
    made = make_sandbox_a(root, monkeypatch)
    project = made[0] / "work" / PRIVATE_FOLDER
    project.mkdir()
    edit_json(
        made[0] / ".claude.json",
        lambda d: d.setdefault("projects", {}).update({str(project): {}}),
    )
    return made


@pytest.fixture
def linker(tmp_path, monkeypatch):
    """That sandbox with a fake GitHub (tests/fake_gist.py): its `gh`, and its files to read."""
    monkeypatch.setenv("GH_CONFIG_DIR", str(tmp_path / "gh-config"))
    github = FakeGitHub(tmp_path / "github")
    options = {"find": github.find, "get_link": github.get}
    with sandbox_page(make_private_folder, tmp_path / "a", monkeypatch, **options) as served:
        served.github = github
        yield served


@contextlib.contextmanager
def clipboard_tab(browser, url: str):
    """A tab whose clipboard the test can read: Chromium grants reading and writing, WebKit
    reading only (it writes on a press). Firefox grants neither: it gets a stand-in for writeText
    that keeps the text, and the test reads that."""
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    grants = {"chromium": ["clipboard-read", "clipboard-write"], "webkit": ["clipboard-read"]}
    granted = browser.browser_type.name in grants
    if granted:
        context.grant_permissions(grants[browser.browser_type.name])
    else:
        context.add_init_script(
            "navigator.clipboard.writeText = async (t) => { window.copiedText = t; };"
        )
    tab, errors = new_tab(context, url)
    tab.copied = lambda: tab.evaluate(
        "navigator.clipboard.readText()" if granted else "window.copiedText"
    )
    # A refusal on purpose is logged by Chromium and WebKit (refusing_tab): listed, not failed.
    tab.refused = []
    tab.on("response", lambda r: r.status >= 400 and tab.refused.append((r.url, r.status)))
    yield tab
    context.close()
    own = [e for e in errors if not e.startswith("Failed to load resource:")]
    if own:
        pytest.fail("The page had errors:\n" + "\n".join(own))


def test_a_kit_with_files_adds_a_skill_and_undo_takes_it_away(browser, mixed, recipient, tmp_path):
    from tests.browser.test_kits_opened import item, key, open_for, preview, state_of, title, want

    saved = tmp_path / "download" / "kitden-kit-team-kit.json"
    saved.parent.mkdir()
    with open_tab(browser, mixed.url) as page:
        save_kit(page, saved, "review", "lint", PRIVATE_SKILL, "tok", files=True)
    skills = recipient.home / "work/api/.agents/skills"
    before = files_of(skills)
    text = (mixed.home / ".claude/skills" / PRIVATE_SKILL / "SKILL.md").read_text()
    with open_tab(browser, recipient.url) as page:
        checks = resolves(page)
        open_for(page, saved, "api")
        expect(title(page)).to_have_text("Team Kit")
        expect(want(page, PRIVATE_SKILL)).to_be_visible()
        expect(item(page, "lint")).to_contain_text("Yours differs")
        expect(want(page, "lint")).to_have_count(0)
        # A skill the file carries is checked at once, offline: no notice, no GitHub words.
        want(page, PRIVATE_SKILL).click()
        with page.expect_response(lambda r: r.url.endswith(RESOLVE)):
            key(page, "kits:check").click()
        expect(state_of(page, PRIVATE_SKILL)).to_have_text("Checked")
        expect(page.get_by_text("Kitden will contact GitHub")).to_have_count(0)
        expect(page.locator("#main .kit-build-foot details.tech")).to_have_count(0)
        expect(key(page, "kits:confirm")).to_be_hidden()
        assert len(checks) == 1 and checks[0].post_data_json["rows"] == [3]
        mine = item(page, PRIVATE_SKILL)
        mine.get_by_text("Details", exact=True).click()
        expect(mine).to_contain_text("Kit file")
        expect(mine.locator("pre")).to_have_text(text)
        expect(mine.get_by_role("link", name="Open on GitHub")).to_have_count(0)
        # Preview, Apply: the skill is added; compared again by itself, its files are here.
        preview(page, 1)
        dock = page.locator("#dock")
        expect(dock).to_contain_text(f"Add {PRIVATE_SKILL} to Codex in api")
        with page.expect_response(lambda r: r.url.endswith("/apply")):
            dock.get_by_role("button", name="Apply", exact=True).click()
        expect(dock.get_by_role("button", name="Undo", exact=True)).to_be_visible()
        assert (skills / PRIVATE_SKILL / "SKILL.md").read_text() == text
        expect(mine.get_by_role("img", name="Same files")).to_be_visible()
        # Undo from Changes: the client folder is as it was, byte for byte.
        page.get_by_role("link", name="Changes", exact=True).click()
        undo = page.get_by_role("listitem").filter(has_text=PRIVATE_SKILL)
        with page.expect_response(lambda r: r.url.endswith("/undo")):
            undo.get_by_role("button", name="Undo", exact=True).click()
        wait_until(lambda: files_of(skills) == before, 15)
    assert files_of(skills) == before


FETCH = "/api/kits/fetch"
GIST_ID = "0123456789abcdef0123"
GIST_RAW = f"https://gist.githubusercontent.com/someone/{GIST_ID}/raw/{REVISION}/kitden-kit.json"


@pytest.fixture
def link_recipient(tmp_path, monkeypatch):
    """Sandbox B; a Kit link's file is read from `served.gists` (address to bytes), and each
    address asked is listed in `served.asked`. Nothing goes to the network."""
    gists: dict[str, bytes] = {}
    asked: list[str] = []

    def get(address: str) -> bytes:
        asked.append(address)
        if address not in gists:
            raise kit_link.Status(404)
        return gists[address]

    with sandbox_page(make_sandbox_b, tmp_path / "b", monkeypatch, get_link=get) as served:
        served.gists, served.asked = gists, asked
        yield served


# --- Pick missing skills, check their sources, add them through the tray --------------------------
# The sample served as `kitden open` serves a home (the `sample` fixture: offline stand-ins and the
# network guard), with GitHub answering from a table at fixed commits. The Kit is compared with
# Codex in atlas, whose skills folder (.agents/skills) is there already.

RESOLVE = "/api/kits/resolve"
KIT_REPO = "acme/kit-skills"
KIT_SHA = "a" * 40
GONE_SHA = "c" * 40
TIDY_TEXT = "---\nname: tidy\ndescription: Tidy files.\n---\nRead before editing.\n"
# Longer than the 20000 characters the page is given: the row says it shows only the start.
FMT_TEXT = "---\nname: fmt\ndescription: Format files.\n---\n" + "Format each file.\n" * 1300
GITHUB_FILES = {
    "skills/tidy/SKILL.md": TIDY_TEXT,
    "skills/fmt/SKILL.md": FMT_TEXT,
    "skills/fmt/run.sh": "#!/bin/sh\necho fmt\n",
}
SKILLS = ".agents/skills"
# A tidy of the person's own, in another client's folder that reads the same project.
OTHER_TIDY = "---\nname: tidy\ndescription: Mine.\n---\nMine.\n"


def kit_skill(name: str, commit: str = KIT_SHA) -> dict:
    return {
        "kind": "skill",
        "name": name,
        "repo": KIT_REPO,
        "commit": commit,
        "path": f"skills/{name}",
    }


ADD_KIT = {
    "version": 1,
    "items": [
        kit_skill("tidy"),
        kit_skill("fmt"),
        {"kind": "plugin", "name": "team-tools", "repo": "demo-owner/team-tools"},
        {"kind": "mcp", "registry": "org.example/reviews"},
    ],
}


def github_table() -> dict:
    """GitHub at KIT_SHA, the tests/unit/test_discovery.py way: exact addresses only."""
    from tests.unit.test_discovery import archive, blob_node

    table = {
        f"https://api.github.com/repos/{KIT_REPO}/git/trees/{KIT_SHA}?recursive=1": json.dumps(
            {"tree": [blob_node(p, t) for p, t in GITHUB_FILES.items()]}
        ).encode(),
        f"https://codeload.github.com/{KIT_REPO}/zip/{KIT_SHA}": archive(
            {f"kit-skills-{KIT_SHA}/{p}": t for p, t in GITHUB_FILES.items()}
        ),
    }
    for path, text in GITHUB_FILES.items():
        table[discovery.raw_url(KIT_REPO, KIT_SHA, path)] = text.encode()
    return table


def recorded_github(monkeypatch) -> list[str]:
    """GitHub answers from the table: every address the server asks it for goes in the list."""
    table = github_table()
    seen: list[str] = []

    def fetch(url):
        if "github" in url:
            seen.append(url)
            if url in table:
                return table[url]
            from tests.unit.test_discovery import not_found

            raise not_found(url)
        return canned_download(url)

    # A sandbox reads JSON from a table of its own: this repository's comes from here there too.
    read = discovery.read_json

    def read_json(url):
        return json.loads(fetch(url)) if KIT_REPO in url else read(url)

    monkeypatch.setattr(discovery, "download", fetch)
    monkeypatch.setattr(discovery, "read_json", read_json)
    return seen


def add_kit(tmp_path: Path) -> Path:
    """ADD_KIT as a sender's download."""
    path = tmp_path / "download" / "kitden-kit.json"
    path.parent.mkdir()
    path.write_text(json.dumps(ADD_KIT, indent=2))
    return path


@pytest.fixture
def kit_site(sample, monkeypatch, tmp_path):
    """The sample with GitHub's table: every address the server asks for goes in `seen`."""
    seen = recorded_github(monkeypatch)
    # The sample's broken Cursor file is in another project (website): it does not stop an add.
    path = add_kit(tmp_path)
    return SimpleNamespace(home=sample.home, url=sample.url, seen=seen, kit=path, tmp=tmp_path)


@contextlib.contextmanager
def kit_tab(browser, site, answers: tuple[int, ...] = ()):
    """A 1280 by 800 tab on the Kit site, once the page read the setup. Any console or page
    error fails the test, except the browser's own line for an answer with a status in
    `answers` (an Apply the server refused or put back answers 409 or 500)."""
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    page, errors = new_tab(context, site.url)
    try:
        with page.expect_response(lambda r: "/api/overview" in r.url, timeout=15000):
            page.locator("#rescan").click()
        yield page
    finally:
        context.close()
    allowed = [f"the server responded with a status of {code} " for code in answers]
    left = [e for e in errors if not any(a in e for a in allowed)]
    if left:
        pytest.fail("The page had errors:\n" + "\n".join(left))


def github_asks(*names: str) -> set[str]:
    """The addresses a check of these skills asks GitHub for: the file list at the commit and
    each of their files (no archive: none of them is at the repository's root)."""
    asks = {f"https://api.github.com/repos/{KIT_REPO}/git/trees/{KIT_SHA}?recursive=1"}
    for path in GITHUB_FILES:
        if any(path.startswith(f"skills/{name}/") for name in names):
            asks.add(discovery.raw_url(KIT_REPO, KIT_SHA, path))
    return asks


def watch_dock(page) -> None:
    """Every text the dock shows from now on, kept in the page (window.dockWords)."""
    page.evaluate(
        """() => {
            const dock = document.querySelector('#dock');
            window.dockWords = [dock.textContent];
            new MutationObserver(() => window.dockWords.push(dock.textContent))
                .observe(dock, { childList: true, subtree: true, characterData: true });
        }"""
    )


def tab_key(page) -> str:
    """Tab to the next button: WebKit on a Mac, as Safari, uses Option+Tab (tab_to)."""
    return "Alt+Tab" if page.context.browser.browser_type.name == "webkit" else "Tab"


def tree(home: Path) -> dict:
    """Every path under the home outside Kitden's own folder: folders, links and file bytes."""
    own = data_dir(home)
    out = {}
    for p in sorted(home.rglob("*")):
        if p == own or own in p.parents:
            continue
        key = p.relative_to(home).as_posix()
        if p.is_symlink():
            out[key] = ("link", str(p.readlink()))
        elif p.is_dir():
            out[key] = ("dir",)
        else:
            out[key] = ("file", p.read_bytes())
    return out


def resolves(page) -> list:
    """Every source check the page asks for, as it goes."""
    requests: list = []
    page.on("request", lambda r: r.url.endswith(RESOLVE) and requests.append(r))
    return requests


def checked_and_previewed(page, site):
    """The Kit opened, tidy and fmt picked, checked and in the tray: the dock."""
    from tests.browser.test_kits_opened import open_checked, preview

    open_checked(page, site.kit, "tidy", "fmt")
    preview(page, 2)
    dock = page.locator("#dock")
    expect(dock).to_contain_text("2 changes in preview")
    return dock


def test_a_failed_second_step_is_put_back_and_said_as_the_engine_says(
    browser, kit_site, monkeypatch
):
    from kitden.changes import engine

    real = engine.copy_folder

    def second_fails(source, target):
        if Path(target).name == "fmt":
            raise OSError(13, "Permission denied", str(target))
        return real(source, target)

    monkeypatch.setattr(engine, "copy_folder", second_fails)
    before = tree(kit_site.home)
    with kit_tab(browser, kit_site, (500,)) as page:
        dock = checked_and_previewed(page, kit_site)
        with page.expect_response(lambda r: r.url.endswith("/apply")) as applied:
            dock.get_by_role("button", name="Apply all").click()
        result = applied.value.json()
        assert result["state"] == "restored"
        assert result["error"].endswith("The original settings were restored.")
        expect(dock).to_contain_text("Nothing was changed")
        expect(dock).to_contain_text("did not go through.")
        expect(dock).to_contain_text("Kitden put the files back.")
        expect(dock.get_by_role("button", name="Try again")).to_be_visible()
    assert tree(kit_site.home) == before


def test_undo_keeps_a_newer_edit_of_the_added_skill(browser, kit_site):
    with kit_tab(browser, kit_site, (409,)) as page:
        dock = checked_and_previewed(page, kit_site)
        with page.expect_response(lambda r: r.url.endswith("/apply")):
            dock.get_by_role("button", name="Apply all").click()
        expect(page.get_by_role("button", name="Undo all")).to_be_visible()
        edited = kit_site.home / f"work/atlas/{SKILLS}/tidy/SKILL.md"
        edited.write_text(TIDY_TEXT + "My own line.\n")
        with page.expect_response(lambda r: r.url.endswith("/undo")) as undone:
            page.get_by_role("button", name="Undo all").click()
        assert undone.value.json()["state"] == "undo_blocked"
        expect(page.locator("#dock .toast")).to_contain_text("Undo stopped: ")
    assert edited.read_text() == TIDY_TEXT + "My own line.\n"


def mixed_kit(kit_site) -> None:
    """The site's Kit with two more skills: one that is here with the same files, and one with
    two copies here."""
    home = kit_site.home
    # A matching skill: the local api-style is the same as its public copy Kitden holds.
    local = home / "work/atlas" / SKILLS / "api-style"
    cache = discovery.Discovery(home)._cache_folder(KIT_REPO, KIT_SHA, "skills/api-style")
    held = cache / "skills/api-style"
    held.parent.mkdir(parents=True)
    shutil.copytree(local, held)
    # A same-name conflict: a second code-review in atlas, beside the one for all projects.
    (home / "work/atlas" / SKILLS / "code-review").mkdir()
    (home / "work/atlas" / SKILLS / "code-review/SKILL.md").write_text(
        "---\nname: code-review\ndescription: Another review.\n---\nReview.\n"
    )
    doc = json.loads(kit_site.kit.read_text())
    doc["items"] = [
        doc["items"][0],
        doc["items"][1],
        kit_skill("api-style"),
        kit_skill("code-review"),
        *doc["items"][2:],
    ]
    kit_site.kit.write_text(json.dumps(doc))
