// Business profiles: one JSON file per business in businesses/. Files are re-read when they
// change on disk, so edits go live on the next message without a restart.
import fs from 'node:fs';
import path from 'node:path';
import { WEEKDAYS, isDate, toMinutes } from './time.js';

const DEFAULTS = {
  assistant_name: 'Ava',
  timezone: 'Asia/Kolkata',
  currency: 'INR',
  words: { provider: 'staff member', customer: 'customer', booking: 'appointment' },
  booking: { slot_step_minutes: 30, min_notice_minutes: 60, max_days_ahead: 30, cancel_policy: '' },
  closed_dates: [],
  faq: [],
  safety: { no_medical_advice: false, escalations: [] },
  channels: {},
  theme: { accent: '#4f46e5' },
  notes_for_assistant: '',
};

/** Fill defaults and check a profile. Returns {business} or {errors: [...]}. */
export function normalise(raw) {
  const errors = [];
  const b = {
    ...DEFAULTS,
    ...raw,
    words: { ...DEFAULTS.words, ...(raw.words || {}) },
    booking: { ...DEFAULTS.booking, ...(raw.booking || {}) },
    safety: { ...DEFAULTS.safety, ...(raw.safety || {}) },
    theme: { ...DEFAULTS.theme, ...(raw.theme || {}) },
    contact: raw.contact || {},
  };

  if (!/^[a-z0-9][a-z0-9-]{1,40}$/.test(b.key || '')) errors.push('"key" must be 2-41 lowercase letters, digits or dashes');
  if (!b.name) errors.push('"name" is required');
  try {
    new Intl.DateTimeFormat('en', { timeZone: b.timezone });
  } catch {
    errors.push(`unknown timezone "${b.timezone}"`);
  }
  for (const field of ['slot_step_minutes', 'min_notice_minutes', 'max_days_ahead']) {
    if (!Number.isInteger(b.booking[field]) || b.booking[field] < 0) errors.push(`booking.${field} must be a whole number`);
  }
  if (b.booking.slot_step_minutes < 5) errors.push('booking.slot_step_minutes must be at least 5');
  for (const d of b.closed_dates) if (!isDate(d)) errors.push(`closed date "${d}" is not YYYY-MM-DD`);

  if (!Array.isArray(b.providers) || b.providers.length === 0) errors.push('at least one provider is required');
  const providerIds = new Set();
  for (const p of b.providers || []) {
    if (!p.id || !p.name) errors.push('every provider needs an "id" and a "name"');
    if (providerIds.has(p.id)) errors.push(`duplicate provider id "${p.id}"`);
    providerIds.add(p.id);
    for (const [day, shifts] of Object.entries(p.hours || {})) {
      if (!WEEKDAYS.includes(day)) errors.push(`provider ${p.id}: "${day}" is not one of ${WEEKDAYS.join(', ')}`);
      for (const shift of shifts) {
        try {
          if (toMinutes(shift[0]) >= toMinutes(shift[1])) errors.push(`provider ${p.id}: shift ${shift.join('-')} ends before it starts`);
        } catch (err) {
          errors.push(`provider ${p.id}: ${err.message}`);
        }
      }
    }
    for (const d of p.time_off || []) if (!isDate(d)) errors.push(`provider ${p.id}: time off "${d}" is not YYYY-MM-DD`);
    if (p.capacity !== undefined && (!Number.isInteger(p.capacity) || p.capacity < 1)) errors.push(`provider ${p.id}: capacity must be 1 or more`);
  }

  if (!Array.isArray(b.services) || b.services.length === 0) errors.push('at least one service is required');
  const serviceIds = new Set();
  for (const s of b.services || []) {
    if (!s.id || !s.name) errors.push('every service needs an "id" and a "name"');
    if (serviceIds.has(s.id)) errors.push(`duplicate service id "${s.id}"`);
    serviceIds.add(s.id);
    if (!Number.isInteger(s.minutes) || s.minutes < 5) errors.push(`service ${s.id}: "minutes" must be a whole number of at least 5`);
    if (s.price !== undefined && (typeof s.price !== 'number' || s.price < 0)) errors.push(`service ${s.id}: price must be a number`);
    for (const pid of s.providers || []) if (!providerIds.has(pid)) errors.push(`service ${s.id}: unknown provider "${pid}"`);
  }

  for (const rule of b.safety.escalations || []) {
    if (!Array.isArray(rule.keywords) || !rule.keywords.length || !rule.reply) errors.push('each safety escalation needs "keywords" and a "reply"');
  }

  return errors.length ? { errors } : { business: b };
}

export class BusinessRegistry {
  constructor(dir, { log = console } = {}) {
    this.dir = dir;
    this.log = log;
    this.cache = new Map(); // file -> {mtimeMs, business|null}
  }

  refresh() {
    const files = fs.existsSync(this.dir) ? fs.readdirSync(this.dir).filter((f) => f.endsWith('.json')) : [];
    const seen = new Set();
    for (const file of files) {
      const full = path.join(this.dir, file);
      seen.add(full);
      const mtimeMs = fs.statSync(full).mtimeMs;
      if (this.cache.get(full)?.mtimeMs === mtimeMs) continue;
      let business = null;
      try {
        const result = normalise(JSON.parse(fs.readFileSync(full, 'utf8')));
        if (result.errors) this.log.error(`[business] ${file} skipped:\n  - ${result.errors.join('\n  - ')}`);
        else business = result.business;
      } catch (err) {
        this.log.error(`[business] ${file} skipped: ${err.message}`);
      }
      this.cache.set(full, { mtimeMs, business });
    }
    for (const full of this.cache.keys()) if (!seen.has(full)) this.cache.delete(full);
  }

  all() {
    this.refresh();
    const list = [...this.cache.values()].map((e) => e.business).filter(Boolean);
    const byKey = new Map();
    for (const b of list) {
      if (byKey.has(b.key)) this.log.error(`[business] duplicate key "${b.key}", keeping the first file`);
      else byKey.set(b.key, b);
    }
    return [...byKey.values()];
  }

  get(key) {
    return this.all().find((b) => b.key === key) || null;
  }

  byWhatsAppNumber(phoneNumberId) {
    return this.all().find((b) => String(b.channels?.whatsapp_phone_id || '') === String(phoneNumberId)) || null;
  }
}

/** A registry backed by in-memory objects, for tests and embedding. */
export function staticRegistry(profiles) {
  const businesses = profiles.map((p) => {
    const r = normalise(p);
    if (r.errors) throw new Error(r.errors.join('; '));
    return r.business;
  });
  return {
    all: () => businesses,
    get: (key) => businesses.find((b) => b.key === key) || null,
    byWhatsAppNumber: (id) => businesses.find((b) => String(b.channels?.whatsapp_phone_id || '') === String(id)) || null,
  };
}
