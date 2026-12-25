// A draw that follows a read waits while the mouse button is down. A draw puts new nodes on the page,
// and a button replaced between the press and the release gets no click: the press would be lost.
// A drag is a press too, so no late draw takes the node from under it.
let pressed = false;
let waiting = [];

// Run `draw` now, or once the press under way is over and its click has run. During a press it
// gives a promise that ends with the draw; else what `draw` gives.
export function afterPress(draw) {
  if (!pressed) return draw();
  return new Promise((resolve) => { waiting.push(resolve); }).then(draw);
}

// A held Enter or Space presses `node` no more after its first press, also when it was pressed on
// another control and the focus came here since.
export const pressesOnce = (node) => node.addEventListener("keydown", (event) => {
  if (event.repeat && ["Enter", " "].includes(event.key)) event.preventDefault();
});

// A press start waits for its click until the release is over; a tap's, TAP_CLICK_MS more, as its click may be a later task.
// The next press may begin before the timer runs: only what waited at the release ends.
const TAP_CLICK_MS = 500;
const ends = { mouse: [], Enter: [], " ": [] };
const finish = (what, wait = 0) => {
  const over = ends[what].splice(0);
  if (over.length) setTimeout(() => { for (const end of over) end(); }, wait);
};

// What `read()` gave when the press on `node` began: ask once, at its click. Undefined when no start
// was heard (a screen reader's click). A press let go elsewhere has no click: its start goes too.
export function atPressStart(node, read) {
  let from;
  let presses = 0;
  const start = (what) => {
    const mine = ++presses;
    from = read();
    ends[what].push(() => { if (mine === presses) from = undefined; });
  };
  node.addEventListener("pointerdown", (event) => { if (!event?.button) start("mouse"); });
  node.addEventListener("keydown", (event) => {
    if (["Enter", " "].includes(event.key) && !event.repeat) start(event.key);
  });
  return () => {
    const began = from;
    from = undefined;
    return began;
  };
}

// A press on `node` that acts once: `act()` runs only when `stands()` is not null at the click and is
// what it was when the press began. `stands()` names what the press would do now; null: the button is
// off. Not on the second click of a double click, and not on the release of a mouse press during
// which a key pressed the node.
export function actOnce(node, stands, act) {
  const startedOn = atPressStart(node, stands);
  let held = null; // the mouse press on the node whose button is down
  let spent = false;
  node.addEventListener("pointerdown", (event) => {
    spent = false;
    if (event?.button) return;
    const mine = {};
    held = mine;
    ends.mouse.push(() => {
      if (held !== mine) return;
      held = null;
      spent = false;
    });
  });
  node.addEventListener("click", (event) => {
    const began = startedOn();
    const now = stands();
    if (event.detail && spent) return;
    if (!event.detail) spent = held !== null;
    if (event.detail > 1 || now === null || (began !== undefined && began !== now)) return;
    act();
  });
  pressesOnce(node);
}

export function startPresses(root = window) {
  const over = () => {
    if (!pressed) return;
    pressed = false;
    // The click comes right after the release, in the same task.
    setTimeout(() => {
      const ready = waiting;
      waiting = [];
      for (const go of ready) go();
    }, 0);
  };
  root.addEventListener("pointerdown", (event) => { if (event.button === 0) pressed = true; }, true);
  // The button is up. Not when the window only lost the focus: a click may still come.
  const up = (wait) => {
    finish("mouse", wait);
    over();
  };
  root.addEventListener("pointerup", (event) => up(["touch", "pen"].includes(event.pointerType) ? TAP_CLICK_MS : 0), true);
  root.addEventListener("pointercancel", () => up(0), true);
  // A release outside the window may not be heard: the pointer then comes back with no button down.
  root.addEventListener("pointermove", (event) => { if (!event.buttons) up(0); }, true);
  root.addEventListener("blur", over);
  root.addEventListener("keyup", (event) => { if (["Enter", " "].includes(event.key)) finish(event.key); }, true);
}
