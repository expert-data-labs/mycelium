/** TanStack Query hooks for graphs, nodes and chat history. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { applyNodeChanges } from "../features/canvas/model";
import { useUi } from "../stores/ui";
import { api, type DeleteMode, type GraphNodes, type NodeCreate, type NodeUpdate } from "./client";

export const keys = {
  graphs: ["graphs"] as const,
  graphNodes: (graphId: string) => ["graphs", graphId, "nodes"] as const,
  messages: (nodeId: string) => ["nodes", nodeId, "messages"] as const,
};

function useErrorToast() {
  const pushToast = useUi((s) => s.pushToast);
  return (err: Error) => pushToast(err.message);
}

// ---------------------------------------------------------------- graphs

export function useGraphs() {
  return useQuery({ queryKey: keys.graphs, queryFn: api.listGraphs });
}

export function useCreateGraph() {
  const qc = useQueryClient();
  const onError = useErrorToast();
  return useMutation({
    mutationFn: (title: string) => api.createGraph(title),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.graphs }),
    onError,
  });
}

export function useRenameGraph() {
  const qc = useQueryClient();
  const onError = useErrorToast();
  return useMutation({
    mutationFn: ({ graphId, title }: { graphId: string; title: string }) =>
      api.renameGraph(graphId, title),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.graphs }),
    onError,
  });
}

export function useDeleteGraph() {
  const qc = useQueryClient();
  const onError = useErrorToast();
  return useMutation({
    mutationFn: (graphId: string) => api.deleteGraph(graphId),
    onSuccess: (_data, graphId) => {
      qc.removeQueries({ queryKey: keys.graphNodes(graphId) });
      return qc.invalidateQueries({ queryKey: keys.graphs });
    },
    onError,
  });
}

// ---------------------------------------------------------------- nodes

export function useGraphNodes(graphId: string) {
  return useQuery({
    queryKey: keys.graphNodes(graphId),
    queryFn: () => api.getGraphNodes(graphId),
  });
}

export function useCreateNode(graphId: string) {
  const qc = useQueryClient();
  const onError = useErrorToast();
  return useMutation({
    mutationFn: (body: NodeCreate) => api.createNode(graphId, body),
    onSuccess: (node) => {
      qc.setQueryData<GraphNodes>(keys.graphNodes(graphId), (prev) =>
        prev ? { ...prev, nodes: [...prev.nodes, node] } : prev,
      );
    },
    onError,
  });
}

/**
 * Rename, move or re-parent a node. Optimistic: the cache changes immediately, and if the
 * server rejects the change (e.g. a cycle) the previous snapshot is restored and the server's
 * message is shown. The backend is the source of truth for tree rules.
 */
export function useUpdateNode(graphId: string) {
  const qc = useQueryClient();
  const onErrorToast = useErrorToast();
  const key = keys.graphNodes(graphId);

  return useMutation({
    mutationFn: ({ nodeId, changes }: { nodeId: string; changes: NodeUpdate }) =>
      api.updateNode(nodeId, changes),
    onMutate: async ({ nodeId, changes }) => {
      await qc.cancelQueries({ queryKey: key });
      const previous = qc.getQueryData<GraphNodes>(key);
      if (previous) qc.setQueryData(key, applyNodeChanges(previous, nodeId, changes));
      return { previous };
    },
    onError: (err, _vars, context) => {
      if (context?.previous) qc.setQueryData(key, context.previous);
      onErrorToast(err);
    },
    onSuccess: (node) => {
      qc.setQueryData<GraphNodes>(key, (prev) =>
        prev ? { ...prev, nodes: prev.nodes.map((n) => (n.id === node.id ? node : n)) } : prev,
      );
    },
  });
}

export function useDeleteNode(graphId: string) {
  const qc = useQueryClient();
  const onError = useErrorToast();
  return useMutation({
    mutationFn: ({ nodeId, children }: { nodeId: string; children: DeleteMode }) =>
      api.deleteNode(nodeId, children),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.graphNodes(graphId) }),
    onError,
  });
}

// ---------------------------------------------------------------- messages

export function useNodeMessages(nodeId: string) {
  return useQuery({
    queryKey: keys.messages(nodeId),
    queryFn: async () => (await api.listMessages(nodeId)).messages,
  });
}
