"""A Kit between homes: the file the Kits page saves (test_kits_page.py) is opened in another home
(test_kits_opened.py), its skills are added and taken away, and Review Kit on the List asks
/api/kits/export too. The Library's + Add names no Kit. What the Kit tests share is here: the Kit
files, the sandbox homes and GitHub's table."""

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
from tests.browser.conftest import START, new_tab, open_tab, origin, serving, wait_until
from tests.conftest import guarded_lookups
from tests.offline import STAND_INS, canned_download
from tests.unit.test_kit_link import fake_gh
from tests.unit.test_kit_sources import (
    PRIVATE_SKILL,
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


def exports(page) -> list:
    """Every export request the page sends, as it goes."""
    requests: list = []
    page.on("request", lambda r: r.url.endswith(EXPORT) and requests.append(r))
    return requests


def save_kit(page, path: Path, *names: str, files: bool = False) -> None:
    """The sender's half: a New Kit of website's `names` on the Kits page, saved at `path`."""
    from tests.browser.test_kits_page import build, room, saved

    build(page, *names)
    left = "1 left out"
    if files:
        page.get_by_role("switch", name="Include files").click()
        left = "2 as files · 1 left out"
    expect(room(page)).to_have_text(f"1 ready · {left}")
    saved(page, path)


def note(panel):
    """The panel's message line (the GitHub notice is a line of its own)."""
    return panel.locator(".kit-note[aria-live]")


def listed(panel, name: str):
    return panel.get_by_role("list", name=name).get_by_role("listitem")


# The panel, its scroller (the floating panel scrolls as a whole, the drawer its body), the
# foot, and `target` (a selector in the panel, or ":focus"), read at once. `end` scrolls the
# scroller to its end first.
FOOT_BOXES = """([target, end]) => {
  const panel = document.querySelector('#drawer');
  const floating = panel.classList.contains('floating');
  const scroller = floating ? panel : panel.querySelector(':scope > .body');
  if (end) scroller.scrollTop = scroller.scrollHeight;
  const foot = panel.querySelector('.share-foot');
  const node = target === ':focus' ? document.activeElement : panel.querySelector(target);
  const box = (n) => {
    const r = n.getBoundingClientRect();
    return { top: r.top, bottom: r.bottom, left: r.left, right: r.right, height: r.height };
  };
  return {
    panel: box(panel), foot: box(foot), target: box(node), window: [innerWidth, innerHeight],
    top: scroller.scrollTop, end: scroller.scrollHeight - scroller.clientHeight,
    floating, focused: node.textContent,
    footColor: getComputedStyle(foot).backgroundColor,
    panelColor: getComputedStyle(panel).backgroundColor,
  };
}"""


def in_view(seen: dict) -> bool:
    """The target is inside the panel's visible box and the window."""
    t, p = seen["target"], seen["panel"]
    width, height = seen["window"]
    inside = t["top"] >= p["top"] and t["bottom"] <= p["bottom"]
    return inside and t["top"] >= 0 and t["bottom"] <= height and t["right"] <= width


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
NO_SCOPE = "echo 'This command requires the gist scope.' >&2; exit 1"


@pytest.fixture
def linker(tmp_path, monkeypatch):
    """Sandbox A with a fake `gh` (fake_gh, in tmp_path) as the page's `find` finds it."""
    monkeypatch.setenv("GH_CONFIG_DIR", str(tmp_path / "gh-config"))
    ran = tmp_path / "fake"
    script = fake_gh(ran, NO_SCOPE)
    find = lambda name, home: str(script) if name == "gh" else None  # noqa: E731
    with sandbox_page(make_sandbox_a, tmp_path / "a", monkeypatch, find=find) as served:
        served.ran = ran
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

    saved = tmp_path / "download" / "kitden-kit-website.json"
    saved.parent.mkdir()
    with open_tab(browser, mixed.url) as page:
        save_kit(page, saved, "review", "lint", PRIVATE_SKILL, "tok", files=True)
    skills = recipient.home / "work/api/.agents/skills"
    before = files_of(skills)
    text = (mixed.home / ".claude/skills" / PRIVATE_SKILL / "SKILL.md").read_text()
    with open_tab(browser, recipient.url) as page:
        checks = resolves(page)
        open_for(page, saved, "api")
        expect(title(page)).to_have_text("website")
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


# --- Review Kit: the plan's ten-skill run ------------------------------------------------------
# A sandbox home with Codex only and a fake Atlas project. Nine skills were added through Kitden
# from one offline public repository, so each has its own valid public reference; design-tokens was
# edited afterwards; skill-creator is built into Codex. The Library's Kit draft picks by task and
# Review Kit asks /api/kits/export, as the Kits page does.

ATLAS_REPO = "demo-owner/atlas-skills"
ATLAS_COMMIT = "a7145" + "0" * 35
ATLAS_SKILLS = {
    "frontend-design": "Builds pages and components for the web.",
    "a11y-check": "Checks a page against the accessibility rules.",
    "ui-review": "Reads a screen and says what to change.",
    "design-tokens": "Keeps colours, type and spacing in one place.",
    "pr-review": "Reads a change before it is merged.",
    "test-plan": "Writes the plan of what to check.",
    "webapp-testing": "Drives a web app in a browser.",
    "write-docs": "Writes the guide for a feature.",
    "changelog": "Writes what changed, for release automation.",
}
ATLAS_FILES = {
    f"skills/{name}/SKILL.md": f"---\nname: {name}\ndescription: {words}\n---\n\n# {name}\n"
    for name, words in ATLAS_SKILLS.items()
}
LIST_HASH = "#library?kind=plugin&view=list"


def atlas_catalog(monkeypatch):
    """The public repository of the nine skills, answered from ATLAS_FILES."""

    def read(url):
        if url == f"https://api.github.com/repos/{ATLAS_REPO}/commits/HEAD":
            return {"sha": ATLAS_COMMIT}
        if url == f"https://api.github.com/repos/{ATLAS_REPO}/git/trees/{ATLAS_COMMIT}?recursive=1":
            return {"tree": [{"path": p, "type": "blob", "mode": "100644"} for p in ATLAS_FILES]}
        raise AssertionError(url)

    def fetch(url):
        for path, text in ATLAS_FILES.items():
            if url == discovery.raw_url(ATLAS_REPO, ATLAS_COMMIT, path):
                return text.encode()
        raise AssertionError(url)

    monkeypatch.setattr(discovery, "read_json", read)
    monkeypatch.setattr(discovery, "download", fetch)


def make_atlas(root: Path, monkeypatch):
    """Codex only, the ten skills and the Atlas project; nothing else of the fixture's skills."""
    import shutil

    from starlette.testclient import TestClient

    from tests.conftest import make_home
    from tests.unit.test_kit_sources import ORIGIN, POST

    atlas_catalog(monkeypatch)
    home = make_home(root, "codex/0.159.2")
    for folder in (".agents/skills", ".codex/skills", "work/api/.agents/skills"):
        shutil.rmtree(home / folder, ignore_errors=True)
    atlas = home / "work/atlas"
    atlas.mkdir(parents=True)
    config = home / ".codex/config.toml"
    config.write_text(config.read_text() + f'\n[projects."{atlas}"]\ntrust_level = "trusted"\n')
    discovery.Discovery(home).add_source(ATLAS_REPO)
    app = create_app(lambda: build_inventory(home), token="tok", port=47800, home=home)
    with TestClient(app, base_url=ORIGIN) as client:
        client.get("/?token=tok")
        for name in ATLAS_SKILLS:
            search = {"source": ATLAS_REPO, "query": name, "kind": "skill"}
            found = client.post("/api/discovery/search", json=search, headers=POST).json()
            row = next(r for r in found["results"] if r["name"] == name)
            body = {
                "action": "skill.install",
                "targets": [{"client": "codex"}],
                "params": {"skill": name, "discovery": row["id"]},
            }
            change = client.post("/api/changes/preview", json=body, headers=POST).json()
            done = client.post(f"/api/changes/{change['id']}/apply", headers=POST).json()
            assert done["state"] == "verified", done
    tokens = home / ".agents/skills/design-tokens/SKILL.md"
    tokens.write_text(tokens.read_text() + "A local edit.\n")
    built = home / ".codex/skills/.system/skill-creator/SKILL.md"
    built.parent.mkdir(parents=True)
    built.write_text(
        "---\nname: skill-creator\ndescription: Makes a new skill from a description.\n---\n"
    )
    return home, atlas, None


@pytest.fixture
def atlas(tmp_path, monkeypatch):
    with sandbox_page(make_atlas, tmp_path / "atlas", monkeypatch) as served:
        yield served


def client_files(home: Path) -> dict:
    """Every file under the home but Kitden's own folder: the clients' files."""
    own = data_dir(home).relative_to(home).as_posix()
    return {k: v for k, v in files_of(home).items() if not k.startswith(f"{own}/")}


def atlas_id(page, site) -> str:
    projects = page.request.get(f"{origin(site)}/api/projects").json()
    return next(p["id"] for p in projects if p["path"].endswith("/work/atlas"))


def codex_copies(page, site) -> dict:
    """Each skill's id of the copy Codex loads in Atlas, from the Library's map."""
    map_ = page.request.get(f"{origin(site)}/api/library-map?project={atlas_id(page, site)}")
    entries = [i for g in map_.json()["groups"] for i in g["items"] if i["kind"] == "skill"]
    return {i["name"]: i["kit"]["codex"].get("id") for i in entries}


def atlas_list(page, site):
    """Library → List → Installed on Atlas, settled, and its Task button."""
    from tests.browser.test_task_menu import settled

    return settled(page, f"{LIST_HASH}&project={atlas_id(page, site)}")


def press_task(page, label: str) -> None:
    """The Task menu by keys: Enter, the arrows to `label`, Enter."""
    page.locator('#main [data-focus="filter:task"]').focus()
    page.keyboard.press("Enter")
    listbox = page.get_by_role("listbox", name="Tasks")
    expect(listbox).to_be_focused()
    labels = listbox.locator(".where-label").all_inner_texts()
    picked = listbox.locator('[aria-selected="true"] .where-label').inner_text()
    steps = labels.index(label) - labels.index(picked)
    for _ in range(abs(steps)):
        page.keyboard.press("ArrowDown" if steps > 0 else "ArrowUp")
    page.keyboard.press("Enter")


def review_kit(page):
    """Review Kit, once its answer is in: the panel and the response."""
    with page.expect_response(lambda r: r.url.endswith(EXPORT)) as answer:
        page.locator('#main [data-focus="kit:review"]').click()
    panel = page.locator("#drawer")
    expect(panel.get_by_role("heading", name="Review Kit")).to_be_visible()
    expect(panel.locator(".kit-list.kit-wait")).to_have_count(0)
    return panel, answer.value


def picks_shown(page) -> list[str]:
    return page.locator("#main .kit-chips .kit-name").all_inner_texts()


def test_all_skills_adds_nine_and_their_review_has_eight_ready(browser, atlas):
    from tests.browser.test_task_menu import counts

    with open_tab(browser, atlas.url) as page:
        sent = exports(page)
        button = atlas_list(page, atlas)
        assert counts(page, button)["All skills"] == 10
        press_task(page, "All skills")
        add = page.locator('#main [data-focus="kit:add"]')
        expect(add).to_have_text("Add 9 to Kit")
        add.click()
        expect(page.locator('#main [data-focus="kit:line"]')).to_have_text("Kit · 9")
        assert sent == []
        panel, answer = review_kit(page)
        expect(note(panel)).to_have_text("8 ready · 1 left out")
        left = listed(panel, "Left out")
        expect(left).to_have_count(1)
        expect(left.first).to_contain_text("design-tokens")
        expect(left.first).to_contain_text("Skill · Changed since it was added")
        expect(listed(panel, "In file")).to_have_count(8)
        assert answer.status == 200 and len(sent) == 1


@pytest.mark.parametrize("end", ["read", "fail"])
def test_the_reviews_share_link_comes_with_a_late_start(browser, atlas, end):
    from tests.browser.test_kits_page import LINK_FACT, end_start, slow_start

    with refusing_tab(browser, atlas) as (page, _):
        held = slow_start(page)
        atlas_list(page, atlas)
        press_task(page, "All skills")
        page.locator('#main [data-focus="kit:add"]').click()
        panel, _ = review_kit(page)
        download = panel.get_by_role("button", name="Download", exact=True)
        expect(download).to_be_enabled()
        share = panel.get_by_role("button", name="Share link")
        expect(share).to_have_count(0)
        expect(panel.get_by_text(LINK_FACT)).to_be_hidden()
        download.focus()
        end_start(page, held, end)
        expect(share).to_be_enabled()
        expect(panel.get_by_text(LINK_FACT)).to_be_visible()
        expect(download).to_be_focused()


def test_the_ten_skill_run_reviews_and_downloads_five_references(browser, atlas, tmp_path):
    from tests.browser.test_task_menu import counts

    before, changes = client_files(atlas.home), None
    with open_tab(browser, atlas.url) as page:
        sent = exports(page)
        changes = page.request.get(f"{origin(atlas)}/api/changes").json()
        main = page.locator("#main")
        button = atlas_list(page, atlas)
        line = main.locator('[data-focus="kit:line"]')
        add = main.locator('[data-focus="kit:add"]')
        # 1. The idle List: no Kit line.
        expect(main.locator(".kit-line")).to_have_count(0)
        automatic = counts(page, button)
        assert automatic["All skills"] == 10
        copies = codex_copies(page, atlas)

        # 2. UI & design adds four; Testing shows three, one picked; Add 2 more makes six.
        press_task(page, "UI & design")
        expect(add).to_have_text("Add 4 to Kit")
        add.click()
        expect(line).to_have_text("Kit · 4")
        press_task(page, "Testing")
        expect(main.locator('[role="row"][data-row^="item:"]')).to_have_count(3)
        expect(main.get_by_role("button", name="Remove a11y-check from Kit")).to_have_attribute(
            "aria-pressed", "true"
        )
        expect(add).to_have_text("Add 2 more")
        add.click()
        expect(line).to_have_text("Kit · 6")
        expect(add).to_have_text("All added")
        add.focus()
        page.keyboard.press("Enter")
        expect(line).to_have_text("Kit · 6")

        # 3. A search keeps the picks: all six are listed and removable.
        page.locator("#q").fill("test-plan")
        expect(main.locator('[role="row"][data-row^="item:"] .words.name')).to_have_text(
            ["test-plan"]
        )
        line.click()
        # In the order they were added: the List's order under each task.
        six = ["a11y-check", "design-tokens", "frontend-design", "ui-review", "test-plan"]
        six.append("webapp-testing")
        assert picks_shown(page) == six
        expect(main.locator(".kit-chips .kit-x")).to_have_count(6)
        line.click()
        page.locator("#q").fill("")
        press_task(page, "All items")
        expect(button).to_have_text("Task")
        expect(line).to_have_text("Kit · 6")
        assert sent == [], "a pick asks the export route nothing"

        panel, _ = review_kit(page)
        expect(note(panel)).to_have_text("5 ready · 1 left out")
        expect(listed(panel, "Left out").first).to_contain_text("design-tokens")
        # The place and the six ids in the order they were picked; no choice, no download flag.
        assert sent[-1].post_data_json == {
            "project": atlas_id(page, atlas),
            "client": "codex",
            "items": [copies[name] for name in six],
        }
        # Edit Kit: back to the same List, focus on Review Kit.
        panel.get_by_role("button", name="Edit Kit").click()
        review = main.locator('[data-focus="kit:review"]')
        expect(review).to_be_focused()
        expect(button).to_have_text("Task")
        expect(page.locator("#q")).to_have_value("")
        line.click()
        main.locator(".kit-chips").get_by_role(
            "button", name="Remove design-tokens from Kit"
        ).click()
        expect(line).to_have_text("Kit · 5")
        panel, made = review_kit(page)
        expect(note(panel)).to_have_text("5 ready")
        expect(listed(panel, "Left out")).to_have_count(0)
        with page.expect_download() as saving:
            panel.get_by_role("button", name="Download", exact=True).click()
        assert saving.value.suggested_filename == "kitden-kit-atlas.json"
        saved = tmp_path / "kitden-kit.json"
        saving.value.save_as(saved)
        assert saved.read_bytes() == made.json()["kit"].encode()
        kit = json.loads(saved.read_text())
        assert set(kit) == {"version", "items"}
        five = {"frontend-design", "a11y-check", "ui-review", "test-plan", "webapp-testing"}
        assert {
            (i["kind"], i["name"], i["repo"], i["commit"], i["path"]) for i in kit["items"]
        } == {("skill", name, ATLAS_REPO, ATLAS_COMMIT, f"skills/{name}") for name in five}
        # No task in the file; one request per Review Kit, none with the download flag.
        assert "ui-design" not in saved.read_text() and "task" not in saved.read_text()
        assert len(sent) == 2
        assert all(set(r.post_data_json) == {"project", "client", "items"} for r in sent)
        panel.get_by_role("button", name="Edit Kit").click()

        # 4. A correction in Details moves the counts; Use automatic brings them back.
        main.locator('[role="row"][data-row^="item:"] .words.name', has_text="write-docs").click()
        tasks = page.get_by_role("complementary", name="Details").get_by_role("group", name="Tasks")
        docs = tasks.get_by_role("button", name="Docs")
        expect(docs).to_have_attribute("aria-pressed", "true")
        tasks.get_by_role("button", name="Testing").click()
        docs.click()
        expect(tasks.get_by_role("button", name="Testing")).to_have_attribute(
            "aria-pressed", "true"
        )
        expect(docs).to_have_attribute("aria-pressed", "false")
        corrected = counts(page, button)
        assert corrected["Testing"] == automatic["Testing"] + 1
        assert corrected["Docs"] == automatic["Docs"] - 1
        tasks.get_by_role("button", name="Use automatic").click()
        expect(tasks.get_by_role("button", name="Testing")).to_have_attribute(
            "aria-pressed", "false"
        )
        assert counts(page, button) == automatic
        # Client files and the recorded changes are as they were; nothing waits in the tray.
        assert page.request.get(f"{origin(atlas)}/api/changes").json() == changes
        expect(page.locator("#dock")).not_to_contain_text("in preview")
        # The address and the page's storage hold none of the picks' ids.
        kept = page.evaluate(
            "JSON.stringify([location.href, {...localStorage}, {...sessionStorage}])"
        )
        assert not [name for name in six if copies[name] in kept], kept
    assert client_files(atlas.home) == before


def test_a_review_with_nothing_to_share_says_why_and_offers_no_download(browser, atlas):
    with refusing_tab(browser, atlas) as (page, refused):
        atlas_list(page, atlas)
        press_task(page, "UI & design")
        page.get_by_role("button", name="Add design-tokens to Kit").click()
        panel, answer = review_kit(page)
        assert answer.status == 422
        expect(note(panel)).to_have_text("None of these items can be shared.")
        expect(listed(panel, "Left out").first).to_contain_text(
            "Skill · Changed since it was added"
        )
        expect(panel.get_by_role("button", name="Download", exact=True)).to_be_hidden()
        panel.get_by_role("button", name="Edit Kit").click()
        expect(page.locator('#main [data-focus="kit:review"]')).to_be_focused()
        expect(page.locator('#main [data-focus="kit:line"]')).to_have_text("Kit · 1")
        assert [status for url, status in refused if url.endswith(EXPORT)] == [422]


def test_an_obsolete_review_answer_never_offers_download(browser, atlas):
    with open_tab(browser, atlas.url) as page:
        sent = exports(page)
        main = page.locator("#main")
        panel = page.locator("#drawer")
        download = panel.get_by_role("button", name="Download", exact=True)
        atlas_list(page, atlas)
        press_task(page, "Testing")
        main.locator('[data-focus="kit:add"]').click()
        review = main.locator('[data-focus="kit:review"]')

        # An answer that comes after Edit Kit is dropped.
        held: list = []
        page.route(f"**{EXPORT}", held_first(held))
        with page.expect_request(lambda r: r.url.endswith(EXPORT)):
            review.click()
        panel.get_by_role("button", name="Edit Kit").click()
        expect(panel.get_by_role("heading", name="Review Kit")).to_have_count(0)
        with page.expect_response(lambda r: r.url.endswith(EXPORT)):
            held[0].continue_()
        page.wait_for_timeout(300)
        expect(panel.get_by_role("heading", name="Review Kit")).to_have_count(0)

        # A pick removed while the answer waits closes the review; its answer is dropped.
        page.unroute(f"**{EXPORT}")
        held = []
        page.route(f"**{EXPORT}", held_first(held))
        with page.expect_request(lambda r: r.url.endswith(EXPORT)):
            review.click()
        main.get_by_role("button", name="Remove test-plan from Kit").click()
        expect(panel.get_by_role("heading", name="Review Kit")).to_have_count(0)
        with page.expect_response(lambda r: r.url.endswith(EXPORT)):
            held[0].continue_()
        page.wait_for_timeout(300)
        expect(panel.get_by_role("heading", name="Review Kit")).to_have_count(0)

        # A rescan while it loads: the answer comes stale, with no rows and no Download.
        page.unroute(f"**{EXPORT}")
        held = []
        page.route(f"**{EXPORT}", held_first(held))
        with page.expect_request(lambda r: r.url.endswith(EXPORT)):
            review.click()
        with page.expect_response(lambda r: "/api/overview" in r.url, timeout=15000):
            page.locator("#rescan").click()
        with page.expect_response(lambda r: r.url.endswith(EXPORT)):
            held[0].continue_()
        expect(note(panel)).to_have_text("Your setup was read again.")
        expect(panel.locator(".kit-row")).to_have_count(0)
        expect(download).to_be_hidden()
        # Asked again, the fresh answer can be downloaded.
        with page.expect_response(lambda r: r.url.endswith(EXPORT)):
            panel.get_by_role("button", name="Review Kit").click()
        expect(download).to_be_visible()
        assert len(sent) == 4
        assert not any(r.post_data_json.get("download") for r in sent)


def offer_copy(page, item: str) -> None:
    """From now on an export's answer leaves `item` out and offers a public copy for it."""

    def answer(route):
        made = route.fetch().json()
        made["shared"] = [row for row in made["shared"] if row["item"] != item]
        left = {"item": item, "reason": "No public reference", "download": False}
        made["excluded"] = [{**left, "pick": True}]
        route.fulfill(json=made)

    page.route(f"**{EXPORT}", answer)


def search_copy(page, panel, name: str):
    """Choose a public copy… on the left-out row `name`, and its result opened: its Use button."""
    row = listed(panel, "Left out").filter(has_text=name)
    row.get_by_role("button", name="Choose a public copy…").click()
    expect(panel.get_by_role("heading", name="Choose a public copy")).to_be_visible()
    panel.get_by_role("button", name=ATLAS_REPO, exact=True).click()
    panel.get_by_role("button", name="Search", exact=True).click()
    panel.locator(".discovery-results .res", has_text=name).first.click()
    use = panel.get_by_role("button", name=f"Use for {name}")
    expect(use).to_be_visible()
    return use


def to_catalog(page, copies: dict, name: str):
    """Review Kit, with an answer that offers a public copy for `name`; then its catalog."""
    offer_copy(page, copies[name])
    panel, _ = review_kit(page)
    page.unroute(f"**{EXPORT}")
    return panel, search_copy(page, panel, name)


def test_the_review_asks_again_with_a_chosen_copy_and_after_back(browser, atlas):
    """Review Kit's catalog, with the pick still in the Kit: Back asks again and gives focus to the
    row's button; Use for test-plan asks with the choice. Neither says yes to a download."""
    with open_tab(browser, atlas.url) as page:
        sent = exports(page)
        atlas_list(page, atlas)
        press_task(page, "Testing")
        page.locator('#main [data-focus="kit:add"]').click()
        copies = codex_copies(page, atlas)
        offer_copy(page, copies["test-plan"])
        panel, _ = review_kit(page)
        search_copy(page, panel, "test-plan")
        # The answer to Back's ask waits: until it comes, the row's button is off.
        held: list = []

        def hold(route):
            held.append(route)

        page.route(f"**{EXPORT}", hold)
        with page.expect_request(lambda r: r.url.endswith(EXPORT)):
            panel.get_by_role("button", name="Back", exact=True).click()
        expect(panel.get_by_role("heading", name="Review Kit")).to_be_visible()
        row = listed(panel, "Left out").filter(has_text="test-plan")
        again = row.get_by_role("button", name="Choose a public copy…")
        expect(again).to_be_disabled()
        page.unroute(f"**{EXPORT}", hold)
        with page.expect_response(lambda r: r.url.endswith(EXPORT)):
            held[0].fallback()
        expect(again).to_be_enabled()
        expect(again).to_be_focused()
        assert len(sent) == 2 and "chosen" not in sent[-1].post_data_json

        use = search_copy(page, panel, "test-plan")
        page.unroute(f"**{EXPORT}")
        with page.expect_response(lambda r: r.url.endswith(EXPORT)):
            use.click()
        expect(panel.get_by_role("heading", name="Review Kit")).to_be_visible()
        expect(note(panel)).to_have_text("3 ready")
        body = sent[-1].post_data_json
        assert len(sent) == 3 and len(body["items"]) == 3
        assert list(body["chosen"]) == [copies["test-plan"]]
        assert not any("download" in r.post_data_json for r in sent)


def test_a_pick_removed_while_a_public_copy_is_chosen_is_asked_again(browser, atlas):
    """Choose a public copy… is open when its pick leaves the Kit: coming back asks again for the
    picks there are now, or, with none left, closes the review; no old row or dead Download."""
    with open_tab(browser, atlas.url) as page:
        sent = exports(page)
        main = page.locator("#main")
        line = main.locator('[data-focus="kit:line"]')
        atlas_list(page, atlas)
        press_task(page, "Testing")
        main.locator('[data-focus="kit:add"]').click()
        expect(line).to_have_text("Kit · 3")
        copies = codex_copies(page, atlas)

        def by_keys(locator):
            locator.focus()
            page.keyboard.press("Enter")

        # The pick leaves the Kit while the catalog is open; Use for test-plan asks again.
        panel, use = to_catalog(page, copies, "test-plan")
        by_keys(main.get_by_role("button", name="Remove test-plan from Kit"))
        expect(line).to_have_text("Kit · 2")
        with page.expect_response(lambda r: r.url.endswith(EXPORT), timeout=10000):
            use.click()
        expect(panel.get_by_role("heading", name="Review Kit")).to_be_visible()
        expect(note(panel)).to_have_text("2 ready")
        expect(panel.locator(".kit-row", has_text="test-plan")).to_have_count(0)
        expect(panel.get_by_role("button", name="Download", exact=True)).to_be_visible()
        assert sent[-1].post_data_json["items"] == [copies["a11y-check"], copies["webapp-testing"]]
        assert len(sent) == 2
        panel.get_by_role("button", name="Edit Kit").click()

        # The Kit cleared while the catalog is open: Use closes the review and asks nothing.
        panel, use = to_catalog(page, copies, "a11y-check")
        by_keys(line)
        by_keys(main.locator('[data-focus="kit:clear"]'))
        expect(main.locator(".kit-open")).to_have_count(0)
        use.click()
        expect(panel.get_by_role("heading", name="Review Kit")).to_have_count(0)
        expect(panel.get_by_role("button", name="Download", exact=True)).to_have_count(0)
        assert len(sent) == 3


def test_a_view_on_its_way_takes_no_kit_add(browser, atlas):
    """Installed → Differences while that List is held: the old bulk action and row buttons add
    nothing, by mouse or by Enter, until the choice settles, and a removal still works; back on
    Installed nothing was added."""
    with open_tab(browser, atlas.url) as page:
        main = page.locator("#main")
        atlas_list(page, atlas)
        press_task(page, "Testing")
        add = main.locator('[data-focus="kit:add"]')
        expect(add).to_have_text("Add 3 to Kit")
        # The rows stop moving before a spot is taken from them.
        page.wait_for_function(
            "() => document.getAnimations().every(a => a.playState !== 'running')"
        )
        row = main.locator(".kit-pick").first
        box = row.bounding_box()
        assert box
        picked = main.locator(".kit-pick").last
        picked.focus()
        page.keyboard.press("Enter")
        line = main.locator('[data-focus="kit:line"]')
        expect(line).to_have_text("Kit · 1")
        held: list = []
        page.route("**/api/library-list*show=diff*", held_first(held))
        main.get_by_role("button", name="Differences").click()
        # The page's own wait lets the route handler run (a plain sleep does not).
        for _ in range(100):
            if held:
                break
            page.wait_for_timeout(100)
        assert held, "the Differences List"
        expect(main.get_by_role("button", name="Differences")).to_have_attribute(
            "aria-pressed", "true"
        )
        add.click()
        add.focus()
        page.keyboard.press("Enter")
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        row.focus()
        page.keyboard.press("Enter")
        page.wait_for_timeout(300)
        expect(line).to_have_text("Kit · 1")
        picked.focus()
        page.keyboard.press("Enter")
        expect(line).to_have_count(0)
        with page.expect_response(lambda r: "show=diff" in r.url):
            held[0].continue_()
        page.unroute("**/api/library-list*show=diff*")
        expect(main.locator(".kit-line")).to_have_count(0)
        main.get_by_role("button", name="Installed").click()
        expect(add).to_have_text("Add 3 to Kit")
        expect(line).to_have_count(0)


def test_a_rescan_drops_the_document_before_its_reads_end(browser, atlas, tmp_path):
    """A document on screen, then Rescan with the setup's reads held: Download saves nothing, by
    mouse or by keys, until a review asked after the reads gives the new document. Review Kit
    pressed in the review while the place is read waits: no export, the panel stays."""
    with open_tab(browser, atlas.url) as page:
        # The edit below starts a live scan too, whose read would drop the new document as well.
        # With the page's event stream held, only the Rescan button reads.
        atlas_list(page, atlas)
        page.route("**/api/events", lambda r: None)
        page.reload()
        sent = exports(page)
        saved: list = []
        page.on("download", lambda d: saved.append(d))
        main = page.locator("#main")
        panel = page.locator("#drawer")
        download = panel.get_by_role("button", name="Download", exact=True)
        atlas_list(page, atlas)
        press_task(page, "Testing")
        main.locator('[data-focus="kit:add"]').click()
        review_kit(page)
        expect(note(panel)).to_have_text("3 ready")
        box = download.bounding_box()
        assert box
        # A local edit the next scan reads: test-plan can no longer be shared.
        skill = atlas.home / ".agents/skills/test-plan/SKILL.md"
        skill.write_text(skill.read_text() + "A local edit.\n")
        held: list = []
        free: list = []
        page.route("**/api/projects*", lambda r: r.continue_() if free else held.append(r))
        page.locator("#rescan").click()
        for _ in range(150):
            if held:
                break
            page.wait_for_timeout(100)
        assert held, "the reads after the scan"
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        # By keys too: the button as it was, focused, then Enter and Space.
        panel.locator(".share-foot button", has_text="Download").evaluate("n => n.focus()")
        page.keyboard.press("Enter")
        page.keyboard.press("Space")
        page.wait_for_timeout(300)
        assert saved == []
        expect(download).to_be_hidden()
        # Review Kit in the review while the place is read: it waits.
        asks = len(sent)
        again = panel.get_by_role("button", name="Review Kit")
        expect(again).to_have_attribute("aria-disabled", "true")
        spot = again.bounding_box()
        assert spot
        page.mouse.click(spot["x"] + spot["width"] / 2, spot["y"] + spot["height"] / 2)
        again.focus()
        page.keyboard.press("Enter")
        expect(panel.get_by_role("heading", name="Review Kit")).to_be_visible()
        assert len(sent) == asks
        free.append(True)
        for route in held:
            route.continue_()
        # Asked again once the reads are in: the new document, without test-plan.
        # It waits, said to a screen reader, until the reads are in.
        expect(again).not_to_have_attribute("aria-disabled", "true", timeout=15000)
        with page.expect_response(lambda r: r.url.endswith(EXPORT)) as made:
            again.click()
        expect(note(panel)).to_have_text("2 ready · 1 left out")
        with page.expect_download() as saving:
            download.click()
        file = tmp_path / "kit.json"
        saving.value.save_as(file)
        assert file.read_bytes() == made.value.json()["kit"].encode()
        assert {i["name"] for i in json.loads(file.read_text())["items"]} == {
            "a11y-check",
            "webapp-testing",
        }


def test_a_review_made_while_the_server_scan_ran_goes_stale_when_it_ends(browser, atlas):
    """A document made while the server's scan ran was read from the old setup: when the scan
    ends it is dropped, even while an open menu holds back the page's own read."""
    with open_tab(browser, atlas.url) as page:
        # The first load settles before the reload, so no read of it is cut off midway.
        atlas_list(page, atlas)
        held: list = []
        page.route("**/api/events", lambda r: held.append(r))
        page.reload()
        main = page.locator("#main")
        panel = page.locator("#drawer")
        download = panel.get_by_role("button", name="Download", exact=True)
        atlas_list(page, atlas)
        press_task(page, "Testing")
        main.locator('[data-focus="kit:add"]').click()
        review_kit(page)
        expect(note(panel)).to_have_text("3 ready")
        expect(download).to_be_visible()
        # An open menu in the List holds back the page's read after the scan.
        page.locator('#main [data-focus="filter:task"]').focus()
        page.keyboard.press("Enter")
        expect(page.get_by_role("listbox", name="Tasks")).to_be_visible()
        assert held, "the page's event stream"
        held[-1].fulfill(
            status=200,
            headers={"Content-Type": "text/event-stream"},
            body="retry: 600000\nevent: rescan_finished\ndata: {}\n\n",
        )
        expect(download).to_be_hidden()
        expect(panel.get_by_role("button", name="Review Kit")).to_be_visible()


LINE_AND_LIST = """() => [
  document.querySelector('#main .kit-line').getBoundingClientRect().height,
  document.querySelector('#main [role="treegrid"]').getBoundingClientRect().top,
]"""


@pytest.mark.parametrize("width", [390, 1280])
def test_a_pick_that_no_longer_fits_is_named_on_the_line(browser, atlas, width):
    """A picked skill gone after a rescan: its name and why stand where Review Kit stood, in the
    line's own height, and are said once; the list of picks stays shut."""
    import shutil

    with open_tab(browser, atlas.url) as page:
        page.set_viewport_size({"width": width, "height": 900})
        main = page.locator("#main")
        atlas_list(page, atlas)
        press_task(page, "Testing")
        main.locator('[data-focus="kit:add"]').focus()
        page.keyboard.press("Enter")
        expect(main.locator('[data-focus="kit:review"]')).to_be_visible()
        height, top = page.evaluate(LINE_AND_LIST)
        shutil.rmtree(atlas.home / ".agents/skills/test-plan")
        page.locator("#rescan").click()
        out = main.locator(".kit-line .kit-out")
        expect(out).to_have_text("test-plan · Not installed", timeout=15000)
        expect(page.locator("#said")).to_have_text("test-plan · Not installed")
        expect(main.locator('[data-focus="kit:review"]')).to_have_count(0)
        expect(main.locator('[data-focus="kit:line"]')).to_have_attribute("aria-expanded", "false")
        # Measured in one step on the page as drawn now: a node taken first may be redrawn away.
        assert page.evaluate(LINE_AND_LIST) == [height, top]
