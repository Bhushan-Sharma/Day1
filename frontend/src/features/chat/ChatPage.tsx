import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import type { ToolActivity } from "../../api/chatStream";
import type { Message } from "../../api/client";
import { Alert, Button, Spinner } from "../../components/ui";
import { NotFound, useCreateConversation, useMessages } from "../conversations/queries";
import { ActionResultCard, ProposalCard, proposalBlocks, resultBlock } from "./ActionCards";
import { DataCards, dataBlocks } from "./DataCards";
import { Markdown } from "./Markdown";
import { useChat, type LiveTurn } from "./useChat";

const MAX_CHARS = 4000;

const SUGGESTIONS = [
  "Plan a relaxed 2-day weekend in Delhi",
  "What's the weather in Chandigarh right now?",
  "Book a table for two tomorrow evening",
  "Explain how currency exchange rates are set",
];

const STAGE_LABEL = {
  sending: "Sending",
  understanding: "Understanding your request",
  answering: "Thinking",
  using_tool: "Working",
} as const;

/** Route element keyed by conversation id, so each conversation gets a fresh instance. */
export function ChatRoute() {
  const { conversationId } = useParams();
  return <ChatPage key={conversationId ?? "new"} conversationId={conversationId} />;
}

function ChatPage({ conversationId }: { conversationId: string | undefined }) {
  const navigate = useNavigate();
  const location = useLocation();
  const messages = useMessages(conversationId);
  const chat = useChat();
  const create = useCreateConversation();
  const [input, setInput] = useState("");
  const [createError, setCreateError] = useState<string | null>(null);
  const handledFirst = useRef(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  async function submit(text: string) {
    const content = text.trim();
    if (!content || chat.busy) return;
    if (!conversationId) {
      // First message of a new chat: create it, then send from the conversation's page.
      try {
        const conv = await create.mutateAsync();
        navigate(`/c/${conv.id}`, { state: { firstMessage: content } });
      } catch (err) {
        setCreateError(err instanceof Error ? err.message : "Could not start a chat.");
      }
      return;
    }
    setInput("");
    const accepted = await chat.send(conversationId, content);
    if (!accepted) setInput((current) => current || content);
  }

  // Send the message typed on the "new chat" screen once we land on the conversation.
  useEffect(() => {
    const first = (location.state as { firstMessage?: string } | null)?.firstMessage;
    if (conversationId && first && !handledFirst.current) {
      handledFirst.current = true;
      navigate(location.pathname, { replace: true, state: null });
      void chat.send(conversationId, first);
    }
  }, [conversationId, location, navigate, chat]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [messages.data, chat.live]);

  if (messages.error instanceof NotFound) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 text-slate-600">
        <p>This conversation doesn't exist or was deleted.</p>
        <Link className="text-indigo-600 hover:underline" to="/">
          Start a new chat
        </Link>
      </div>
    );
  }

  const history = messages.data ?? [];
  const empty = !conversationId || (history.length === 0 && !chat.live && !messages.isLoading);

  return (
    <div className="flex h-full flex-col">
      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto w-full max-w-3xl px-4 py-6">
          {empty ? (
            <EmptyState onPick={(s) => void submit(s)} disabled={chat.busy || create.isPending} />
          ) : messages.isLoading ? (
            <Spinner label="Loading conversation" />
          ) : (
            <ol className="space-y-6" aria-label="Messages">
              {history.map((m) => (
                <MessageItem key={m.id} message={m} />
              ))}
              {chat.live && <LiveItem live={chat.live} />}
            </ol>
          )}
          <div ref={bottomRef} />
        </div>
      </div>

      <div className="border-t border-slate-200 bg-white/80 backdrop-blur">
        <div className="mx-auto w-full max-w-3xl space-y-2 px-4 py-3">
          {(chat.error || createError) && (
            <div className="flex items-start gap-2">
              <div className="flex-1">
                <Alert>{chat.error ?? createError}</Alert>
              </div>
              <Button
                variant="ghost"
                aria-label="Dismiss error"
                onClick={() => {
                  chat.clearError();
                  setCreateError(null);
                }}
              >
                ✕
              </Button>
            </div>
          )}
          <Composer
            value={input}
            onChange={setInput}
            onSubmit={() => void submit(input)}
            onStop={chat.stop}
            busy={chat.busy || create.isPending}
          />
          <p className="text-center text-xs text-slate-400">
            Live data and search results show their source. Not medical advice: in an emergency call 112. Bookings aren't connected yet; any action asks for your confirmation first.
          </p>
        </div>
      </div>
    </div>
  );
}

export function EmptyState({ onPick, disabled }: { onPick: (s: string) => void; disabled: boolean }) {
  return (
    <section className="space-y-6 pt-16 text-center">
      <div className="space-y-2">
        <h1 className="text-2xl font-semibold">What can I help you with?</h1>
        <p className="text-slate-500">Ask anything, or describe something you want done.</p>
      </div>
      <div className="mx-auto grid max-w-xl gap-2 sm:grid-cols-2">
        {SUGGESTIONS.map((s) => (
          <button
            key={s}
            disabled={disabled}
            onClick={() => onPick(s)}
            className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-left text-sm text-slate-700 hover:border-indigo-300 hover:bg-indigo-50 disabled:opacity-50"
          >
            {s}
          </button>
        ))}
      </div>
    </section>
  );
}

function UserBubble({ text }: { text: string }) {
  return (
    <div className="flex justify-end">
      <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-indigo-600 px-4 py-2 whitespace-pre-wrap text-white">
        {text}
      </div>
    </div>
  );
}

export function MessageItem({ message }: { message: Message }) {
  if (message.role === "user") {
    return (
      <li>
        <UserBubble text={message.content} />
      </li>
    );
  }
  const result = resultBlock(message.blocks);
  if (result) {
    // Outcome of a confirmed/cancelled action: the card says it all.
    return (
      <li>
        <ActionResultCard block={result} />
      </li>
    );
  }
  return (
    <li className="text-slate-800">
      <ToolActivityLine message={message} />
      <DataCards blocks={dataBlocks(message.blocks)} />
      {message.content && <Markdown>{message.content}</Markdown>}
      {proposalBlocks(message.blocks).map((b) => (
        <ProposalCard key={b.proposal_id} block={b} conversationId={message.conversation_id} />
      ))}
      {message.status === "error" && (
        <p className="mt-1 text-sm text-red-600">This reply could not be generated.</p>
      )}
      {message.status === "interrupted" && (
        <p className="mt-1 text-xs text-slate-400">Stopped</p>
      )}
    </li>
  );
}

function toolActivities(message: Message): ToolActivity[] {
  const block = message.blocks?.find((b) => b["type"] === "tool_activity");
  return (block?.["items"] as ToolActivity[] | undefined) ?? [];
}

/** Compact, honest provenance: which tools ran, their source, and failures. */
function ToolActivityLine({ message }: { message: Message }) {
  const items = toolActivities(message).filter((t) => t.label);
  if (!items.length) return null;
  return (
    <ul className="mb-2 flex flex-wrap gap-1.5" aria-label="Tools used">
      {items.map((t, i) => (
        <li
          key={t.execution_id ?? i}
          title={[t.source, t.retrieved_at && `Retrieved ${new Date(t.retrieved_at).toLocaleString()}`]
            .filter(Boolean)
            .join(" · ")}
          className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs ${
            t.ok ? "border-slate-200 bg-slate-50 text-slate-600" : "border-red-200 bg-red-50 text-red-700"
          }`}
        >
          <span aria-hidden>{t.ok ? "✓" : "!"}</span>
          {t.label}
          {!t.ok && " (failed)"}
          {t.is_mock && " · mock data"}
        </li>
      ))}
    </ul>
  );
}

export function LiveItem({ live }: { live: LiveTurn }) {
  return (
    <>
      {!live.accepted && (
        <li>
          <UserBubble text={live.userText} />
        </li>
      )}
      <li className="text-slate-800" aria-live="polite">
        <DataCards blocks={dataBlocks(live.blocks)} />
        {live.draft ? (
          <Markdown>{live.draft + " ▍"}</Markdown>
        ) : (
          <Spinner label={live.toolLabel ?? STAGE_LABEL[live.stage]} />
        )}
      </li>
    </>
  );
}

export function Composer(props: {
  value: string;
  onChange: (v: string) => void;
  onSubmit: () => void;
  onStop: () => void;
  busy: boolean;
}) {
  const ref = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
  }, [props.value]);

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      if (!props.busy) props.onSubmit();
    }
  };
  const tooLong = props.value.length > MAX_CHARS;

  return (
    <form
      className="flex items-end gap-2 rounded-xl border border-slate-300 bg-white p-2 shadow-sm focus-within:border-indigo-400"
      onSubmit={(e) => {
        e.preventDefault();
        if (!props.busy) props.onSubmit();
      }}
    >
      <label htmlFor="composer" className="sr-only">
        Message
      </label>
      <textarea
        id="composer"
        ref={ref}
        rows={1}
        value={props.value}
        onChange={(e) => props.onChange(e.target.value)}
        onKeyDown={onKeyDown}
        placeholder="Message Universal Agent…"
        className="max-h-[200px] flex-1 resize-none bg-transparent px-2 py-1.5 text-sm focus:outline-none"
      />
      {props.value.length > MAX_CHARS * 0.8 && (
        <span className={`self-center text-xs ${tooLong ? "text-red-600" : "text-slate-400"}`}>
          {props.value.length}/{MAX_CHARS}
        </span>
      )}
      {props.busy ? (
        <Button type="button" variant="ghost" onClick={props.onStop}>
          Stop
        </Button>
      ) : (
        <Button type="submit" disabled={!props.value.trim() || tooLong}>
          Send
        </Button>
      )}
    </form>
  );
}
