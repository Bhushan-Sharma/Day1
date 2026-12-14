import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ChatRoute } from "./ChatPage";

const CID = "11111111-1111-1111-1111-111111111111";
const now = "2026-12-11T10:00:00Z";
const msg = (id: string, role: "user" | "assistant", content: string, status = "complete") => ({
  id, conversation_id: CID, role, content, status, blocks: null, created_at: now,
});

function sseResponse(events: [string, unknown][]) {
  const body = events.map(([e, d]) => `event: ${e}\ndata: ${JSON.stringify(d)}\n\n`).join("");
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

function renderAt(path: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/" element={<ChatRoute />} />
          <Route path="/c/:conversationId" element={<ChatRoute />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("ChatPage", () => {
  it("streams a reply and renders it as Markdown", async () => {
    const stored: unknown[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: Request | string) => {
        const req = typeof input === "string" ? new Request(new URL(input, "http://localhost")) : input;
        const path = new URL(req.url).pathname;
        if (req.method === "GET" && path.endsWith("/messages")) return json(200, stored);
        if (req.method === "POST" && path.endsWith("/messages")) {
          const user = msg("u1", "user", "Plan my day");
          const reply = msg("a1", "assistant", "**Morning:** walk");
          stored.push(user, reply);
          return sseResponse([
            ["user_message", { message: user }],
            ["status", { stage: "answering", domain: "general" }],
            ["delta", { text: "**Morning:**" }],
            ["delta", { text: " walk" }],
            ["assistant_message", { message: reply }],
            ["done", {}],
          ]);
        }
        return json(200, { items: [], next_before: null });
      }),
    );

    renderAt(`/c/${CID}`);
    await userEvent.type(await screen.findByLabelText("Message"), "Plan my day{Enter}");

    expect(await screen.findByText("Plan my day")).toBeInTheDocument();
    const bold = await screen.findByText("Morning:");
    expect(bold.tagName).toBe("STRONG");
    expect(screen.getByLabelText("Message")).toHaveValue("");
  });

  it("shows the server's error and restores the text when rate limited", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: Request | string) => {
        const req = typeof input === "string" ? new Request(new URL(input, "http://localhost")) : input;
        if (req.method === "POST") {
          return json(429, { code: "rate_limited", detail: "You're sending messages too quickly." });
        }
        return json(200, []);
      }),
    );

    renderAt(`/c/${CID}`);
    await userEvent.type(await screen.findByLabelText("Message"), "hello{Enter}");

    expect(await screen.findByRole("alert")).toHaveTextContent("too quickly");
    await waitFor(() => expect(screen.getByLabelText("Message")).toHaveValue("hello"));
  });

  it("marks failed replies", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => json(200, [msg("u1", "user", "hi"), msg("a1", "assistant", "", "error")])),
    );
    renderAt(`/c/${CID}`);
    expect(await screen.findByText("This reply could not be generated.")).toBeInTheDocument();
  });
});

describe("tool activity", () => {
  it("shows the running tool's label while streaming and a provenance chip afterwards", async () => {
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    const user = msg("u1", "user", "time in Tokyo?");
    const reply = {
      ...msg("a1", "assistant", "It's 5:30 PM."),
      blocks: [
        {
          type: "tool_activity",
          items: [
            {
              tool: "get_current_time", label: "Checking the current time", ok: true,
              error_code: null, source: "System clock", retrieved_at: now, cached: false,
              is_mock: false, execution_id: "e1",
            },
          ],
        },
      ],
    };
    const stored: unknown[] = [];
    const encoder = new TextEncoder();
    const frame = (e: string, d: unknown) => encoder.encode(`event: ${e}\ndata: ${JSON.stringify(d)}\n\n`);
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: Request | string) => {
        const req = typeof input === "string" ? new Request(new URL(input, "http://localhost")) : input;
        if (req.method === "GET") return json(200, stored);
        const body = new ReadableStream({
          async start(controller) {
            controller.enqueue(frame("user_message", { message: user }));
            controller.enqueue(
              frame("status", { stage: "using_tool", tool: "get_current_time", label: "Checking the current time" }),
            );
            await gate;
            stored.push(user, reply);
            controller.enqueue(frame("assistant_message", { message: reply }));
            controller.enqueue(frame("done", {}));
            controller.close();
          },
        });
        return new Response(body, { headers: { "Content-Type": "text/event-stream" } });
      }),
    );

    renderAt(`/c/${CID}`);
    await userEvent.type(await screen.findByLabelText("Message"), "time in Tokyo?{Enter}");
    expect(await screen.findByRole("status")).toHaveTextContent("Checking the current time");

    release();
    const chips = await screen.findByRole("list", { name: "Tools used" });
    expect(chips).toHaveTextContent("Checking the current time");
    expect(screen.getByText("It's 5:30 PM.")).toBeInTheDocument();
  });
});

describe("data cards", () => {
  it("renders stored weather, exchange-rate and news cards with their source", async () => {
    const meta = { source: "Open-Meteo", retrieved_at: now, is_mock: false };
    const reply = {
      ...msg("a1", "assistant", "Overcast and 18.8°C."),
      blocks: [
        {
          type: "weather", ...meta,
          location: { name: "Chandigarh", region: "Chandigarh", country: "India", timezone: "Asia/Kolkata" },
          current: {
            observed_at: "2026-12-11T14:00", temperature_c: 18.8, feels_like_c: 18.9, humidity_pct: 74,
            precipitation_mm: 0, wind_kmh: 8.4, condition: "Overcast",
          },
          daily: [{ date: "2026-12-11", condition: "Rain showers", max_c: 19.2, min_c: 13.6, precipitation_probability_pct: 96 }],
          other_matches: [],
        },
        {
          type: "exchange_rate", ...meta, source: "European Central Bank via Frankfurter",
          base: "USD", amount: 250, rate_date: "2026-12-10", rates: { INR: 92.78 }, converted: { INR: 23195 },
          note: "Reference rates.",
        },
        {
          type: "news", ...meta, source: "GNews", query: "ISRO", category: null,
          articles: [
            { title: "ISRO launches satellite", description: null, url: "https://example.com/a", source: "Example", published_at: null },
            { title: "Sneaky", description: null, url: "javascript:alert(1)", source: null, published_at: null },
          ],
        },
      ],
    };
    vi.stubGlobal("fetch", vi.fn(async () => json(200, [msg("u1", "user", "hi"), reply])));
    renderAt(`/c/${CID}`);

    const weather = await screen.findByRole("region", { name: "Weather in Chandigarh, India" });
    expect(weather).toHaveTextContent("18.8°C");
    expect(weather).toHaveTextContent("Open-Meteo");
    expect(weather).toHaveTextContent("observed 14:00 local time");

    const fx = screen.getByRole("region", { name: "Exchange rates from USD" });
    expect(fx).toHaveTextContent("250 USD = 23,195 INR");
    expect(fx).toHaveTextContent("Rates dated 2026-12-10");

    const link = screen.getByRole("link", { name: "ISRO launches satellite" });
    expect(link).toHaveAttribute("rel", "noopener noreferrer nofollow ugc");
    expect(screen.queryByRole("link", { name: "Sneaky" })).toBeNull();
  });
});

describe("action proposals", () => {
  const proposal = (status = "pending") => ({
    type: "action_proposal", proposal_id: "p1", tool: "book_restaurant_table", side_effect: "write", status,
    summary: { title: "Book a table at Pal Dhaba", details: [{ label: "Guests", value: "2" }], total: null, warnings: [] },
    args_hash: "a".repeat(64), expires_at: "2099-01-01T00:00:00Z", is_mock: true, outcome_message: null,
  });

  it("confirms with the card's hash and then shows the outcome", async () => {
    let confirmed = false;
    let sentBody: unknown;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: Request | string) => {
        const req = typeof input === "string" ? new Request(new URL(input, "http://localhost")) : input;
        const path = new URL(req.url).pathname;
        if (path === "/api/v1/actions/p1/confirm") {
          sentBody = await req.json();
          confirmed = true;
          return json(200, { id: "p1", status: "succeeded" });
        }
        if (path.endsWith("/messages")) {
          const reply = { ...msg("a1", "assistant", "Please confirm."), blocks: [proposal(confirmed ? "succeeded" : "pending")] };
          const outcome = {
            ...msg("a2", "assistant", "**Book a table**: booked"),
            blocks: [{ type: "action_result", proposal_id: "p1", status: "succeeded", title: "Book a table at Pal Dhaba",
              message: "Table for 2 is booked.", reference: "MOCK-ABC123", is_mock: true }],
          };
          return json(200, confirmed ? [msg("u1", "user", "book"), reply, outcome] : [msg("u1", "user", "book"), reply]);
        }
        return json(200, { items: [], next_before: null });
      }),
    );

    renderAt(`/c/${CID}`);
    const card = await screen.findByRole("region", { name: "Book a table at Pal Dhaba" });
    expect(card).toHaveTextContent("Waiting for your confirmation");
    expect(card).toHaveTextContent("Test integration");
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));

    expect(await screen.findByText("MOCK-ABC123")).toBeInTheDocument();
    expect(sentBody).toEqual({ args_hash: "a".repeat(64), confirm_total: null });
    await waitFor(() => expect(screen.queryByRole("button", { name: "Confirm" })).toBeNull());
  });

  it("requires ticking the amount for payments", async () => {
    const pay = { ...proposal(), side_effect: "financial", summary: { ...proposal().summary, title: "Pay deposit", total: "INR 2,400.00" } };
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: Request | string) => {
        const req = typeof input === "string" ? new Request(new URL(input, "http://localhost")) : input;
        if (new URL(req.url).pathname.endsWith("/messages")) return json(200, [{ ...msg("a1", "assistant", "Pay?"), blocks: [pay] }]);
        return json(200, { items: [], next_before: null });
      }),
    );
    renderAt(`/c/${CID}`);
    const confirm = await screen.findByRole("button", { name: "Confirm" });
    expect(confirm).toBeDisabled();
    await userEvent.click(screen.getByLabelText("I agree to pay INR 2,400.00"));
    expect(confirm).toBeEnabled();
  });
});

describe("restaurant card", () => {
  it("lists restaurants with safe contact links and the data caveat", async () => {
    const block = {
      type: "restaurants", source: "OpenStreetMap contributors", retrieved_at: now, is_mock: false,
      near: "Chandigarh, India", radius_km: 3, cuisine: null, data_source: "OpenStreetMap (Overpass)",
      note: "Community-maintained OpenStreetMap data.",
      restaurants: [
        { id: "osm:node/1", name: "Virgin Courtyard", cuisines: ["italian"], address: "Madhya Marg", distance_km: 1.2,
          opening_hours: "Mo-Su 11:30-23:30", phone: "08699 000999", website: "https://virgincourtyard.in",
          reservation: "recommended", map_url: "https://www.openstreetmap.org/node/1" },
        { id: "osm:node/2", name: "Sneaky", cuisines: [], address: null, distance_km: 2, opening_hours: null,
          phone: null, website: "javascript:alert(1)", reservation: null, map_url: null },
      ],
    };
    vi.stubGlobal("fetch", vi.fn(async () => json(200, [{ ...msg("a1", "assistant", "Two places."), blocks: [block] }])));
    renderAt(`/c/${CID}`);
    const card = await screen.findByRole("region", { name: "Restaurants near Chandigarh, India" });
    expect(card).toHaveTextContent("Virgin Courtyard");
    expect(card).toHaveTextContent("Hours: Mo-Su 11:30-23:30");
    expect(card).toHaveTextContent("Community-maintained OpenStreetMap data.");
    expect(screen.getByRole("link", { name: "08699 000999" })).toHaveAttribute("href", "tel:08699000999");
    expect(screen.getAllByRole("link", { name: "Website" })).toHaveLength(1);
  });
});

describe("healthcare and web cards", () => {
  it("shows clinics with specialty match, emergency flag and the safety note", async () => {
    const health = {
      type: "healthcare_places", source: "OpenStreetMap contributors", retrieved_at: now, is_mock: false,
      near: "Chandigarh, India", kind: "any", specialty: "dermatology", radius_km: 5,
      data_source: "OpenStreetMap (Nominatim)", note: "Call ahead; in an emergency call 112.",
      places: [
        { id: "osm:node/2", name: "Skin Care Clinic", kind: "clinic", specialities: ["dermatology"], matches_specialty: true,
          address: null, distance_km: 0.8, opening_hours: null, phone: "0172 555", website: null, emergency: null, map_url: null },
        { id: "osm:way/1", name: "PGIMER", kind: "hospital", specialities: [], matches_specialty: false,
          address: "Sector 12", distance_km: 3.6, opening_hours: null, phone: null, website: null, emergency: true, map_url: null },
      ],
    };
    const web = {
      type: "web_results", source: "Web search", retrieved_at: now, is_mock: false, query: "q",
      data_source: "Wikipedia", live_web: false, note: "Encyclopedia results.",
      results: [{ title: "Ranji Trophy", url: "https://en.wikipedia.org/wiki/Ranji_Trophy", snippet: "Cricket.", published: null }],
    };
    vi.stubGlobal("fetch", vi.fn(async () => json(200, [{ ...msg("a1", "assistant", "Here."), blocks: [health, web] }])));
    renderAt(`/c/${CID}`);
    const card = await screen.findByRole("region", { name: "dermatology care near Chandigarh, India" });
    expect(card).toHaveTextContent("Skin Care Clinic");
    expect(card).toHaveTextContent("Hospital · Emergency department · Sector 12");
    expect(card).toHaveTextContent("in an emergency call 112");
    expect(screen.getByRole("region", { name: "Encyclopedia results" })).toHaveTextContent("Cricket.");
    expect(screen.getByRole("link", { name: "Ranji Trophy" })).toHaveAttribute("href", "https://en.wikipedia.org/wiki/Ranji_Trophy");
  });
});
