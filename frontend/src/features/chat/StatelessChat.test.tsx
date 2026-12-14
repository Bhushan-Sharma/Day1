import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppShell, RequireSession } from "../../app/AppShell";
import { SessionProvider } from "../session/SessionProvider";
import { ChatRoute } from "./ChatPage";

const CID = "11111111-1111-1111-1111-111111111111";
const now = "2026-12-11T10:00:00Z";
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const dbDown = () =>
  json(503, { code: "database_unavailable", status: 503, title: "Database unavailable", detail: "Saved chats are temporarily unavailable." });
function sse(events: [string, unknown][]) {
  const body = events.map(([e, d]) => `event: ${e}\ndata: ${JSON.stringify(d)}\n\n`).join("");
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}
const reply = (content: string) => ({
  message: { id: crypto.randomUUID(), conversation_id: null, role: "assistant", content, status: "complete", blocks: null, created_at: now },
  saved: false,
});

function renderApp(path = "/") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <SessionProvider>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route element={<RequireSession />}>
              <Route element={<AppShell />}>
                <Route index element={<ChatRoute />} />
                <Route path="/c/:conversationId" element={<ChatRoute />} />
              </Route>
            </Route>
          </Routes>
        </MemoryRouter>
      </SessionProvider>
    </QueryClientProvider>,
  );
}

const toRequest = (input: Request | string | URL, init?: RequestInit) =>
  input instanceof Request ? input : new Request(new URL(String(input), "http://localhost"), init);

beforeEach(() => sessionStorage.clear());
afterEach(() => vi.unstubAllGlobals());

describe("without the database", () => {
  it("starts in no-history mode and sends the whole conversation each time", async () => {
    const bodies: { messages: { role: string; content: string }[] }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: Request | string | URL, init?: RequestInit) => {
        const req = toRequest(input, init);
        const path = new URL(req.url).pathname;
        if (path === "/api/v1/session") return dbDown();
        if (path === "/api/v1/chat/stateless") {
          bodies.push(await req.json());
          return sse([["delta", { text: "Hi!" }], ["assistant_message", reply(`Answer ${bodies.length}`)], ["done", {}]]);
        }
        return json(404, {});
      }),
    );

    renderApp();
    expect(await screen.findByText(/Saved chats are unavailable right now/)).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText("Message"), "Hello{Enter}");
    expect(await screen.findByText("Answer 1")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Message"), "And then?{Enter}");
    expect(await screen.findByText("Answer 2")).toBeInTheDocument();

    expect(bodies[1]!.messages.map((m) => [m.role, m.content])).toEqual([
      ["user", "Hello"],
      ["assistant", "Answer 1"],
      ["user", "And then?"],
    ]);
    expect(JSON.parse(sessionStorage.getItem("uap:stateless-chat")!)).toHaveLength(4);
  });

  it("switches over mid-use and still answers the message that failed", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: Request | string | URL, init?: RequestInit) => {
        const req = toRequest(input, init);
        const path = new URL(req.url).pathname;
        if (path === "/api/v1/session") return json(201, { user: { id: "u", name: null, timezone: "UTC", locale: "en" }, created: true });
        if (path === "/api/v1/conversations" && req.method === "GET") return json(200, { items: [], next_before: null });
        if (path === `/api/v1/conversations/${CID}/messages` && req.method === "GET") return json(200, []);
        if (path === `/api/v1/conversations/${CID}/messages`) return dbDown();
        if (path === "/api/v1/chat/stateless") {
          const body = await req.json();
          return sse([["assistant_message", reply(`Got: ${body.messages.at(-1).content}`)], ["done", {}]]);
        }
        return json(404, {});
      }),
    );

    renderApp(`/c/${CID}`);
    await userEvent.type(await screen.findByLabelText("Message"), "Weather in Pune?{Enter}");

    expect(await screen.findByText(/Saved chats are unavailable right now/)).toBeInTheDocument();
    expect(await screen.findByText("Got: Weather in Pune?")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByLabelText("Message")).toHaveValue(""));
  });
});
