import { createContext, useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { ensureSession, onDatabaseUnavailable, type User } from "../../api/client";

export type SessionState =
  | { status: "loading" }
  | { status: "ready"; user: User }
  /** Server reachable but saved chats (database) are down: chat without history. */
  | { status: "stateless" }
  | { status: "error" };

export interface SessionContextValue {
  state: SessionState;
  /** A message that could not be sent to a saved chat; StatelessChat sends it. */
  pendingMessage: string | null;
  takePendingMessage: () => string | null;
}

export const SessionContext = createContext<SessionContextValue>({
  state: { status: "loading" },
  pendingMessage: null,
  takePendingMessage: () => null,
});

/** Starts (or resumes) the anonymous guest session. No login screen. */
export function SessionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<SessionState>({ status: "loading" });

  useEffect(() => {
    let cancelled = false;
    void ensureSession().then((outcome) => {
      if (cancelled) return;
      if (outcome.kind === "user") setState({ status: "ready", user: outcome.user });
      else setState({ status: outcome.kind });
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const [pendingMessage, setPendingMessage] = useState<string | null>(null);

  // The database can also go down while the app is open: switch over automatically.
  useEffect(
    () =>
      onDatabaseUnavailable((pending) => {
        setState({ status: "stateless" });
        if (pending) setPendingMessage(pending);
      }),
    [],
  );

  const takePendingMessage = useCallback(() => {
    const message = pendingMessage;
    setPendingMessage(null);
    return message;
  }, [pendingMessage]);

  const value = useMemo(
    () => ({ state, pendingMessage, takePendingMessage }),
    [state, pendingMessage, takePendingMessage],
  );
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}
