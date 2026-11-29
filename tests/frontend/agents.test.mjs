import assert from 'node:assert/strict';
import { test } from 'node:test';

// agents.js needs only this from a browser to load.
globalThis.matchMedia = () => ({ matches: false });
delete globalThis.navigator;

const { readAction } = await import('../../src/kitden/web/static/js/agents.js');

test('Add and Remove carry no name of their own: the change has one name everywhere', () => {
  // The tray row said "Stop Codex's agent reading this setup" while Show changes, the toast and
  // Changes said "Disconnect Codex from the gateway" (round 4, R4C-2).
  const add = readAction({ client: 'cursor', state: 'not_added' });
  assert.equal(add.label, 'Add…');
  assert.deepEqual(add.body, { action: 'setup_server.register', targets: [{ client: 'cursor' }], params: {} });
  assert.equal(add.named, undefined);
});

test('an added entry can be removed here', () => {
  const remove = readAction({ client: 'codex', state: 'added', enabled: true });
  assert.equal(remove.label, 'Remove…');
  assert.deepEqual(remove.body, { action: 'client.disconnect', targets: [{ client: 'codex' }], params: {} });
  assert.equal(remove.named, undefined);
});
