import { staticRegistry } from '../src/business.js';
import { Store } from '../src/db.js';

// Monday 14 Dec 2026, 10:00 in Asia/Kolkata.
export const NOW = Date.parse('2026-12-14T04:30:00Z');

export const PROFILE = {
  key: 'test-salon',
  name: 'Test Salon',
  kind: 'salon',
  assistant_name: 'Ava',
  timezone: 'Asia/Kolkata',
  contact: { phone: '+91 90000 00000', address: 'Somewhere' },
  booking: { slot_step_minutes: 30, min_notice_minutes: 60, max_days_ahead: 10 },
  closed_dates: ['2026-12-17'],
  providers: [
    { id: 'ana', name: 'Ana', hours: { mon: [['10:00', '14:00']], tue: [['10:00', '14:00']], wed: [['10:00', '14:00']], fri: [['10:00', '14:00']] }, time_off: ['2026-12-16'] },
    { id: 'raj', name: 'Raj', hours: { mon: [['12:00', '16:00']] } },
    { id: 'room', name: 'Group class', capacity: 2, hours: { tue: [['18:00', '19:00']] } },
  ],
  services: [
    { id: 'cut', name: 'Haircut', minutes: 30, price: 300, providers: ['ana', 'raj'] },
    { id: 'colour', name: 'Colour', minutes: 60, price: 1200, buffer_minutes: 15, providers: ['ana'] },
    { id: 'class', name: 'Class', minutes: 60, price: 200, providers: ['room'] },
  ],
  safety: {
    no_medical_advice: true,
    escalations: [{ name: 'emergency', keywords: ['chest pain'], reply: 'Call 108 now.' }],
  },
};

export function setup(overrides = {}) {
  const registry = staticRegistry([{ ...PROFILE, ...overrides }]);
  const business = registry.get(overrides.key || PROFILE.key);
  const store = new Store(':memory:');
  return { registry, business, store };
}

export function ctxFor(business, store, conversation = 'web:a', now = NOW) {
  return { business, store, conversation, channel: 'web', now, holdMinutes: 10, events: [] };
}

export const quiet = { error() {}, info() {} };
