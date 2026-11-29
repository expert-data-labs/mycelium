import { describe, expect, it } from "vitest";

import type { GraphNodes, TopicNode } from "../../api/client";
import {
  NODE_HEIGHT,
  applyNodeChanges,
  descendantIds,
  resolvePositions,
  toEdges,
  wouldCreateCycle,
} from "./model";

function node(id: string, parent_id: string | null, pos?: [number, number]): TopicNode {
  return {
    id,
    parent_id,
    graph_id: "g",
    title: id,
    description: "",
    pos_x: pos?.[0] ?? null,
    pos_y: pos?.[1] ?? null,
    created_at: "2026-10-04T00:00:00Z",
    updated_at: "2026-10-04T00:00:00Z",
  };
}

// ds ─┬─ kafka ── cg
//     └─ consensus ── raft
const tree = [
  node("ds", null),
  node("kafka", "ds"),
  node("cg", "kafka"),
  node("consensus", "ds"),
  node("raft", "consensus"),
];

describe("toEdges", () => {
  it("draws one edge from each parent to each child", () => {
    expect(toEdges(tree).map((e) => `${e.source}->${e.target}`)).toEqual([
      "ds->kafka",
      "kafka->cg",
      "ds->consensus",
      "consensus->raft",
    ]);
  });
});

describe("descendantIds / wouldCreateCycle", () => {
  it("finds the whole subtree", () => {
    expect(descendantIds(tree, "ds")).toEqual(new Set(["kafka", "cg", "consensus", "raft"]));
    expect(descendantIds(tree, "raft")).toEqual(new Set());
  });

  it("flags moving a node under itself or its descendants", () => {
    expect(wouldCreateCycle(tree, "ds", "raft")).toBe(true);
    expect(wouldCreateCycle(tree, "raft", "raft")).toBe(true);
    expect(wouldCreateCycle(tree, "raft", "kafka")).toBe(false);
  });
});

describe("applyNodeChanges", () => {
  const data: GraphNodes = {
    graph: { id: "g", title: "G", created_at: "", updated_at: "" },
    nodes: tree,
  };

  it("changes only the keys that are present", () => {
    const next = applyNodeChanges(data, "raft", { parent_id: "kafka", pos_x: null, pos_y: null });
    const raft = next.nodes.find((n) => n.id === "raft")!;
    expect(raft.parent_id).toBe("kafka");
    expect(raft.title).toBe("raft");
  });

  it("can make a node a root", () => {
    const next = applyNodeChanges(data, "raft", { parent_id: null });
    expect(next.nodes.find((n) => n.id === "raft")!.parent_id).toBeNull();
  });

  it("does not mutate the input", () => {
    applyNodeChanges(data, "raft", { title: "Raft!" });
    expect(tree.find((n) => n.id === "raft")!.title).toBe("raft");
  });
});

describe("resolvePositions", () => {
  it("keeps saved positions", () => {
    const pos = resolvePositions([node("a", null, [10, 20])], new Map());
    expect(pos.get("a")).toEqual({ x: 10, y: 20 });
  });

  it("uses the auto layout for unplaced roots", () => {
    const pos = resolvePositions([node("a", null)], new Map([["a", { x: 5, y: 6 }]]));
    expect(pos.get("a")).toEqual({ x: 5, y: 6 });
  });

  it("places new children in a row under a placed parent", () => {
    const nodes = [node("p", null, [100, 100]), node("c1", "p"), node("c2", "p")];
    const pos = resolvePositions(nodes, new Map());
    const c1 = pos.get("c1")!;
    const c2 = pos.get("c2")!;
    expect(c1.x).toBe(100);
    expect(c1.y).toBeGreaterThan(100 + NODE_HEIGHT);
    expect(c2.y).toBe(c1.y);
    expect(c2.x).toBeGreaterThan(c1.x);
  });

  it("places chains of new nodes top-down", () => {
    const nodes = [node("p", null, [0, 0]), node("c", "p"), node("gc", "c")];
    const pos = resolvePositions(nodes, new Map());
    expect(pos.get("gc")!.y).toBeGreaterThan(pos.get("c")!.y);
  });

  it("still places every node when the data contains a cycle", () => {
    const nodes = [node("a", "b"), node("b", "a")];
    expect(resolvePositions(nodes, new Map()).size).toBe(2);
  });
});
