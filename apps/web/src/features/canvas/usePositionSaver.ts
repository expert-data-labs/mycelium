import { useCallback, useEffect, useRef } from "react";

import { useUpdateNode } from "../../api/queries";
import type { XY } from "./model";

const DEBOUNCE_MS = 400;

/**
 * Save positions after drags end, batched: several drags within DEBOUNCE_MS (or a multi-node
 * drag) become one PATCH per moved node, sent once things settle.
 */
export function usePositionSaver(graphId: string) {
  const { mutate } = useUpdateNode(graphId);
  const pending = useRef(new Map<string, XY>());
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  const flush = useCallback(() => {
    for (const [nodeId, p] of pending.current) {
      mutate({ nodeId, changes: { pos_x: Math.round(p.x), pos_y: Math.round(p.y) } });
    }
    pending.current.clear();
  }, [mutate]);

  useEffect(
    () => () => {
      clearTimeout(timer.current);
      flush(); // don't lose a pending save when switching graphs
    },
    [flush],
  );

  return useCallback(
    (nodeId: string, position: XY) => {
      pending.current.set(nodeId, position);
      clearTimeout(timer.current);
      timer.current = setTimeout(flush, DEBOUNCE_MS);
    },
    [flush],
  );
}
