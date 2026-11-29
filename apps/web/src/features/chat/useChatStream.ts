import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useRef, useState } from "react";

import { type ChatMessage, type ChatStreamEvent, streamMessage } from "../../api/client";
import { keys } from "../../api/queries";

export type ChatStatus = "idle" | "streaming" | "error";

export interface ChatStreamState {
  status: ChatStatus;
  /** The message being answered right now; not saved until the reply finishes. */
  pendingUserText: string | null;
  /** The reply so far. Thrown away if the turn doesn't finish (ADR 0003). */
  partialReply: string;
  /** Provider and model answering, from the `start` event. */
  answeredBy: { provider: string; model: string } | null;
  error: string | null;
}

const IDLE: ChatStreamState = {
  status: "idle",
  pendingUserText: null,
  partialReply: "",
  answeredBy: null,
  error: null,
};

/**
 * Sends a message in one topic and follows the streamed reply.
 *
 * A turn is saved whole or not at all, so on Stop or any failure the partial reply is dropped
 * and `onRestoreDraft` gives the user's text back for resending. On success the saved pair is
 * appended to the cached history.
 *
 * Leaving the topic mid-reply doesn't abort: the stream keeps running, and if it finishes the
 * turn is saved and shows up in the history. Only Stop cancels.
 */
export function useChatStream(nodeId: string, onRestoreDraft: (text: string) => void) {
  const qc = useQueryClient();
  const [state, setState] = useState<ChatStreamState>(IDLE);
  const abortRef = useRef<AbortController | null>(null);

  const send = useCallback(
    async (text: string) => {
      const controller = new AbortController();
      abortRef.current = controller;
      setState({ ...IDLE, status: "streaming", pendingUserText: text });
      let finished = false;

      const fail = (message: string | null) => {
        setState({ ...IDLE, status: message ? "error" : "idle", error: message });
        onRestoreDraft(text);
      };

      const onEvent = (event: ChatStreamEvent) => {
        switch (event.type) {
          case "start":
            setState((s) => ({
              ...s,
              answeredBy: { provider: event.provider, model: event.model },
            }));
            break;
          case "token":
            setState((s) => ({ ...s, partialReply: s.partialReply + event.text }));
            break;
          case "done":
            finished = true;
            qc.setQueryData<ChatMessage[]>(keys.messages(nodeId), (prev) =>
              appendUnique(prev, [event.user_message, event.assistant_message]),
            );
            setState(IDLE);
            break;
          case "error":
            finished = true;
            fail(event.message);
            break;
        }
      };

      try {
        await streamMessage(nodeId, text, onEvent, controller.signal);
        if (!finished) fail("The connection closed before the reply finished. Nothing was saved.");
      } catch (err) {
        if (controller.signal.aborted) fail(null);
        else fail(err instanceof Error ? err.message : "Something went wrong.");
      } finally {
        if (abortRef.current === controller) abortRef.current = null;
      }
    },
    [nodeId, onRestoreDraft, qc],
  );

  const stop = useCallback(() => abortRef.current?.abort(), []);
  const dismissError = useCallback(() => setState(IDLE), []);

  return { ...state, send, stop, dismissError };
}

export function appendUnique(
  prev: ChatMessage[] | undefined,
  added: ChatMessage[],
): ChatMessage[] | undefined {
  if (!prev) return prev; // not loaded yet: the next fetch brings the turn in
  const seen = new Set(prev.map((m) => m.id));
  return [...prev, ...added.filter((m) => !seen.has(m.id))];
}
