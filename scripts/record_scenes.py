"""The README's pictures and three kept for posts, played on the real page with Playwright:
stills and short animations. docs/readme-media.md says which is which.

Used by scripts/record_readme.py, which starts a fresh page for each one. An animated scene is
set up first, then filmed: the page runs on a paused clock that moves one frame at a time, and
the part of the page the scene is about is saved after each step. So the motion is as even as
on a real screen, however long a frame takes to save. img2webp joins the frames into one looping
WebP. A drawn cursor shows the pointer, since a headless browser shows none.
"""

import math
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from playwright.sync_api import Error, Page, sync_playwright

VIEW = {"width": 1280, "height": 800}
SCALE = 1.5  # device pixels per CSS pixel; the README shows each animation at its CSS size
FPS = 30

# A pointer drawn on the page: it follows the mouse and dips at its tip while pressed.
# Animations note when they start in page time, so a filmed frame can show each one where it
# should be.
CURSOR = """
(() => {
  const animate = Element.prototype.animate;
  Element.prototype.animate = function (...args) {
    const motion = animate.apply(this, args);
    motion.filmStart = performance.now();
    return motion;
  };
  const arrow = '<svg width="22" height="22" viewBox="0 0 16 16">'
    + '<path d="M2 1 L14 8 L8.6 9.4 L6.1 15 Z" fill="#fff" stroke="#161a21"'
    + ' stroke-width="1.1" stroke-linejoin="round"/></svg>';
  const draw = () => {
    if (document.getElementById('readme-cursor')) return;
    const c = document.createElement('div');
    c.id = 'readme-cursor';
    c.innerHTML = arrow;
    Object.assign(c.style, {
      position: 'fixed', left: '0', top: '0', width: '22px', height: '22px',
      transformOrigin: '3px 2px', zIndex: 2147483647, pointerEvents: 'none',
      translate: '-100px -100px', transition: 'scale 120ms ease',
      filter: 'drop-shadow(0 1px 2px rgba(0,0,0,.35))',
    });
    document.documentElement.append(c);
    // `translate`, not `transform`: the press scale then shrinks it at its tip, not toward 0,0.
    const at = (e) => { c.style.translate = `${e.clientX - 3}px ${e.clientY - 2}px`; };
    addEventListener('pointermove', at, true);
    addEventListener('pointerdown', () => { c.style.scale = '0.86'; }, true);
    addEventListener('pointerup', () => { c.style.scale = '1'; }, true);
  };
  if (document.readyState === 'loading') addEventListener('DOMContentLoaded', draw);
  else draw();
})();
"""

# Puts every running animation at the page's time. One found here for the first time (a CSS
# transition) started after the last frame.
SYNC = """
() => {
  const now = performance.now();
  const before = window.filmAt ?? now;
  window.filmAt = now;
  for (const motion of document.getAnimations()) {
    if (motion.filmStart === undefined) motion.filmStart = before;
    if (motion.playState === 'finished' || !motion.effect) continue;
    const at = now - motion.filmStart;
    if (at >= motion.effect.getComputedTiming().endTime) motion.finish();
    else { motion.pause(); motion.currentTime = at; }
  }
}
"""


class Film:
    """The page on a paused clock: each step moves it one frame on and saves that frame."""

    def __init__(self, page: Page, clip: dict, folder: Path):
        self.page, self.clip, self.folder = page, clip, folder
        self.frames = 0
        self.ms = 0.0  # page time since filming started
        self.done = 0  # whole ms the clock has run

    def start(self) -> None:
        """Pause the page's clock 50 ms on from where it is. The page counts milliseconds and
        Playwright reads a number as seconds. A clock that lands anywhere else stops the scene."""
        for tries in range(10):
            at = self.page.evaluate("Date.now()") + 50
            try:
                self.page.clock.pause_at(at / 1000)
                break
            except Error as error:  # a busy computer took longer than 50 ms: ask again
                if "to the past" not in str(error) or tries == 9:
                    raise
        off = self.page.evaluate("Date.now()") - at
        if abs(off) > 1:  # 1 ms: the division rounds
            raise RuntimeError(f"The page's clock paused {off} ms from where it was asked to.")

    def step(self, keep: bool = True) -> None:
        self.ms += 1000 / FPS
        self.page.clock.run_for(round(self.ms) - self.done)
        self.done = round(self.ms)
        self.page.evaluate(SYNC)
        if keep:
            path = self.folder / f"{self.frames:05d}.png"
            self.page.screenshot(path=path, clip=self.clip)
            self.frames += 1

    def hold(self, seconds: float) -> None:
        for _ in range(round(seconds * FPS)):
            self.step()

    def freeze(self, seconds: float) -> None:
        """Keep the last frame on screen while page time stands still."""
        last = self.folder / f"{self.frames - 1:05d}.png"
        for _ in range(round(seconds * FPS)):
            shutil.copy(last, self.folder / f"{self.frames:05d}.png")
            self.frames += 1

    def still(self, name: str = "still", clip: dict | None = None) -> None:
        """One picture instead of frames: the scene is a still. `clip` is another part of the
        page than the scene's own."""
        self.page.screenshot(path=self.folder / f"{name}.png", clip=clip or self.clip)

    def side_by_side(self, left: str, right: str, gap: int = 36) -> None:
        """The scene's still from two pictures taken with `still(name)`, their tops in line,
        with clear space between and under them, so it sits on a light page and a dark one."""
        run_ffmpeg(
            "-i",
            str(self.folder / f"{left}.png"),
            "-i",
            str(self.folder / f"{right}.png"),
            "-filter_complex",
            "[0]format=rgba[l];[1]format=rgba[r];"
            f"[l][r]xstack=inputs=2:layout=0_0|w0+{round(gap * SCALE)}_0:fill=black@0",
            str(self.folder / "still.png"),
        )

    def loop(self, seconds: float = 0.4) -> None:
        """Fade the last frame into the first, so the loop starts again without a jump."""
        last = self.folder / f"{self.frames - 1:05d}.png"
        first = self.folder / "00000.png"
        steps = round(seconds * FPS)
        for i in range(1, steps + 1):
            share = ease(i / (steps + 1))
            path = self.folder / f"{self.frames:05d}.png"
            run_ffmpeg(
                "-i",
                str(last),
                "-i",
                str(first),
                "-filter_complex",
                f"[1][0]blend=all_mode=normal:all_opacity={share:.3f}",
                str(path),
            )
            self.frames += 1

    def until(self, selector: str, seconds: float = 20, gone: bool = False) -> None:
        """Let page time pass without filming until the selector shows (or is `gone`): waiting
        is cut out."""
        node = self.page.locator(selector).first
        end = time.monotonic() + seconds
        while node.is_visible() == gone:
            if time.monotonic() > end:
                raise TimeoutError(selector)
            self.step(keep=False)


def ease(t: float) -> float:
    return 4 * t**3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


class Pointer:
    """Moves the mouse along an eased, slightly curved path, as a hand would."""

    def __init__(self, page: Page, film: Film, x: float = 640, y: float = 700):
        self.page, self.film, self.x, self.y = page, film, x, y
        page.mouse.move(x, y)

    def jump(self, x: float, y: float) -> None:
        """Before filming: put the pointer there at once."""
        self.page.mouse.move(x, y)
        self.x, self.y = x, y

    def glide(self, x: float, y: float, seconds: float = 0.7) -> None:
        x0, y0 = self.x, self.y
        bow = 0.08 * math.hypot(x - x0, y - y0)  # a hand's path bends a little
        nx, ny = (y0 - y, x - x0) if (x, y) != (x0, y0) else (0, 0)
        size = math.hypot(nx, ny) or 1
        steps = max(1, round(seconds * FPS))
        for i in range(1, steps + 1):
            t = ease(i / steps)
            side = bow * math.sin(math.pi * t) / size
            self.page.mouse.move(x0 + (x - x0) * t + nx * side, y0 + (y - y0) * t + ny * side)
            self.film.step()
        self.x, self.y = x, y

    def to(self, selector: str, seconds: float = 0.7, dx: float = 0.5, dy: float = 0.5) -> None:
        box = self.page.locator(selector).first.bounding_box()
        self.glide(box["x"] + box["width"] * dx, box["y"] + box["height"] * dy, seconds)

    def click(self, selector: str, seconds: float = 0.7) -> None:
        self.to(selector, seconds)
        self.film.hold(0.12)
        self.page.mouse.down()
        self.film.hold(0.08)
        self.page.mouse.up()

    def drag(self, x: float, y: float, seconds: float = 1.0) -> None:
        """Press, drag to (x, y) and keep holding there."""
        self.page.mouse.down()
        self.film.hold(0.12)
        self.glide(self.x + 8, self.y + 6, 0.12)  # past the drag threshold
        self.glide(x, y, seconds)


def center(page: Page, selector: str) -> tuple[float, float]:
    box = page.locator(selector).first.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def low_on_gateway(page: Page) -> tuple[float, float]:
    """A point low on the gateway: what is held there does not hide its name while it lights."""
    box = page.locator('[data-focus="block:gateway:kitden"]').bounding_box()
    return box["x"] + box["width"] * 0.4, box["y"] + box["height"] - 10


def open_gateway(page: Page, link: str) -> None:
    page.goto(link)
    page.goto(link.split("/?")[0] + "/#gateway")
    page.locator('[data-focus="block:gateway:kitden"]').wait_for()
    time.sleep(1.2)  # the map has landed


OUTSIDE = '[data-focus="block:stack:group:outside:all"]'  # the servers outside, folded


def scene_pick(page: Page, film: Film, pointer: Pointer) -> None:
    """The servers outside the gateway start as a stack. A press opens it, and three servers
    are picked with a band and dragged onto the gateway together."""
    stack = page.locator(OUTSIDE).bounding_box()
    pointer.jump(stack["x"] + stack["width"] + 36, stack["y"] + stack["height"] + 40)
    film.start()
    film.hold(0.5)
    pointer.click(OUTSIDE, 0.6)
    # While the cards slide out, on to just above context7, the first card (where the stack's
    # top was), so the band takes all three. Resting on a card would light its path.
    pointer.glide(stack["x"] + stack["width"] + 26, stack["y"] - 3, 0.45)
    film.hold(0.3)
    first = page.locator('[data-focus="block:outside:move:context7"]').bounding_box()
    last = page.locator('[data-focus="block:outside:local:playwright"]').bounding_box()
    page.mouse.down()
    pointer.glide(first["x"] - 18, last["y"] + last["height"] + 12, 0.9)
    page.mouse.up()
    film.hold(0.4)
    pointer.glide(first["x"] + 40, first["y"] + first["height"] / 2, 0.6)
    film.hold(0.15)
    pointer.drag(*low_on_gateway(page), 1.1)
    film.hold(1.6)  # held over the lit gateway
    film.loop()


def link_point(page: Page, tool: str, share: float = 0.75) -> tuple[float, float]:
    """A point on the map's link from memory to one of its tools, `share` of the way along."""
    return page.locator(f'[data-focus="link:held:kitden:memory>tool:memory/{tool}"]').evaluate(
        """(path, share) => {
          const at = path.getPointAtLength(path.getTotalLength() * share);
          const p = new DOMPoint(at.x, at.y).matrixTransform(path.getScreenCTM());
          return [p.x, p.y];
        }""",
        share,
    )


def scene_tools(page: Page, film: Film, pointer: Pointer) -> None:
    """memory is in the gateway with its tools. The three that delete are turned off on the map
    and applied for every agent."""
    page.locator(OUTSIDE).click()  # open the stack, to drag memory out of it
    memory = page.locator('[data-focus="block:outside:local:memory"]')
    memory.wait_for()
    time.sleep(0.5)  # the cards have slid out
    box = memory.bounding_box()
    page.mouse.move(box["x"] + 40, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(*center(page, '[data-focus="block:gateway:kitden"]'), steps=12)
    page.mouse.up()
    page.locator("#dock button:has-text('Apply')").first.click()
    held = page.locator('[data-focus="block:held:kitden:memory"]')
    held.wait_for()
    # The two servers left outside fold back into their stack, as the page opens.
    page.locator('[data-focus="block:collapse:group:outside"]').click()
    page.locator(OUTSIDE).wait_for()
    held.click()
    page.locator("#drawer button:has-text('Close')").first.click()
    time.sleep(0.5)
    pointer.jump(*link_point(page, "read_graph", 0.6))
    film.start()
    film.until("text=Moved memory into", 60, gone=True)  # its note leaves in 9 s
    film.hold(0.3)
    for tool in ("delete_entities", "delete_observations", "delete_relations"):
        pointer.glide(*link_point(page, tool), 0.55)
        film.hold(0.3)  # the link lights and shows its ×
        pointer.click(f"[aria-label='Turn off {tool}']", 0.35)
        film.hold(0.35)
    film.hold(0.3)
    pointer.click("#dock button:has-text('Apply')", 0.6)
    film.hold(1.6)
    film.loop()


def open_library(page: Page, link: str) -> None:
    page.goto(link)
    page.goto(link.split("/?")[0] + "/#library")
    page.locator('[data-focus="block:client:codex"]').wait_for()
    time.sleep(1.2)  # the map has landed


def scene_library(page: Page, film: Film, pointer: Pointer) -> None:
    """One still picture: the Library map, which agent loads which plugin and skill. The pointer
    stays out of it."""
    pointer.jump(1100, 700)
    time.sleep(0.4)
    film.still()


def scene_compare(page: Page, film: Film, pointer: Pointer) -> None:
    """Two clients are pressed, and the map keeps only what they do not share. A plus in an
    empty cell picks the plugin Codex lacks, and Preview lights with the count."""
    pointer.jump(300, 560)
    film.start()
    film.hold(0.6)
    pointer.click('[data-focus="block:client:claude_code"]', 0.7)
    film.hold(0.5)
    pointer.click('[data-focus="block:client:codex"]', 0.5)
    film.until("#drawer .mirror-client")
    film.hold(1.3)  # the panel has come and the map has settled
    pointer.click("#drawer button[aria-label='Add superpowers to Codex']", 0.8)
    film.hold(0.7)
    # Lit, and not pressed: the tray would cover the map.
    pointer.to("#drawer button:has-text('Preview')", 0.8)
    film.hold(2.2)
    film.loop()


def atlas(page: Page) -> dict:
    """The sample's project, as the page lists it."""
    projects = page.evaluate("fetch('/api/projects').then(r => r.json())")
    return next(p for p in projects if p["path"].endswith("/work/atlas"))


def open_kits(page: Page, link: str) -> None:
    page.goto(link)
    page.goto(link.split("/?")[0] + f"/#kits?project={atlas(page)['id']}")
    page.locator('#main [data-focus="kits:open"]').wait_for()
    time.sleep(1.2)  # the shelf has landed


def scene_kit(page: Page, film: Film, pointer: Pointer) -> None:
    """One still picture: a Kit made from Codex's skills, opened beside Claude Code. The page
    makes the file first, as a sender would. Then Claude Code gets one of those skills as it
    is and one of its own making, as on another person's computer."""
    main = page.locator("#main")
    clients = main.get_by_role("group", name="Client")
    clients.get_by_role("button", name="Codex").click()
    main.locator('[data-focus="kits:new"]').click()
    main.get_by_role("button", name="Select all").click()
    main.get_by_role("switch", name="Include files").click()
    with page.expect_download() as saving:
        main.get_by_role("button", name="Download").click()
    kit = film.folder / "kitden-kit.json"
    saving.value.save_as(kit)
    home = Path(atlas(page)["path"]).parents[1]
    same = home / ".claude/skills/pdf/SKILL.md"
    same.parent.mkdir(parents=True)
    shutil.copy(home / ".agents/skills/pdf/SKILL.md", same)
    own = home / ".claude/skills/frontend-design/SKILL.md"
    own.parent.mkdir(parents=True)
    own.write_text("---\nname: frontend-design\ndescription: My own notes.\n---\n")
    main.locator('[data-focus="kits:back"]').click()
    clients.get_by_role("button", name="Claude Code").click()
    main.get_by_role("button", name="Clear and switch").click()  # the file is saved
    with page.expect_file_chooser() as chooser:
        main.locator('[data-focus="kits:open"]').click()
    chooser.value.set_files(str(kit))
    main.get_by_role("list", name="Kit items").wait_for()
    page.get_by_role("button", name="Rescan").click()
    main.get_by_text("Yours differs").wait_for()  # the scan is over, the Kit compared again
    time.sleep(0.6)
    pointer.jump(1200, 760)
    time.sleep(0.4)
    film.still()


def open_find(page: Page, link: str) -> None:
    open_library(page, link)
    page.locator('.head-actions [data-focus="add:plugins"]').first.click()
    page.locator(".discovery-results .res").first.wait_for()


def search_catalog(page: Page, words: str, result: str):
    """Search the open add panel and open one result; returns the panel's details part."""
    search = page.locator("[aria-label='Search catalogs']")
    search.fill(words)
    search.press("Enter")
    page.locator(f".discovery-results .res:has-text('{result}')").first.click()
    return page.locator(".discovery-inspector")


def scene_find(page: Page, film: Film, pointer: Pointer) -> None:
    """One still picture of two panels, side by side: a search for skills with the agents one
    is added to, and a search for MCP servers with one that signs in."""
    panel = page.locator("#drawer")
    inspector = search_catalog(page, "mcp", "mcp-builder")
    inspector.locator("text=Add to").wait_for()
    for client in ("Claude Code", "Codex"):
        inspector.locator(f"label:has-text('{client}')").click()
    pointer.jump(60, 700)
    time.sleep(0.6)
    film.still("skills", panel.bounding_box())
    page.goto(page.url.split("#")[0] + "#gateway")
    page.locator('[data-focus="block:gateway:kitden"]').wait_for()
    time.sleep(1.2)  # the map has landed
    page.locator("button:has-text('Add servers')").first.click()
    inspector = search_catalog(page, "linear", "app.linear")
    inspector.locator("button:has-text('Sign in')").wait_for()
    pointer.jump(60, 700)
    time.sleep(0.6)
    film.still("servers", panel.bounding_box())
    film.side_by_side("skills", "servers")


def open_context(page: Page, link: str) -> None:
    page.goto(link)
    page.goto(link.split("/?")[0] + "/#context")
    page.locator(".ctx-groups").wait_for()
    time.sleep(1.2)  # the bars have grown


def scene_context(page: Page, film: Film, pointer: Pointer) -> None:
    """One still picture: Context, with the last Claude Code chat of the demo's sample. The
    pointer stays out of it."""
    pointer.jump(1200, 880)
    time.sleep(0.4)
    film.still()


# A scene that needs another window than VIEW. find and context: taller, so their part of the
# page shows whole. tools: shorter, so the page can scroll from the start. Else it starts to when
# the tray opens, the browser then draws the whole map a pixel higher, and the loop's fade from
# the last frame to the first changes every pixel.
VIEWS = {
    "find": {"width": 1280, "height": 1000},
    "context": {"width": 1280, "height": 1250},
    "tools": {"width": 1280, "height": 780},
    "compare": {"width": 1280, "height": 700},
}
OPEN = {
    "library": open_library,
    "compare": open_library,
    "kit": open_kits,
    "find": open_find,
    "context": open_context,
}

# The part of the page each animation shows, in CSS pixels: x, y, width, height.
SCENES = (
    ("library", scene_library, (180, 173, 520, 370)),  # the clients and their plugins, a still
    ("compare", scene_compare, (175, 158, 1076, 488)),  # two clients and what each lacks
    ("kit", scene_kit, (175, 100, 1076, 440)),  # an opened Kit beside a client, a still
    ("find", scene_find, (661, 110, 580, 850)),  # two add panels after a search, a still
    ("context", scene_context, (175, 176, 960, 668)),  # the verdict and the groups it names
    ("pick", scene_pick, (355, 298, 450, 368)),  # the gateway and the servers outside it
    ("tools", scene_tools, (180, 205, 860, 550)),  # memory, its tools and the changes waiting
)


def run_ffmpeg(*args: str) -> None:
    ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
    # Fixed arguments; ffmpeg from PATH is the point.
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", *args], check=True)  # noqa: S603


def encode(frames: Path, out: Path) -> None:
    """One looping WebP from the numbered frames. Lossy WebP leaves dark blocks where frames
    differ a little, so it is near-lossless: no colour moves more than a few steps."""
    args = ["-loop", "0", "-lossless", "-near_lossless", "60", "-m", "6"]
    for index, frame in enumerate(sorted(frames.glob("*.png"))):
        ms = round((index + 1) * 1000 / FPS) - round(index * 1000 / FPS)
        args += ["-d", str(ms), str(frame)]
    img2webp = shutil.which("img2webp") or "img2webp"
    # Fixed arguments; img2webp from PATH is the point.
    subprocess.run([img2webp, *args, "-o", str(out)], check=True, capture_output=True)  # noqa: S603


def record_all(fresh_page, out: Path, only: str = "") -> None:
    """Make every scene's animation in light and dark, each on a fresh page for that scene;
    `only` keeps the ones whose name (as "pick-dark") starts with it."""
    out.mkdir(parents=True, exist_ok=True)
    run = 0
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for name, play, (x, y, w, h) in SCENES:
            for theme in ("light", "dark"):
                if not f"{name}-{theme}".startswith(only):
                    continue
                link, server = fresh_page(run, name)
                run += 1
                context = browser.new_context(
                    viewport=VIEWS.get(name, VIEW), device_scale_factor=SCALE, color_scheme=theme
                )
                context.add_init_script(CURSOR)
                page = context.new_page()
                page.clock.install()
                clip = {"x": x, "y": y, "width": w, "height": h}
                with tempfile.TemporaryDirectory() as frames:
                    try:
                        OPEN.get(name, open_gateway)(page, link)
                        film = Film(page, clip, Path(frames))
                        play(page, film, Pointer(page, film))
                    finally:
                        context.close()
                        server.should_exit = True
                    still = Path(frames) / "still.png"
                    if still.exists():
                        target = out / f"{name}-{theme}.png"
                        shutil.copy(still, target)
                        length = "a still"
                    else:
                        target = out / f"{name}-{theme}.webp"
                        encode(Path(frames), target)
                        length = f"{film.frames / FPS:.1f} s"
                print(f"{target.name}: {length}, {target.stat().st_size // 1024} KB")
        browser.close()
