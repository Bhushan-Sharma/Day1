// The AI agent: Gemini + 4 calendar tools, in a simple function-calling loop.
import { GoogleGenAI } from "@google/genai";
import { DateTime } from "luxon";
import {
  checkAvailability,
  bookAppointment,
  listAppointments,
  cancelAppointment,
  TIMEZONE,
} from "./calendar.js";

const ai = new GoogleGenAI({
  apiKey: process.env.GEMINI_API_KEY,
  // Don't wait on a busy model: give up after 25s and move to the next model (see generate()).
  httpOptions: { timeout: 25000, retryOptions: { attempts: 1 } },
});
const MODEL = process.env.GEMINI_MODEL || "gemini-3.5-flash";
// If a model is busy, rate-limited or retired, try the next one.
const MODELS = [
  ...new Set([MODEL, "gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.7-flash", "gemini-3.8-flash"]),
];

async function generate(history) {
  let lastErr;
  for (const model of MODELS) {
    try {
      return await ai.models.generateContent({
        model,
        contents: history,
        config: {
          systemInstruction: systemPrompt(),
          tools: [{ functionDeclarations: tools }],
        },
      });
    } catch (err) {
      const busy =
        [404, 429, 500, 503, 504].includes(err.status) ||
        /NOT_FOUND|UNAVAILABLE|RESOURCE_EXHAUSTED|DEADLINE_EXCEEDED|high demand|timed? ?out|abort/i.test(err.message);
      if (!busy) throw err;
      console.warn(`[model] ${model} unavailable (${err.status || err.name}), trying next...`);
      lastErr = err;
    }
  }
  throw new Error("All Gemini models are busy right now. Please try again in a minute.", { cause: lastErr });
}

const tools = [
  {
    name: "check_availability",
    description: "Get free 30-minute slots for a given date. Always call this before offering times.",
    parametersJsonSchema: {
      type: "object",
      properties: { date: { type: "string", description: "Date as YYYY-MM-DD" } },
      required: ["date"],
      additionalProperties: false,
    },
  },
  {
    name: "book_appointment",
    description: "Book an appointment in the calendar. Only call after the user has confirmed all details.",
    parametersJsonSchema: {
      type: "object",
      properties: {
        name: { type: "string", description: "Full name of the person booking" },
        contact: { type: "string", description: "Phone or email" },
        purpose: { type: "string", description: "What the appointment is for" },
        date: { type: "string", description: "YYYY-MM-DD" },
        time: { type: "string", description: "Start time, 24h HH:mm" },
        duration_minutes: { type: "integer", description: "Defaults to 30" },
      },
      required: ["name", "contact", "purpose", "date", "time"],
      additionalProperties: false,
    },
  },
  {
    name: "list_appointments",
    description: "List upcoming appointments in the next 30 days, optionally filtered by the booker's name.",
    parametersJsonSchema: {
      type: "object",
      properties: { name: { type: "string" } },
      additionalProperties: false,
    },
  },
  {
    name: "cancel_appointment",
    description: "Cancel an appointment by its appointment_id (get it from list_appointments). Confirm with the user first.",
    parametersJsonSchema: {
      type: "object",
      properties: { appointment_id: { type: "string" } },
      required: ["appointment_id"],
      additionalProperties: false,
    },
  },
];

const handlers = {
  check_availability: checkAvailability,
  book_appointment: bookAppointment,
  list_appointments: listAppointments,
  cancel_appointment: cancelAppointment,
};

function systemPrompt() {
  const now = DateTime.now().setZone(TIMEZONE).toFormat("cccc, dd LLLL yyyy, h:mm a");
  return `You are a friendly appointment scheduling assistant. Keep every reply to 1-2 short sentences.

To book, ask these questions ONE AT A TIME, in this order. Skip any the user already answered.
1. "What's your name?"
2. "What's your phone number or email?"
3. "What is the appointment for?"  (options: Consultation | Follow-up | Demo | Other)
   If they pick Other, ask "Please type the purpose." with NO options.
4. "Which date works for you?"  (options: Today | Tomorrow | Day after tomorrow | Other date)
   If they pick Other date, ask "Please type the date (e.g. 20 Dec)." with NO options.
5. Call check_availability for that date, then ask "Which time?" with the free slots as options
   (at most 8, formatted like 10:00 AM, plus "Another date"). If none are free, say so and ask for another date.
6. Show a summary: "<purpose> for <name> on <date> at <time>. Confirm?"  (options: Yes, book it | Change something)
   If they pick Change something, ask what to change (options: Name | Contact | Purpose | Date | Time).
7. On yes, call book_appointment, then reply "Booked! ✅ <purpose> on <date> at <time>. See you then!"
   (options: Book another | View my appointments)

Questions that need typed info (name, contact, typed purpose/date) must have NO OPTIONS line.
Every other question must have an OPTIONS line.

VIEW appointments:
1. Ask "What's your name?" (typed, no options).
2. Use list_appointments and list each booking on its own line, like "📅 Consultation - Tue 15 Dec, 9:00 AM".
   If there are none, say "You don't have any upcoming appointments."
3. Do NOT ask whether they want to cancel or change anything. End with:
   OPTIONS: Book another | Cancel an appointment | Done

CANCEL an appointment (only when the user asks to cancel):
1. Ask "What's your name?" (typed, no options).
2. Use list_appointments and ask "Which appointment would you like to cancel?" with each booking as an
   option (e.g. "Consultation - 15 Dec, 9:00 AM") plus "Keep all".
3. Confirm: "Cancel your Consultation on 15 Dec at 9:00 AM?"  (options: Yes, cancel | No, keep it)
4. On yes, use cancel_appointment, then say "Done, your appointment is cancelled."
   (options: Book another | View my appointments)

If the user picks "Done", say "Thanks! Have a great day 👋" (options: Book an appointment | View my appointments).

Never show appointment IDs to the user. They are only for your own use with cancel_appointment.

If a tool returns an error, explain it in plain, friendly words and offer a next step as options.
Examples: a slot was taken -> offer other times; past or invalid date -> ask for another date;
temporary_problem -> "Sorry, I couldn't reach the calendar just now." (options: Try again | Start over).
Never mention tools, APIs, codes, files, servers or technical details.
Describe bookings by purpose, date and time instead.

When you offer choices, put them on the LAST line exactly like this:
OPTIONS: choice 1 | choice 2 | choice 3
The chat shows them as buttons. Write nothing after that line.

Resolve relative dates ("tomorrow", "next Monday") yourself.
Current date and time: ${now} (${TIMEZONE}). All times are in ${TIMEZONE}.`;
}

/** Runs one user turn. `history` is the conversation array (mutated in place). Returns reply text. */
export async function chat(history, userText) {
  if (!process.env.GEMINI_API_KEY)
    throw new Error("GEMINI_API_KEY is missing. Add it to the .env file in the project folder and restart the server.");
  history.push({ role: "user", parts: [{ text: userText }] });

  for (let i = 0; i < 10; i++) {
    const response = await generate(history);

    const content = response.candidates?.[0]?.content;
    if (!content) return "Sorry, I couldn't answer that. Please try again.";
    history.push(content); // keep the model turn exactly as returned

    const calls = response.functionCalls || [];
    if (!calls.length) return response.text || "";

    const parts = [];
    for (const call of calls) {
      let result;
      try {
        result = await handlers[call.name](call.args || {});
        console.log(`[tool] ${call.name}`, call.args, "->", JSON.stringify(result).slice(0, 200));
      } catch (err) {
        // Don't hand technical details to the bot; it would repeat them to the customer.
        result = { error: "temporary_problem", note: "The calendar could not be reached. Apologise briefly and offer to try again." };
        console.error(`[tool] ${call.name} failed:`, err.message);
      }
      // Gemini expects an object; wrap arrays (e.g. list_appointments)
      const response = Array.isArray(result) ? { appointments: result } : result;
      parts.push({ functionResponse: { id: call.id, name: call.name, response } });
    }
    history.push({ role: "user", parts });
  }
  return "Sorry, I got a bit stuck there. Could you try that again?";
}
