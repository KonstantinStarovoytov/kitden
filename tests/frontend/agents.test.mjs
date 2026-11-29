import assert from 'node:assert/strict';
import { test } from 'node:test';

// agents.js needs only this from a browser to load.
globalThis.matchMedia = () => ({ matches: false });
delete globalThis.navigator;

const { readAction } = await import('../../src/kitden/web/static/js/agents.js');

test('Add is titled for what it does on this page, not as a gateway connection', () => {
  // The review said "Connect Cursor to the gateway" (round 3, A7).
  const add = readAction({ client: 'cursor', state: 'not_added' });
  assert.equal(add.label, 'Add…');
  assert.deepEqual(add.body, { action: 'setup_server.register', targets: [{ client: 'cursor' }], params: {} });
  assert.equal(add.named, "Let Cursor's agent read this setup");
});

test('an added entry can be removed here', () => {
  const remove = readAction({ client: 'codex', state: 'added', enabled: true });
  assert.equal(remove.label, 'Remove…');
  assert.deepEqual(remove.body, { action: 'client.disconnect', targets: [{ client: 'codex' }], params: {} });
  assert.equal(remove.named, "Stop Codex's agent reading this setup");
});
