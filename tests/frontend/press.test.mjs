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
    down: () => tell('pointerdown', { button: 0 }),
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
