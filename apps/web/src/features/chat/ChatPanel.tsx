import { useCallback, useEffect, useRef, useState } from "react";

import type { ChatMessage, TopicNode } from "../../api/client";
import { useNodeMessages } from "../../api/queries";
import { useChatStream } from "./useChatStream";

/** The chat for one topic. Keyed by node id by its parent, so state resets per topic. */
export function ChatPanel({ node }: { node: TopicNode }) {
  const { data: messages, isPending, isError, error, refetch } = useNodeMessages(node.id);
  const [draft, setDraft] = useState("");
  const restoreDraft = useCallback((text: string) => setDraft(text), []);
  const chat = useChatStream(node.id, restoreDraft);
  const streaming = chat.status === "streaming";

  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [messages?.length, chat.partialReply, chat.pendingUserText]);

  useEffect(() => {
    if (!streaming) inputRef.current?.focus();
  }, [streaming]);

  const submit = () => {
    const text = draft.trim();
    if (!text || streaming) return;
    setDraft("");
    void chat.send(text);
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-4" aria-live="polite">
        {isPending && <p className="text-sm text-stone-500">Loading chat…</p>}
        {isError && (
          <p className="text-sm text-red-600">
            Couldn't load this chat: {error.message}{" "}
            <button type="button" className="link" onClick={() => void refetch()}>
              Retry
            </button>
          </p>
        )}
        {messages?.length === 0 && !chat.pendingUserText && (
          <p className="pt-8 text-center text-sm text-stone-500">
            Ask anything about <span className="font-medium">{node.title}</span>.
          </p>
        )}

        {messages?.map((m) => (
          <MessageBubble key={m.id} message={m} />
        ))}

        {chat.pendingUserText && (
          <>
            <Bubble role="user" text={chat.pendingUserText} />
            <Bubble
              role="assistant"
              text={chat.partialReply}
              label={
                chat.answeredBy
                  ? `${chat.answeredBy.provider} · ${chat.answeredBy.model}`
                  : "Connecting…"
              }
              streaming
            />
          </>
        )}

        {chat.error && (
          <div
            role="alert"
            className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-200"
          >
            <p>{chat.error}</p>
            <p className="mt-1 text-xs opacity-80">
              Nothing was saved. Your message is back in the box below.{" "}
              <button type="button" className="link" onClick={chat.dismissError}>
                Dismiss
              </button>
            </p>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <form
        className="flex items-end gap-2 border-t border-stone-200 p-3 dark:border-stone-700"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <textarea
          ref={inputRef}
          aria-label="Message"
          className="input max-h-40 min-h-10 flex-1 resize-none text-sm"
          rows={2}
          maxLength={20000}
          placeholder={streaming ? "Waiting for the reply…" : "Message (Enter to send)"}
          value={draft}
          disabled={streaming}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit();
            }
          }}
        />
        {streaming ? (
          <button type="button" className="btn-danger" onClick={chat.stop}>
            Stop
          </button>
        ) : (
          <button type="submit" className="btn" disabled={!draft.trim()}>
            Send
          </button>
        )}
      </form>
    </div>
  );
}

function MessageBubble({ message }: { message: ChatMessage }) {
  const label =
    message.role === "assistant" && message.provider
      ? `${message.provider} · ${message.model ?? ""}`
      : undefined;
  return (
    <Bubble
      role={message.role === "user" ? "user" : "assistant"}
      text={message.content}
      label={label}
    />
  );
}

function Bubble({
  role,
  text,
  label,
  streaming = false,
}: {
  role: "user" | "assistant";
  text: string;
  label?: string;
  streaming?: boolean;
}) {
  const isUser = role === "user";
  return (
    <div className={`flex flex-col gap-1 ${isUser ? "items-end" : "items-start"}`}>
      <div
        className={`max-w-[90%] rounded-lg px-3 py-2 text-sm whitespace-pre-wrap ${
          isUser
            ? "bg-stone-800 text-white dark:bg-stone-200 dark:text-stone-900"
            : "bg-stone-100 text-stone-900 dark:bg-stone-800 dark:text-stone-100"
        }`}
      >
        {text}
        {streaming && <span className="ml-0.5 inline-block animate-pulse">▍</span>}
      </div>
      {label && (
        // Privacy requirement: show which provider each reply came from.
        <span className="text-[11px] text-stone-400">{label}</span>
      )}
    </div>
  );
}
