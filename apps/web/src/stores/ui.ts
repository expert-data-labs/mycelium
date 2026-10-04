import { create } from "zustand";

export interface Toast {
  id: number;
  message: string;
}

interface UiState {
  selectedGraphId: string | null;
  selectedNodeId: string | null;
  /** Node whose title field should grab focus once (set right after creating it). */
  focusTitleFor: string | null;
  toasts: Toast[];

  selectGraph: (id: string | null) => void;
  selectNode: (id: string | null, opts?: { focusTitle?: boolean }) => void;
  clearFocusTitle: () => void;
  pushToast: (message: string) => void;
  dismissToast: (id: number) => void;
}

let nextToastId = 1;
const TOAST_MS = 6000;

export const useUi = create<UiState>()((set, get) => ({
  selectedGraphId: null,
  selectedNodeId: null,
  focusTitleFor: null,
  toasts: [],

  selectGraph: (id) => set({ selectedGraphId: id, selectedNodeId: null }),
  selectNode: (id, opts) =>
    set({ selectedNodeId: id, focusTitleFor: opts?.focusTitle && id ? id : null }),
  clearFocusTitle: () => set({ focusTitleFor: null }),
  pushToast: (message) => {
    const id = nextToastId++;
    set({ toasts: [...get().toasts, { id, message }] });
    setTimeout(() => get().dismissToast(id), TOAST_MS);
  },
  dismissToast: (id) => set({ toasts: get().toasts.filter((t) => t.id !== id) }),
}));
