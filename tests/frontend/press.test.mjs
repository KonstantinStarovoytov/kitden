// A draw that follows a read waits for a press under way (press.js).
import test from 'node:test';
import assert from 'node:assert/strict';
import { afterPress, startPresses } from '../../src/kitden/web/static/js/press.js';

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
