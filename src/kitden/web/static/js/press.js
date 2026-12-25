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

// What `read()` gave when the press on `node` began: ask once, at its click. Undefined when no start
// was heard (a screen reader's click).
export function atPressStart(node, read) {
  let from;
  const start = () => { from = read(); };
  node.addEventListener("pointerdown", start);
  node.addEventListener("keydown", (event) => {
    if (["Enter", " "].includes(event.key) && !event.repeat) start();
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
  let spent = false;
  node.addEventListener("pointerdown", () => { spent = false; });
  node.addEventListener("click", (event) => {
    const began = startedOn();
    const now = stands();
    if (event.detail && spent) return;
    if (!event.detail) spent = true;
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
  root.addEventListener("pointerup", over, true);
  root.addEventListener("pointercancel", over, true);
  // A release outside the window may not be heard: the pointer then comes back with no button down.
  root.addEventListener("pointermove", (event) => { if (!event.buttons) over(); }, true);
  root.addEventListener("blur", over);
}
