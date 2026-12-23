import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';

// An opened Kit on the Kits page: how each row looks by the server's key, and what its file never uses.
globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });

const { rowLook } = await import('../../src/kitden/web/static/js/kits.js');
const { ICONS } = await import('../../src/kitden/web/static/js/icons.js');

const read = (path) => readFileSync(new URL(`../../src/kitden/${path}`, import.meta.url), 'utf8');
const row = (key, kind = 'skill') => ({ key, kind, status: `S-${key}`, reason: `R-${key}.` });
const both = (key) => `S-${key} · R-${key}.`;

const LOOKS = {
  here: ['item', 'equal', ''],
  same: ['item', 'equal', 'R-same.'],
  source: ['item', 'equal-not', both('source')],
  edits: ['item', 'equal-not', both('edits')],
  yours: ['item', 'equal-not', both('yours')],
  copies: ['warn', null, both('copies')],
  off: ['warn', null, both('off')],
  unsure: ['warn', null, both('unsure')],
  missing: ['plus', null, ''],
  review: ['flat', null, both('review')],
  access: ['flat', null, both('access')],
  unavailable: ['flat', null, both('unavailable')],
};

test('each status of the server has its look, and an unknown one is flat', () => {
  const words = read('views/words.py').match(/KIT_STATUS[^{]*\{([^}]*)\}/)[1];
  const keys = [...words.matchAll(/"(\w+)":/g)].map((found) => found[1]);
  assert.deepEqual(keys.sort(), Object.keys(LOOKS).sort());
  for (const [key, [client, sign, said]] of Object.entries(LOOKS)) {
    assert.deepEqual(rowLook(row(key)), { client, sign, words: said }, key);
  }
  for (const key of ['later', 'constructor']) {
    assert.deepEqual(rowLook(row(key)), { client: 'flat', sign: null, words: both(key) });
  }
});

test('only a missing skill that can be picked has a plus', () => {
  const flat = { client: 'flat', sign: null, words: both('missing') };
  assert.deepEqual(rowLook(row('missing'), false), flat);
  assert.deepEqual(rowLook(row('missing', 'plugin')), flat);
});

test('the two signs are icons', () => {
  for (const name of ['equal', 'equal-not']) assert.ok(name in ICONS, name);
});

test('the file keeps nothing about a Kit and writes no markup', () => {
  const source = read('web/static/js/kits-opened.js');
  for (const word of ['localStorage', 'sessionStorage', 'history', 'location', 'innerHTML', 'file.name']) {
    assert.equal(source.includes(word), false, word);
  }
});
