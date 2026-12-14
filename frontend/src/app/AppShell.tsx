import { useContext, useState } from "react";
import { NavLink, Outlet, useNavigate, useParams } from "react-router-dom";
import { Button, Spinner } from "../components/ui";
import {
  useConversations,
  useDeleteConversation,
  useRenameConversation,
} from "../features/conversations/queries";
import { StatelessChat } from "../features/chat/StatelessChat";
import { SessionContext } from "../features/session/SessionProvider";

/** Waits for the guest session; shows a retry if the backend is unreachable. */
export function RequireSession() {
  const session = useContext(SessionContext).state;
  if (session.status === "stateless") return <StatelessChat />;
  if (session.status === "loading") {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Spinner label="Starting" />
      </div>
    );
  }
  if (session.status === "error") {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-3 text-slate-600">
        <p>Can't reach the server right now.</p>
        <Button onClick={() => window.location.reload()}>Try again</Button>
      </div>
    );
  }
  return <Outlet />;
}

export function AppShell() {
  const [open, setOpen] = useState(false);
  return (
    <div className="flex h-dvh">
      <aside
        className={`${open ? "flex" : "hidden"} fixed inset-y-0 left-0 z-20 w-72 flex-col border-r border-slate-200 bg-white md:static md:flex`}
      >
        <Sidebar onNavigate={() => setOpen(false)} />
      </aside>
      {open && (
        <button
          aria-label="Close menu"
          className="fixed inset-0 z-10 bg-slate-900/20 md:hidden"
          onClick={() => setOpen(false)}
        />
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-2 border-b border-slate-200 px-3 py-2 md:hidden">
          <Button variant="ghost" aria-label="Open menu" onClick={() => setOpen(true)}>
            ☰
          </Button>
          <span className="text-sm font-semibold text-indigo-600">Universal Agent</span>
        </header>
        <main className="min-h-0 flex-1">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

function Sidebar({ onNavigate }: { onNavigate: () => void }) {
  const navigate = useNavigate();
  const { conversationId } = useParams();
  const conversations = useConversations();
  const rename = useRenameConversation();
  const remove = useDeleteConversation();

  const onRename = (id: string, current: string | null) => {
    const title = window.prompt("Rename conversation", current ?? "")?.trim();
    if (title) rename.mutate({ id, title });
  };
  const onDelete = (id: string) => {
    if (!window.confirm("Delete this conversation?")) return;
    remove.mutate(id, {
      onSuccess: () => {
        if (id === conversationId) navigate("/");
      },
    });
  };

  return (
    <>
      <div className="space-y-3 p-3">
        <p className="px-2 pt-1 text-sm font-semibold text-indigo-600">Universal Agent</p>
        <Button
          className="w-full"
          onClick={() => {
            navigate("/");
            onNavigate();
          }}
        >
          + New chat
        </Button>
      </div>
      <nav className="flex-1 overflow-y-auto px-3 pb-3" aria-label="Conversations">
        {conversations.isLoading && <Spinner label="Loading chats" />}
        {conversations.data?.length === 0 && (
          <p className="px-2 text-sm text-slate-400">No conversations yet.</p>
        )}
        <ul className="space-y-0.5">
          {conversations.data?.map((c) => (
            <li key={c.id} className="group relative">
              <NavLink
                to={`/c/${c.id}`}
                onClick={onNavigate}
                className={({ isActive }) =>
                  `block truncate rounded-md py-2 pr-16 pl-3 text-sm ${isActive ? "bg-indigo-50 font-medium text-indigo-700" : "text-slate-700 hover:bg-slate-100"}`
                }
              >
                {c.title ?? "New chat"}
              </NavLink>
              {/* Always visible on touch screens; faded (not removed) on desktop until hover or
                  keyboard focus, so screen readers and keyboards can still reach them. */}
              <div className="absolute top-1/2 right-1 flex -translate-y-1/2 gap-0.5 opacity-100 transition-opacity md:opacity-0 md:group-focus-within:opacity-100 md:group-hover:opacity-100">
                <button
                  className="rounded px-1.5 py-0.5 text-xs text-slate-500 hover:bg-slate-200"
                  aria-label={`Rename ${c.title ?? "chat"}`}
                  onClick={() => onRename(c.id, c.title)}
                >
                  ✎
                </button>
                <button
                  className="rounded px-1.5 py-0.5 text-xs text-slate-500 hover:bg-red-100 hover:text-red-700"
                  aria-label={`Delete ${c.title ?? "chat"}`}
                  onClick={() => onDelete(c.id)}
                >
                  🗑
                </button>
              </div>
            </li>
          ))}
        </ul>
      </nav>
      <p className="border-t border-slate-200 p-3 text-xs text-slate-400">
        No account needed. Chats are saved in this browser's session.
      </p>
    </>
  );
}
