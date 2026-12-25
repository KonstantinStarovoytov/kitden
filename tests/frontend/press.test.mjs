// A draw that follows a read waits for a press under way (press.js).
import test from 'node:test';
import assert from 'node:assert/strict';
import { actOnce, afterPress, startPresses } from '../../src/kitden/web/static/js/press.js';

const heard = {};
startPresses({ addEventListener: (type, fn) => { heard[type] = fn; } });
const later = () => new Promise((done) => setTimeout(done, 5));

test('with no press under way a draw runs at once', () => {
  let drawn = 0;
  afterPress(() => { drawn += 1; });
  assert.equal(drawn, 1);
});

test('during a press the draws wait for the click, then run in order', async () => {
  const log = [];
  heard.pointerdown({ button: 0 });
  const done = afterPress(() => { log.push('first'); }).then(() => log.push('done'));
  afterPress(() => { log.push('second'); });
  await later();
  assert.deepEqual(log, []);
  heard.pointerup({});
  log.push('click');
  await done;
  assert.deepEqual(log, ['click', 'first', 'second', 'done']);
});

test('a press that the browser takes over, or whose release was not heard, ends too', async () => {
  for (const [type, event] of [['pointercancel', {}], ['pointermove', { buttons: 0 }], ['blur', {}]]) {
    let drawn = 0;
    heard.pointerdown({ button: 0 });
    afterPress(() => { drawn += 1; });
    heard.pointermove({ buttons: 1 });
    await later();
    assert.equal(drawn, 0, type);
    heard[type](event);
    await later();
    assert.equal(drawn, 1, type);
  }
});

test('another button of the mouse holds nothing back', () => {
  let drawn = 0;
  heard.pointerdown({ button: 2 });
  afterPress(() => { drawn += 1; });
  assert.equal(drawn, 1);
});

test('a draw that breaks fails its own promise, and the next one still runs', async () => {
  let drawn = 0;
  heard.pointerdown({ button: 0 });
  const broken = afterPress(() => { throw new Error('no'); });
  afterPress(() => { drawn += 1; });
  heard.pointerup({});
  await assert.rejects(broken, /no/);
  assert.equal(drawn, 1);
});

// A button whose press is `now()`, and what was done. `press` and `click` play the mouse, `key` a key
// (a keydown the page does not stop is a click, as for Enter).
function once(now) {
  const heardBy = {};
  const node = { addEventListener: (type, fn) => { (heardBy[type] ||= []).push(fn); } };
  const tell = (type, event) => { for (const fn of heardBy[type] || []) fn(event); };
  const did = [];
  actOnce(node, now, () => did.push(now()));
  const click = (detail = 1) => tell('click', { detail });
  return {
    did, click,
    down: (button = 0) => tell('pointerdown', { button }),
    space: () => tell('keydown', { key: ' ', repeat: false, preventDefault() {} }),
    key: (repeat = false) => {
      let stopped = false;
      tell('keydown', { key: 'Enter', repeat, preventDefault() { stopped = true; } });
      if (!stopped) click(0);
    },
  };
}

test('what a press would do changed since it began: nothing', () => {
  let now = 'check';
  const it = once(() => now);
  it.down();
  now = 'update';
  it.click();
  assert.deepEqual(it.did, []);
  // The next press is one of its own.
  it.down();
  it.click();
  assert.deepEqual(it.did, ['update']);
});

test('off at the start: nothing', () => {
  let now = null;
  const it = once(() => now);
  it.down();
  now = 'update';
  it.click();
  assert.deepEqual(it.did, []);
  // Off at the end: nothing.
  it.down();
  now = null;
  it.click();
  it.key();
  assert.deepEqual(it.did, []);
});

test('a held key acts once', () => {
  let n = 0;
  const it = once(() => `press ${n}`);
  it.key();
  n = 1;
  it.key(true);
  it.key(true);
  assert.deepEqual(it.did, ['press 0']);
  it.key();
  assert.deepEqual(it.did, ['press 0', 'press 1']);
});

test('the second click of a double click does nothing', () => {
  const it = once(() => 'update');
  it.down();
  it.click(1);
  it.down();
  it.click(2);
  assert.deepEqual(it.did, ['update']);
});

test('a click with no start acts', () => {
  let now = 'update';
  const it = once(() => now);
  it.click(0);
  assert.deepEqual(it.did, ['update']);
  now = null;
  it.click(0);
  assert.deepEqual(it.did, ['update']);
});

test('a key pressed while the mouse button is down: one press, also when the first one ended', () => {
  let now = 'check';
  const it = once(() => now);
  it.down();
  it.key();
  now = 'update';
  it.click(1);
  assert.deepEqual(it.did, ['check']);
  it.down();
  it.click(1);
  assert.deepEqual(it.did, ['check', 'update']);
});

test('a press start with no click does not stay: the next click with no start acts', async () => {
  let now = 'check';
  const it = once(() => now);
  // The mouse let go elsewhere.
  heard.pointerdown({ button: 0 });
  it.down();
  now = 'update';
  heard.pointerup({});
  await later();
  it.click();
  // A right click.
  it.down(2);
  now = 'share';
  it.click();
  // Space pressed here and let go elsewhere.
  it.space();
  now = 'open';
  heard.keyup({ key: ' ' });
  await later();
  it.click(0);
  assert.deepEqual(it.did, ['update', 'share', 'open']);
});

test('a click with no start acts also after a press by a key', () => {
  const it = once(() => 'check');
  it.key();
  it.click(1);
  assert.deepEqual(it.did, ['check', 'check']);
});

test('a key let go elsewhere does not end the start of a mouse press', async () => {
  let now = 'check';
  const it = once(() => now);
  heard.pointerdown({ button: 0 });
  it.down();
  heard.keyup({ key: 'Enter' });
  await later();
  now = 'update';
  heard.pointerup({});
  it.click();
  assert.deepEqual(it.did, []);
  await later();
});

test('a window that loses the focus under a held mouse does not end the start of its press', async () => {
  let now = 'check';
  const it = once(() => now);
  heard.pointerdown({ button: 0 });
  it.down();
  heard.blur();
  await later();
  now = 'update';
  heard.pointerup({});
  it.click();
  assert.deepEqual(it.did, []);
  await later();
});

test('the end of a press leaves alone a press that began before its timer ran', async () => {
  for (const [first, second, up] of [['space', 'space', () => heard.keyup({ key: ' ' })], ['down', 'down', () => heard.pointerup({})]]) {
    let now = 'check';
    const other = once(() => 'other');
    const it = once(() => now);
    if (first === 'down') heard.pointerdown({ button: 0 });
    other[first]();
    up();
    // A browser may give the next input before a timer that is due.
    if (first === 'down') heard.pointerdown({ button: 0 });
    it[second]();
    await later();
    now = 'update';
    up();
    it.click(first === 'down' ? 1 : 0);
    assert.deepEqual(it.did, [], first);
    await later();
  }
});

test('one key let go does not end the press of another', async () => {
  let now = 'check';
  const it = once(() => now);
  it.space();
  heard.keyup({ key: 'Enter' });
  await later();
  now = 'update';
  heard.keyup({ key: ' ' });
  it.click(0);
  assert.deepEqual(it.did, []);
  await later();
});

test('a touch tap whose click comes in a later task keeps its start until then', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const tap = (it, wait) => {
    heard.pointerdown({ button: 0, pointerType: 'touch' });
    it.down();
    heard.pointerup({ pointerType: 'touch' });
    t.mock.timers.tick(wait);
  };
  let now = 'check';
  const it = once(() => now);
  tap(it, 50);
  it.click();
  assert.deepEqual(it.did, ['check']);
  tap(it, 50);
  now = 'update';
  it.click();
  assert.deepEqual(it.did, ['check']);
  // No click followed: the next one with no start acts.
  tap(it, 1000);
  now = 'share';
  it.click(0);
  assert.deepEqual(it.did, ['check', 'share']);
  // The start of a second tap is not ended by the first.
  tap(it, 400);
  heard.pointerdown({ button: 0, pointerType: 'touch' });
  it.down();
  t.mock.timers.tick(400);
  now = 'open';
  it.click();
  assert.deepEqual(it.did, ['check', 'share']);
  heard.pointerup({ pointerType: 'touch' });
  t.mock.timers.tick(1000);
});

test('a cancelled touch has no click: its start goes at once', async () => {
  let now = 'check';
  const it = once(() => now);
  heard.pointerdown({ button: 0, pointerType: 'touch' });
  it.down();
  heard.pointercancel({ type: 'pointercancel', pointerType: 'touch' });
  await later();
  now = 'update';
  it.click(0);
  assert.deepEqual(it.did, ['update']);
});
