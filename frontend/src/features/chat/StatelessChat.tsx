import { useCallback, useContext, useEffect, useRef, useState } from "react";
import { ChatRequestError, streamStateless } from "../../api/chatStream";
import type { Message } from "../../api/client";
import { Alert, Button } from "../../components/ui";
import { SessionContext } from "../session/SessionProvider";
import { Composer, EmptyState, LiveItem, MessageItem } from "./ChatPage";
import type { LiveTurn } from "./useChat";

const STORAGE_KEY = "uap:stateless-chat";
const MAX_HISTORY = 59; // the server accepts 60 messages including the new one

function load(): Message[] {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as Message[]) : [];
  } catch {
    return [];
  }
}

function localMessage(role: "user" | "assistant", content: string): Message {
  return {
    id: crypto.randomUUID(),
    conversation_id: "",
    role,
    content,
    status: "complete",
    blocks: null,
    created_at: new Date().toISOString(),
  };
}

/**
 * Chat while saved chats (the database) are unavailable. The conversation lives in this
 * browser tab only; each request sends it to the server, which stores nothing.
 */
export function StatelessChat() {
  const { takePendingMessage, pendingMessage } = useContext(SessionContext);
  const [messages, setMessages] = useState<Message[]>(load);
  const [live, setLive] = useState<LiveTurn | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(messages));
  }, [messages]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [messages, live]);

  const send = useCallback(
    async (text: string) => {
      const content = text.trim();
      if (!content || abortRef.current) return;
      setError(null);
      setInput("");
      const userMessage = localMessage("user", content);
      const history = [...messages, userMessage];
      setMessages(history);
      setLive({ userText: content, accepted: true, draft: "", stage: "sending", toolLabel: null, blocks: [] });
      const controller = new AbortController();
      abortRef.current = controller;
      let draft = "";
      let replied = false;
      try {
        await streamStateless(
          history
            .filter((m) => m.content.trim() && m.status !== "error")
            .slice(-MAX_HISTORY - 1)
            .map(({ role, content: c }) => ({ role, content: c })),
          (e) => {
            switch (e.event) {
              case "status": {
                const label = e.data.stage === "using_tool" ? e.data.label : null;
                setLive((l) => (l ? { ...l, stage: e.data.stage, toolLabel: label } : l));
                break;
              }
              case "block":
                setLive((l) => (l ? { ...l, blocks: [...l.blocks, e.data.block] } : l));
                break;
              case "delta":
                draft += e.data.text;
                setLive((l) => (l ? { ...l, draft: l.draft + e.data.text } : l));
                break;
              case "assistant_message":
                replied = true;
                setMessages((m) => [...m, { ...e.data.message, conversation_id: "" }]);
                break;
              case "error":
                setError(e.data.detail);
                break;
              default:
                break;
            }
          },
          controller.signal,
        );
      } catch (err) {
        if (controller.signal.aborted) {
          if (draft) setMessages((m) => [...m, { ...localMessage("assistant", draft), status: "interrupted" }]);
        } else if (!replied) {
          // Not answered: take the message back so it can be sent again.
          setMessages((m) => m.filter((x) => x.id !== userMessage.id));
          setInput((current) => current || content);
          setError(err instanceof ChatRequestError ? err.message : "Connection lost. Please try again.");
        }
      } finally {
        abortRef.current = null;
        setLive(null);
      }
    },
    [messages],
  );

  // A message that failed to reach a saved chat is answered here instead.
  useEffect(() => {
    if (pendingMessage && !abortRef.current) {
      const message = takePendingMessage();
      if (message) void send(message);
    }
  }, [pendingMessage, takePendingMessage, send]);

  return (
    <div className="flex h-dvh flex-col">
      <div role="status" className="border-b border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-900">
        <div className="mx-auto flex max-w-3xl flex-wrap items-center justify-between gap-2">
          <span>
            Saved chats are unavailable right now. You can keep chatting, but this conversation is kept only in this
            tab. Bookings are paused.
          </span>
          <div className="flex gap-2">
            {messages.length > 0 && (
              <Button variant="ghost" onClick={() => setMessages([])} disabled={live !== null}>
                Clear
              </Button>
            )}
            <Button variant="ghost" onClick={() => window.location.reload()}>
              Try saved chats again
            </Button>
          </div>
        </div>
      </div>
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto w-full max-w-3xl px-4 py-6">
          {messages.length === 0 && !live ? (
            <EmptyState onPick={(s) => void send(s)} disabled={live !== null} />
          ) : (
            <ol className="space-y-6" aria-label="Messages">
              {messages.map((m) => (
                <MessageItem key={m.id} message={m} />
              ))}
              {live && <LiveItem live={live} />}
            </ol>
          )}
          <div ref={bottomRef} />
        </div>
      </div>
      <div className="border-t border-slate-200 bg-white/80 backdrop-blur">
        <div className="mx-auto w-full max-w-3xl space-y-2 px-4 py-3">
          {error && <Alert>{error}</Alert>}
          <Composer
            value={input}
            onChange={setInput}
            onSubmit={() => void send(input)}
            onStop={() => abortRef.current?.abort()}
            busy={live !== null}
          />
        </div>
      </div>
    </div>
  );
}
