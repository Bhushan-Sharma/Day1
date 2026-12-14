// Pure availability logic: given a business profile, the bookings that already occupy time,
// and "now", work out which start times are open for a service. No I/O happens here.
import { addDays, daysBetween, localNow, toHHMM, toMinutes, weekdayOf } from './time.js';

export function serviceById(business, serviceId) {
  return business.services.find((s) => s.id === serviceId);
}

export function providerById(business, providerId) {
  return business.providers.find((p) => p.id === providerId);
}

/** Providers allowed to perform a service (all providers if the service doesn't restrict it). */
export function eligibleProviders(business, service) {
  if (!service.providers || service.providers.length === 0) return business.providers;
  return business.providers.filter((p) => service.providers.includes(p.id));
}

/** Why a date can't be booked at all, or null when it can. */
export function dateProblem(business, date, now = Date.now()) {
  const today = localNow(business.timezone, now).date;
  const ahead = daysBetween(today, date);
  if (ahead < 0) return 'That date is in the past.';
  if (ahead > business.booking.max_days_ahead) {
    return `Bookings open only ${business.booking.max_days_ahead} days ahead (until ${addDays(today, business.booking.max_days_ahead)}).`;
  }
  if ((business.closed_dates || []).includes(date)) return 'The business is closed that day.';
  return null;
}

/**
 * Open start times for one service on one date.
 * `taken` is a list of {provider_id, start_min, block_end_min} for active bookings that date.
 * Returns [{start, end, providers: [id, ...]}] sorted by start time.
 */
export function openSlots(business, { service, date, providerId = null, taken = [], now = Date.now() }) {
  if (dateProblem(business, date, now)) return [];

  const local = localNow(business.timezone, now);
  const earliest = local.date === date ? local.minutes + business.booking.min_notice_minutes : -1;
  const step = business.booking.slot_step_minutes;
  const length = service.minutes;
  const blockLength = service.minutes + (service.buffer_minutes || 0);
  const weekday = weekdayOf(date);

  let candidates = eligibleProviders(business, service);
  if (providerId) candidates = candidates.filter((p) => p.id === providerId);

  const byStart = new Map();
  for (const provider of candidates) {
    if ((provider.time_off || []).includes(date)) continue;
    const capacity = provider.capacity || 1;
    const busy = taken.filter((b) => b.provider_id === provider.id);

    for (const [from, to] of provider.hours[weekday] || []) {
      const shiftStart = toMinutes(from);
      const shiftEnd = toMinutes(to);
      for (let start = shiftStart; start + length <= shiftEnd; start += step) {
        if (start < earliest) continue;
        // The buffer may run past closing, but the service itself may not.
        const blockEnd = start + blockLength;
        const overlapping = busy.filter((b) => b.start_min < blockEnd && start < b.block_end_min).length;
        if (overlapping >= capacity) continue;
        if (!byStart.has(start)) byStart.set(start, []);
        byStart.get(start).push(provider.id);
      }
    }
  }

  return [...byStart.entries()]
    .sort((a, b) => a[0] - b[0])
    .map(([start, providers]) => ({ start, end: start + length, providers }));
}

/** Is this exact start time open? Returns the provider ids that can take it. */
export function providersFreeAt(business, { service, date, startMin, providerId = null, taken = [], now = Date.now() }) {
  const slot = openSlots(business, { service, date, providerId, taken, now }).find((s) => s.start === startMin);
  return slot ? slot.providers : [];
}

/** Compact, model-friendly view of slots: "10:00 (Anita, Ravi)". */
export function describeSlots(business, slots) {
  const nameOf = (id) => providerById(business, id)?.name || id;
  return slots.map((s) => ({ time: toHHMM(s.start), with: s.providers.map(nameOf) }));
}
