import assert from 'node:assert/strict';
import { test } from 'node:test';

// The Kits place: its address.
globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });

const { hashFor, parseHash, state } = await import('../../src/kitden/web/static/js/store.js');

test('the address names the Kits page', () => {
  assert.equal(parseHash('#kits').view, 'kits');
  assert.ok(hashFor({ ...state, view: 'kits' }).startsWith('#kits'));
});
