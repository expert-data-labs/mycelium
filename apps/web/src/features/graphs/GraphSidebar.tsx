import { useEffect, useState, type FormEvent } from "react";

import type { Graph } from "../../api/client";
import { useCreateGraph, useDeleteGraph, useGraphs, useRenameGraph } from "../../api/queries";
import { HealthBadge } from "../../components/HealthBadge";
import { useUi } from "../../stores/ui";

export function GraphSidebar() {
  const { data: graphs, isPending, isError } = useGraphs();
  const selectedGraphId = useUi((s) => s.selectedGraphId);
  const selectGraph = useUi((s) => s.selectGraph);
  const createGraph = useCreateGraph();
  const [newTitle, setNewTitle] = useState("");

  // Keep a valid graph selected: the first one on load, or after the selected one is deleted.
  useEffect(() => {
    if (!graphs) return;
    if (!selectedGraphId || !graphs.some((g) => g.id === selectedGraphId)) {
      selectGraph(graphs[0]?.id ?? null);
    }
  }, [graphs, selectedGraphId, selectGraph]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const title = newTitle.trim();
    if (!title) return;
    createGraph.mutate(title, {
      onSuccess: (g) => {
        setNewTitle("");
        selectGraph(g.id);
      },
    });
  };

  return (
    <aside
      aria-label="Graphs"
      className="flex w-64 shrink-0 flex-col border-r border-stone-200 bg-stone-50 dark:border-stone-700 dark:bg-stone-900"
    >
      <h1 className="px-4 pt-4 pb-2 text-lg font-semibold tracking-tight">Mycelium</h1>

      <form onSubmit={submit} className="flex gap-2 px-4 pb-3">
        <input
          className="input min-w-0 flex-1 text-sm"
          placeholder="New graph…"
          aria-label="New graph title"
          value={newTitle}
          maxLength={200}
          onChange={(e) => setNewTitle(e.target.value)}
        />
        <button type="submit" className="btn-primary" disabled={!newTitle.trim()}>
          Add
        </button>
      </form>

      <nav className="flex-1 overflow-y-auto px-2">
        {isPending && <p className="px-2 text-sm text-stone-500">Loading…</p>}
        {isError && <p className="px-2 text-sm text-red-600">Couldn't load graphs.</p>}
        {graphs?.length === 0 && (
          <p className="px-2 text-sm text-stone-500">No graphs yet. Create one above.</p>
        )}
        <ul className="flex flex-col gap-0.5">
          {graphs?.map((g) => (
            <GraphItem
              key={g.id}
              graph={g}
              selected={g.id === selectedGraphId}
              onSelect={() => selectGraph(g.id)}
            />
          ))}
        </ul>
      </nav>

      <footer className="border-t border-stone-200 px-4 py-2 dark:border-stone-700">
        <HealthBadge />
      </footer>
    </aside>
  );
}

function GraphItem({
  graph,
  selected,
  onSelect,
}: {
  graph: Graph;
  selected: boolean;
  onSelect: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(graph.title);
  const rename = useRenameGraph();
  const remove = useDeleteGraph();

  const save = () => {
    setEditing(false);
    const trimmed = title.trim();
    if (trimmed && trimmed !== graph.title) rename.mutate({ graphId: graph.id, title: trimmed });
    else setTitle(graph.title);
  };

  const confirmDelete = () => {
    if (window.confirm(`Delete the graph “${graph.title}” and all its topics?`)) {
      remove.mutate(graph.id);
    }
  };

  if (editing) {
    return (
      <li>
        <input
          autoFocus
          className="input w-full text-sm"
          aria-label="Graph title"
          value={title}
          maxLength={200}
          onChange={(e) => setTitle(e.target.value)}
          onBlur={save}
          onKeyDown={(e) => {
            if (e.key === "Enter") e.currentTarget.blur();
            if (e.key === "Escape") {
              setTitle(graph.title);
              setEditing(false);
            }
          }}
        />
      </li>
    );
  }

  return (
    <li className="group flex items-center">
      <button
        type="button"
        onClick={onSelect}
        onDoubleClick={() => setEditing(true)}
        aria-current={selected ? "page" : undefined}
        title="Double-click to rename"
        className={`flex-1 truncate rounded-md px-2 py-1.5 text-left text-sm ${
          selected
            ? "bg-indigo-100 font-medium text-indigo-900 dark:bg-indigo-900/40 dark:text-indigo-100"
            : "hover:bg-stone-200/60 dark:hover:bg-stone-800"
        }`}
      >
        {graph.title}
      </button>
      <button
        type="button"
        onClick={() => setEditing(true)}
        className="icon-btn"
        aria-label={`Rename ${graph.title}`}
      >
        ✎
      </button>
      <button
        type="button"
        onClick={confirmDelete}
        className="icon-btn hover:text-red-600"
        aria-label={`Delete ${graph.title}`}
      >
        ×
      </button>
    </li>
  );
}
