import assert from 'node:assert/strict';
import test from 'node:test';
import { normalisePhone, runTool } from '../src/tools.js';
import { NOW, ctxFor, setup } from './helpers.js';

function book(business, store, { conversation = 'web:a', date = '2026-12-15', time = '11:00', service_id = 'cut', phone = '9811111111' } = {}) {
  const ctx = ctxFor(business, store, conversation);
  const hold = runTool('hold_slot', { service_id, date, time }, ctx);
  assert.ok(hold.ok, hold.error);
  const done = runTool('confirm_booking', { hold_code: hold.hold_code, customer_name: 'Priya', customer_phone: phone, customer_said_yes: true }, ctx);
  assert.ok(done.ok, done.error);
  return { hold, done, ctx };
}

test('phone numbers normalise to the last 10 digits', () => {
  assert.equal(normalisePhone('+91 98111-11111'), '9811111111');
  assert.equal(normalisePhone('9811111111'), '9811111111');
  assert.equal(normalisePhone('123'), null);
});

test('hold then confirm creates a booking and an event', () => {
  const { business, store } = setup();
  const { done, ctx } = book(business, store);
  assert.equal(done.booking.status, 'confirmed');
  assert.match(done.booking.booking_code, /^RSV-[A-Z2-9]{6}$/);
  assert.equal(ctx.events[0].type, 'booking.confirmed');
});

test('confirm needs an explicit yes, a name and a valid phone', () => {
  const { business, store } = setup();
  const ctx = ctxFor(business, store);
  const hold = runTool('hold_slot', { service_id: 'cut', date: '2026-12-15', time: '11:00' }, ctx);
  const base = { hold_code: hold.hold_code, customer_name: 'Priya', customer_phone: '9811111111' };
  assert.equal(runTool('confirm_booking', { ...base, customer_said_yes: false }, ctx).ok, false);
  assert.equal(runTool('confirm_booking', { ...base, customer_name: '', customer_said_yes: true }, ctx).ok, false);
  assert.equal(runTool('confirm_booking', { ...base, customer_phone: '12', customer_said_yes: true }, ctx).ok, false);
});

test('a held slot is not offered or bookable from another conversation', () => {
  const { business, store } = setup();
  runTool('hold_slot', { service_id: 'colour', date: '2026-12-15', time: '11:00' }, ctxFor(business, store, 'web:a'));
  const other = ctxFor(business, store, 'web:b');
  const slots = runTool('find_slots', { service_id: 'colour', date: '2026-12-15' }, other);
  assert.ok(!slots.open_times.some((s) => s.time === '11:00'));
  assert.equal(runTool('hold_slot', { service_id: 'colour', date: '2026-12-15', time: '11:00' }, other).ok, false);
});

test('a hold from one conversation cannot be confirmed by another', () => {
  const { business, store } = setup();
  const hold = runTool('hold_slot', { service_id: 'cut', date: '2026-12-15', time: '11:00' }, ctxFor(business, store, 'web:a'));
  const res = runTool('confirm_booking', { hold_code: hold.hold_code, customer_name: 'Eve', customer_phone: '9800000000', customer_said_yes: true }, ctxFor(business, store, 'web:b'));
  assert.equal(res.ok, false);
});

test('expired holds free the slot, and late confirm still works if nobody took it', () => {
  const { business, store } = setup();
  const ctx = ctxFor(business, store, 'web:a');
  const hold = runTool('hold_slot', { service_id: 'colour', date: '2026-12-15', time: '11:00' }, ctx);
  const later = ctxFor(business, store, 'web:a', NOW + 11 * 60000);
  const ok = runTool('confirm_booking', { hold_code: hold.hold_code, customer_name: 'Priya', customer_phone: '9811111111', customer_said_yes: true }, later);
  assert.ok(ok.ok, ok.error);
});

test('expired hold loses the slot if someone else booked it meanwhile', () => {
  const { business, store } = setup();
  const hold = runTool('hold_slot', { service_id: 'colour', date: '2026-12-15', time: '11:00' }, ctxFor(business, store, 'web:a'));
  const t = NOW + 11 * 60000;
  const bCtx = ctxFor(business, store, 'web:b', t);
  const h2 = runTool('hold_slot', { service_id: 'colour', date: '2026-12-15', time: '11:00' }, bCtx);
  assert.ok(h2.ok, h2.error);
  const late = runTool('confirm_booking', { hold_code: hold.hold_code, customer_name: 'Priya', customer_phone: '9811111111', customer_said_yes: true }, ctxFor(business, store, 'web:a', t));
  assert.equal(late.ok, false);
  assert.match(late.error, /taken/);
});

test('the same slot can never be confirmed twice', () => {
  const { business, store } = setup();
  book(business, store, { service_id: 'colour' });
  const res = runTool('hold_slot', { service_id: 'colour', date: '2026-12-15', time: '11:00' }, ctxFor(business, store, 'web:z'));
  assert.equal(res.ok, false);
});

test('lookups and cancellations need the matching phone number', () => {
  const { business, store } = setup();
  const { done } = book(business, store);
  const code = done.booking.booking_code;
  const stranger = ctxFor(business, store, 'web:x');

  assert.equal(runTool('my_bookings', { customer_phone: '9822222222' }, stranger).bookings.length, 0);
  assert.equal(runTool('my_bookings', { customer_phone: '+91 9811111111' }, stranger).bookings.length, 1);
  assert.equal(runTool('cancel_booking', { booking_code: code, customer_phone: '9822222222', customer_said_yes: true }, stranger).ok, false);

  const ask = runTool('cancel_booking', { booking_code: code, customer_phone: '9811111111', customer_said_yes: false }, stranger);
  assert.equal(ask.needs_confirmation, true);
  const cancelled = runTool('cancel_booking', { booking_code: code, customer_phone: '9811111111', customer_said_yes: true }, stranger);
  assert.equal(cancelled.booking.status, 'cancelled');
});

test('reschedule swaps the booking only when confirmed', () => {
  const { business, store } = setup();
  const { done } = book(business, store);
  const oldCode = done.booking.booking_code;
  const ctx = ctxFor(business, store, 'web:later');

  assert.equal(runTool('hold_slot', { service_id: 'cut', date: '2026-12-15', time: '12:00', replaces_booking_code: oldCode, customer_phone: '9800000000' }, ctx).ok, false);

  const hold = runTool('hold_slot', { service_id: 'cut', date: '2026-12-15', time: '12:00', replaces_booking_code: oldCode, customer_phone: '9811111111' }, ctx);
  assert.ok(hold.ok, hold.error);
  assert.equal(store.booking('test-salon', oldCode).status, 'confirmed'); // untouched until confirmed

  const moved = runTool('confirm_booking', { hold_code: hold.hold_code, customer_name: 'Priya', customer_phone: '9811111111', customer_said_yes: true }, ctx);
  assert.ok(moved.ok, moved.error);
  assert.equal(moved.replaced_booking, oldCode);
  assert.equal(store.booking('test-salon', oldCode).status, 'cancelled');
  assert.equal(ctx.events[0].type, 'booking.rescheduled');
});

test('find_slots suggests other dates when a day is full or closed', () => {
  const { business, store } = setup();
  const res = runTool('find_slots', { service_id: 'cut', date: '2026-12-17' }, ctxFor(business, store));
  assert.equal(res.open_times.length, 0);
  assert.equal(res.next_dates_with_room[0].date, '2026-12-18');
});

test('bad input comes back as a friendly error, never an exception', () => {
  const { business, store } = setup();
  const ctx = ctxFor(business, store);
  assert.equal(runTool('find_slots', { service_id: 'nope', date: '2026-12-15' }, ctx).ok, false);
  assert.equal(runTool('find_slots', { service_id: 'cut', date: 'tomorrow' }, ctx).ok, false);
  assert.equal(runTool('hold_slot', { service_id: 'cut', date: '2026-12-15', time: 'noon' }, ctx).ok, false);
  assert.equal(runTool('does_not_exist', {}, ctx).ok, false);
});

test('request_human records a handoff', () => {
  const { business, store } = setup();
  const ctx = ctxFor(business, store);
  const res = runTool('request_human', { reason: 'Wants to complain', customer_phone: '9811111111' }, ctx);
  assert.ok(res.ok);
  assert.equal(store.listHandoffs('test-salon')[0].reason, 'Wants to complain');
});
