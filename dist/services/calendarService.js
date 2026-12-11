"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.calendarService = void 0;
const appointmentRepository_1 = require("../repositories/appointmentRepository");
const clinicRepository_1 = require("../repositories/clinicRepository");
const doctorRepository_1 = require("../repositories/doctorRepository");
const availabilityService_1 = require("./availabilityService");
const errors_1 = require("../utils/errors");
const dateTime_1 = require("../utils/dateTime");
exports.calendarService = {
    async getCalendarEvents(params) {
        if (!(0, dateTime_1.isValidDateString)(params.start) || !(0, dateTime_1.isValidDateString)(params.end)) {
            throw new errors_1.AppError('Invalid start or end date. Expected YYYY-MM-DD.', 400, 'INVALID_DATE');
        }
        const appointments = await appointmentRepository_1.appointmentRepository.findConfirmedInRange({
            startDate: params.start,
            endDate: params.end,
            patientId: params.userId,
        });
        const holidays = await clinicRepository_1.clinicRepository.findHolidaysInRange(params.start, params.end, params.clinicId);
        const doctors = await doctorRepository_1.doctorRepository.findAll({
            clinicId: params.clinicId,
        });
        const targetDoctors = params.doctorId
            ? doctors.filter((d) => d.id === params.doctorId)
            : doctors;
        const dates = (0, dateTime_1.getDatesBetween)(params.start, params.end, 62);
        const todayInTz = (0, dateTime_1.getCurrentDateInTimezone)(params.timezone);
        const dayStatuses = [];
        for (const date of dates) {
            if (date < todayInTz) {
                dayStatuses.push({
                    date,
                    status: 'unavailable',
                    availableSlotCount: 0,
                });
                continue;
            }
            if (targetDoctors.length === 0) {
                const holidayForDate = holidays.find((h) => h.date === date);
                dayStatuses.push({
                    date,
                    status: holidayForDate ? 'holiday' : 'unavailable',
                    availableSlotCount: 0,
                    holidayReason: holidayForDate?.reason,
                });
                continue;
            }
            let totalAvailableSlots = 0;
            let allHolidays = true;
            let holidayReason;
            for (const doc of targetDoctors) {
                const docAvail = await availabilityService_1.availabilityService.getDoctorAvailability({
                    clinicId: doc.clinicId,
                    doctorId: doc.id,
                    date,
                    timezone: params.timezone,
                });
                totalAvailableSlots += docAvail.availableSlots.length;
                if (!docAvail.isHoliday) {
                    allHolidays = false;
                }
                else if (!holidayReason) {
                    holidayReason = docAvail.holidayReason;
                }
            }
            if (allHolidays) {
                dayStatuses.push({
                    date,
                    status: 'holiday',
                    availableSlotCount: 0,
                    holidayReason,
                });
            }
            else if (totalAvailableSlots > 0) {
                dayStatuses.push({
                    date,
                    status: 'available',
                    availableSlotCount: totalAvailableSlots,
                });
            }
            else {
                dayStatuses.push({
                    date,
                    status: 'unavailable',
                    availableSlotCount: 0,
                });
            }
        }
        return {
            appointments,
            holidays,
            dayStatuses,
        };
    },
};
//# sourceMappingURL=calendarService.js.map