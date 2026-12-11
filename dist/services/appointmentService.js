"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.appointmentService = void 0;
const sequelize_1 = require("sequelize");
const models_1 = require("../models");
const appointmentRepository_1 = require("../repositories/appointmentRepository");
const userRepository_1 = require("../repositories/userRepository");
const availabilityService_1 = require("./availabilityService");
const errors_1 = require("../utils/errors");
const dateTime_1 = require("../utils/dateTime");
exports.appointmentService = {
    async bookAppointment(params) {
        if (!(0, dateTime_1.isValidDateString)(params.date)) {
            throw new errors_1.AppError('Invalid appointment date. Expected YYYY-MM-DD.', 400, 'INVALID_DATE');
        }
        const normalizedTime = (0, dateTime_1.normalizeTimeString)(params.time);
        if (!(0, dateTime_1.isValidTimeString)(normalizedTime)) {
            throw new errors_1.AppError('Invalid appointment time. Expected HH:mm.', 400, 'INVALID_TIME');
        }
        const user = await userRepository_1.userRepository.findById(params.patientId);
        if (!user)
            throw new errors_1.NotFoundError('Patient account not found');
        try {
            const createdId = await models_1.sequelize.transaction(async (transaction) => {
                const availability = await availabilityService_1.availabilityService.getDoctorAvailability({
                    clinicId: params.clinicId,
                    doctorId: params.doctorId,
                    date: params.date,
                    timezone: user.timezone,
                    transaction,
                });
                const matchingSlot = availability.availableSlots.find((slot) => slot.startTime === normalizedTime);
                if (!matchingSlot) {
                    throw new errors_1.ConflictError(availability.unavailableReason ||
                        `The ${normalizedTime} slot on ${params.date} is no longer available. Please choose another available slot.`, 'SLOT_UNAVAILABLE');
                }
                const endTime = (0, dateTime_1.addMinutesToTime)(normalizedTime, availability.appointmentDuration);
                const appointment = await appointmentRepository_1.appointmentRepository.create({
                    patientId: params.patientId,
                    clinicId: params.clinicId,
                    doctorId: params.doctorId,
                    appointmentDate: params.date,
                    startTime: normalizedTime,
                    endTime,
                    reason: params.reason?.trim() ?? '',
                }, transaction);
                return appointment.id;
            });
            return appointmentRepository_1.appointmentRepository.findById(createdId);
        }
        catch (error) {
            if (error instanceof sequelize_1.UniqueConstraintError) {
                throw new errors_1.ConflictError('That appointment slot was just booked by another patient. Please select another available time.', 'SLOT_ALREADY_BOOKED');
            }
            throw error;
        }
    },
    async getUserAppointments(patientId, status) {
        return appointmentRepository_1.appointmentRepository.findByPatient(patientId, status);
    },
    async getAppointmentById(appointmentId, requestingUserId) {
        const appointment = await appointmentRepository_1.appointmentRepository.findById(appointmentId);
        if (!appointment)
            throw new errors_1.NotFoundError('Appointment not found');
        if (appointment.patientId !== requestingUserId) {
            throw new errors_1.ForbiddenError('You can only access your own appointments');
        }
        return appointment;
    },
    async cancelAppointment(appointmentId, requestingUserId) {
        const appointment = await appointmentRepository_1.appointmentRepository.findById(appointmentId);
        if (!appointment)
            throw new errors_1.NotFoundError('Appointment not found');
        if (appointment.patientId !== requestingUserId) {
            throw new errors_1.ForbiddenError('You can only cancel your own appointments');
        }
        if (appointment.status === 'cancelled') {
            throw new errors_1.AppError('This appointment is already cancelled', 400, 'ALREADY_CANCELLED');
        }
        if (appointment.status === 'completed') {
            throw new errors_1.AppError('Completed appointments cannot be cancelled', 400, 'ALREADY_COMPLETED');
        }
        await appointment.update({ status: 'cancelled' });
        return appointmentRepository_1.appointmentRepository.findById(appointment.id);
    },
    async rescheduleAppointment(params) {
        if (!(0, dateTime_1.isValidDateString)(params.newDate)) {
            throw new errors_1.AppError('Invalid newDate. Expected YYYY-MM-DD.', 400, 'INVALID_DATE');
        }
        const normalizedTime = (0, dateTime_1.normalizeTimeString)(params.newTime);
        if (!(0, dateTime_1.isValidTimeString)(normalizedTime)) {
            throw new errors_1.AppError('Invalid newTime. Expected HH:mm.', 400, 'INVALID_TIME');
        }
        const user = await userRepository_1.userRepository.findById(params.requestingUserId);
        if (!user)
            throw new errors_1.NotFoundError('User account not found');
        try {
            await models_1.sequelize.transaction(async (transaction) => {
                const appointment = await appointmentRepository_1.appointmentRepository.findById(params.appointmentId, transaction);
                if (!appointment)
                    throw new errors_1.NotFoundError('Appointment not found');
                if (appointment.patientId !== params.requestingUserId) {
                    throw new errors_1.ForbiddenError('You can only reschedule your own appointments');
                }
                if (appointment.status !== 'confirmed') {
                    throw new errors_1.AppError(`Cannot reschedule an appointment with status "${appointment.status}"`, 400, 'INVALID_STATUS');
                }
                if (appointment.appointmentDate === params.newDate &&
                    appointment.startTime === normalizedTime) {
                    throw new errors_1.AppError('New date and time are the same as the current appointment.', 400, 'SAME_SLOT');
                }
                const availability = await availabilityService_1.availabilityService.getDoctorAvailability({
                    clinicId: appointment.clinicId,
                    doctorId: appointment.doctorId,
                    date: params.newDate,
                    timezone: user.timezone,
                    transaction,
                });
                const matchingSlot = availability.availableSlots.find((slot) => slot.startTime === normalizedTime);
                if (!matchingSlot) {
                    throw new errors_1.ConflictError(availability.unavailableReason ||
                        `The ${normalizedTime} slot on ${params.newDate} is unavailable.`, 'SLOT_UNAVAILABLE');
                }
                const endTime = (0, dateTime_1.addMinutesToTime)(normalizedTime, availability.appointmentDuration);
                await appointment.update({
                    appointmentDate: params.newDate,
                    startTime: normalizedTime,
                    endTime,
                }, { transaction });
            });
            return appointmentRepository_1.appointmentRepository.findById(params.appointmentId);
        }
        catch (error) {
            if (error instanceof sequelize_1.UniqueConstraintError) {
                throw new errors_1.ConflictError('That new appointment slot was just booked. Please select another available time.', 'SLOT_ALREADY_BOOKED');
            }
            throw error;
        }
    },
};
//# sourceMappingURL=appointmentService.js.map