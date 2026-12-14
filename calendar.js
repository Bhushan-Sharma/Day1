// Google Calendar helpers. Bookings live only in your Google Calendar (no DB).
import { google } from "googleapis";
import { DateTime } from "luxon";
import fs from "node:fs/promises";

const TZ = process.env.TIMEZONE || "Asia/Kolkata";
// "primary" = the main calendar of the Google account you signed in with (npm run login)
const CALENDAR_ID = process.env.GOOGLE_CALENDAR_ID || "primary";
const TOKEN_PATH = process.env.GOOGLE_TOKEN_FILE || "./token.json";
const OPEN_HOUR = Number(process.env.OPEN_HOUR || 9); // business hours start
const CLOSE_HOUR = Number(process.env.CLOSE_HOUR || 18); // business hours end
const SLOT_MIN = 30;

let calendar;
async function getCalendar() {
  if (calendar) return calendar;
  let token;
  try {
    token = JSON.parse(await fs.readFile(TOKEN_PATH, "utf8"));
  } catch {
    throw new Error("Not signed in to Google yet. Stop the server, run `npm run login`, then `npm start`.");
  }
  calendar = google.calendar({ version: "v3", auth: google.auth.fromJSON(token) });
  return calendar;
}

async function eventsBetween(start, end) {
  const res = await (await getCalendar()).events.list({
    calendarId: CALENDAR_ID,
    timeMin: start.toISO(),
    timeMax: end.toISO(),
    singleEvents: true,
    orderBy: "startTime",
  });
  return (res.data.items || []).filter((e) => e.start?.dateTime); // skip all-day events
}

const fmt = (iso) => DateTime.fromISO(iso, { zone: TZ }).toFormat("ccc dd LLL yyyy, h:mm a");

/** Free 30-min slots on a date (YYYY-MM-DD). */
export async function checkAvailability({ date }) {
  const day = DateTime.fromISO(date, { zone: TZ });
  if (!day.isValid) return { error: `Invalid date: ${date}` };
  const open = day.set({ hour: OPEN_HOUR, minute: 0 });
  const close = day.set({ hour: CLOSE_HOUR, minute: 0 });
  const busy = (await eventsBetween(open, close)).map((e) => [
    DateTime.fromISO(e.start.dateTime),
    DateTime.fromISO(e.end.dateTime),
  ]);
  const now = DateTime.now().setZone(TZ);
  const free = [];
  for (let t = open; t.plus({ minutes: SLOT_MIN }) <= close; t = t.plus({ minutes: SLOT_MIN })) {
    const end = t.plus({ minutes: SLOT_MIN });
    if (t < now) continue;
    if (busy.some(([s, e]) => t < e && end > s)) continue;
    free.push(t.toFormat("HH:mm"));
  }
  return { date, timezone: TZ, business_hours: `${OPEN_HOUR}:00-${CLOSE_HOUR}:00`, free_slots: free };
}

/** Create the appointment as an event in your calendar. */
export async function bookAppointment({ name, contact, purpose, date, time, duration_minutes = 30 }) {
  const start = DateTime.fromISO(`${date}T${time}`, { zone: TZ });
  if (!start.isValid) return { error: `Invalid date/time: ${date} ${time}` };
  if (start < DateTime.now().setZone(TZ)) return { error: "That time is in the past." };
  const end = start.plus({ minutes: duration_minutes });
  if (start.hour < OPEN_HOUR || end > start.set({ hour: CLOSE_HOUR, minute: 0 }))
    return { error: `Outside business hours (${OPEN_HOUR}:00-${CLOSE_HOUR}:00).` };

  // Re-check right before booking so two chats can't take the same slot.
  const clash = await eventsBetween(start, end);
  if (clash.length) return { error: "That slot was just taken. Please pick another." };

  const res = await (await getCalendar()).events.insert({
    calendarId: CALENDAR_ID,
    requestBody: {
      summary: `${purpose} - ${name}`,
      description: `Booked by: ${name}\nContact: ${contact}\nPurpose: ${purpose}\n\n(Booked via AI appointment agent)`,
      start: { dateTime: start.toISO({ includeOffset: false }), timeZone: TZ },
      end: { dateTime: end.toISO({ includeOffset: false }), timeZone: TZ },
    },
  });
  return { booked: true, appointment_id: res.data.id, when: fmt(res.data.start.dateTime), name, purpose };
}

/** List upcoming appointments (optionally filtered by name). */
export async function listAppointments({ name } = {}) {
  const now = DateTime.now().setZone(TZ);
  const events = await eventsBetween(now, now.plus({ days: 30 }));
  return events
    .filter((e) => !name || (e.summary || "").toLowerCase().includes(name.toLowerCase()))
    .map((e) => ({ appointment_id: e.id, title: e.summary, when: fmt(e.start.dateTime) }));
}

/** Cancel (delete) an appointment by id. */
export async function cancelAppointment({ appointment_id }) {
  await (await getCalendar()).events.delete({ calendarId: CALENDAR_ID, eventId: appointment_id });
  return { cancelled: true, appointment_id };
}

export const TIMEZONE = TZ;
