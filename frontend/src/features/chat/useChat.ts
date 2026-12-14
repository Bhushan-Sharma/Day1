import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useRef, useState } from "react";
import type { Message } from "../../api/client";
import { ChatRequestError, streamMessage } from "../../api/chatStream";
import { notifyDatabaseUnavailable } from "../../api/client";
import { keys } from "../conversations/queries";

export type Stage = "sending" | "understanding" | "answering" | "using_tool";

/** In-flight turn, shown until the stored messages replace it. */
export interface LiveTurn {
  userText: string;
  /** True once the server stored the user message (it then renders from the cache). */
  accepted: boolean;
  draft: string;
  stage: Stage;
  /** Label of the tool currently running, e.g. "Checking the current time". */
  toolLabel: string | null;
  /** Data cards (weather, rates, news) that arrived during this turn. */
  blocks: Record<string, unknown>[];
}

/** Mount once per conversation (key the page by id). A reply that is streaming when the
 * user navigates away keeps going in the background and lands in the query cache. */
export function useChat() {
  const qc = useQueryClient();
  const [live, setLive] = useState<LiveTurn | null>(null);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const appendMessages = useCallback(
    (id: string, ...messages: Message[]) =>
      qc.setQueryData<Message[]>(keys.messages(id), (old = []) => {
        const seen = new Set(old.map((m) => m.id));
        return [...old, ...messages.filter((m) => !seen.has(m.id))];
      }),
    [qc],
  );

  /** Returns false if the message was not accepted (so the caller can restore the input). */
  const send = useCallback(
    async (id: string, text: string): Promise<boolean> => {
      setError(null);
      setLive({ userText: text, accepted: false, draft: "", stage: "sending", toolLabel: null, blocks: [] });
      const controller = new AbortController();
      abortRef.current = controller;
      let accepted = false;
      try {
        await streamMessage(
          id,
          text,
          (e) => {
            switch (e.event) {
              case "user_message":
                accepted = true;
                appendMessages(id, e.data.message);
                setLive((l) => (l ? { ...l, accepted: true } : l));
                break;
              case "status": {
                const label = e.data.stage === "using_tool" ? e.data.label : null;
                setLive((l) => (l ? { ...l, stage: e.data.stage, toolLabel: label } : l));
                break;
              }
              case "tool_result":
                break;
              case "block":
                setLive((l) => (l ? { ...l, blocks: [...l.blocks, e.data.block] } : l));
                break;
              case "delta":
                setLive((l) => (l ? { ...l, draft: l.draft + e.data.text } : l));
                break;
              case "assistant_message":
                appendMessages(id, e.data.message);
                setLive(null);
                break;
              case "title":
                void qc.invalidateQueries({ queryKey: keys.conversations });
                break;
              case "error":
                setError(e.data.detail);
                break;
              case "done":
                break;
            }
          },
          controller.signal,
        );
      } catch (err) {
        if (controller.signal.aborted) {
          // Stopped by the user: the server keeps the partial reply; reload it.
          void qc.invalidateQueries({ queryKey: keys.messages(id) });
        } else if (
          err instanceof ChatRequestError &&
          err.code === "database_unavailable" &&
          !accepted
        ) {
          notifyDatabaseUnavailable(text); // re-sent by the no-history chat
        } else {
          setError(
            err instanceof ChatRequestError ? err.message : "Connection lost. Please try again.",
          );
          if (accepted) void qc.invalidateQueries({ queryKey: keys.messages(id) });
        }
      } finally {
        setLive(null);
        abortRef.current = null;
        // Re-sync with the server: guards against a history fetch that raced the stream.
        if (accepted) void qc.invalidateQueries({ queryKey: keys.messages(id) });
        void qc.invalidateQueries({ queryKey: keys.conversations });
      }
      return accepted;
    },
    [appendMessages, qc],
  );

  const stop = useCallback(() => abortRef.current?.abort(), []);

  return { live, error, send, stop, busy: live !== null, clearError: () => setError(null) };
}
