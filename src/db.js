// Storage on Node's built-in SQLite. Conversations, bookings, handoff requests and
// processed webhook ids all live here, so the server process itself holds no state.
import crypto from 'node:crypto';
import { DatabaseSync } from 'node:sqlite';

const SCHEMA = `
CREATE TABLE IF NOT EXISTS messages (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  business      TEXT NOT NULL,
  conversation  TEXT NOT NULL,
  payload       TEXT NOT NULL,
  created_at    INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS messages_by_conversation ON messages(business, conversation, id);

CREATE TABLE IF NOT EXISTS bookings (
  code            TEXT PRIMARY KEY,
  business        TEXT NOT NULL,
  service_id      TEXT NOT NULL,
  provider_id     TEXT NOT NULL,
  date            TEXT NOT NULL,
  start_min       INTEGER NOT NULL,
  end_min         INTEGER NOT NULL,
  block_end_min   INTEGER NOT NULL,
  status          TEXT NOT NULL,          -- held | confirmed | cancelled | completed | no_show
  hold_expires_at INTEGER,                -- epoch ms, only for held
  replaces_code   TEXT,                   -- set when this hold is a reschedule of another booking
  conversation    TEXT NOT NULL,
  channel         TEXT NOT NULL DEFAULT 'web',
  customer_name   TEXT,
  customer_phone  TEXT,
  notes           TEXT,
  price           REAL,
  created_at      INTEGER NOT NULL,
  updated_at      INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS bookings_by_day ON bookings(business, date, provider_id);
CREATE INDEX IF NOT EXISTS bookings_by_phone ON bookings(business, customer_phone);

CREATE TABLE IF NOT EXISTS handoffs (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  business       TEXT NOT NULL,
  conversation   TEXT NOT NULL,
  customer_name  TEXT,
  customer_phone TEXT,
  reason         TEXT NOT NULL,
  status         TEXT NOT NULL DEFAULT 'open',
  created_at     INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS seen_events (
  id         TEXT PRIMARY KEY,
  created_at INTEGER NOT NULL
);
`;

const CODE_ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'; // no 0/O or 1/I/L confusion

export function newCode(prefix = 'RSV') {
  const bytes = crypto.randomBytes(6);
  let out = '';
  for (const b of bytes) out += CODE_ALPHABET[b % CODE_ALPHABET.length];
  return `${prefix}-${out}`;
}

export class Store {
  constructor(file = ':memory:') {
    this.db = new DatabaseSync(file);
    this.db.exec('PRAGMA journal_mode = WAL; PRAGMA busy_timeout = 5000;');
    this.db.exec(SCHEMA);
  }

  /** Run fn inside a write transaction. SQLite serialises writers, so check-then-insert is safe. */
  transaction(fn) {
    this.db.exec('BEGIN IMMEDIATE');
    try {
      const result = fn();
      this.db.exec('COMMIT');
      return result;
    } catch (err) {
      this.db.exec('ROLLBACK');
      throw err;
    }
  }

  // ---- conversation history -------------------------------------------------

  history(business, conversation, limit = 40) {
    const rows = this.db
      .prepare('SELECT payload FROM messages WHERE business = ? AND conversation = ? ORDER BY id DESC LIMIT ?')
      .all(business, conversation, limit);
    const messages = rows.reverse().map((r) => JSON.parse(r.payload));
    // A trimmed history must start at a customer message, never mid tool exchange.
    while (messages.length && messages[0].role !== 'user') messages.shift();
    return messages;
  }

  append(business, conversation, messages) {
    const insert = this.db.prepare('INSERT INTO messages (business, conversation, payload, created_at) VALUES (?, ?, ?, ?)');
    const now = Date.now();
    this.transaction(() => {
      for (const m of messages) insert.run(business, conversation, JSON.stringify(m), now);
    });
  }

  // ---- bookings ---------------------------------------------------------------

  /** Bookings that occupy time on a date: confirmed ones, plus holds that haven't expired. */
  activeOn(business, date, now = Date.now(), { ignoreCode = null } = {}) {
    return this.db
      .prepare(
        `SELECT * FROM bookings
         WHERE business = ? AND date = ?
           AND (status = 'confirmed' OR (status = 'held' AND hold_expires_at > ?))
           AND code IS NOT ?`
      )
      .all(business, date, now, ignoreCode);
  }

  booking(business, code) {
    return this.db.prepare('SELECT * FROM bookings WHERE business = ? AND code = ?').get(business, String(code).toUpperCase());
  }

  insertBooking(row) {
    const now = Date.now();
    const full = { channel: 'web', replaces_code: null, hold_expires_at: null, customer_name: null, customer_phone: null, notes: null, price: null, ...row, created_at: now, updated_at: now };
    const cols = Object.keys(full);
    this.db.prepare(`INSERT INTO bookings (${cols.join(', ')}) VALUES (${cols.map(() => '?').join(', ')})`).run(...cols.map((c) => full[c]));
    return full;
  }

  updateBooking(business, code, changes) {
    const cols = Object.keys(changes);
    this.db
      .prepare(`UPDATE bookings SET ${cols.map((c) => `${c} = ?`).join(', ')}, updated_at = ? WHERE business = ? AND code = ?`)
      .run(...cols.map((c) => changes[c]), Date.now(), business, code);
    return this.booking(business, code);
  }

  releaseHolds(business, conversation) {
    this.db.prepare("UPDATE bookings SET status = 'cancelled', updated_at = ? WHERE business = ? AND conversation = ? AND status = 'held'").run(Date.now(), business, conversation);
  }

  bookingsForPhone(business, phone, fromDate) {
    return this.db
      .prepare("SELECT * FROM bookings WHERE business = ? AND customer_phone = ? AND status = 'confirmed' AND date >= ? ORDER BY date, start_min")
      .all(business, phone, fromDate);
  }

  listBookings(business, { status = null, date = null, phone = null, limit = 200 } = {}) {
    const where = ['business = ?'];
    const args = [business];
    if (status) where.push('status = ?'), args.push(status);
    else where.push("status != 'held'");
    if (date) where.push('date = ?'), args.push(date);
    if (phone) where.push('customer_phone = ?'), args.push(phone);
    args.push(limit);
    return this.db.prepare(`SELECT * FROM bookings WHERE ${where.join(' AND ')} ORDER BY date DESC, start_min DESC LIMIT ?`).all(...args);
  }

  recentBookings(business, limit = 20) {
    return this.db.prepare("SELECT * FROM bookings WHERE business = ? AND status != 'held' ORDER BY updated_at DESC LIMIT ?").all(business, limit);
  }

  // ---- handoffs to a human ----------------------------------------------------

  addHandoff({ business, conversation, customer_name = null, customer_phone = null, reason }) {
    const res = this.db
      .prepare('INSERT INTO handoffs (business, conversation, customer_name, customer_phone, reason, created_at) VALUES (?, ?, ?, ?, ?, ?)')
      .run(business, conversation, customer_name, customer_phone, reason, Date.now());
    return Number(res.lastInsertRowid);
  }

  listHandoffs(business, status = null) {
    if (status) return this.db.prepare('SELECT * FROM handoffs WHERE business = ? AND status = ? ORDER BY id DESC').all(business, status);
    return this.db.prepare('SELECT * FROM handoffs WHERE business = ? ORDER BY id DESC LIMIT 200').all(business);
  }

  setHandoffStatus(business, id, status) {
    this.db.prepare('UPDATE handoffs SET status = ? WHERE business = ? AND id = ?').run(status, business, Number(id));
    return this.db.prepare('SELECT * FROM handoffs WHERE business = ? AND id = ?').get(business, Number(id));
  }

  // ---- webhook de-duplication -------------------------------------------------

  /** True the first time an event id is seen; false for repeats (survives restarts). */
  firstSighting(id) {
    const res = this.db.prepare('INSERT OR IGNORE INTO seen_events (id, created_at) VALUES (?, ?)').run(id, Date.now());
    if (Math.random() < 0.01) this.db.prepare('DELETE FROM seen_events WHERE created_at < ?').run(Date.now() - 7 * 86400000);
    return res.changes === 1;
  }
}
