import { create } from "zustand";

export interface Toast {
  id: number;
  message: string;
}

export type PanelTab = "chat" | "details";

interface UiState {
  selectedGraphId: string | null;
  selectedNodeId: string | null;
  /** Node whose title field should grab focus once (set right after creating it). */
  focusTitleFor: string | null;
  /** Which tab of the topic panel is open; kept when switching topics. */
  panelTab: PanelTab;
  toasts: Toast[];

  selectGraph: (id: string | null) => void;
  selectNode: (id: string | null, opts?: { focusTitle?: boolean }) => void;
  clearFocusTitle: () => void;
  setPanelTab: (tab: PanelTab) => void;
  pushToast: (message: string) => void;
  dismissToast: (id: number) => void;
}

let nextToastId = 1;
const TOAST_MS = 6000;

export const useUi = create<UiState>()((set, get) => ({
  selectedGraphId: null,
  selectedNodeId: null,
  focusTitleFor: null,
  panelTab: "chat",
  toasts: [],

  selectGraph: (id) => set({ selectedGraphId: id, selectedNodeId: null }),
  selectNode: (id, opts) =>
    set(
      opts?.focusTitle && id
        ? { selectedNodeId: id, focusTitleFor: id, panelTab: "details" }
        : { selectedNodeId: id, focusTitleFor: null },
    ),
  clearFocusTitle: () => set({ focusTitleFor: null }),
  setPanelTab: (tab) => set({ panelTab: tab }),
  pushToast: (message) => {
    const id = nextToastId++;
    set({ toasts: [...get().toasts, { id, message }] });
    setTimeout(() => get().dismissToast(id), TOAST_MS);
  },
  dismissToast: (id) => set({ toasts: get().toasts.filter((t) => t.id !== id) }),
}));
