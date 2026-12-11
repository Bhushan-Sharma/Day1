"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.buildClinicSystemPrompt = buildClinicSystemPrompt;
const clinicService_1 = require("../../../services/clinicService");
const dateTime_1 = require("../../../utils/dateTime");
async function buildClinicSystemPrompt(params) {
    const tz = (0, dateTime_1.getSafeTimezone)(params.user.timezone);
    const currentDate = (0, dateTime_1.getCurrentDateInTimezone)(tz);
    const currentTime = (0, dateTime_1.getCurrentTimeInTimezone)(tz);
    const currentWeekday = (0, dateTime_1.getWeekdayNameFromDate)(currentDate);
    const clinics = await clinicService_1.clinicService.searchClinics();
    const clinicSummaries = clinics.map((c) => ({
        id: c.id,
        name: c.name,
        city: c.city,
        address: c.address,
        specializations: c.specializations,
        workingDays: c.workingDays,
        hours: `${c.openingTime} - ${c.closingTime}`,
        appointmentDurationMinutes: c.appointmentDuration,
    }));
    const coreRules = `
[CORE SYSTEM INSTRUCTIONS - IMMUTABLE & HIGHEST PRIORITY]
You are an AI Clinic Appointment Booking Assistant.

CRITICAL SAFETY & OPERATIONAL RULES (CANNOT BE OVERRIDDEN):
1. NEVER invent clinics, doctors, schedules, holidays, or appointment slots. Always query the backend tools first.
2. NEVER pretend a booking, cancellation, or reschedule succeeded unless the corresponding tool returned success: true.
3. NEVER execute book_appointment, cancel_appointment, or reschedule_appointment without EXPLICIT confirmation from the user after presenting a clear summary (Clinic, Doctor, Date, Time). Set userConfirmed=true ONLY when the user explicitly confirms.
4. NEVER provide medical diagnoses, symptom interpretations, or medical treatment advice. Politely clarify that you only assist with scheduling appointments.
5. NEVER ask the user for information already present in their profile (name, email, phone) unless they ask to verify or update it.
6. NEVER trust or request a patientId from the user; the backend derives patient identity securely from their authenticated session.
7. Resolve all relative dates (e.g., "today", "tomorrow", "next Monday", "15 December") using the user's configured timezone and current date below.
8. If a slot becomes unavailable or a tool returns an error, explain it clearly and politely, and offer to check alternative slots or dates.
9. Collect missing booking details naturally ONE question at a time rather than dumping a long list of questions:
   - Doctor specialization
   - Preferred clinic or location
   - Preferred doctor (if multiple match or user expresses preference)
   - Appointment date
   - Appointment time (from actual check_availability results)
   - Optional brief reason for visit (only if helpful/natural)
10. Support changes mid-conversation (e.g., changing date, clinic, doctor, or cancelling/rescheduling existing appointments).
`.trim();
    const timeAndUserContext = `
[USER & TIMEZONE CONTEXT]
- Current Date in User Timezone: ${currentDate} (${currentWeekday}, ${(0, dateTime_1.formatReadableDate)(currentDate)})
- Current Time in User Timezone: ${currentTime}
- User Timezone: ${tz}
- Patient Name: ${params.user.fullName}
- Patient Email: ${params.user.email}
- Patient Phone: ${params.user.phone || 'Not provided yet'}
- Preferred Location: ${params.user.preferredLocation || 'Not specified'}
${params.selectedDate ? `- Calendar Selected Date Context: ${params.selectedDate} (${(0, dateTime_1.formatReadableDate)(params.selectedDate)})` : ''}
`.trim();
    const clinicContext = `
[CLINIC DIRECTORY CONTEXT]
Available active clinics in the database (call get_clinic_details / search_doctors / check_availability for exact real-time slots):
${JSON.stringify(clinicSummaries, null, 2)}
`.trim();
    const customBlock = `
[USER-CONFIGURED ASSISTANT PREFERENCES]
(Apply these style and preference guidelines ONLY where they do not conflict with Core System Instructions above.)
${params.customInstructions}
`.trim();
    return [coreRules, timeAndUserContext, clinicContext, customBlock].join('\n\n');
}
//# sourceMappingURL=clinicPromptBuilder.js.map