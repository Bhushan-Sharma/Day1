"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.availabilityService = void 0;
const models_1 = require("../models");
const appointmentRepository_1 = require("../repositories/appointmentRepository");
const clinicRepository_1 = require("../repositories/clinicRepository");
const doctorRepository_1 = require("../repositories/doctorRepository");
const errors_1 = require("../utils/errors");
const dateTime_1 = require("../utils/dateTime");
function computeIntersection(aStart, aEnd, bStart, bEnd) {
    const start = (0, dateTime_1.timeToMinutes)(aStart) > (0, dateTime_1.timeToMinutes)(bStart) ? aStart : bStart;
    const end = (0, dateTime_1.timeToMinutes)(aEnd) < (0, dateTime_1.timeToMinutes)(bEnd) ? aEnd : bEnd;
    if ((0, dateTime_1.timeToMinutes)(start) >= (0, dateTime_1.timeToMinutes)(end))
        return null;
    return { start, end };
}
exports.availabilityService = {
    async getDoctorAvailability(params) {
        if (!(0, dateTime_1.isValidDateString)(params.date)) {
            throw new errors_1.AppError('Invalid date format. Expected YYYY-MM-DD.', 400, 'INVALID_DATE');
        }
        const clinic = await models_1.Clinic.findByPk(params.clinicId, { transaction: params.transaction });
        if (!clinic || !clinic.isActive) {
            throw new errors_1.NotFoundError('Clinic not found');
        }
        const doctor = await models_1.Doctor.findOne({
            where: { id: params.doctorId, clinicId: params.clinicId, isActive: true },
            include: [{ model: models_1.DoctorSchedule, as: 'schedules' }],
            transaction: params.transaction,
        });
        if (!doctor) {
            throw new errors_1.NotFoundError('Doctor not found at the specified clinic');
        }
        const tz = (0, dateTime_1.getSafeTimezone)(params.timezone);
        const todayInTz = (0, dateTime_1.getCurrentDateInTimezone)(tz);
        const currentTimeInTz = (0, dateTime_1.getCurrentTimeInTimezone)(tz);
        const weekday = (0, dateTime_1.getWeekdayNameFromDate)(params.date);
        const dayOfWeek = (0, dateTime_1.getDayOfWeekFromDate)(params.date);
        if (params.date < todayInTz) {
            return {
                clinicId: clinic.id,
                clinicName: clinic.name,
                doctorId: doctor.id,
                doctorName: doctor.name,
                specialization: doctor.specialization,
                date: params.date,
                weekday,
                isClinicOpen: false,
                isHoliday: false,
                isDoctorWorking: false,
                unavailableReason: 'Cannot book appointments in the past.',
                appointmentDuration: clinic.appointmentDuration,
                availableSlots: [],
                bookedSlots: [],
            };
        }
        const holiday = await clinicRepository_1.clinicRepository.findHoliday(clinic.id, params.date);
        if (holiday) {
            return {
                clinicId: clinic.id,
                clinicName: clinic.name,
                doctorId: doctor.id,
                doctorName: doctor.name,
                specialization: doctor.specialization,
                date: params.date,
                weekday,
                isClinicOpen: false,
                isHoliday: true,
                holidayReason: holiday.reason,
                isDoctorWorking: false,
                unavailableReason: `${clinic.name} is closed on ${params.date} for ${holiday.reason}.`,
                appointmentDuration: clinic.appointmentDuration,
                availableSlots: [],
                bookedSlots: [],
            };
        }
        const isClinicOpen = clinic.workingDays.includes(weekday);
        if (!isClinicOpen) {
            return {
                clinicId: clinic.id,
                clinicName: clinic.name,
                doctorId: doctor.id,
                doctorName: doctor.name,
                specialization: doctor.specialization,
                date: params.date,
                weekday,
                isClinicOpen: false,
                isHoliday: false,
                isDoctorWorking: false,
                unavailableReason: `${clinic.name} is closed on ${weekday}s.`,
                appointmentDuration: clinic.appointmentDuration,
                availableSlots: [],
                bookedSlots: [],
            };
        }
        const schedules = doctor.get('schedules') ?? [];
        const daySchedule = schedules.find((s) => s.dayOfWeek === dayOfWeek);
        if (!daySchedule || !daySchedule.isAvailable) {
            return {
                clinicId: clinic.id,
                clinicName: clinic.name,
                doctorId: doctor.id,
                doctorName: doctor.name,
                specialization: doctor.specialization,
                date: params.date,
                weekday,
                isClinicOpen: true,
                isHoliday: false,
                isDoctorWorking: false,
                unavailableReason: `${doctor.name} is not scheduled on ${weekday}s.`,
                appointmentDuration: clinic.appointmentDuration,
                availableSlots: [],
                bookedSlots: [],
            };
        }
        const window = computeIntersection(clinic.openingTime, clinic.closingTime, daySchedule.startTime, daySchedule.endTime);
        if (!window) {
            return {
                clinicId: clinic.id,
                clinicName: clinic.name,
                doctorId: doctor.id,
                doctorName: doctor.name,
                specialization: doctor.specialization,
                date: params.date,
                weekday,
                isClinicOpen: true,
                isHoliday: false,
                isDoctorWorking: false,
                unavailableReason: `No overlapping working hours for ${doctor.name} on ${weekday}.`,
                appointmentDuration: clinic.appointmentDuration,
                availableSlots: [],
                bookedSlots: [],
            };
        }
        const allSlots = (0, dateTime_1.generateTimeSlots)(window.start, window.end, clinic.appointmentDuration);
        const existingAppointments = await appointmentRepository_1.appointmentRepository.findConfirmedForDoctorOnDate(doctor.id, params.date, params.transaction);
        const bookedTimes = new Set(existingAppointments.map((a) => a.startTime));
        const bookedSlots = existingAppointments.map((a) => ({
            startTime: a.startTime,
            endTime: a.endTime,
        }));
        const availableSlots = allSlots.filter((slot) => {
            if (bookedTimes.has(slot.startTime))
                return false;
            if (params.date === todayInTz && slot.startTime <= currentTimeInTz)
                return false;
            return true;
        });
        return {
            clinicId: clinic.id,
            clinicName: clinic.name,
            doctorId: doctor.id,
            doctorName: doctor.name,
            specialization: doctor.specialization,
            date: params.date,
            weekday,
            isClinicOpen: true,
            isHoliday: false,
            isDoctorWorking: true,
            unavailableReason: availableSlots.length === 0 ? 'All appointment slots for this date are booked or past.' : undefined,
            appointmentDuration: clinic.appointmentDuration,
            availableSlots,
            bookedSlots,
        };
    },
    async checkAvailability(params) {
        if (!(0, dateTime_1.isValidDateString)(params.date)) {
            throw new errors_1.AppError('Invalid date format. Expected YYYY-MM-DD.', 400, 'INVALID_DATE');
        }
        if (params.doctorId && params.clinicId) {
            return {
                date: params.date,
                doctors: [
                    await this.getDoctorAvailability({
                        clinicId: params.clinicId,
                        doctorId: params.doctorId,
                        date: params.date,
                        timezone: params.timezone,
                    }),
                ],
            };
        }
        if (params.doctorId && !params.clinicId) {
            const doctor = await doctorRepository_1.doctorRepository.findById(params.doctorId);
            if (!doctor)
                throw new errors_1.NotFoundError('Doctor not found');
            return {
                date: params.date,
                doctors: [
                    await this.getDoctorAvailability({
                        clinicId: doctor.clinicId,
                        doctorId: doctor.id,
                        date: params.date,
                        timezone: params.timezone,
                    }),
                ],
            };
        }
        if (params.clinicId) {
            const doctors = await doctorRepository_1.doctorRepository.findAll({ clinicId: params.clinicId });
            const results = await Promise.all(doctors.map((d) => this.getDoctorAvailability({
                clinicId: params.clinicId,
                doctorId: d.id,
                date: params.date,
                timezone: params.timezone,
            })));
            return { date: params.date, doctors: results };
        }
        throw new errors_1.AppError('Either clinicId or doctorId is required to check availability', 400);
    },
};
//# sourceMappingURL=availabilityService.js.map