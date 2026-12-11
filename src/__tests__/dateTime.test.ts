import { describe, expect, it } from 'vitest';
import {
  addMinutesToTime,
  generateTimeSlots,
  getDayOfWeekFromDate,
  getWeekdayNameFromDate,
  isValidDateString,
  normalizeTimeString,
} from '../utils/dateTime';

describe('dateTime utilities', () => {
  it('validates YYYY-MM-DD calendar dates accurately', () => {
    expect(isValidDateString('2026-12-12')).toBe(true);
    expect(isValidDateString('2026-02-30')).toBe(false);
    expect(isValidDateString('12-12-2026')).toBe(false);
  });

  it('normalizes 12-hour and 24-hour time strings', () => {
    expect(normalizeTimeString('11:30 AM')).toBe('11:30');
    expect(normalizeTimeString('2:30 PM')).toBe('14:30');
    expect(normalizeTimeString('9:00')).toBe('09:00');
    expect(normalizeTimeString('12:00 AM')).toBe('00:00');
  });

  it('generates non-overlapping appointment slots within clinic hours', () => {
    const slots = generateTimeSlots('09:00', '11:00', 30);
    expect(slots).toEqual([
      { startTime: '09:00', endTime: '09:30' },
      { startTime: '09:30', endTime: '10:00' },
      { startTime: '10:00', endTime: '10:30' },
      { startTime: '10:30', endTime: '11:00' },
    ]);
  });

  it('computes weekday and end time accurately', () => {
    // 2026-12-11 is Friday
    expect(getDayOfWeekFromDate('2026-12-11')).toBe(5);
    expect(getWeekdayNameFromDate('2026-12-11')).toBe('Friday');
    expect(addMinutesToTime('10:30', 30)).toBe('11:00');
  });
});

