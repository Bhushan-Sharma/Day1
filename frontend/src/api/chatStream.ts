import { problemMessage, sessionFetch, type Message, type Problem } from "./client";

/** Safe summary of one tool call (no raw data). Also stored in `tool_activity` blocks. */
export interface ToolActivity {
  tool: string;
  label: string | null;
  ok: boolean;
  error_code: string | null;
  source: string | null;
  retrieved_at: string | null;
  cached: boolean;
  is_mock: boolean;
  execution_id: string | null;
}

/** Events streamed by POST /api/v1/conversations/{id}/messages (Server-Sent Events). */
export type ChatEvent =
  | { event: "user_message"; data: { message: Message } }
  | {
      event: "status";
      data:
        | { stage: "understanding" | "answering"; domain?: string }
        | { stage: "using_tool"; tool: string; label: string | null };
    }
  | { event: "tool_result"; data: ToolActivity }
  | { event: "block"; data: { block: Record<string, unknown> } }
  | { event: "delta"; data: { text: string } }
  | { event: "assistant_message"; data: { message: Message; saved?: boolean } }
  | { event: "title"; data: { conversation_id: string; title: string } }
  | { event: "error"; data: { code: string; detail: string } }
  | { event: "done"; data: Record<string, never> };

export class ChatRequestError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string | null = null,
  ) {
    super(message);
  }
}

async function requestError(res: Response, fallback: string): Promise<ChatRequestError> {
  let body: unknown;
  try {
    body = await res.json();
  } catch {
    body = undefined;
  }
  const code = (body as Partial<Problem> | undefined)?.code ?? null;
  return new ChatRequestError(problemMessage(body, fallback), res.status, code);
}

async function readEvents(res: Response, onEvent: (e: ChatEvent) => void): Promise<void> {
  const parse = createSseParser();
  const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader();
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    for (const event of parse(value)) onEvent(event);
  }
}

export interface StatelessMessage {
  role: "user" | "assistant";
  content: string;
  status?: "complete" | "interrupted" | "error";
}

/**
 * Chat without saved history (used when the database is unavailable). The browser sends
 * the whole conversation; nothing is stored on the server and no session is needed.
 */
export async function streamStateless(
  messages: StatelessMessage[],
  onEvent: (e: ChatEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || undefined;
  const res = await fetch(new URL("/api/v1/chat/stateless", window.location.origin), {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify({ messages, timezone }),
    signal,
  });
  if (!res.ok || !res.body) throw await requestError(res, "Could not send the message.");
  await readEvents(res, onEvent);
}

/** Incremental SSE parser: feed text chunks, get complete events back. */
export function createSseParser() {
  let buffer = "";
  return (chunk: string): ChatEvent[] => {
    buffer += chunk.replace(/\r\n/g, "\n");
    const events: ChatEvent[] = [];
    let sep: number;
    while ((sep = buffer.indexOf("\n\n")) !== -1) {
      const block = buffer.slice(0, sep);
      buffer = buffer.slice(sep + 2);
      let event = "message";
      const data: string[] = [];
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
      }
      if (data.length) events.push({ event, data: JSON.parse(data.join("\n")) } as ChatEvent);
    }
    return events;
  };
}

/**
 * Send a message and invoke `onEvent` for each streamed event.
 * Throws ChatRequestError for HTTP errors returned before streaming (429, 409, 503...).
 */
export async function streamMessage(
  conversationId: string,
  content: string,
  onEvent: (e: ChatEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const url = new URL(`/api/v1/conversations/${conversationId}/messages`, window.location.origin);
  const req = new Request(url, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify({ content }),
    signal,
  });
  const res = await sessionFetch(req);
  if (!res.ok || !res.body) throw await requestError(res, "Could not send the message.");
  await readEvents(res, onEvent);
}
