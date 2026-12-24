import assert from 'node:assert/strict';
import { test } from 'node:test';

// gateway.js (for its columns) needs only this from a browser to load.
globalThis.matchMedia = () => ({ matches: false });
delete globalThis.navigator;
const { CAPTION_H, GAP, NARROW_GAP, blockLabel, blockOrder, collapseGroup, drawPlan, focusAfter, foldStep, enterDelays, findChip, findIn, foldable, groupOfStack, groupsWith, isNarrow, newCards, keepFolded, layoutTree, linkClass, linkDashed, linkKey, linkPath, litFrom, litPath, midPoint, pagesNow, pressCount, pressStack, shownFound, stackFront, stackOf, stackSaid, toggleOpen, turnWords, unfoldDelays, wideWidth, withStacks } = await import('../../src/kitden/web/static/js/map.js');
const { cutName } = await import('../../src/kitden/web/static/js/dom.js');
const { GATEWAY_COLUMNS } = await import('../../src/kitden/web/static/js/gateway.js');

const CLIENTS = ['claude_code', 'codex', 'cursor'];
const LINKED = ['claude_code', 'codex'];
const HELD = ['github', 'files', 'linear'];
const OUTSIDE = ['docs', 'analytics', 'n8n'];
const LONG = '-with-a-name-long-enough-that-the-page-cuts-it-short';
// [name, state]: github has one tool off; every other server has six tools, one off.
const GITHUB_TOOLS = [['read_repo', 'on'], ['push_files', 'off'], ['create_issue', 'on'], ['list_prs', 'on']];
const OTHER_TOOLS = ['list_items', 'get_item', 'create_item', 'summarize', 'delete_item', 'export_items'].map((name, i) => [name, i === 4 ? 'off' : 'on']);

// The Gateway as a tree: 3 clients (claude_code and codex linked), the gateway, `held` servers
// in Remote and Local groups, `outside` rows. `open`: the server whose tools are in the model;
// `tools`: every server's tools are; `long`: every tenth outside name is long; `folds`: the three
// groups fold into stacks.
function model(held, outside, { open = null, tools = false, long = false, folds = false } = {}) {
  const blocks = [];
  const links = [];
  for (const id of CLIENTS) blocks.push({ id: `client:${id}`, column: 'clients', kind: 'client', name: id, state: LINKED.includes(id) ? 'on' : 'off' });
  blocks.push({ id: 'gateway:kitden', column: 'gateway', kind: 'gateway', name: 'Kitden gateway', state: 'on' });
  for (const id of LINKED) links.push({ from: `client:${id}`, to: 'gateway:kitden', kind: 'on' });
  const names = Array.from({ length: held }, (_, i) => (i < HELD.length ? HELD[i] : `held-${i - HELD.length}`));
  for (const kind of ['remote', 'local']) {
    const group = `group:kitden:${kind}`;
    blocks.push({ id: group, column: 'servers', kind: 'group', name: kind === 'remote' ? 'Remote' : 'Local', ...(folds ? { folds: true } : {}) });
    names.forEach((name, i) => {
      if ((i % 2 === 0) !== (kind === 'remote')) return;
      const id = `held:kitden:${name}`;
      const list = name === 'github' ? GITHUB_TOOLS : OTHER_TOOLS;
      blocks.push({ id, column: 'servers', parent: group, kind: 'held', name, state: 'on', count: list.length });
      links.push({ from: 'gateway:kitden', to: id, kind: 'on' });
      if (!tools && name !== open) return;
      for (const [tool, state] of list) {
        const toolId = `tool:${name}/${tool}`;
        blocks.push({ id: toolId, column: 'tools', parent: id, kind: 'tool', name: tool, state });
        if (state === 'on') links.push({ from: id, to: toolId, kind: 'on' });
      }
    });
  }
  blocks.push({ id: 'group:outside', column: 'servers', kind: 'group', name: 'Outside the gateway', ...(folds ? { folds: true } : {}) });
  for (let i = 0; i < outside; i++) {
    const name = (i < OUTSIDE.length ? OUTSIDE[i] : `direct-${i}`) + (long && i % 10 === 0 ? LONG : '');
    const id = `outside:${i % 2 ? 'local' : 'move'}:${name}`;
    blocks.push({ id, column: 'servers', parent: 'group:outside', kind: 'outside', name, state: 'on' });
    links.push({ from: `client:${CLIENTS[i % 3]}`, to: id, kind: 'direct' });
  }
  return { columns: GATEWAY_COLUMNS, blocks, links };
}

// Cursor loads an item through Claude Code: a faint link.
const FAINT_MODEL = {
  columns: [{ id: 'clients', w: 150, h: 54 }, { id: 'items', w: 170, h: 54 }],
  blocks: [{ id: 'client:cursor', column: 'clients', kind: 'client', name: 'Cursor' }, { id: 'item:x', column: 'items', kind: 'skill', name: 'x' }],
  links: [{ from: 'client:cursor', to: 'item:x', kind: 'faint' }],
};

const WIDE = { width: 1248, narrow: false };
const key = (link) => `${link.from}>${link.to}`;

test('columns sit at fixed x and blocks take their column size', () => {
  const l = layoutTree(model(3, 2), { open: new Set(), width: 1248, narrow: false });
  const at = (id) => l.blocks.find((b) => b.id === id);
  assert.deepEqual([at('client:codex').x, at('gateway:kitden').x], [0, 150 + GAP]);
  assert.deepEqual([at('held:kitden:github').w, at('held:kitden:github').h], [170, 60]);
  assert.ok(l.blocks.every((b) => b.w >= 132 && b.w <= 220 && (b.h <= 60 || b.id === 'gateway:kitden')));
});

test('any tree lays out by its own columns, wide and narrow', () => {
  // two columns, not the Gateway's: sources 180×54 and items 200×34
  const m = { columns: [{ id: 'a', w: 180, h: 54 }, { id: 'b', w: 200, h: 34 }], blocks: [{ id: 'p', column: 'a' }, { id: 'i1', column: 'b', parent: 'p' }, { id: 'i2', column: 'b', parent: 'p' }], links: [{ from: 'p', to: 'i1', kind: 'on' }] };
  const wide = layoutTree(m, { open: new Set(['p']), width: 900, narrow: false });
  assert.equal(wide.blocks.find((b) => b.id === 'i1').x, 180 + GAP);
  const narrow = layoutTree(m, { open: new Set(['p']), width: 600, narrow: true });
  const [p, i1] = ['p', 'i1'].map((id) => narrow.blocks.find((b) => b.id === id));
  assert.ok(i1.y > p.y && i1.x >= p.x && i1.x + i1.w <= p.x + p.w);
});

test('a folded server shows its count; opening it shows its tools and links', () => {
  const m = model(3, 0, { open: 'github' });
  assert.equal(m.blocks.find((b) => b.id === 'held:kitden:github').count, 4);
  const folded = layoutTree(m, { open: new Set(), ...WIDE });
  assert.ok(!folded.blocks.some((b) => b.id.startsWith('tool:')));
  assert.ok(!folded.links.some((link) => link.to.startsWith('tool:')));
  const opened = layoutTree(m, { open: new Set(['held:kitden:github']), ...WIDE });
  const tools = opened.blocks.filter((b) => b.id.startsWith('tool:github/'));
  const column = opened.columns.find((c) => c.id === 'tools');
  assert.equal(tools.length, 4);
  assert.ok(tools.every((b) => b.x === column.x && b.w === 200 && b.h === 34));
  // The tools start where the centring puts them: their middle is their server's middle.
  const server = opened.blocks.find((b) => b.id === 'held:kitden:github');
  assert.equal(tools[0].y, 31);
  assert.equal((tools[0].y + tools.at(-1).y + tools.at(-1).h) / 2, server.y + server.h / 2);
  const link = opened.links.find((l) => key(l) === 'held:kitden:github>tool:github/read_repo');
  assert.ok(link && link.d.startsWith('M ') && link.d.includes(' C '));
});

test('tools are 200×34, 42 apart, centred on their server, never above y 24', () => {
  const l = layoutTree(model(3, 0, { open: 'github' }), { open: new Set(['held:kitden:github']), ...WIDE });
  const tools = l.blocks.filter((b) => b.id.startsWith('tool:github/'));
  assert.deepEqual(tools.map((b) => [b.y, b.w, b.h]), [[31, 200, 34], [73, 200, 34], [115, 200, 34], [157, 200, 34]]);
  const tall = { columns: GATEWAY_COLUMNS, blocks: [{ id: 'g', column: 'servers', kind: 'group', name: 'Remote' }, { id: 's', column: 'servers', parent: 'g', kind: 'held', name: 's', count: 8 },
    ...Array.from({ length: 8 }, (_, i) => ({ id: `t${i}`, column: 'tools', parent: 's', kind: 'tool', name: `t${i}` }))], links: [] };
  assert.equal(layoutTree(tall, { open: new Set(['s']), ...WIDE }).blocks.find((b) => b.id === 't0').y, 24);
});

test('a column and a block may set their own sizes and spaces; narrow keeps the plain rules', () => {
  const m = {
    columns: [{ id: 'a', w: 100, h: 40, top: 50, rowGap: 12 }, { id: 'b', w: 120, h: 30, colGap: 70, narrowW: 90 }],
    blocks: [
      { id: 'x', column: 'a' }, { id: 'y', column: 'a', h: 20 },
      { id: 'g', column: 'a', kind: 'group', name: 'G', before: 9, rowGap: 4 }, { id: 'g1', column: 'a', parent: 'g' }, { id: 'g2', column: 'a', parent: 'g' },
    ],
    links: [],
  };
  const ids = ['x', 'y', 'g', 'g1', 'g2'];
  const wide = layoutTree(m, { open: new Set(), ...WIDE });
  const ys = (l) => ids.map((id) => l.blocks.find((b) => b.id === id).y);
  // From the top of the column: x is 40 high, a gap of 12, y is 20 high, the group 9 more below
  // with its caption 18 high, its first block 5 under it and its blocks 4 apart.
  assert.deepEqual(ys(wide), [50, 102, 143, 166, 210]);
  assert.deepEqual(wide.blocks.filter((b) => ids.includes(b.id)).map((b) => b.h), [40, 20, CAPTION_H, 40, 40]);
  assert.deepEqual(wide.columns.map((c) => c.x), [0, 170]);
  assert.equal(wideWidth(m), 290);
  // Narrow: from the caption row, 8 apart, a group caption 22 high; a block's own h still counts.
  const narrow = layoutTree(m, { open: new Set(), width: 600, narrow: true });
  assert.deepEqual(ys(narrow), [24, 72, 100, 130, 178]);
  assert.equal(narrow.blocks.find((b) => b.id === 'y').h, 20);
  assert.deepEqual(narrow.columns.map((c) => c.id), ['a']);
});

test('two open blocks: the second stack never starts above the bottom of the first', () => {
  const m = {
    columns: [{ id: 'a', w: 100, h: 30 }, { id: 'b', w: 100, h: 30 }],
    blocks: [{ id: 'p1', column: 'a' }, { id: 'p2', column: 'a' },
      ...['c1', 'c2', 'c3'].map((id) => ({ id, column: 'b', parent: 'p1' })), { id: 'd1', column: 'b', parent: 'p2' }],
    links: [],
  };
  const l = layoutTree(m, { open: new Set(['p1', 'p2']), ...WIDE });
  const y = (id) => l.blocks.find((b) => b.id === id).y;
  // p1 is at 24, so its middle is 39 and three blocks 8 apart (106 high) would start above the
  // caption row: they start at 24. d1 is level with p2 (middle 77), but the column holds c3 to
  // 130, and a gap of 8 more.
  assert.deepEqual(['c1', 'c2', 'c3', 'd1'].map(y), [24, 62, 100, 138]);
  assert.equal(l.blocks.find((b) => b.id === 'd1').opener, 'p2');
});

test('the link is the state: an off tool has no link', () => {
  const l = layoutTree(model(3, 0, { open: 'github' }), { open: new Set(['held:kitden:github']), ...WIDE });
  assert.ok(l.blocks.some((b) => b.id === 'tool:github/push_files'));
  assert.ok(!l.links.some((link) => key(link) === 'held:kitden:github>tool:github/push_files'));
  assert.ok(l.links.some((link) => key(link) === 'held:kitden:github>tool:github/read_repo'));
});

test('a link that skips the gateway turns at right angles on its own channel, 16, 24 or 32 px out, with corners of 8', () => {
  const l = layoutTree(model(0, 4), { open: new Set(), ...WIDE });
  const lines = l.blocks.filter((b) => b.kind === 'outside').map((b) => l.links.find((k) => k.to === b.id));
  assert.deepEqual(lines.map((k) => k.chan), [16, 24, 32, 16]);
  assert.match(lines[3].d, /^M 150 (\d+) H 158 Q 166 \1 166 \d+ V \d+ Q 166 (\d+) 174 \2 H 396$/);
  const narrow = layoutTree(model(0, 2), { open: new Set(), width: 900, narrow: true });
  assert.ok(narrow.links.filter((k) => k.kind === 'direct').every((k) => k.chan === 14));
});

test('direct lines go above and below the gateway, even when both ends are level', () => {
  const l = layoutTree(model(0, 4), WIDE);
  const [above, below] = l.links.filter((k) => k.kind === 'direct');
  // The gateway covers y 124 to 248. Both destinations lie in that range.
  assert.match(above.d, /174 108 H 372 Q 380 108 .* 388 167 H 396$/);
  assert.match(below.d, /182 272 H 364 Q 372 272 .* 380 237 H 396$/);
  const same = linkPath(above, { x: 0, y: 160, w: 150, h: 40 }, { x: 396, y: 160, h: 40 });
  assert.match(same, /174 108 H 372 .* 388 180 H 396$/);
});

test('a skip link level with its block is one straight line, and a leaving link keeps its flag in the layout', () => {
  assert.equal(linkPath({ shape: 'step', chan: 24 }, { x: 0, y: 10, w: 150, h: 54 }, { x: 396, y: 20, w: 170, h: 34 }), 'M 150 37 H 396');
  assert.equal(linkPath({ shape: 'step', chan: 16 }, { x: 0, y: 0, w: 150, h: 20 }, { x: 396, y: 6, w: 170, h: 20 }), 'M 150 10 H 163 Q 166 10 166 13 V 13 Q 166 16 169 16 H 396');
  const m = model(3, 0);
  const marked = { ...m, links: m.links.map((k) => (k.to === 'held:kitden:github' ? { ...k, leaving: true } : k)) };
  const links = layoutTree(marked, { open: new Set(), ...WIDE }).links;
  assert.deepEqual(links.filter((k) => k.leaving).map((k) => k.to), ['held:kitden:github']);
});

test('a curve keeps its handles level, half the gap long and at least 18 px', () => {
  assert.equal(linkPath({ shape: 'curve' }, { x: 0, y: 0, w: 150, h: 54 }, { x: 196, y: 0, w: 150, h: 124 }), 'M 150 27 C 173 27, 173 62, 196 62');
  assert.equal(linkPath({ shape: 'curve' }, { x: 0, y: 0, w: 100, h: 20 }, { x: 110, y: 40, w: 10, h: 20 }), 'M 100 10 C 118 10, 92 50, 110 50');
});

test('a link is dashed when it skips the gateway, is a preview, is leaving or is not known', () => {
  assert.deepEqual([{ kind: 'direct' }, { kind: 'preview' }, { kind: 'on', leaving: true }, { kind: 'on', unk: true }, { kind: 'on' }, { kind: 'faint' }].map(linkDashed), [true, true, true, true, false, false]);
  assert.equal(linkClass({ from: 'a', to: 'b', kind: 'on', leaving: true }), 'link on leaving');
});

test('one block per column is open', () => {
  const m = model(3, 0);
  const open = toggleOpen(m, toggleOpen(m, new Set(), 'held:kitden:github'), 'held:kitden:linear');
  assert.deepEqual([...open], ['held:kitden:linear']);
  assert.deepEqual([...toggleOpen(m, open, 'held:kitden:linear')], []);
});

test('a group that does not fold pages five at a time with a stack below', () => {
  const l = layoutTree(model(0, 9), { open: new Set(), width: 1248, narrow: false });
  assert.equal(l.blocks.filter((b) => b.id.startsWith('outside:')).length, 5);
  assert.equal(stack(l, 'after').holds.length, 4);
  // A line to a server in the stack runs to the stack; six or fewer show whole; no Collapse.
  assert.equal(l.links.filter((link) => link.kind === 'direct' && link.to.startsWith('outside:')).length, 5);
  assert.ok(l.links.some((link) => link.to === 'stack:group:outside:after'));
  assert.ok(!layoutTree(model(0, 6), { open: new Set(), ...WIDE }).blocks.some((b) => b.kind === 'stack'));
  assert.ok(!l.blocks.some((b) => b.kind === 'collapse' || b.kind === 'more'));
});

// A group pages in place (Task 4.9): five a page, the rest in stacks above and below.
const outsideShown = (l) => l.blocks.filter((b) => b.id.startsWith('outside:')).map((b) => b.id.split(':').at(-1));
const groupWords = (l) => l.blocks.find((b) => b.id === 'group:outside').name;
const onPage = (m, page) => layoutTree(m, { open: new Set(), pages: new Map([['group:outside', page]]), ...WIDE });

test('a group of 12 shows five and a stack of 7 below', () => {
  const l = layoutTree(model(0, 12), { open: new Set(), ...WIDE });
  assert.deepEqual(outsideShown(l), ['docs', 'analytics', 'n8n', 'direct-3', 'direct-4']);
  assert.equal(stack(l, 'after').holds.length, 7);
  // The caption says which ones show; a group of six shows all and names no page.
  assert.equal(groupWords(l), 'Outside the gateway · 1–5 of 12');
  assert.equal(groupWords(layoutTree(model(0, 6), { open: new Set(), ...WIDE })), undefined);
});

test('a press turns to the next five and the caption names them', () => {
  const m = model(0, 12);
  const first = layoutTree(m, { open: new Set(), ...WIDE });
  const none = { spread: new Set(), pages: new Map() };
  const { pages } = pressStack(m, none, 'stack:group:outside:after');
  assert.deepEqual([[...none.pages], [...pages]], [[], [['group:outside', 1]]]);
  const next = layoutTree(m, { open: new Set(), pages, ...WIDE });
  assert.deepEqual(outsideShown(next), ['direct-5', 'direct-6', 'direct-7', 'direct-8', 'direct-9']);
  assert.deepEqual([stack(next, 'before').holds.length, stack(next, 'after').holds.length], [5, 2]);
  assert.equal(groupWords(next), 'Outside the gateway · 6–10 of 12');
  // The five shown fold away and the next five come, as a server's tools do.
  const plan = drawPlan(first, next);
  assert.deepEqual(plan.fold, first.blocks.filter((b) => b.id.startsWith('outside:')).map((b) => b.id));
  assert.deepEqual(plan.unfold, next.blocks.filter((b) => b.id.startsWith('outside:')).map((b) => b.id));
  assert.ok(plan.stay.includes('stack:group:outside:after') && plan.stay.includes('group:outside'));
  // A server that only moves up (one before it left) comes in as any new block, not as a turn.
  const gone = 'outside:local:analytics';
  const fewer = { ...m, blocks: m.blocks.filter((b) => b.id !== gone), links: m.links.filter((l) => l.to !== gone) };
  const up = drawPlan(first, layoutTree(fewer, { open: new Set(), ...WIDE }));
  assert.ok(up.enter.includes('outside:local:direct-5'));
  assert.deepEqual([up.unfold, up.fold], [[], []]);
});

test('the last page has a stack above and none below', () => {
  const m = model(0, 12);
  const last = onPage(m, 2);
  assert.deepEqual(outsideShown(last), ['direct-10', 'direct-11']);
  assert.deepEqual([stack(last, 'before').holds.length, stack(last, 'after')], [10, undefined]);
  assert.equal(groupWords(last), 'Outside the gateway · 11–12 of 12');
  const at = { spread: new Set(), pages: new Map([['group:outside', 2]]) };
  assert.deepEqual([...pressStack(m, at, 'stack:group:outside:after').pages], [['group:outside', 2]]);
  // A page past the end (the group has fewer servers now) shows the last one.
  assert.deepEqual(outsideShown(onPage(m, 9)), ['direct-10', 'direct-11']);
});

test('a preview is never in a stack', () => {
  const m = model(0, 12);
  m.blocks.push({ id: 'preview:x', column: 'servers', parent: 'group:outside', kind: 'preview', name: 'x', state: 'preview' });
  for (const page of [0, 1, 2]) {
    const l = onPage(m, page);
    assert.ok(l.blocks.some((b) => b.id === 'preview:x'), `page ${page}`);
    assert.ok(!(stack(l, 'after')?.holds || []).includes('preview:x'), `page ${page}`);
  }
  // It counts in no page.
  assert.equal(groupWords(onPage(m, 0)), 'Outside the gateway · 1–5 of 12');
  assert.equal(stack(onPage(m, 0), 'after').holds.length, 7);
});

test('a group that stops paging forgets its page, so it starts on its first page again', () => {
  const pages = new Map([['group:outside', 2], ['group:kitden:remote', 1]]);
  // Remote holds no more than six: its page goes; the Outside group keeps its own.
  const kept = pagesNow(model(0, 12), pages);
  assert.deepEqual([...kept], [['group:outside', 2]]);
  assert.equal(pagesNow(model(0, 12), kept), kept);
  // Down to six, then up to twelve again: the first page.
  const grown = layoutTree(model(0, 12), { open: new Set(), pages: pagesNow(model(0, 6), kept), ...WIDE });
  assert.deepEqual(outsideShown(grown), ['docs', 'analytics', 'n8n', 'direct-3', 'direct-4']);
});

test('selecting a tool lights the path from every client that reaches it', () => {
  const lit = litPath(model(3, 0, { open: 'github' }), 'tool:github/read_repo');
  for (const id of ['client:claude_code', 'client:codex', 'gateway:kitden', 'held:kitden:github', 'client:claude_code>gateway:kitden', 'client:codex>gateway:kitden']) assert.ok(lit.has(id), id);
  assert.ok(!lit.has('client:cursor'));
  assert.ok(litPath(model(0, 2), 'outside:move:docs').has('client:claude_code>outside:move:docs'));  // direct
  assert.ok(litPath(FAINT_MODEL, 'item:x').has('client:cursor>item:x'));  // faint
});

test('a client lights what it reaches', () => {
  const lit = litFrom(model(3, 1, { open: 'github' }), 'client:codex');
  for (const id of ['gateway:kitden', 'held:kitden:github', 'tool:github/read_repo', 'client:codex>gateway:kitden']) assert.ok(lit.has(id), id);
  assert.ok(!lit.has('tool:github/push_files'));  // off: no link
});

test('find lights matches and opens the folded parent', () => {
  assert.deepEqual(findIn(model(3, 0, { tools: true }), ' PUSH '), { matches: new Set(['tool:github/push_files']), open: new Set(['held:kitden:github', 'group:kitden:remote']) });
  assert.deepEqual(findIn(model(3, 0), '  '), { matches: new Set(), open: new Set() });
});

test('a search finds a block by its id too', () => {
  const blocks = [{ id: 'item:a', kind: 'plugin', name: 'Photo Studio', lookup: 'app-6a3293e1' }, { id: 'item:b', kind: 'plugin', name: 'gmail' }];
  assert.deepEqual(findIn({ blocks }, 'app-6a32').matches, new Set(['item:a']));
  assert.deepEqual(findIn({ blocks }, 'photo').matches, new Set(['item:a']));
});

test('the find chip says how many blocks match', () => {
  const tree = model(3, 0, { tools: true });
  assert.equal(findChip(null), null);
  assert.equal(findChip(findIn(tree, 'zzz')), 'No matches');
  assert.equal(findChip(findIn(tree, 'push')), '1 match');
  assert.equal(findChip(findIn(tree, 'create_')), '3 matches');
});

test('narrow: tools unfold down inside the server; the gateway is a small tile', () => {
  assert.equal(isNarrow(1023), true); assert.equal(isNarrow(1024), false);
  const l = layoutTree(model(3, 0, { open: 'github' }), { open: new Set(['held:kitden:github']), width: 900, narrow: true });
  const server = l.blocks.find((b) => b.id === 'held:kitden:github');
  const tool = l.blocks.find((b) => b.id === 'tool:github/read_repo');
  assert.ok(tool.x >= server.x && tool.y > server.y && tool.x + tool.w <= server.x + server.w);
  assert.deepEqual([l.blocks.find((b) => b.id === 'gateway:kitden').w, l.blocks.find((b) => b.id === 'gateway:kitden').h], [56, 56]);
  assert.equal(tool.h, 30);
  // The server under it moves down to make room.
  const linear = l.blocks.find((b) => b.id === 'held:kitden:linear');
  assert.ok(linear.y > l.blocks.find((b) => b.id === 'tool:github/list_prs').y);
});

test('unfold: links draw for 170 ms, then children start 15 ms apart with no cap; reduced motion starts all at once', () => {
  const d = unfoldDelays(12);
  assert.equal(d[0], 170); assert.equal(d[1] - d[0], 15); assert.equal(d[11], 170 + 11 * 15);
  assert.ok(unfoldDelays(12, true).every((t) => t === 0));
});

test('entrance: blocks start 22 ms apart, and the whole wave ends within 440 ms; reduced motion starts all at once', () => {
  const small = enterDelays(15);
  assert.equal(small.length, 15); assert.equal(small[0], 0); assert.equal(small[1] - small[0], 22); assert.equal(small.at(-1), 308);
  assert.equal(enterDelays(21).at(-1), 440);
  const big = enterDelays(41);
  assert.equal(big.length, 41); assert.equal(big[0], 0); assert.equal(big.at(-1), 440);
  assert.ok(big.every((t, i) => i === 0 || t > big[i - 1]));
  assert.deepEqual(enterDelays(0), []); assert.deepEqual(enterDelays(1), [0]);
  assert.ok(enterDelays(41, true).every((t) => t === 0) && enterDelays(15, true).length === 15);
});

test('the layout of 20 servers and of the large sample stays under 16 ms', () => {
  for (const m of [model(2, 18, { open: 'files' }), model(12, 157, { open: 'held-0', long: true })]) {
    const times = Array.from({ length: 20 }, () => { const t = performance.now(); layoutTree(m, { open: new Set(['held:kitden:held-0', 'held:kitden:files']), width: 1248, narrow: false }); return performance.now() - t; }).sort((a, b) => a - b);
    assert.ok(times[10] < 16, `median ${times[10]} ms`);
  }
});

test('a long name is cut and keeps its whole name in its label', () => {
  const name = 'a-very-long-server-name-from-the-large-sample-0001';
  assert.equal(cutName(name).length, 24); assert.ok(cutName(name).endsWith('…')); assert.equal(cutName('files'), 'files');
});

test('every block is a button in reading order', () => {
  const m = model(3, 2, { open: 'github' });
  const wide = layoutTree(m, { open: new Set(['held:kitden:github']), ...WIDE });
  const order = blockOrder(wide);
  // Groups and column captions are captions, not buttons.
  assert.ok(!order.some((id) => id.startsWith('group:') || id.startsWith('column:')));
  assert.equal(order.length, wide.blocks.filter((b) => !b.id.startsWith('group:') && !b.id.startsWith('column:')).length);
  assert.deepEqual(order.slice(0, 4), ['client:claude_code', 'client:codex', 'client:cursor', 'gateway:kitden']);
  // Column by column, top to bottom.
  const at = new Map(wide.blocks.map((b) => [b.id, b]));
  for (let i = 1; i < order.length; i++) {
    const [a, b] = [at.get(order[i - 1]), at.get(order[i])];
    assert.ok(a.x < b.x || (a.x === b.x && a.y < b.y), `${order[i - 1]} before ${order[i]}`);
  }
  assert.equal(order[order.length - 1], 'tool:github/list_prs');
  // Narrow, a server's tools come right after it.
  const narrow = blockOrder(layoutTree(m, { open: new Set(['held:kitden:github']), width: 900, narrow: true }));
  assert.deepEqual(narrow.slice(narrow.indexOf('held:kitden:github'), narrow.indexOf('held:kitden:github') + 3), ['held:kitden:github', 'tool:github/read_repo', 'tool:github/push_files']);
});

test('narrow: a column with no blocks of its own takes no width', () => {
  const l = layoutTree(model(3, 2, { open: 'github' }), { open: new Set(['held:kitden:github']), width: 900, narrow: true });
  assert.deepEqual(l.columns.map((c) => c.id), ['clients', 'gateway', 'servers']);
  assert.equal(Math.max(...l.blocks.map((b) => b.x + b.w)), 140 + NARROW_GAP + 56 + NARROW_GAP + 220);
  assert.equal(l.narrow, true);
  // Wide, every column keeps its place, so nothing moves sideways when a server opens.
  assert.deepEqual(layoutTree(model(3, 2), { open: new Set(), ...WIDE }).columns.map((c) => c.id), ['clients', 'gateway', 'servers', 'tools']);
});

test('column captions are blocks at the top of their column; Tools only while a server is open', () => {
  const l = layoutTree(model(3, 0), { open: new Set(), ...WIDE });
  const caps = l.blocks.filter((b) => b.kind === 'column');
  assert.deepEqual(caps.map((b) => b.id), ['column:clients', 'column:gateway', 'column:servers']);
  assert.ok(caps.every((b) => b.y === 0 && b.h === CAPTION_H));
  const open = layoutTree(model(3, 0, { open: 'github' }), { open: new Set(['held:kitden:github']), ...WIDE });
  assert.equal(open.blocks.find((b) => b.id === 'column:tools').opener, 'held:kitden:github');
  assert.equal(open.blocks.find((b) => b.id === 'tool:github/read_repo').opener, 'held:kitden:github');
  assert.equal(open.links.find((k) => k.kind === 'on').shape, 'curve');
});

test('the draw plan says what enters, stays and leaves, and what an unfold or a fold moves', () => {
  const m = model(3, 0, { open: 'github' });
  const [closed, open] = [new Set(), new Set(['held:kitden:github'])].map((o) => layoutTree(m, { open: o, ...WIDE }));
  const tools = ['column:tools', 'tool:github/read_repo', 'tool:github/push_files', 'tool:github/create_issue', 'tool:github/list_prs'];
  const p = drawPlan(closed, open);
  assert.deepEqual(p.enter, tools); assert.deepEqual(p.unfold, tools); assert.deepEqual(p.leave, []);
  assert.ok(p.stay.includes('held:kitden:github'));
  assert.equal(p.linksIn.length, 3);  // push_files is off: no link
  assert.deepEqual(drawPlan(open, closed).fold, tools);
  assert.deepEqual(drawPlan(null, closed).enter, closed.blocks.map((b) => b.id));
  assert.deepEqual(drawPlan(null, closed).unfold, []);
});

test('an unknown direct link is dashed by its class', () => {
  assert.equal(linkClass({ from: 'a', to: 'b', kind: 'direct', unk: true }), 'link direct unk');
  assert.equal(linkClass({ from: 'a', to: 'b', kind: 'on' }), 'link on');
  assert.equal(linkKey({ from: 'a', to: 'b' }), 'a>b');
});

test('a block folds when it holds something, also before its tools are read', () => {
  const m = model(3, 0);  // no tool blocks in the model yet
  const folds = foldable(m);
  assert.ok(folds.has('held:kitden:github') && folds.has('held:kitden:files'));
  assert.ok(!folds.has('client:codex') && !folds.has('group:outside') && !folds.has('gateway:kitden'));
  // A server with no tools still folds, so it can say it is open.
  const empty = { ...m, blocks: m.blocks.map((b) => (b.id === 'held:kitden:files' ? { ...b, count: 0 } : b)) };
  assert.ok(foldable(empty).has('held:kitden:files'));
});

test('a preview in a long group shows after the cards of the page, before the stack below', () => {
  const m = model(0, 9);
  m.blocks.push({ id: 'preview:x', column: 'servers', parent: 'group:outside', kind: 'preview', name: 'x', state: 'preview' });
  const l = layoutTree(m, { open: new Set(), ...WIDE });
  const shown = l.blocks.filter((b) => b.id.startsWith('outside:') || b.kind === 'stack' || b.id === 'preview:x').map((b) => b.id);
  assert.deepEqual(shown.slice(5), ['preview:x', 'stack:group:outside:after']);
  // The stack holds only what the page does not show.
  assert.equal(stack(l, 'after').holds.length, 4);
});

test('the middle of a path is the point at half its length', () => {
  assert.deepEqual(midPoint('M 0 0 H 100'), { x: 50, y: 0 });
  assert.deepEqual(midPoint('M 0 0 H 10 V 100 H 20'), { x: 10, y: 50 });
  const c = midPoint('M 0 0 C 50 0, 50 100, 100 100');
  assert.ok(Math.abs(c.x - 50) < 0.5 && Math.abs(c.y - 50) < 0.5);
});

// Final wave: a link's × sits off every block, in the middle of the longest stretch no block covers.
test("a link's × sits on the middle of the longest stretch no block covers", async () => {
  const { crossPoint } = await import('../../src/kitden/web/static/js/map.js');
  assert.deepEqual(crossPoint('M 0 0 H 300'), { x: 150, y: 0 });
  // A block over x 100 to 250, widened 8 px: the free stretches are 0 to 92 and 258 to 300.
  const at = crossPoint('M 0 0 H 300', [{ x: 100, y: -20, w: 150, h: 40 }], 8);
  assert.ok(Math.abs(at.x - 46) <= 2 && at.y === 0, JSON.stringify(at));
  // A path under blocks all the way: the middle of what is free unwidened, else of the path.
  const tight = crossPoint('M 0 0 H 300', [{ x: -5, y: -20, w: 140, h: 40 }, { x: 140, y: -20, w: 170, h: 40 }], 8);
  assert.ok(Math.abs(tight.x - 137.5) <= 2, JSON.stringify(tight));
  assert.deepEqual(crossPoint('M 0 0 H 300', [{ x: -10, y: -20, w: 400, h: 40 }], 8), { x: 150, y: 0 });
  // A right-angle line behind a block keeps its × off it.
  const elbow = crossPoint('M 0 0 H 20 V 200 H 300', [{ x: 100, y: 150, w: 120, h: 100 }], 8);
  assert.ok(!(elbow.x > 92 && elbow.x < 228 && elbow.y > 142 && elbow.y < 258), JSON.stringify(elbow));
});

// Landing (motion-spec M4 step 6): after Apply all each tray row shows on the map in its turn. A
// move in of "github" (row "m") and a removal of "files" (row "r"): before, a preview block in the
// gateway and a leaving server; after, github held and files gone.
const { landOwners, landStage } = await import('../../src/kitden/web/static/js/map.js');
const BEFORE = {
  columns: [],
  blocks: [
    { id: 'client:codex', column: 'clients', kind: 'client', name: 'Codex' },
    { id: 'gateway:kitden', column: 'gateway', kind: 'gateway', name: 'Kitden gateway' },
    { id: 'group:remote', column: 'servers', kind: 'group', name: 'Remote' },
    { id: 'held:files', column: 'servers', parent: 'group:remote', kind: 'held', name: 'files', leaving: true, landsWith: 'r' },
    { id: 'tool:files/read', column: 'tools', parent: 'held:files', kind: 'tool', name: 'read' },
    { id: 'preview:github', column: 'servers', parent: 'group:remote', kind: 'preview', name: 'github', row: 'm' },
  ],
  links: [
    { from: 'client:codex', to: 'gateway:kitden', kind: 'on' },
    { from: 'gateway:kitden', to: 'held:files', kind: 'on', leaving: true, row: 'r' },
    { from: 'held:files', to: 'tool:files/read', kind: 'on' },
    { from: 'gateway:kitden', to: 'preview:github', kind: 'preview', row: 'm' },
    { from: 'client:codex', to: 'preview:github', kind: 'direct', row: 'm' },
  ],
};
const AFTER = {
  columns: [],
  blocks: [
    { id: 'client:codex', column: 'clients', kind: 'client', name: 'Codex' },
    { id: 'gateway:kitden', column: 'gateway', kind: 'gateway', name: 'Kitden gateway', meta: '1 server' },
    { id: 'group:remote', column: 'servers', kind: 'group', name: 'Remote' },
    { id: 'held:github', column: 'servers', parent: 'group:remote', kind: 'held', name: 'github', from: 'preview-out:github' },
    { id: 'tool:github/push', column: 'tools', parent: 'held:github', kind: 'tool', name: 'push' },
  ],
  links: [
    { from: 'client:codex', to: 'gateway:kitden', kind: 'on' },
    { from: 'gateway:kitden', to: 'held:github', kind: 'on' },
    { from: 'held:github', to: 'tool:github/push', kind: 'on' },
  ],
};
const ids = (tree) => tree.blocks.map((b) => b.id);
const keys = (tree) => tree.links.map(linkKey);

test('each part of the map belongs to the tray row that changes it', () => {
  const owners = landOwners(BEFORE, AFTER, ['m', 'r']);
  assert.deepEqual(Object.fromEntries(owners), {
    // What the rows draw says so; what only one map has follows its links, its parent or its twin.
    'held:files': 'r', 'preview:github': 'm',
    'gateway:kitden>held:files': 'r', 'gateway:kitden>preview:github': 'm', 'client:codex>preview:github': 'm',
    'tool:files/read': 'r', 'held:files>tool:files/read': 'r',
    'held:github': 'm', 'tool:github/push': 'm', 'gateway:kitden>held:github': 'm', 'held:github>tool:github/push': 'm',
  });
  // A row that is not one of the keys owns nothing; what an earlier landing found counts first.
  assert.equal(landOwners(BEFORE, AFTER, ['m']).has('held:files'), false);
  assert.equal(landOwners(AFTER, BEFORE, ['m', 'r'], new Map([['held:github', 'r']])).get('held:github'), 'r');
});

test('a stage shows the rows that wait as before and the rest as after', () => {
  const owners = landOwners(BEFORE, AFTER, ['m', 'r']);
  // The move landed, the removal waits: files and its tool stay where they were, github is held.
  const first = landStage(BEFORE, AFTER, owners, new Set(['r']));
  assert.deepEqual(ids(first), ['client:codex', 'gateway:kitden', 'group:remote', 'held:files', 'tool:files/read', 'held:github', 'tool:github/push']);
  assert.deepEqual(keys(first), ['client:codex>gateway:kitden', 'gateway:kitden>held:github', 'held:github>tool:github/push', 'gateway:kitden>held:files', 'held:files>tool:files/read']);
  // The block that lands takes the place of its preview: it starts where the preview shows.
  assert.equal(first.blocks.find((b) => b.id === 'held:github').from, 'preview:github');
  // The gateway, which no row owns, is as after at once.
  assert.equal(first.blocks.find((b) => b.id === 'gateway:kitden').meta, '1 server');
  // Nothing waits: the map after, with the same blocks and links.
  const last = landStage(BEFORE, AFTER, owners, new Set());
  assert.deepEqual([ids(last), keys(last)], [ids(AFTER), keys(AFTER)]);
  // Everything waits: the map before, with a group kept for the blocks it holds.
  const none = landStage(BEFORE, AFTER, owners, new Set(['m', 'r']));
  assert.deepEqual(new Set(ids(none)), new Set(ids(BEFORE)));
  assert.deepEqual(new Set(keys(none)), new Set(keys(BEFORE)));
});

test('a count fold during a search stays folded after a redraw', () => {
  const tree = model(3, 0, { tools: true });
  const server = 'held:kitden:github';
  const folded = new Set();
  const found = findIn(tree, 'push');
  assert.ok(found.open.has(server));
  // The count folds the server the search opened, and a full redraw finds again.
  const open = pressCount(tree, new Set(), found, server, folded);
  const again = keepFolded(findIn(tree, 'push'), folded);
  assert.deepEqual([again.open.has(server), again.matches.has('tool:github/push_files')], [false, true]);
  // The group above it stays open. A second press on the count opens the server again.
  assert.ok(again.open.has('group:kitden:remote'));
  assert.ok(pressCount(tree, open, again, server, folded).has(server));
  // Another search starts with no fold.
  assert.ok(keepFolded(findIn(tree, 'push'), new Set()).open.has(server));
});

test('the find chip counts only the matches the shown page holds', () => {
  const tree = model(3, 0, { tools: true });
  const found = findIn(tree, 'push');
  const all = layoutTree(tree, { open: found.open, narrow: false });
  assert.equal(findChip(shownFound(found, all)), '1 match');
  // The same search with the server folded: its tool is not on the page.
  const folded = layoutTree(tree, { open: new Set(), narrow: false });
  assert.equal(findChip(shownFound(found, folded)), 'No matches');
  assert.equal(shownFound(null, all), null);
});

// Card stacks: a group that folds (`folds`) starts as one stack; open (`spread`), it shows its page
// between a stack of the cards before and a stack of the cards after, and a Collapse under it.
const FOLDS = { folds: true };
const stack = (l, role, g = 'group:outside') => l.blocks.find((b) => b.id === `stack:${g}:${role}`);
const spreadOut = (g = 'group:outside') => new Set([g]);
const ofKind = (l, kind) => l.blocks.filter((b) => b.kind === kind);
// One folding group of `n` cards in a column `h` high, each card linked from one client by `kinds[i]`.
function shelf(n, h, kinds = []) {
  const blocks = [{ id: 'client:a', column: 'clients', kind: 'client', name: 'a' }, { id: 'g', column: 'items', kind: 'group', name: 'Things', folds: true }];
  const links = [];
  for (let i = 0; i < n; i++) {
    blocks.push({ id: `i${i}`, column: 'items', parent: 'g', kind: 'skill', name: `i${i}` });
    if (kinds[i]) links.push({ from: 'client:a', to: `i${i}`, ...kinds[i] });
  }
  return { columns: [{ id: 'clients', w: 150, h: 54 }, { id: 'items', w: 170, h }], blocks, links };
}

test('a folding group starts as one stack; its caption counts it', () => {
  const l = layoutTree(model(0, 12, FOLDS), WIDE);
  assert.deepEqual(outsideShown(l), []);
  const all = stack(l, 'all');
  assert.deepEqual([all.kind, all.role, all.group, all.holds.length, all.more], ['stack', 'all', 'group:outside', 12, 9]);
  assert.equal(groupWords(l), 'Outside the gateway · 12');
  assert.ok(!l.blocks.some((b) => b.id === 'collapse:group:outside'));
});

test('an open group shows its page between a stack before and a stack after', () => {
  const m = model(0, 12, FOLDS);
  const at = (page) => layoutTree(m, { spread: spreadOut(), pages: new Map([['group:outside', page]]), ...WIDE });
  const first = at(0);
  assert.deepEqual(outsideShown(first), ['docs', 'analytics', 'n8n', 'direct-3', 'direct-4']);
  assert.equal(stack(first, 'before'), undefined);
  assert.equal(stack(first, 'after').holds.length, 7);
  assert.equal(groupWords(first), 'Outside the gateway · 1–5 of 12');
  const second = at(1);
  assert.deepEqual([stack(second, 'before').holds.length, stack(second, 'after').holds.length], [5, 2]);
  const last = at(2);
  assert.deepEqual([stack(last, 'before').holds.length, stack(last, 'after')], [10, undefined]);
  for (const l of [first, second, last]) assert.deepEqual(ofKind(l, 'more'), []);
});

test("a stack's height follows its first card", () => {
  const spread = new Set(['g']);
  assert.equal(stack(layoutTree(model(0, 12, FOLDS), WIDE), 'all').h, 2 * 20 + 60);
  assert.equal(stack(layoutTree(shelf(3, 50), WIDE), 'all', 'g').h, 2 * 18 + 50);
  assert.equal(stack(layoutTree(shelf(3, 34), WIDE), 'all', 'g').h, 2 * 15 + 34);
  assert.equal(stack(layoutTree(shelf(2, 34), WIDE), 'all', 'g').h, 15 + 34);
  const eleven = layoutTree(model(0, 11, FOLDS), { spread: spreadOut(), pages: new Map([['group:outside', 1]]), ...WIDE });
  assert.deepEqual([stack(eleven, 'after').holds.length, stack(eleven, 'after').h], [1, 64]);
  assert.equal(stack(layoutTree(model(0, 12, FOLDS), { width: 800 }), 'all').h, 2 * 18 + 54);
  assert.ok(!layoutTree(shelf(3, 34), { spread, ...WIDE }).blocks.some((b) => b.kind === 'stack'));
});

test("Collapse sits 6 px under an open group at its column's right edge", () => {
  const l = layoutTree(model(0, 12, FOLDS), { spread: spreadOut(), ...WIDE });
  const c = l.blocks.find((b) => b.id === 'collapse:group:outside');
  const servers = l.columns.find((col) => col.id === 'servers');
  assert.deepEqual([c.kind, c.group, c.name, c.w, c.h, c.x], ['collapse', 'group:outside', 'Collapse', 74, 20, servers.x + servers.w - 74]);
  const after = stack(l, 'after');
  assert.equal(c.y, after.y + after.h + 6);
  assert.equal(l.blocks.at(-1).id, 'collapse:group:outside');
});

test('a group of one never folds and two to six open whole', () => {
  const one = layoutTree(model(2, 0, FOLDS), WIDE);
  assert.ok(one.blocks.some((b) => b.id === 'held:kitden:github'));
  assert.deepEqual([ofKind(one, 'stack'), ofKind(one, 'collapse')], [[], []]);
  const six = layoutTree(model(0, 6, FOLDS), { spread: spreadOut(), ...WIDE });
  assert.equal(outsideShown(six).length, 6);
  assert.deepEqual(ofKind(six, 'stack'), []);
  assert.ok(six.blocks.some((b) => b.id === 'collapse:group:outside'));
});

test('a card with a change waiting stays out of the stack', () => {
  const m = model(0, 12, FOLDS);
  m.blocks.find((b) => b.id === 'outside:local:analytics').wait = ' · in preview';
  m.links.find((l) => l.to === 'outside:move:n8n').leaving = true;
  m.blocks.push({ id: 'preview:x', column: 'servers', parent: 'group:outside', kind: 'preview', name: 'x', state: 'preview' });
  const l = layoutTree(m, WIDE);
  // Twelve cards, two of them waiting: ten stay in the stack. The preview is a block of its own.
  assert.equal(stack(l, 'all').holds.length, 10);
  const ids = l.blocks.map((b) => b.id);
  for (const id of ['outside:local:analytics', 'outside:move:n8n', 'preview:x']) assert.ok(ids.indexOf(id) > ids.indexOf('stack:group:outside:all'), id);
  assert.ok(l.links.some((link) => link.to === 'outside:move:n8n' && link.leaving));
});

test('a group whose cards all wait shows them and no stack', () => {
  const m = model(0, 2, FOLDS);
  for (const b of m.blocks.filter((b) => b.kind === 'outside')) b.wait = ' · in preview';
  const l = layoutTree(m, WIDE);
  assert.equal(outsideShown(l).length, 2);
  assert.deepEqual([ofKind(l, 'stack'), ofKind(l, 'collapse')], [[], []]);
});

test('a group down to one card while open shows it and no Collapse', () => {
  const l = layoutTree(model(0, 1, FOLDS), { spread: spreadOut(), ...WIDE });
  assert.equal(outsideShown(l).length, 1);
  assert.deepEqual([ofKind(l, 'stack'), ofKind(l, 'collapse')], [[], []]);
});

test('a stack takes one link from each client that links into it', () => {
  const l = layoutTree(model(0, 12, FOLDS), WIDE);
  const into = l.links.filter((link) => link.to === 'stack:group:outside:all');
  assert.deepEqual(into.map((link) => link.from).sort(), ['client:codex', 'client:claude_code', 'client:cursor'].sort());
  for (const link of into) assert.deepEqual([link.kind, link.shape, link.stack, link.stands.length, typeof link.chan], ['direct', 'step', true, 4, 'number']);
  assert.ok(!l.links.some((link) => link.to.startsWith('outside:')));
});

test('a merged link is as strong as its strongest link', () => {
  const merged = (kinds) => layoutTree(shelf(3, 34, kinds), WIDE).links.filter((link) => link.to === 'stack:g:all');
  const strong = merged([{ kind: 'direct' }, { kind: 'faint' }, { kind: 'on' }]);
  assert.deepEqual(strong.map((link) => [link.kind, link.shape, Boolean(link.unk)]), [['on', 'curve', false]]);
  assert.deepEqual(strong[0].stands, ['client:a>i0', 'client:a>i1', 'client:a>i2']);
  const unknown = merged([{ kind: 'direct', unk: true }, { kind: 'direct', unk: true }, { kind: 'direct', unk: true }]);
  assert.deepEqual(unknown.map((link) => [link.kind, Boolean(link.unk)]), [['direct', true]]);
  const known = merged([{ kind: 'direct', unk: true }, { kind: 'direct' }, { kind: 'direct', unk: true }]);
  assert.deepEqual(known.map((link) => [link.kind, Boolean(link.unk)]), [['direct', false]]);
});

test('stack names say what is inside and what a press does', () => {
  const m = model(0, 12, FOLDS);
  const at = (page) => layoutTree(m, { spread: spreadOut(), pages: new Map([['group:outside', page]]), ...WIDE });
  assert.equal(stack(layoutTree(m, WIDE), 'all').name, 'Open Outside the gateway, 12: docs, analytics, n8n');
  assert.equal(stack(at(0), 'after').name, 'Show 5 more: direct-5, direct-6, direct-7');
  assert.equal(stack(at(1), 'before').name, 'Show the 5 before: docs, analytics, n8n');
  assert.equal(stack(at(1), 'after').name, 'Show 2 more: direct-10, direct-11');
});

test('opening a stack unfolds its cards; Collapse folds them back', () => {
  const m = model(0, 12, FOLDS);
  const folded = layoutTree(m, WIDE);
  const open = layoutTree(m, { spread: spreadOut(), ...WIDE });
  const five = open.blocks.filter((b) => b.id.startsWith('outside:')).map((b) => b.id);
  assert.equal(five.length, 5);
  assert.deepEqual(drawPlan(folded, open).unfold, five);
  assert.deepEqual(drawPlan(open, folded).fold, five);
});

test('a press on a stack opens it, turns forward and back; Collapse folds it', () => {
  const m = model(0, 12, FOLDS);
  const start = { spread: new Set(), pages: new Map() };
  let v = pressStack(m, start, 'stack:group:outside:all');
  assert.deepEqual([[...v.spread], [...v.pages]], [['group:outside'], []]);
  assert.deepEqual([[...start.spread], [...start.pages]], [[], []]);
  v = pressStack(m, v, 'stack:group:outside:after');
  assert.deepEqual([...v.pages], [['group:outside', 1]]);
  v = pressStack(m, v, 'stack:group:outside:before');
  assert.deepEqual([...v.pages], [['group:outside', 0]]);
  v = pressStack(m, v, 'stack:group:outside:before');
  assert.deepEqual([...v.pages], [['group:outside', 0]]);
  v = collapseGroup({ ...v, pages: new Map([['group:outside', 2]]) }, 'collapse:group:outside');
  assert.deepEqual([[...v.spread], [...v.pages]], [[], []]);
});

test('stack and Collapse ids give back group ids that hold colons', () => {
  assert.equal(groupOfStack('stack:group:kitden:remote:after'), 'group:kitden:remote');
  assert.equal(groupOfStack('collapse:group:marketplace:a-b'), 'group:marketplace:a-b');
  assert.equal(groupOfStack('stack:group:files:all'), 'group:files');
});

test('turn words name the page a press shows', () => {
  const m = model(0, 12, FOLDS);
  assert.equal(turnWords(m, new Map([['group:outside', 1]]), 'stack:group:outside:after'), 'Outside the gateway · 6–10 of 12');
  assert.equal(turnWords(model(0, 4, FOLDS), new Map(), 'stack:group:outside:all'), '');
});

test('a search or a selection opens the folded group that holds it', () => {
  const m = model(0, 12, FOLDS);
  const spread = new Set();
  assert.deepEqual([...groupsWith(m, spread, ['outside:local:direct-9'])], ['group:outside']);
  assert.equal(groupsWith(m, spread, ['client:codex']), spread);
  const open = new Set(['group:outside']);
  assert.equal(groupsWith(m, open, ['outside:local:direct-9']), open);
});

test("a lit card lights its stack and that stack's link, and only the lit cards of it", () => {
  const m = model(0, 12, FOLDS);
  const folded = layoutTree(m, WIDE);
  const reach = litFrom(m, 'client:codex');
  const lit = withStacks(reach, folded);
  assert.ok(lit.has('stack:group:outside:all'));
  assert.ok(lit.has('client:codex>stack:group:outside:all'));
  assert.ok(!lit.has('client:cursor>stack:group:outside:all'));
  assert.equal(stackOf(folded, 'outside:local:direct-9').id, 'stack:group:outside:all');
  assert.equal(stackOf(folded, 'client:codex'), null);
  const none = new Set(['client:a']);
  assert.equal(withStacks(none, folded), none);
  // The stack's front is Codex's cards (every third, from the second); the set that also lights the
  // stack says the same.
  for (const set of [reach, lit]) {
    const front = stackFront(stack(folded, 'all'), set);
    assert.deepEqual(front.cards, ['outside:local:analytics', 'outside:move:direct-4', 'outside:local:direct-7']);
    assert.deepEqual([[...front.lit], front.count, front.words], [front.cards, 4, '4 of 12']);
  }
});

const pile = (...holds) => ({ kind: 'stack', holds, name: 'Open Things' });

test('with nothing lit a stack shows its first three cards, none of them lit, and no count', () => {
  const was = { cards: ['a', 'b', 'c'], lit: new Set(), count: 0, words: '' };
  assert.deepEqual(stackFront(pile('a', 'b', 'c', 'd'), new Set()), was);
  // A path that runs past the stack changes nothing on it.
  assert.deepEqual(stackFront(pile('a', 'b', 'c', 'd'), new Set(['client:x', 'z'])), was);
});

test('the lit cards of a stack come to its front in its order; the cards that fill it stay behind them', () => {
  const front = (holds, lit) => { const f = stackFront(pile(...holds), new Set(lit)); return [f.cards, [...f.lit], f.words]; };
  const abcde = ['a', 'b', 'c', 'd', 'e'];
  assert.deepEqual(front(abcde, ['e']), [['a', 'b', 'e'], ['e'], '1 of 5']);
  assert.deepEqual(front(abcde, ['a']), [['b', 'c', 'a'], ['a'], '1 of 5']);
  assert.deepEqual(front(abcde, ['e', 'b']), [['a', 'b', 'e'], ['b', 'e'], '2 of 5']);
  assert.deepEqual(front(abcde, ['e', 'd', 'c', 'b']), [['b', 'c', 'd'], ['b', 'c', 'd'], '4 of 5']);
  assert.deepEqual(front(abcde, abcde), [['a', 'b', 'c'], ['a', 'b', 'c'], '5 of 5']);
  // A stack of two or of one shows as many cards as before.
  assert.deepEqual(front(['a', 'b'], ['a']), [['b', 'a'], ['a'], '1 of 2']);
  assert.deepEqual(front(['a'], ['a']), [['a'], ['a'], '1 of 1']);
});

test('a lit stack says how many of its cards are on the path, and which ones it shows', () => {
  const names = (id) => id.toUpperCase();
  const said = (lit) => { const s = pile('a', 'b', 'c', 'd', 'e'); return stackSaid(s, stackFront(s, new Set(lit)), names); };
  assert.equal(said([]), 'Open Things');
  assert.equal(said(['e', 'b']), 'Open Things. 2 of 5 linked: B, E');
  assert.equal(said(['b', 'c', 'd', 'e']), 'Open Things. 4 of 5 linked: B, C, D and 1 more');
});

test('a card with a warning comes to the front of its stack, last of the cards that light or of all', () => {
  const front = (lit, warns) => { const f = stackFront(pile('a', 'b', 'c', 'd', 'e'), new Set(lit), new Set(warns)); return [f.cards, f.words]; };
  assert.deepEqual(front([], ['e']), [['a', 'b', 'e'], '']);
  assert.deepEqual(front([], ['a']), [['b', 'c', 'a'], '']);
  assert.deepEqual(front([], ['b', 'c', 'd', 'e']), [['b', 'c', 'd'], '']);
  assert.deepEqual(front(['a', 'b'], ['e']), [['c', 'a', 'b'], '2 of 5']);
  assert.deepEqual(front(['a', 'b', 'c', 'd'], ['d']), [['a', 'b', 'd'], '4 of 5']);
});

test('a stack says the warnings of the cards it shows, and how many more it holds', () => {
  const said = (lit, warns) => {
    const s = pile('a', 'b', 'c', 'd', 'e');
    return stackSaid(s, stackFront(s, new Set(lit), new Set(Object.keys(warns))), (id) => id.toUpperCase(), (id) => warns[id] || []);
  };
  const twice = ['Cursor loads it twice'];
  assert.equal(said([], { e: twice }), 'Open Things. E: Cursor loads it twice');
  assert.equal(said([], { e: [...twice, 'Needs review in Codex'] }), 'Open Things. E: Cursor loads it twice, Needs review in Codex');
  // E is not among the cards shown.
  assert.equal(said(['a', 'b'], { e: twice }), 'Open Things. 2 of 5 linked: A, B');
  assert.equal(said(['e'], { e: twice }), 'Open Things. 1 of 5 linked: E. E: Cursor loads it twice');
  const review = ['Needs review in Codex'];
  assert.equal(said([], { b: twice, c: review, d: twice, e: review }), 'Open Things. B: Cursor loads it twice. C: Needs review in Codex. D: Cursor loads it twice and 1 more');
});

test("a search's matches come to a stack's front in place of the lit cards, and are counted as matches", () => {
  const s = pile('a', 'b', 'c', 'd', 'e');
  const front = stackFront(s, new Set(['a']), new Set(), new Set(['d', 'e']));
  assert.deepEqual([front.cards, [...front.lit], front.count, front.words, front.hits], [['a', 'd', 'e'], ['d', 'e'], 2, '2 matches', true]);
  assert.equal(stackSaid(s, front, (id) => id.toUpperCase()), 'Open Things. 2 matches: D, E');
  assert.equal(stackFront(s, new Set(), new Set(), new Set(['b'])).words, '1 match');
  // A match with a warning stands last among the matches.
  assert.deepEqual(stackFront(s, new Set(), new Set(['b', 'c']), new Set(['b', 'd', 'e'])).cards, ['d', 'e', 'b']);
  // A search that finds none of its cards leaves it as it is without one.
  assert.deepEqual(stackFront(s, new Set(['a']), new Set(), new Set(['z'])), stackFront(s, new Set(['a'])));
});

test('a path moves no block and turns no page: the stacks of a page keep their place, cards and name', () => {
  const m = model(0, 12, FOLDS);
  const l = layoutTree(m, { spread: spreadOut(), pages: new Map([['group:outside', 1]]), ...WIDE });
  const was = structuredClone(l.blocks);
  const fronts = ['before', 'after'].map((role) => stackFront(stack(l, role), litFrom(m, 'client:cursor')));
  assert.deepEqual(fronts.map((front) => front.words), ['1 of 5', '1 of 2']);
  assert.deepEqual(fronts.map((front) => [...front.lit]), [['outside:move:n8n'], ['outside:local:direct-11']]);
  assert.deepEqual(l.blocks, was);
});

test('a card whose change waits keeps its place in an open group', () => {
  const m = model(0, 4, FOLDS);
  m.blocks.find((b) => b.id === 'outside:local:analytics').wait = ' · in preview';
  assert.deepEqual(outsideShown(layoutTree(m, { spread: spreadOut(), ...WIDE })), ['docs', 'analytics', 'n8n', 'direct-3']);
  // On a page too: it shows where it stands among the cards, before the stack below.
  const twelve = model(0, 12, FOLDS);
  twelve.blocks.find((b) => b.id === 'outside:move:n8n').wait = ' · in preview';
  const l = layoutTree(twelve, { spread: spreadOut(), ...WIDE });
  assert.deepEqual(outsideShown(l), ['docs', 'analytics', 'n8n', 'direct-3', 'direct-4', 'direct-5']);
  const ids = l.blocks.map((b) => b.id);
  assert.ok(ids.indexOf('outside:local:direct-5') < ids.indexOf('stack:group:outside:after'));
});

// Final review fixes.
test('the stack above names the page a press brings back, from page 3 on too', () => {
  const m = model(0, 12, FOLDS);
  const l = layoutTree(m, { spread: spreadOut(), pages: new Map([['group:outside', 2]]), ...WIDE });
  const above = stack(l, 'before');
  assert.equal(above.name, 'Show the 5 before: direct-5, direct-6, direct-7');
  // Its strips are the cards of that page.
  assert.deepEqual(above.holds.slice(0, 3), ['outside:local:direct-5', 'outside:move:direct-6', 'outside:local:direct-7']);
  assert.equal(above.holds.length, 10);
});

test('a server whose tool change waits stays out of the stack', () => {
  const m = model(6, 0, { folds: true, tools: true });
  m.links.find((l) => l.from === 'held:kitden:github' && l.to === 'tool:github/read_repo').leaving = true;
  const l = layoutTree(m, WIDE);
  assert.ok(!stack(l, 'all', 'group:kitden:remote').holds.includes('held:kitden:github'));
  assert.ok(l.blocks.some((b) => b.id === 'held:kitden:github'));
});

test('only a new card in a group that was there opens it', () => {
  const was = model(0, 4, FOLDS);
  const now = model(0, 5, FOLDS);
  assert.deepEqual(newCards(was, now), ['outside:move:direct-4']);
  // A new group that came with its cards (a gateway read later) opens nothing; nor does a new tool.
  const bare = { ...was, blocks: was.blocks.filter((b) => b.id !== 'group:outside' && !b.id.startsWith('outside:')) };
  assert.deepEqual(newCards(bare, was), []);
  assert.deepEqual(newCards(model(6, 0, FOLDS), model(6, 0, { folds: true, tools: true })), []);
});

test('a group that does not fold gets Collapse past its first page, which takes it back there', () => {
  const m = model(0, 12);
  assert.ok(!layoutTree(m, { open: new Set(), ...WIDE }).blocks.some((b) => b.kind === 'collapse'));
  const last = onPage(m, 2);
  const c = last.blocks.find((b) => b.id === 'collapse:group:outside');
  assert.ok(c && last.blocks.at(-1).id === c.id);
  const back = collapseGroup({ spread: new Set(), pages: new Map([['group:outside', 2]]) }, c.id);
  assert.deepEqual(outsideShown(layoutTree(m, { open: new Set(), pages: back.pages, ...WIDE })), ['docs', 'analytics', 'n8n', 'direct-3', 'direct-4']);
});

test('a fold step says the caption after a press on a stack, and nothing after Collapse', () => {
  const m = model(0, 12, FOLDS);
  const step = foldStep(m, { spread: spreadOut(), pages: new Map() }, 'stack:group:outside:after');
  assert.deepEqual([[...step.pages], step.words], [[['group:outside', 1]], 'Outside the gateway · 6–10 of 12']);
  const back = foldStep(m, step, 'collapse:group:outside');
  assert.deepEqual([[...back.spread], [...back.pages], back.words], [[], [], '']);
});

test('focus after a press: the stack while it shows, else the first block shown, or the folded stack', () => {
  const m = model(0, 12, FOLDS);
  m.blocks.find((b) => b.id === 'outside:move:docs').wait = ' · in preview';
  const open = layoutTree(m, { spread: spreadOut(), ...WIDE });
  assert.equal(focusAfter(open, 'stack:group:outside:after'), null);
  // The first block shown, a pinned one too.
  assert.equal(focusAfter(open, 'stack:group:outside:all'), 'outside:move:docs');
  assert.equal(focusAfter(layoutTree(m, WIDE), 'collapse:group:outside'), 'stack:group:outside:all');
  // A group that does not fold goes back to its first card.
  assert.equal(focusAfter(onPage(model(0, 12), 0), 'collapse:group:outside'), 'outside:move:docs');
});

test('a card says its warnings before its state, and each once', () => {
  assert.equal(blockLabel({ name: 'release-notes', label: { words: 'Skill' }, warns: ['Cursor loads it 3 times'], state: 'on' }), 'release-notes, Skill, Cursor loads it 3 times, On');
  // In a comparison the second line can say one of them already.
  const both = { name: 'release-notes', meta: 'Needs review in Codex', warns: ['Cursor loads it 3 times', 'Needs review in Codex'], state: 'on' };
  assert.equal(blockLabel(both), 'release-notes, Needs review in Codex, Cursor loads it 3 times, On');
});
