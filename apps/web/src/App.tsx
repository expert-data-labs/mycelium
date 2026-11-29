import { ReactFlowProvider } from "@xyflow/react";

import { Toasts } from "./components/Toasts";
import { GraphCanvas } from "./features/canvas/GraphCanvas";
import { GraphSidebar } from "./features/graphs/GraphSidebar";
import { NodePanel } from "./features/nodes/NodePanel";
import { useUi } from "./stores/ui";

export function App() {
  const graphId = useUi((s) => s.selectedGraphId);

  return (
    <div className="flex h-screen bg-white text-stone-900 dark:bg-stone-950 dark:text-stone-100">
      <GraphSidebar />
      <main className="relative min-w-0 flex-1">
        {graphId ? (
          // key: a fresh canvas (and viewport) per graph
          <ReactFlowProvider key={graphId}>
            <GraphCanvas graphId={graphId} />
          </ReactFlowProvider>
        ) : (
          <div className="flex h-full items-center justify-center text-sm text-stone-500">
            Create a graph to get started.
          </div>
        )}
      </main>
      {graphId && <NodePanel graphId={graphId} />}
      <Toasts />
    </div>
  );
}
