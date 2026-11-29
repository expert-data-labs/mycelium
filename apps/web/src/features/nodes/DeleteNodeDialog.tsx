import { useEffect, useRef, useState } from "react";

import type { DeleteMode, TopicNode } from "../../api/client";
import { useDeleteNode } from "../../api/queries";
import { useUi } from "../../stores/ui";
import { descendantIds } from "../canvas/model";

export function DeleteNodeDialog({
  graphId,
  node,
  allNodes,
  onClose,
}: {
  graphId: string;
  node: TopicNode;
  allNodes: TopicNode[];
  onClose: () => void;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [mode, setMode] = useState<DeleteMode>("promote");
  const deleteNode = useDeleteNode(graphId);
  const selectNode = useUi((s) => s.selectNode);

  const below = descendantIds(allNodes, node.id).size;
  const directChildren = allNodes.filter((n) => n.parent_id === node.id).length;
  const parent = allNodes.find((n) => n.id === node.parent_id);

  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  const confirm = () => {
    deleteNode.mutate(
      { nodeId: node.id, children: mode },
      {
        onSuccess: () => {
          selectNode(null);
          onClose();
        },
      },
    );
  };

  return (
    <dialog
      ref={dialogRef}
      onClose={onClose}
      aria-labelledby="delete-node-title"
      className="m-auto w-[26rem] rounded-xl border border-stone-200 p-0 shadow-xl backdrop:bg-black/30 dark:border-stone-700 dark:bg-stone-900 dark:text-stone-100"
    >
      <form
        method="dialog"
        className="flex flex-col gap-4 p-5"
        onSubmit={(e) => {
          e.preventDefault();
          confirm();
        }}
      >
        <h2 id="delete-node-title" className="text-base font-semibold">
          Delete “{node.title}”?
        </h2>

        {below === 0 ? (
          <p className="text-sm text-stone-600 dark:text-stone-300">This topic has no children.</p>
        ) : (
          <fieldset className="flex flex-col gap-2 text-sm">
            <legend className="mb-1 text-stone-600 dark:text-stone-300">
              It has {below} topic{below === 1 ? "" : "s"} below it. What should happen to them?
            </legend>
            <label className="flex items-start gap-2">
              <input
                type="radio"
                name="mode"
                value="promote"
                checked={mode === "promote"}
                onChange={() => setMode("promote")}
              />
              <span>
                Keep them: move{" "}
                {directChildren === 1 ? "its child" : `its ${directChildren} children`} up to{" "}
                {parent ? `“${parent.title}”` : "the top level"}.
              </span>
            </label>
            <label className="flex items-start gap-2">
              <input
                type="radio"
                name="mode"
                value="cascade"
                checked={mode === "cascade"}
                onChange={() => setMode("cascade")}
              />
              <span>
                Delete them too ({below} topic{below === 1 ? "" : "s"}).
              </span>
            </label>
          </fieldset>
        )}

        <div className="flex justify-end gap-2">
          <button type="button" className="btn" onClick={() => dialogRef.current?.close()}>
            Cancel
          </button>
          <button type="submit" className="btn-danger" disabled={deleteNode.isPending}>
            {deleteNode.isPending ? "Deleting…" : "Delete"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
