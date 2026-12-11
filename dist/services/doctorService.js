"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.doctorService = void 0;
const clinicRepository_1 = require("../repositories/clinicRepository");
const doctorRepository_1 = require("../repositories/doctorRepository");
const errors_1 = require("../utils/errors");
const dateTime_1 = require("../utils/dateTime");
exports.doctorService = {
    async searchDoctors(filters) {
        return doctorRepository_1.doctorRepository.findAll(filters);
    },
    async getDoctorDetails(doctorId) {
        const doctor = await doctorRepository_1.doctorRepository.findById(doctorId);
        if (!doctor || !doctor.isActive) {
            throw new errors_1.NotFoundError('Doctor not found');
        }
        return doctor;
    },
    async createDoctor(data) {
        const clinic = await clinicRepository_1.clinicRepository.findByIdWithDetails(data.clinicId);
        if (!clinic)
            throw new errors_1.NotFoundError('Clinic not found');
        return doctorRepository_1.doctorRepository.create(data);
    },
    async setSchedule(doctorId, schedules) {
        const doctor = await doctorRepository_1.doctorRepository.findById(doctorId);
        if (!doctor)
            throw new errors_1.NotFoundError('Doctor not found');
        for (const s of schedules) {
            if (!(0, dateTime_1.isValidTimeString)(s.startTime) || !(0, dateTime_1.isValidTimeString)(s.endTime)) {
                throw new errors_1.AppError('Invalid schedule time format (expected HH:mm)', 400);
            }
            if (s.isAvailable && s.startTime >= s.endTime) {
                throw new errors_1.AppError('Schedule endTime must be after startTime', 400);
            }
            await doctorRepository_1.doctorRepository.upsertSchedule(doctorId, s.dayOfWeek, s.startTime, s.endTime, s.isAvailable);
        }
        return doctorRepository_1.doctorRepository.findById(doctorId);
    },
};
//# sourceMappingURL=doctorService.js.map