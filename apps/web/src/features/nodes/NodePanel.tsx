import { useEffect, useRef, useState } from "react";

import { useCreateNode, useGraphNodes, useUpdateNode } from "../../api/queries";
import type { TopicNode } from "../../api/client";
import { type PanelTab, useUi } from "../../stores/ui";
import { ChatPanel } from "../chat/ChatPanel";
import { DeleteNodeDialog } from "./DeleteNodeDialog";

const TABS: { id: PanelTab; label: string }[] = [
  { id: "chat", label: "Chat" },
  { id: "details", label: "Details" },
];

/** Right-hand panel for the selected topic: its chat and its details. */
export function NodePanel({ graphId }: { graphId: string }) {
  const selectedNodeId = useUi((s) => s.selectedNodeId);
  const tab = useUi((s) => s.panelTab);
  const setTab = useUi((s) => s.setPanelTab);
  const { data } = useGraphNodes(graphId);
  const node = data?.nodes.find((n) => n.id === selectedNodeId);
  if (!node || !data) return null;

  return (
    <aside
      aria-label="Topic"
      className="flex w-[28rem] shrink-0 flex-col border-l border-stone-200 bg-white dark:border-stone-700 dark:bg-stone-900"
    >
      <header className="border-b border-stone-200 px-4 pt-3 dark:border-stone-700">
        <h2 className="truncate text-sm font-semibold" title={node.title}>
          {node.title}
        </h2>
        <div role="tablist" aria-label="Topic panel" className="mt-2 flex gap-4 text-sm">
          {TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={tab === t.id}
              className={`-mb-px border-b-2 pb-2 ${
                tab === t.id
                  ? "border-stone-900 font-medium dark:border-stone-100"
                  : "border-transparent text-stone-500 hover:text-stone-800 dark:hover:text-stone-200"
              }`}
              onClick={() => setTab(t.id)}
            >
              {t.label}
            </button>
          ))}
        </div>
      </header>
      {/* key: reset local state (form fields, chat draft) when the selection changes. */}
      {tab === "chat" ? (
        <ChatPanel key={node.id} node={node} />
      ) : (
        <NodeDetails key={node.id} graphId={graphId} node={node} allNodes={data.nodes} />
      )}
    </aside>
  );
}

function NodeDetails({
  graphId,
  node,
  allNodes,
}: {
  graphId: string;
  node: TopicNode;
  allNodes: TopicNode[];
}) {
  const { mutate: updateNode } = useUpdateNode(graphId);
  const createNode = useCreateNode(graphId);
  const selectNode = useUi((s) => s.selectNode);
  const focusTitleFor = useUi((s) => s.focusTitleFor);
  const clearFocusTitle = useUi((s) => s.clearFocusTitle);

  const [title, setTitle] = useState(node.title);
  const [description, setDescription] = useState(node.description);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const titleRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (focusTitleFor === node.id) {
      titleRef.current?.focus();
      titleRef.current?.select();
      clearFocusTitle();
    }
  }, [focusTitleFor, node.id, clearFocusTitle]);

  const parent = allNodes.find((n) => n.id === node.parent_id);

  const saveTitle = () => {
    const trimmed = title.trim();
    if (!trimmed) {
      setTitle(node.title);
      return;
    }
    if (trimmed !== node.title) updateNode({ nodeId: node.id, changes: { title: trimmed } });
  };

  const saveDescription = () => {
    if (description !== node.description) {
      updateNode({ nodeId: node.id, changes: { description } });
    }
  };

  const addChild = () =>
    createNode.mutate(
      { title: "New topic", parent_id: node.id },
      { onSuccess: (child) => selectNode(child.id, { focusTitle: true }) },
    );

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto p-4">
      <label className="flex flex-col gap-1 text-xs font-medium text-stone-500">
        Title
        <input
          ref={titleRef}
          className="input text-base font-semibold"
          value={title}
          maxLength={200}
          onChange={(e) => setTitle(e.target.value)}
          onBlur={saveTitle}
          onKeyDown={(e) => {
            if (e.key === "Enter") e.currentTarget.blur();
            if (e.key === "Escape") {
              setTitle(node.title);
              e.currentTarget.blur();
            }
          }}
        />
      </label>

      <label className="flex flex-col gap-1 text-xs font-medium text-stone-500">
        Description
        <textarea
          className="input min-h-24 resize-y text-sm"
          value={description}
          maxLength={5000}
          placeholder="What is this topic about?"
          onChange={(e) => setDescription(e.target.value)}
          onBlur={saveDescription}
        />
      </label>

      <p className="text-xs text-stone-500">
        Parent:{" "}
        {parent ? (
          <button type="button" className="link" onClick={() => selectNode(parent.id)}>
            {parent.title}
          </button>
        ) : (
          "none (root topic)"
        )}
      </p>

      <div className="mt-auto flex gap-2">
        <button type="button" className="btn flex-1" onClick={addChild}>
          + Child topic
        </button>
        <button type="button" className="btn-danger" onClick={() => setDeleteOpen(true)}>
          Delete…
        </button>
      </div>

      {deleteOpen && (
        <DeleteNodeDialog
          graphId={graphId}
          node={node}
          allNodes={allNodes}
          onClose={() => setDeleteOpen(false)}
        />
      )}
    </div>
  );
}
