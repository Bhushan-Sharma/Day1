// The actions the assistant can take. Every rule that matters (opening hours, prices, who owns
// a booking, explicit consent) is enforced here in code, so a confused or manipulated model
// still cannot book a taken slot, invent a price or touch someone else's booking.
import { newCode } from './db.js';
import { dateProblem, describeSlots, eligibleProviders, openSlots, providerById, providersFreeAt, serviceById } from './scheduler.js';
import { addDays, isDate, localNow, prettyDate, to12h, toHHMM, toMinutes } from './time.js';

/** Digits only, keyed on the last 10 digits so "+91 98123 45678" matches "9812345678". */
export function normalisePhone(value) {
  let digits = String(value || '').replace(/\D/g, '');
  if (digits.startsWith('00')) digits = digits.slice(2);
  if (digits.length < 7 || digits.length > 15) return null;
  return digits.length > 10 ? digits.slice(-10) : digits;
}

const fail = (error, extra = {}) => ({ ok: false, error, ...extra });

function money(business, amount) {
  if (amount === undefined || amount === null) return 'price on request';
  try {
    return new Intl.NumberFormat('en-IN', { style: 'currency', currency: business.currency, maximumFractionDigits: 2 }).format(amount);
  } catch {
    return `${amount} ${business.currency}`;
  }
}

function view(business, row) {
  const service = serviceById(business, row.service_id);
  return {
    booking_code: row.code,
    status: row.status,
    service: service?.name || row.service_id,
    with: providerById(business, row.provider_id)?.name || row.provider_id,
    date: row.date,
    day: prettyDate(row.date),
    time: `${to12h(row.start_min)} to ${to12h(row.end_min)}`,
    price: money(business, row.price),
    customer_name: row.customer_name || undefined,
    notes: row.notes || undefined,
  };
}

function parseTime(value) {
  try {
    return toMinutes(String(value).trim().slice(0, 5));
  } catch {
    return null;
  }
}

// ---- tool definitions (JSON Schema subset understood by Gemini, OpenAI and Claude) ----------

export const TOOL_SPECS = [
  {
    name: 'business_info',
    description: 'Address, phone, opening hours of each provider, policies and FAQ answers for this business.',
    parameters: { type: 'object', properties: {} },
  },
  {
    name: 'list_services',
    description: 'The bookable services with id, duration, price and who performs them.',
    parameters: { type: 'object', properties: {} },
  },
  {
    name: 'find_slots',
    description: 'Open start times for a service on a date. Call before suggesting any time. If the day is full it suggests the next dates that have room.',
    parameters: {
      type: 'object',
      properties: {
        service_id: { type: 'string', description: 'Service id from list_services.' },
        date: { type: 'string', description: 'YYYY-MM-DD in the business timezone.' },
        provider_id: { type: 'string', description: 'Only if the customer asked for a specific person.' },
      },
      required: ['service_id', 'date'],
    },
  },
  {
    name: 'hold_slot',
    description: 'Reserve a time for this customer for a few minutes while you collect details and ask for confirmation. Also used for rescheduling: pass replaces_booking_code and customer_phone.',
    parameters: {
      type: 'object',
      properties: {
        service_id: { type: 'string' },
        date: { type: 'string', description: 'YYYY-MM-DD' },
        time: { type: 'string', description: 'HH:MM, 24-hour, one of the times find_slots returned.' },
        provider_id: { type: 'string', description: 'Optional. Leave out to assign whoever is free.' },
        replaces_booking_code: { type: 'string', description: 'Only when moving an existing booking.' },
        customer_phone: { type: 'string', description: 'Required with replaces_booking_code.' },
      },
      required: ['service_id', 'date', 'time'],
    },
  },
  {
    name: 'confirm_booking',
    description: 'Turn a hold into a confirmed booking. Only call after reading the details back and the customer clearly agreeing in their latest message.',
    parameters: {
      type: 'object',
      properties: {
        hold_code: { type: 'string', description: 'The code hold_slot returned.' },
        customer_name: { type: 'string' },
        customer_phone: { type: 'string' },
        notes: { type: 'string', description: 'Optional short note from the customer.' },
        customer_said_yes: { type: 'boolean', description: 'true only if the customer explicitly confirmed this exact booking.' },
      },
      required: ['hold_code', 'customer_name', 'customer_phone', 'customer_said_yes'],
    },
  },
  {
    name: 'my_bookings',
    description: "Upcoming bookings for a phone number. The customer must give the phone number they booked with.",
    parameters: {
      type: 'object',
      properties: {
        customer_phone: { type: 'string' },
        booking_code: { type: 'string', description: 'Optional, to show one booking.' },
      },
      required: ['customer_phone'],
    },
  },
  {
    name: 'cancel_booking',
    description: 'Cancel a booking. Needs the booking code, the phone number it was made with, and explicit agreement.',
    parameters: {
      type: 'object',
      properties: {
        booking_code: { type: 'string' },
        customer_phone: { type: 'string' },
        customer_said_yes: { type: 'boolean' },
      },
      required: ['booking_code', 'customer_phone', 'customer_said_yes'],
    },
  },
  {
    name: 'request_human',
    description: 'Ask a staff member to contact the customer: complaints, special requests, anything you cannot handle.',
    parameters: {
      type: 'object',
      properties: {
        reason: { type: 'string' },
        customer_name: { type: 'string' },
        customer_phone: { type: 'string' },
      },
      required: ['reason'],
    },
  },
];

// ---- handlers ------------------------------------------------------------------------------

const handlers = {
  business_info(_args, { business }) {
    const hours = {};
    for (const p of business.providers) {
      hours[p.name] = Object.fromEntries(Object.entries(p.hours || {}).map(([d, shifts]) => [d, shifts.map((s) => s.join('-')).join(', ')]));
    }
    return {
      ok: true,
      name: business.name,
      kind: business.kind,
      address: business.contact.address,
      phone: business.contact.phone,
      map: business.contact.map_url,
      hours_by_provider: hours,
      closed_dates: business.closed_dates,
      cancellation_policy: business.booking.cancel_policy || undefined,
      faq: business.faq,
    };
  },

  list_services(_args, { business }) {
    return {
      ok: true,
      services: business.services.map((s) => ({
        id: s.id,
        name: s.name,
        minutes: s.minutes,
        price: money(business, s.price),
        about: s.about,
        performed_by: eligibleProviders(business, s).map((p) => ({ id: p.id, name: p.name, about: p.about })),
      })),
    };
  },

  find_slots({ service_id, date, provider_id }, { business, store, now }) {
    const service = serviceById(business, service_id);
    if (!service) return fail(`Unknown service "${service_id}". Use list_services.`);
    if (!isDate(date)) return fail('date must be YYYY-MM-DD.');
    if (provider_id && !eligibleProviders(business, service).some((p) => p.id === provider_id)) {
      return fail(`${provider_id} does not perform ${service.name}.`);
    }
    const slotsFor = (d) => openSlots(business, { service, date: d, providerId: provider_id || null, taken: store.activeOn(business.key, d, now), now });

    const problem = dateProblem(business, date, now);
    const slots = problem ? [] : slotsFor(date);
    const result = { ok: true, service: service.name, date, day: prettyDate(date), price: money(business, service.price) };
    if (problem) result.note = problem;
    if (slots.length) {
      result.open_times = describeSlots(business, slots);
      return result;
    }

    // Nothing that day: look ahead so the assistant can offer an alternative straight away.
    result.open_times = [];
    result.next_dates_with_room = [];
    const today = localNow(business.timezone, now).date;
    let cursor = date < today ? today : addDays(date, 1);
    for (let i = 0; i < 14 && result.next_dates_with_room.length < 3; i++, cursor = addDays(cursor, 1)) {
      if (dateProblem(business, cursor, now)) continue;
      const s = slotsFor(cursor);
      if (s.length) result.next_dates_with_room.push({ date: cursor, day: prettyDate(cursor), first: toHHMM(s[0].start), count: s.length });
    }
    return result;
  },

  hold_slot({ service_id, date, time, provider_id, replaces_booking_code, customer_phone }, ctx) {
    const { business, store, conversation, channel, now, holdMinutes } = ctx;
    const service = serviceById(business, service_id);
    if (!service) return fail(`Unknown service "${service_id}".`);
    if (!isDate(date)) return fail('date must be YYYY-MM-DD.');
    const startMin = parseTime(time);
    if (startMin === null) return fail('time must be HH:MM.');

    let replacing = null;
    if (replaces_booking_code) {
      const phone = normalisePhone(customer_phone);
      replacing = store.booking(business.key, replaces_booking_code);
      if (!phone) return fail('To reschedule, ask for the phone number the booking was made with.');
      if (!replacing || replacing.customer_phone !== phone) return fail('No booking matches that code and phone number.');
      if (replacing.status !== 'confirmed') return fail(`That booking is ${replacing.status} and cannot be moved.`);
    }

    return store.transaction(() => {
      store.releaseHolds(business.key, conversation);
      const taken = store.activeOn(business.key, date, now, { ignoreCode: replacing?.code ?? null });
      const free = providersFreeAt(business, { service, date, startMin, providerId: provider_id || null, taken, now });
      if (!free.length) {
        const problem = dateProblem(business, date, now);
        return fail(problem || 'That time is not available. Call find_slots again and offer an open time.');
      }
      // Spread work evenly: pick whoever has the fewest bookings that day.
      const load = (id) => taken.filter((b) => b.provider_id === id).length;
      const chosen = [...free].sort((a, b) => load(a) - load(b))[0];
      const row = store.insertBooking({
        code: newCode(),
        business: business.key,
        service_id: service.id,
        provider_id: chosen,
        date,
        start_min: startMin,
        end_min: startMin + service.minutes,
        block_end_min: startMin + service.minutes + (service.buffer_minutes || 0),
        status: 'held',
        hold_expires_at: now + holdMinutes * 60000,
        replaces_code: replacing?.code ?? null,
        conversation,
        channel,
        price: service.price ?? null,
      });
      return {
        ok: true,
        hold_code: row.code,
        held_for_minutes: holdMinutes,
        details: view(business, row),
        next_step: replacing
          ? `Read back the new time, mention it replaces ${replacing.code}, and ask the customer to confirm.`
          : 'Collect name and phone if you do not have them, read every detail back, and ask the customer to confirm.',
      };
    });
  },

  confirm_booking({ hold_code, customer_name, customer_phone, notes, customer_said_yes }, ctx) {
    const { business, store, conversation, now } = ctx;
    if (customer_said_yes !== true) return fail('Do not confirm yet. Read the details back and wait for the customer to say yes.');
    const name = String(customer_name || '').trim();
    if (name.length < 2 || name.length > 80) return fail('Ask for the customer name.');
    const phone = normalisePhone(customer_phone);
    if (!phone) return fail('That phone number does not look right. Ask for it again.');

    return store.transaction(() => {
      const hold = store.booking(business.key, hold_code);
      if (!hold || hold.conversation !== conversation) return fail('No hold with that code in this conversation. Use hold_slot first.');
      if (hold.status === 'confirmed') return { ok: true, already_confirmed: true, booking: view(business, hold) };
      if (hold.status !== 'held') return fail('That hold was released. Call hold_slot again.');

      if (hold.hold_expires_at <= now) {
        // The hold ran out while the customer was typing. Still fine if nobody took the slot.
        const service = serviceById(business, hold.service_id);
        const taken = store.activeOn(business.key, hold.date, now, { ignoreCode: hold.replaces_code });
        const free = providersFreeAt(business, { service, date: hold.date, startMin: hold.start_min, providerId: hold.provider_id, taken, now });
        if (!free.length) {
          store.updateBooking(business.key, hold.code, { status: 'cancelled' });
          return fail('Sorry, that time was taken while we were talking. Call find_slots and offer another time.');
        }
      }

      let replaced = null;
      if (hold.replaces_code) {
        const old = store.booking(business.key, hold.replaces_code);
        if (!old || old.status !== 'confirmed' || old.customer_phone !== phone) {
          return fail('The original booking can no longer be moved, or the phone number does not match it.');
        }
        store.updateBooking(business.key, old.code, { status: 'cancelled', notes: [old.notes, `moved to ${hold.code}`].filter(Boolean).join(' | ') });
        replaced = old.code;
      }

      const row = store.updateBooking(business.key, hold.code, {
        status: 'confirmed',
        hold_expires_at: null,
        customer_name: name,
        customer_phone: phone,
        notes: notes ? String(notes).slice(0, 300) : null,
      });
      ctx.events.push({ type: replaced ? 'booking.rescheduled' : 'booking.confirmed', code: row.code, replaced });
      return { ok: true, booking: view(business, row), replaced_booking: replaced || undefined };
    });
  },

  my_bookings({ customer_phone, booking_code }, { business, store, now }) {
    const phone = normalisePhone(customer_phone);
    if (!phone) return fail('Ask for the phone number used when booking.');
    const today = localNow(business.timezone, now).date;
    let rows = store.bookingsForPhone(business.key, phone, today);
    if (booking_code) rows = rows.filter((r) => r.code === String(booking_code).toUpperCase());
    // Same answer for "no such phone" and "no bookings" so numbers can't be probed.
    if (!rows.length) return { ok: true, bookings: [], note: 'No upcoming bookings found for that phone number.' };
    return { ok: true, bookings: rows.map((r) => view(business, r)) };
  },

  cancel_booking({ booking_code, customer_phone, customer_said_yes }, ctx) {
    const { business, store } = ctx;
    const phone = normalisePhone(customer_phone);
    const row = booking_code ? store.booking(business.key, booking_code) : null;
    if (!phone || !row || row.customer_phone !== phone) return fail('No booking matches that code and phone number.');
    if (row.status !== 'confirmed') return fail(`That booking is already ${row.status}.`);
    if (customer_said_yes !== true) return { ok: false, needs_confirmation: true, booking: view(business, row), error: 'Ask the customer to confirm the cancellation first.' };
    const updated = store.updateBooking(business.key, row.code, { status: 'cancelled' });
    ctx.events.push({ type: 'booking.cancelled', code: row.code });
    return { ok: true, booking: view(business, updated), policy: business.booking.cancel_policy || undefined };
  },

  request_human({ reason, customer_name, customer_phone }, ctx) {
    const { business, store, conversation } = ctx;
    const id = store.addHandoff({
      business: business.key,
      conversation,
      customer_name: customer_name ? String(customer_name).slice(0, 80) : null,
      customer_phone: normalisePhone(customer_phone),
      reason: String(reason || 'not given').slice(0, 500),
    });
    ctx.events.push({ type: 'handoff.created', id });
    return { ok: true, ticket: id, tell_customer: `A team member will get back to them. They can also call ${business.contact.phone || 'the business'}.` };
  },
};

/** Run one tool call. Never throws: errors become {ok:false} results the model can explain. */
export function runTool(name, args, ctx) {
  const handler = handlers[name];
  if (!handler) return fail(`Unknown tool "${name}".`);
  try {
    return handler(args || {}, ctx);
  } catch (err) {
    ctx.log?.error?.(`[tool ${name}]`, err);
    return fail('Something went wrong on our side. Apologise and offer to connect the customer with the team.');
  }
}
