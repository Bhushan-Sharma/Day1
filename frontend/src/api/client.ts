import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

export type User = components["schemas"]["UserOut"];
export type Conversation = components["schemas"]["ConversationOut"];
export type Message = components["schemas"]["MessageOut"];
export type Problem = components["schemas"]["Problem"];

/**
 * There is no login. The backend identifies each browser by an httpOnly session cookie,
 * created by POST /api/v1/session. If the cookie is missing or expired, requests return
 * 401 `session_required`; we then start a session and retry once.
 */
let sessionInFlight: Promise<SessionOutcome> | null = null;

/** `stateless`: the server is up but saved chats (the database) are unavailable. */
export type SessionOutcome = { kind: "user"; user: User } | { kind: "stateless" } | { kind: "error" };

type Listener = (pendingMessage?: string) => void;
const databaseListeners = new Set<Listener>();

/** Subscribe to "saved chats are unavailable" (any 503 database_unavailable). */
export function onDatabaseUnavailable(listener: Listener): () => void {
  databaseListeners.add(listener);
  return () => databaseListeners.delete(listener);
}

/** `pendingMessage`: a message the user just tried to send, to re-send without saving. */
export function notifyDatabaseUnavailable(pendingMessage?: string): void {
  databaseListeners.forEach((listener) => listener(pendingMessage));
}

export async function isDatabaseUnavailable(res: Response): Promise<boolean> {
  if (res.status !== 503) return false;
  try {
    return ((await res.clone().json()) as Partial<Problem>).code === "database_unavailable";
  } catch {
    return false;
  }
}

export function ensureSession(): Promise<SessionOutcome> {
  sessionInFlight ??= (async () => {
    try {
      const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || undefined;
      const res = await fetch("/api/v1/session", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ timezone }),
      });
      if (res.ok) return { kind: "user", user: ((await res.json()) as { user: User }).user };
      return (await isDatabaseUnavailable(res)) ? { kind: "stateless" } : { kind: "error" };
    } catch {
      return { kind: "error" };
    } finally {
      sessionInFlight = null;
    }
  })();
  return sessionInFlight;
}

async function isSessionRequired(res: Response): Promise<boolean> {
  if (res.status !== 401) return false;
  try {
    return ((await res.clone().json()) as Partial<Problem>).code === "session_required";
  } catch {
    return false;
  }
}

/** fetch that transparently (re)starts the guest session once. */
export async function sessionFetch(input: Request): Promise<Response> {
  const retry = input.clone();
  const res = await fetch(input);
  if (await isDatabaseUnavailable(res)) notifyDatabaseUnavailable();
  if (!(await isSessionRequired(res))) return res;
  return (await ensureSession()).kind === "user" ? fetch(retry) : res;
}

export const api = createClient<paths>({
  baseUrl: typeof window === "undefined" ? "http://localhost" : window.location.origin,
  credentials: "same-origin",
  fetch: sessionFetch,
});

/** Human-readable message from a problem+json error body. */
export function problemMessage(error: unknown, fallback = "Something went wrong."): string {
  if (error && typeof error === "object") {
    const p = error as Partial<Problem>;
    const first = p.errors?.[0] as { loc?: unknown[]; msg?: string } | undefined;
    if (p.code === "validation_error" && first?.msg) {
      const field = first.loc?.at(-1);
      return field ? `${String(field)}: ${first.msg}` : first.msg;
    }
    if (p.detail) return p.detail;
  }
  return fallback;
}
