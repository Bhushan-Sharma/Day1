"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.isValidTimezone = isValidTimezone;
exports.getSafeTimezone = getSafeTimezone;
exports.getCurrentDateInTimezone = getCurrentDateInTimezone;
exports.getCurrentTimeInTimezone = getCurrentTimeInTimezone;
exports.isValidDateString = isValidDateString;
exports.isValidTimeString = isValidTimeString;
exports.normalizeTimeString = normalizeTimeString;
exports.getDayOfWeekFromDate = getDayOfWeekFromDate;
exports.getWeekdayNameFromDate = getWeekdayNameFromDate;
exports.timeToMinutes = timeToMinutes;
exports.minutesToTime = minutesToTime;
exports.addMinutesToTime = addMinutesToTime;
exports.generateTimeSlots = generateTimeSlots;
exports.getDatesBetween = getDatesBetween;
exports.formatReadableDate = formatReadableDate;
const WEEKDAY_NAMES = [
    'Sunday',
    'Monday',
    'Tuesday',
    'Wednesday',
    'Thursday',
    'Friday',
    'Saturday',
];
function isValidTimezone(tz) {
    try {
        Intl.DateTimeFormat('en-US', { timeZone: tz });
        return true;
    }
    catch {
        return false;
    }
}
function getSafeTimezone(tz) {
    if (tz && isValidTimezone(tz))
        return tz;
    return 'Asia/Kolkata';
}
function getCurrentDateInTimezone(tz, now = new Date()) {
    const safeTz = getSafeTimezone(tz);
    const parts = new Intl.DateTimeFormat('en-CA', {
        timeZone: safeTz,
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
    }).formatToParts(now);
    const year = parts.find((p) => p.type === 'year')?.value;
    const month = parts.find((p) => p.type === 'month')?.value;
    const day = parts.find((p) => p.type === 'day')?.value;
    return `${year}-${month}-${day}`;
}
function getCurrentTimeInTimezone(tz, now = new Date()) {
    const safeTz = getSafeTimezone(tz);
    const parts = new Intl.DateTimeFormat('en-GB', {
        timeZone: safeTz,
        hour: '2-digit',
        minute: '2-digit',
        hour12: false,
    }).formatToParts(now);
    const hour = parts.find((p) => p.type === 'hour')?.value ?? '00';
    const minute = parts.find((p) => p.type === 'minute')?.value ?? '00';
    return `${hour === '24' ? '00' : hour}:${minute}`;
}
function isValidDateString(dateStr) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(dateStr))
        return false;
    const [y, m, d] = dateStr.split('-').map(Number);
    const dt = new Date(Date.UTC(y, m - 1, d));
    return (dt.getUTCFullYear() === y &&
        dt.getUTCMonth() === m - 1 &&
        dt.getUTCDate() === d);
}
function isValidTimeString(timeStr) {
    if (!/^\d{2}:\d{2}$/.test(timeStr))
        return false;
    const [h, m] = timeStr.split(':').map(Number);
    return h >= 0 && h <= 23 && m >= 0 && m <= 59;
}
function normalizeTimeString(input) {
    const trimmed = input.trim().toUpperCase();
    if (/^\d{2}:\d{2}$/.test(trimmed))
        return trimmed;
    if (/^\d{1}:\d{2}$/.test(trimmed))
        return `0${trimmed}`;
    const ampmMatch = trimmed.match(/^(\d{1,2}):(\d{2})\s*(AM|PM)$/);
    if (ampmMatch) {
        let hour = Number(ampmMatch[1]);
        const minute = ampmMatch[2];
        const period = ampmMatch[3];
        if (period === 'PM' && hour < 12)
            hour += 12;
        if (period === 'AM' && hour === 12)
            hour = 0;
        return `${String(hour).padStart(2, '0')}:${minute}`;
    }
    return trimmed;
}
function getDayOfWeekFromDate(dateStr) {
    const [y, m, d] = dateStr.split('-').map(Number);
    return new Date(Date.UTC(y, m - 1, d, 12, 0, 0)).getUTCDay();
}
function getWeekdayNameFromDate(dateStr) {
    return WEEKDAY_NAMES[getDayOfWeekFromDate(dateStr)];
}
function timeToMinutes(hhmm) {
    const [h, m] = hhmm.split(':').map(Number);
    return h * 60 + m;
}
function minutesToTime(totalMinutes) {
    const h = Math.floor(totalMinutes / 60);
    const m = totalMinutes % 60;
    return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`;
}
function addMinutesToTime(hhmm, durationMinutes) {
    return minutesToTime(timeToMinutes(hhmm) + durationMinutes);
}
function generateTimeSlots(startHHmm, endHHmm, durationMinutes) {
    if (durationMinutes <= 0)
        return [];
    const start = timeToMinutes(startHHmm);
    const end = timeToMinutes(endHHmm);
    const slots = [];
    for (let t = start; t + durationMinutes <= end; t += durationMinutes) {
        slots.push({
            startTime: minutesToTime(t),
            endTime: minutesToTime(t + durationMinutes),
        });
    }
    return slots;
}
function getDatesBetween(startDateStr, endDateStr, maxDays = 90) {
    if (!isValidDateString(startDateStr) || !isValidDateString(endDateStr))
        return [];
    const [sy, sm, sd] = startDateStr.split('-').map(Number);
    const [ey, em, ed] = endDateStr.split('-').map(Number);
    const cursor = new Date(Date.UTC(sy, sm - 1, sd));
    const end = new Date(Date.UTC(ey, em - 1, ed));
    const dates = [];
    while (cursor <= end && dates.length < maxDays) {
        const y = cursor.getUTCFullYear();
        const m = String(cursor.getUTCMonth() + 1).padStart(2, '0');
        const d = String(cursor.getUTCDate()).padStart(2, '0');
        dates.push(`${y}-${m}-${d}`);
        cursor.setUTCDate(cursor.getUTCDate() + 1);
    }
    return dates;
}
function formatReadableDate(dateStr) {
    if (!isValidDateString(dateStr))
        return dateStr;
    const [y, m, d] = dateStr.split('-').map(Number);
    const dt = new Date(Date.UTC(y, m - 1, d, 12, 0, 0));
    return new Intl.DateTimeFormat('en-US', {
        timeZone: 'UTC',
        weekday: 'long',
        year: 'numeric',
        month: 'long',
        day: 'numeric',
    }).format(dt);
}
//# sourceMappingURL=dateTime.js.map