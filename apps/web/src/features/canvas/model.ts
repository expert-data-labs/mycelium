/** Pure helpers for turning API nodes into canvas data. No React here, so they're easy to test. */

import type { GraphNodes, NodeUpdate, TopicNode } from "../../api/client";

export interface XY {
  x: number;
  y: number;
}

export const NODE_WIDTH = 180;
export const NODE_HEIGHT = 44;
const CHILD_GAP_X = 24;
const CHILD_GAP_Y = 64;

/** Apply only the keys present in `changes` to one node; returns a new GraphNodes. */
export function applyNodeChanges(
  data: GraphNodes,
  nodeId: string,
  changes: NodeUpdate,
): GraphNodes {
  return {
    ...data,
    nodes: data.nodes.map((n) => {
      if (n.id !== nodeId) return n;
      const next: TopicNode = { ...n };
      if (changes.title != null) next.title = changes.title;
      if (changes.description != null) next.description = changes.description;
      if ("parent_id" in changes) next.parent_id = changes.parent_id ?? null;
      if ("pos_x" in changes) next.pos_x = changes.pos_x ?? null;
      if ("pos_y" in changes) next.pos_y = changes.pos_y ?? null;
      return next;
    }),
  };
}

export interface FlowEdgeData {
  id: string;
  source: string;
  target: string;
}

export function toEdges(nodes: TopicNode[]): FlowEdgeData[] {
  return nodes
    .filter((n): n is TopicNode & { parent_id: string } => n.parent_id !== null)
    .map((n) => ({ id: `e-${n.parent_id}-${n.id}`, source: n.parent_id, target: n.id }));
}

/** Ids of every node below `nodeId` (not including it). */
export function descendantIds(nodes: TopicNode[], nodeId: string): Set<string> {
  const children = new Map<string, string[]>();
  for (const n of nodes) {
    if (n.parent_id === null) continue;
    const list = children.get(n.parent_id) ?? [];
    list.push(n.id);
    children.set(n.parent_id, list);
  }
  const out = new Set<string>();
  const stack = [...(children.get(nodeId) ?? [])];
  while (stack.length > 0) {
    const id = stack.pop()!;
    if (out.has(id)) continue;
    out.add(id);
    stack.push(...(children.get(id) ?? []));
  }
  return out;
}

/** True if making `newParentId` the parent of `nodeId` would put the node inside itself. */
export function wouldCreateCycle(nodes: TopicNode[], nodeId: string, newParentId: string): boolean {
  return newParentId === nodeId || descendantIds(nodes, nodeId).has(newParentId);
}

export function hasSavedPosition(n: TopicNode): boolean {
  return n.pos_x !== null && n.pos_y !== null;
}

/**
 * Decide where every node goes on the canvas.
 *
 * 1. A saved position always wins (the user put it there).
 * 2. A node without one, whose parent is placed, goes in a row under that parent, after any
 *    siblings that are also being placed. This keeps new children near their parent even when
 *    the rest of the tree was arranged by hand.
 * 3. Otherwise (e.g. a new root) use the ELK auto-layout position.
 *
 * Nodes are visited parent-first, so chains of new nodes are placed top-down.
 */
export function resolvePositions(nodes: TopicNode[], autoLayout: Map<string, XY>): Map<string, XY> {
  const byParent = new Map<string | null, TopicNode[]>();
  for (const n of nodes) {
    const list = byParent.get(n.parent_id) ?? [];
    list.push(n);
    byParent.set(n.parent_id, list);
  }
  const ids = new Set(nodes.map((n) => n.id));
  // Nodes whose parent isn't in this list are treated as roots.
  const roots = nodes.filter((n) => n.parent_id === null || !ids.has(n.parent_id));

  const out = new Map<string, XY>();
  const placedUnder = new Map<string, number>();
  const queue = [...roots];
  const seen = new Set<string>();

  while (queue.length > 0) {
    const n = queue.shift()!;
    if (seen.has(n.id)) continue;
    seen.add(n.id);

    let pos: XY | undefined;
    if (hasSavedPosition(n)) {
      pos = { x: n.pos_x!, y: n.pos_y! };
    } else {
      const parentPos = n.parent_id ? out.get(n.parent_id) : undefined;
      if (parentPos && n.parent_id) {
        const i = placedUnder.get(n.parent_id) ?? 0;
        placedUnder.set(n.parent_id, i + 1);
        pos = {
          x: parentPos.x + i * (NODE_WIDTH + CHILD_GAP_X),
          y: parentPos.y + NODE_HEIGHT + CHILD_GAP_Y,
        };
      } else {
        pos = autoLayout.get(n.id) ?? { x: 0, y: 0 };
      }
    }
    out.set(n.id, pos);
    queue.push(...(byParent.get(n.id) ?? []));
  }
  // Defensive: anything unreachable from a root (only possible with bad data) still gets a spot.
  for (const n of nodes) {
    if (!out.has(n.id)) out.set(n.id, autoLayout.get(n.id) ?? { x: 0, y: 0 });
  }
  return out;
}
