import "dotenv/config";
import express from "express";
import crypto from "node:crypto";
import { chat } from "./agent.js";

const app = express();
app.use(express.json());
// Allow the chat page to call the API even when opened directly as a file (testing only).
app.use((req, res, next) => {
  res.set("Access-Control-Allow-Origin", "*");
  res.set("Access-Control-Allow-Headers", "Content-Type");
  if (req.method === "OPTIONS") return res.sendStatus(204);
  next();
});
app.use(express.static("public"));

// Chat history per browser session, in memory only (lost on restart - fine for testing).
const sessions = new Map();

app.post("/api/chat", async (req, res) => {
  const { message } = req.body;
  const sessionId = req.body.sessionId || crypto.randomUUID();
  if (!message) return res.status(400).json({ sessionId, error: "Please type a message." });
  if (!sessions.has(sessionId)) sessions.set(sessionId, []);
  const history = sessions.get(sessionId);
  const before = history.length;

  try {
    const raw = await chat(history, message);
    // Split a trailing "OPTIONS: a | b | c" line into clickable buttons.
    const match = raw.match(/\n?\s*OPTIONS:\s*(.+)\s*$/i);
    const options = match ? match[1].split("|").map((o) => o.trim()).filter(Boolean) : [];
    const reply = (match ? raw.slice(0, match.index).trim() : raw.trim()) || FALLBACK_REPLY;
    // Show the reply in red if a calendar step failed during this turn.
    const isError = history
      .slice(before)
      .some((c) => c.parts?.some((p) => p.functionResponse?.response?.error === "temporary_problem"));
    res.json({ sessionId, reply, options, isError });
  } catch (err) {
    console.error("[chat error]", err); // full details stay in the server log for you
    history.length = before; // forget the failed turn so "Try again" starts clean
    res.status(500).json({ sessionId, error: friendlyError(err), retry: true });
  }
});

const FALLBACK_REPLY = "Sorry, I didn't catch that. Could you say it again?";

// What the customer sees. Technical details are only written to the server log.
function friendlyError(err) {
  const msg = `${err?.message || ""} ${err?.cause?.message || ""}`;
  if (/busy|high demand|UNAVAILABLE|RESOURCE_EXHAUSTED|DEADLINE_EXCEEDED|429|503|504|timed? ?out/i.test(msg))
    return "We're a little busy right now. Please try again in a moment.";
  if (/ENOTFOUND|ECONNRESET|ECONNREFUSED|fetch failed|network/i.test(msg))
    return "We're having trouble connecting. Please try again in a moment.";
  return "Sorry, something went wrong on our side. Please try again, or come back a bit later.";
}

const port = process.env.PORT || 3000;
app.listen(port, () => console.log(`Appointment agent running at http://localhost:${port}`));
