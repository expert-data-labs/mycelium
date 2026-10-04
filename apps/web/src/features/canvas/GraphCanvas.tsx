import {
  Background,
  Controls,
  Panel,
  ReactFlow,
  useNodesState,
  useReactFlow,
  type Edge,
  type OnNodeDrag,
} from "@xyflow/react";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import type { TopicNode } from "../../api/client";
import { useCreateNode, useGraphNodes, useUpdateNode } from "../../api/queries";
import { useUi } from "../../stores/ui";
import { autoLayout } from "./layout";
import { hasSavedPosition, resolvePositions, toEdges, wouldCreateCycle, type XY } from "./model";
import { TopicNodeCard, type TopicFlowNode } from "./TopicNodeCard";
import { usePositionSaver } from "./usePositionSaver";

const nodeTypes = { topic: TopicNodeCard };

/** Must be rendered inside <ReactFlowProvider>. */
export function GraphCanvas({ graphId }: { graphId: string }) {
  const { data, isPending, isError, error } = useGraphNodes(graphId);
  const selectedNodeId = useUi((s) => s.selectedNodeId);
  const selectNode = useUi((s) => s.selectNode);
  const pushToast = useUi((s) => s.pushToast);
  const createNode = useCreateNode(graphId);
  const { mutate: updateNode } = useUpdateNode(graphId);
  const savePosition = usePositionSaver(graphId);
  const { getIntersectingNodes } = useReactFlow();

  const [nodes, setNodes, onNodesChange] = useNodesState<TopicFlowNode>([]);
  const [dropTargetId, setDropTargetId] = useState<string | null>(null);
  // Where each node was last placed from server data, so a rejected drop can snap back.
  const placed = useRef(new Map<string, XY>());

  // Server data → canvas nodes. Runs ELK only when some node has no saved position.
  useEffect(() => {
    if (!data) return;
    let cancelled = false;
    const place = async () => {
      const needsLayout = data.nodes.some((n) => !hasSavedPosition(n));
      const auto = needsLayout ? await autoLayout(data.nodes) : new Map<string, XY>();
      if (cancelled) return;
      const positions = resolvePositions(data.nodes, auto);
      placed.current = positions;
      setNodes(
        data.nodes.map(
          (n): TopicFlowNode => ({
            id: n.id,
            type: "topic",
            position: positions.get(n.id) ?? { x: 0, y: 0 },
            data: { title: n.title, isSelected: false, isDropTarget: false },
          }),
        ),
      );
    };
    void place();
    return () => {
      cancelled = true;
    };
  }, [data, setNodes]);

  const edges: Edge[] = useMemo(() => toEdges(data?.nodes ?? []), [data]);

  // Selection and drop-target highlighting are derived, so they never fight with drag state.
  const displayNodes = useMemo(
    () =>
      nodes.map((n) => ({
        ...n,
        data: {
          ...n.data,
          isSelected: n.id === selectedNodeId,
          isDropTarget: n.id === dropTargetId,
        },
      })),
    [nodes, selectedNodeId, dropTargetId],
  );

  const byId = useMemo(
    () => new Map<string, TopicNode>((data?.nodes ?? []).map((n) => [n.id, n])),
    [data],
  );

  const findDropTarget = (dragged: TopicFlowNode): string | null => {
    const hit = getIntersectingNodes(dragged).find((n) => n.id !== dragged.id);
    return hit?.id ?? null;
  };

  const onNodeDrag: OnNodeDrag<TopicFlowNode> = (_event, node) => {
    setDropTargetId(findDropTarget(node));
  };

  const onNodeDragStop: OnNodeDrag<TopicFlowNode> = (_event, node, draggedNodes) => {
    setDropTargetId(null);
    const targetId = draggedNodes.length === 1 ? findDropTarget(node) : null;
    const current = byId.get(node.id);

    if (targetId && current && current.parent_id !== targetId) {
      // Instant feedback for the obvious mistake. The backend still enforces this rule
      // (and catches anything this misses, e.g. a change made in another tab).
      const target = byId.get(targetId);
      if (data && target && wouldCreateCycle(data.nodes, node.id, targetId)) {
        pushToast(
          `Can't move "${current.title}" under "${target.title}", because "${target.title}" is inside "${current.title}".`,
        );
        const home = placed.current.get(node.id);
        if (home) {
          setNodes((prev) => prev.map((n) => (n.id === node.id ? { ...n, position: home } : n)));
        }
        return;
      }
      // Dropped onto another topic: re-parent. Clearing the saved position lets the canvas
      // place it under its new parent. If the server rejects it, the optimistic change rolls
      // back and the server's message is shown.
      updateNode({ nodeId: node.id, changes: { parent_id: targetId, pos_x: null, pos_y: null } });
      return;
    }
    for (const n of draggedNodes) savePosition(n.id, n.position);
  };

  const addTopic = (parentId: string | null) => {
    createNode.mutate(
      { title: "New topic", parent_id: parentId },
      { onSuccess: (node) => selectNode(node.id, { focusTitle: true }) },
    );
  };

  if (isPending) return <CenteredNote>Loading graph…</CenteredNote>;
  if (isError) return <CenteredNote>Couldn't load this graph: {error?.message}</CenteredNote>;

  return (
    <ReactFlow
      nodes={displayNodes}
      edges={edges}
      nodeTypes={nodeTypes}
      onNodesChange={onNodesChange}
      onNodeDrag={onNodeDrag}
      onNodeDragStop={onNodeDragStop}
      onNodeClick={(_e, node) => selectNode(node.id)}
      onPaneClick={() => selectNode(null)}
      nodesConnectable={false}
      deleteKeyCode={null}
      fitView
      fitViewOptions={{ padding: 0.3, maxZoom: 1.2 }}
      minZoom={0.2}
      proOptions={{ hideAttribution: true }}
    >
      <Background gap={24} />
      <Controls showInteractive={false} />
      <Panel position="top-left" className="flex gap-2">
        <button type="button" className="btn-primary" onClick={() => addTopic(null)}>
          + Root topic
        </button>
        <button
          type="button"
          className="btn"
          disabled={!selectedNodeId}
          onClick={() => addTopic(selectedNodeId)}
          title={selectedNodeId ? "Add a child to the selected topic" : "Select a topic first"}
        >
          + Child topic
        </button>
      </Panel>
      {data?.nodes.length === 0 && (
        <Panel position="top-center" className="mt-16 text-sm text-stone-500">
          This graph is empty. Add a root topic to start.
        </Panel>
      )}
      <Panel position="bottom-center" className="text-xs text-stone-500">
        Drag a topic onto another to make it a child.
      </Panel>
    </ReactFlow>
  );
}

function CenteredNote({ children }: { children: ReactNode }) {
  return (
    <div className="flex h-full items-center justify-center text-sm text-stone-500">{children}</div>
  );
}
