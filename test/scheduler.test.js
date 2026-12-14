import assert from 'node:assert/strict';
import test from 'node:test';
import { normalise } from '../src/business.js';
import { dateProblem, openSlots, serviceById } from '../src/scheduler.js';
import { toHHMM } from '../src/time.js';
import { NOW, PROFILE, setup } from './helpers.js';

const times = (slots) => slots.map((s) => toHHMM(s.start));

test('today respects minimum notice and merges providers', () => {
  const { business } = setup();
  const slots = openSlots(business, { service: serviceById(business, 'cut'), date: '2026-12-14', now: NOW });
  // now 10:00 + 60 min notice -> first slot 11:00. Ana until 14:00, Raj 12:00-16:00.
  assert.equal(times(slots)[0], '11:00');
  assert.equal(times(slots).at(-1), '15:30');
  assert.deepEqual(slots.find((s) => toHHMM(s.start) === '12:00').providers, ['ana', 'raj']);
});

test('service must finish inside the shift', () => {
  const { business } = setup();
  const slots = openSlots(business, { service: serviceById(business, 'colour'), date: '2026-12-15', now: NOW });
  assert.equal(times(slots).at(-1), '13:00'); // 60 min colour must end by 14:00
});

test('closed dates, time off, past and too-far dates give nothing', () => {
  const { business } = setup();
  const cut = serviceById(business, 'cut');
  assert.equal(openSlots(business, { service: cut, date: '2026-12-17', now: NOW }).length, 0); // closed
  assert.equal(openSlots(business, { service: cut, date: '2026-12-16', now: NOW }).length, 0); // Ana off, Raj not working
  assert.match(dateProblem(business, '2026-12-13', NOW), /past/);
  assert.match(dateProblem(business, '2026-12-30', NOW), /10 days/);
});

test('existing bookings and buffers block overlapping starts', () => {
  const { business } = setup();
  const colour = serviceById(business, 'colour');
  // Ana has a colour 10:00-11:00 with 15 min buffer -> busy until 11:15.
  const taken = [{ provider_id: 'ana', start_min: 600, block_end_min: 675 }];
  const slots = openSlots(business, { service: colour, date: '2026-12-15', taken, now: NOW });
  assert.deepEqual(times(slots), ['11:30', '12:00', '12:30', '13:00']);
});

test('capacity lets several people share a slot', () => {
  const { business } = setup();
  const cls = serviceById(business, 'class');
  const one = [{ provider_id: 'room', start_min: 1080, block_end_min: 1140 }];
  assert.equal(openSlots(business, { service: cls, date: '2026-12-15', taken: one, now: NOW }).length, 1);
  const two = [...one, ...one];
  assert.equal(openSlots(business, { service: cls, date: '2026-12-15', taken: two, now: NOW }).length, 0);
});

test('profile validation catches mistakes', () => {
  const bad = normalise({ ...PROFILE, key: 'Bad Key', services: [{ id: 'x', name: 'X', minutes: 2, providers: ['ghost'] }] });
  assert.ok(bad.errors.some((e) => e.includes('key')));
  assert.ok(bad.errors.some((e) => e.includes('minutes')));
  assert.ok(bad.errors.some((e) => e.includes('ghost')));
  assert.ok(normalise(PROFILE).business);
});
