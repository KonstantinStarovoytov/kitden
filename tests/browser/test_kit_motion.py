"""The Kit's one motion: an add drops a sheet onto the stack beside Kit · N, once, by mouse, by
keys or in bulk; a removal, Clear Kit, a rescan and reduced motion drop none. While it runs no
row or control changes its box and focus stays; on the first pick the chip unrolls clear of
the place text, and the number on the chip is the picks' at every frame."""

import itertools

import pytest
from playwright.sync_api import expect

from tests.browser.test_kit_draft import choose_claude_code, redrawn
from tests.browser.test_kits_page import (  # the sample with the nine example skills
    before_start,  # noqa: F401
    press,
)

pytestmark = pytest.mark.browser

STILL = "() => document.getAnimations().every(a => a.playState !== 'running')"

# At rest the gap from the chip to the place's words is the line's own 10 px. The engines read it
# a little short: Firefox a few thousandths, Chrome 0.0125 on the nightly runner.
CLEAR = 10 - 0.05

# The drops running now: animations on the stack's top layer, read on the page as drawn.
DROPS = """() => document.getAnimations().filter(a => {
  const t = a.effect && a.effect.target;
  return t && t.isConnected && t.matches('#main .kit-stack > path:first-child');
}).map(a => a.effect.getTiming().duration)"""

# Every scripted animation inside the Kit line or a row's Kit button (a hover colour's CSS
# transition is not the cue).
KIT_MOTION = """() => document.getAnimations().filter(a => {
  const t = a.effect && a.effect.target;
  return !(a instanceof CSSTransition) && t && t.isConnected
    && t.closest('#main .kit-line, #main .kit-pick');
}).length"""

# The number's roll running now: each span in Kit · N's roll that moves, leaving or coming.
ROLL = """() => document.getAnimations().filter(a => {
  const t = a.effect && a.effect.target;
  return !(a instanceof CSSTransition) && t && t.isConnected
    && t.matches('#main [data-focus="kit:line"] .kit-roll > span');
}).map(a => a.effect.target.getAttribute('aria-hidden') === 'true' ? 'out' : 'in').sort()"""

# The boxes that must not move: the row's button, the Kit line and the first row; and focus.
BOXES = """(label) => {
  const box = (n) => { const b = n.getBoundingClientRect(); return [b.x, b.y, b.width, b.height]; };
  const pick = [...document.querySelectorAll('#main .kit-pick')]
    .find(n => [` ${label} from Kit`, ` ${label} to Kit`]
      .some(end => n.getAttribute('aria-label').endsWith(end)));
  return {
    pick: box(pick),
    line: box(document.querySelector('#main .kit-line')),
    row: box(document.querySelector('#main [role="row"][data-row^="item:"]')),
    focus: document.activeElement && document.activeElement.dataset.focus,
  };
}"""

# Each frame for `ms`: the boxes, the chip's shown right edge, where the place text starts, the
# number the chip shows and the picks the rows show, all read in one frame.
SAMPLE = (
    """async ([label, ms]) => {
  const boxes = """
    + BOXES
    + """;
  const out = [];
  const end = performance.now() + ms;
  while (performance.now() < end) {
    await new Promise(r => requestAnimationFrame(r));
    const chip = document.querySelector('#main [data-focus="kit:line"]');
    const place = document.querySelector('#main .kit-line .kit-place');
    const text = place && (place.lastElementChild || place).firstChild;
    let gap = null;
    if (chip && text) {
      const range = document.createRange();
      range.setStart(text, 0);
      range.setEnd(text, 1);
      const left = range.getBoundingClientRect().left;
      const clip = getComputedStyle(chip).clipPath;
      const m = /inset\\(([^)]*)\\)/.exec(clip);
      const right = m ? m[1].split(' round')[0].trim().split(/\\s+/) : [];
      const inset = right.length ? right[right.length === 1 ? 0 : 1] : '0px';
      const b = chip.getBoundingClientRect();
      const cut = inset.endsWith('%') ? b.width * parseFloat(inset) / 100 : parseFloat(inset) || 0;
      gap = left - (b.right - cut);
    }
    const shown = chip
      ? [...chip.querySelectorAll('.kit-roll > span:not([aria-hidden="true"])')]
        .map(s => s.textContent).join('')
      : '0';
    const picks = document.querySelectorAll('#main .kit-pick[aria-pressed="true"]').length;
    out.push({ ...boxes(label), gap, shown, picks });
  }
  return out;
}"""
)


def ready(page, width: int = 1280, motion: str = "no-preference"):
    page.emulate_media(reduced_motion=motion)
    main = choose_claude_code(page, width)
    page.wait_for_function(STILL)
    return main


@pytest.mark.parametrize("way", ["mouse", "keys", "bulk"])
def test_an_add_drops_one_sheet_onto_the_stack(page, demo, way):
    main = ready(page)
    line = main.locator('[data-focus="kit:line"]')
    # A first pick, then let it rest.
    main.get_by_role("button", name="Add ui-review to Kit").click()
    expect(line).to_have_text("Kit · 1")
    page.wait_for_function(STILL)
    if way == "mouse":
        main.get_by_role("button", name="Add a11y-check to Kit").click()
    elif way == "keys":
        target = main.get_by_role("button", name="Add a11y-check to Kit")
        target.focus()
        page.keyboard.press("Enter")
        # The press moves no focus.
        expect(main.get_by_role("button", name="Remove a11y-check from Kit")).to_be_focused()
    else:
        press(page, main.locator('[data-focus="kit:add"]'))
    drops = page.evaluate(DROPS)
    rolls = page.evaluate(ROLL)
    expect(line).to_have_text("Kit · 4" if way == "bulk" else "Kit · 2")
    assert len(drops) == 1, drops
    # The drop is its base 320 ms at the pace 0.33.
    assert 960 <= drops[0] <= 980, drops
    # One add, by any way, rolls the number once: one leaving, one coming.
    assert rolls == ["in", "out"], rolls
    page.wait_for_function(STILL)
    assert page.evaluate(DROPS) == []
    # A fast second add carries the drop on: one runs, not two.
    if way != "bulk":
        main.get_by_role("button", name="Add design-tokens to Kit").click()
        main.get_by_role("button", name="Add frontend-design to Kit").click()
        assert len(page.evaluate(DROPS)) == 1


@pytest.mark.parametrize("motion", ["no-preference", "reduce"])
def test_no_drop_on_removal_clear_kit_rescan_or_reduced_motion(page, demo, motion):
    main = ready(page, motion=motion)
    line = main.locator('[data-focus="kit:line"]')
    press(page, main.locator('[data-focus="kit:add"]'))
    expect(line).to_have_text("Kit · 4")
    if motion == "reduce":
        # Reduced motion: the add shows its state, and nothing moves.
        assert page.evaluate(DROPS) == []
        assert page.evaluate(KIT_MOTION) == 0
        main.get_by_role("button", name="Remove ui-review from Kit").click()
        expect(line).to_have_text("Kit · 3")
        assert page.evaluate(KIT_MOTION) == 0
        return
    page.wait_for_function(STILL)
    # A removal: the number rolls down, nothing drops.
    main.get_by_role("button", name="Remove ui-review from Kit").click()
    assert page.evaluate(DROPS) == []
    assert page.evaluate(KIT_MOTION) > 0
    expect(line).to_have_text("Kit · 3")
    page.wait_for_function(STILL)
    # A rescan draws the List again: nothing drops.
    redrawn(page, '#main [data-focus="kit:line"]', "document.getElementById('rescan').click()")
    assert page.evaluate(DROPS) == []
    assert page.evaluate(KIT_MOTION) == 0
    # Clear Kit: the chip goes at once, and nothing drops.
    press(page, line)
    press(page, main.locator('[data-focus="kit:clear"]'))
    expect(main.locator(".kit-open")).to_have_count(0)
    assert page.evaluate(DROPS) == []


@pytest.mark.parametrize("pick", ["first", "bulk"])
def test_the_cue_moves_no_box_keeps_focus_and_shows_the_picks(page, demo, pick):
    """Measured before, during and after, each in one read: the row's button, the Kit line and
    the first row keep their boxes; focus stays; the chip's number is the picks' at every frame;
    on the first pick the chip's shown edge stays 10 px or more left of the place text."""
    main = ready(page)
    line = main.locator('[data-focus="kit:line"]')
    if pick == "bulk":
        main.get_by_role("button", name="Add ui-review to Kit").click()
        expect(line).to_have_text("Kit · 1")
        page.wait_for_function(STILL)
        target = main.locator('[data-focus="kit:add"]')
        # An added row's button: it animates, and keeps its box.
        label = "a11y-check"
    else:
        target = main.get_by_role("button", name="Add ui-review to Kit")
        label = "ui-review"
    target.focus()
    before = page.evaluate(BOXES, label)
    page.keyboard.press("Enter")
    frames = page.evaluate(SAMPLE, [label, 1800])
    after = page.evaluate(BOXES, label)
    assert len(frames) > 20, len(frames)
    for frame in [*frames, after]:
        for key in ("pick", "line", "row", "focus"):
            assert frame[key] == before[key], (key, before[key], frame[key])
    assert all(f["shown"] == str(f["picks"]) for f in frames), [
        (f["shown"], f["picks"]) for f in frames if f["shown"] != str(f["picks"])
    ][:5]
    if pick == "first":
        gaps = [f["gap"] for f in frames if f["gap"] is not None]
        assert len(gaps) > 20 and min(gaps) >= CLEAR, (min(gaps), gaps[:10])
    page.wait_for_function(STILL)


# Every row's glyphs, read with each of the rows' Kit animations held at `ms` after it started:
# the add glyph's and the tick's opacity, and how much of the tick's stroke is still to draw.
ROWS_AT = """(ms) => {
  for (const a of document.getAnimations()) {
    const t = a.effect && a.effect.target;
    if (!(a instanceof CSSTransition) && t && t.isConnected && t.closest('#main .kit-pick')) {
      a.pause();
      a.currentTime = ms;
    }
  }
  return [...document.querySelectorAll('#main .kit-pick[aria-pressed="true"]')].map(pick => ({
    // left: how much of the tick's stroke is still to draw.
    label: pick.getAttribute('aria-label'),
    add: Number(getComputedStyle(pick.querySelector('.kit-glyph-add')).opacity),
    tick: Number(getComputedStyle(pick.querySelector('.kit-glyph-on')).opacity),
    left: Math.abs(parseFloat(
      getComputedStyle(pick.querySelector('.kit-glyph-on path')).strokeDashoffset) || 0),
  }));
}"""


@pytest.mark.parametrize("way", ["one", "bulk"])
def test_an_added_row_shows_its_tick_at_once(page, demo, way):
    """The rows' ticks are not paced: the add glyph is gone from the first frame, and at 250 ms
    after the press every added row's tick is whole, the last row's too."""
    main = ready(page)
    line = main.locator('[data-focus="kit:line"]')
    if way == "bulk":
        main.get_by_role("button", name="Add ui-review to Kit").click()
        expect(line).to_have_text("Kit · 1")
        page.wait_for_function(STILL)
        press(page, main.locator('[data-focus="kit:add"]'))
    else:
        main.get_by_role("button", name="Add ui-review to Kit").click()
    first = page.evaluate(ROWS_AT, 0)
    later = page.evaluate(ROWS_AT, 250)
    assert len(later) == (4 if way == "bulk" else 1), later
    assert all(row["add"] == 0 and row["tick"] == 1 for row in first), first
    assert all(row["add"] == 0 and row["tick"] == 1 and row["left"] < 0.01 for row in later), later


# Add `first`, wait `gap` ms (or until all is still), then add `second`, all on the page: the
# drops' currentTime just before the second add and just after it.
BURST = """async ([first, second, gap]) => {
  const pick = (name) => [...document.querySelectorAll('#main .kit-pick')]
    .find(n => n.getAttribute('aria-label').endsWith(` ${name} to Kit`));
  const drops = () => document.getAnimations().filter(a => {
    const t = a.effect && a.effect.target;
    return t && t.isConnected && t.matches('#main .kit-stack > path:first-child');
  }).map(a => a.currentTime);
  const frame = () => new Promise(r => requestAnimationFrame(r));
  // A press runs its work a microtask later (dom.js button).
  const done = async () => { await null; await null; };
  pick(first).click();
  await done();
  const start = performance.now();
  if (gap === null) {
    while (document.getAnimations().some(a => a.playState === 'running')) await frame();
  } else {
    while (performance.now() - start < gap) await frame();
  }
  const was = drops();
  pick(second).click();
  await done();
  return { was, now: drops() };
}"""


@pytest.mark.parametrize("gap", [150, None])
def test_a_burst_of_adds_carries_one_drop_on(page, demo, gap):
    """An add while the drop still runs carries that drop on from where it was; an add after it
    has ended drops a new sheet."""
    main = ready(page)
    main.get_by_role("button", name="Add ui-review to Kit").click()
    expect(main.locator('[data-focus="kit:line"]')).to_have_text("Kit · 1")
    page.wait_for_function(STILL)
    burst = page.evaluate(BURST, ["a11y-check", "design-tokens", gap])
    expect(main.locator('[data-focus="kit:line"]')).to_have_text("Kit · 3")
    if gap is None:
        assert burst["was"] == [], burst
        assert len(burst["now"]) == 1 and burst["now"][0] < 50, burst
    else:
        assert len(burst["was"]) == 1 and burst["was"][0] >= 100, burst
        assert len(burst["now"]) == 1 and abs(burst["now"][0] - burst["was"][0]) <= 1, burst


# The first pick, and when `again` is a number a second add that many ms later; then each frame
# for `ms`: its time, where the place's words start, and the gap from the chip's shown edge to them.
SLIDE = """async ([again, ms]) => {
  const pick = (name) => [...document.querySelectorAll('#main .kit-pick')]
    .find(n => n.getAttribute('aria-label').endsWith(` ${name} to Kit`));
  const read = () => {
    const chip = document.querySelector('#main [data-focus="kit:line"]');
    const place = document.querySelector('#main .kit-line .kit-place');
    const text = place && (place.lastElementChild || place).firstChild;
    const range = document.createRange();
    range.setStart(text, 0);
    range.setEnd(text, 1);
    const left = range.getBoundingClientRect().left;
    const at = document.timeline.currentTime;
    if (!chip) return { at, left, gap: null };
    const m = /inset\\(([^)]*)\\)/.exec(getComputedStyle(chip).clipPath);
    const right = m ? m[1].split(' round')[0].trim().split(/\\s+/) : [];
    const inset = right.length ? right[right.length === 1 ? 0 : 1] : '0px';
    const b = chip.getBoundingClientRect();
    const cut = inset.endsWith('%') ? b.width * parseFloat(inset) / 100 : parseFloat(inset) || 0;
    return { at, left, gap: left - (b.right - cut) };
  };
  // Read from the first frame after the press: before it the line says other words.
  const out = [];
  pick('ui-review').click();
  const start = performance.now();
  let added = again === null;
  while (performance.now() - start < ms) {
    await new Promise(r => requestAnimationFrame(r));
    if (!added && performance.now() - start >= again) {
      pick('a11y-check').click();
      added = true;
    }
    out.push(read());
  }
  return out;
}"""


def test_the_first_picks_slide_finishes_through_a_second_add(page, demo):
    """A second add inside the first pick's slide: the words go on to their place from where they
    were, no step larger than the slide's own, and the chip's shown edge stays 10 px clear."""
    main = ready(page)
    line = main.locator('[data-focus="kit:line"]')

    def steps(frames):
        # The way in one 60 Hz frame: a busy runner drops frames, and the next step is then longer.
        return [
            abs(b["left"] - a["left"]) / max(1, (b["at"] - a["at"]) / (1000 / 60))
            for a, b in itertools.pairwise(frames)
        ]

    alone = page.evaluate(SLIDE, [None, 1400])
    expect(line).to_have_text("Kit · 1")
    page.wait_for_function(STILL)
    largest = max(steps(alone))
    assert largest > 1, alone[:10]
    main.get_by_role("button", name="Remove ui-review from Kit").click()
    expect(main.locator(".kit-open, [data-focus='kit:line']")).to_have_count(0)
    page.wait_for_function(STILL)
    burst = page.evaluate(SLIDE, [150, 1400])
    expect(line).to_have_text("Kit · 2")
    assert max(steps(burst)) <= largest + 1, (largest, steps(burst))
    gaps = [f["gap"] for f in burst if f["gap"] is not None]
    assert len(gaps) > 20 and min(gaps) >= CLEAR, (min(gaps), gaps[:12])


# Add ui-review, remove it 150 ms later, then add it again at once, all on the page: the drop's
# currentTime before the removal, and after the new add the drop's and the slide's (the place's
# words and the chip's unroll).
AGAIN = """async () => {
  const pick = (end) => [...document.querySelectorAll('#main .kit-pick')]
    .find(n => n.getAttribute('aria-label').endsWith(end));
  const times = (selector, prop = null) => document.getAnimations().filter(a => {
    const t = a.effect && a.effect.target;
    return !(a instanceof CSSTransition) && t && t.isConnected && t.matches(selector)
      && (!prop || a.effect.getKeyframes().some(k => prop in k));
  }).map(a => a.currentTime);
  const done = async () => { await null; await null; };
  pick(' ui-review to Kit').click();
  await done();
  const start = performance.now();
  while (performance.now() - start < 150) await new Promise(r => requestAnimationFrame(r));
  const was = times('#main .kit-stack > path:first-child');
  pick(' ui-review from Kit').click();
  await done();
  pick(' ui-review to Kit').click();
  await done();
  return {
    was,
    drop: times('#main .kit-stack > path:first-child'),
    slide: [
      ...times('#main .kit-line .kit-place'),
      ...times('#main [data-focus="kit:line"]', 'clipPath'),
    ],
  };
}"""


def test_an_add_after_a_removal_starts_its_own_drop(page, demo):
    """A removal ends the running cue: the next add drops a new sheet and slides from the start,
    and does not carry on the drop that is no longer shown."""
    main = ready(page)
    again = page.evaluate(AGAIN)
    expect(main.locator('[data-focus="kit:line"]')).to_have_text("Kit · 1")
    assert len(again["was"]) == 1 and again["was"][0] >= 100, again
    assert len(again["drop"]) == 1 and again["drop"][0] < 50, again
    assert again["slide"] and all(time < 50 for time in again["slide"]), again
