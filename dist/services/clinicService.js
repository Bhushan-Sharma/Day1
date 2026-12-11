"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.clinicService = void 0;
const clinicRepository_1 = require("../repositories/clinicRepository");
const errors_1 = require("../utils/errors");
const dateTime_1 = require("../utils/dateTime");
exports.clinicService = {
    async searchClinics(filters) {
        const clinics = await clinicRepository_1.clinicRepository.findAllActive(filters);
        return clinics.map((clinic) => {
            const plain = clinic.get({ plain: true });
            const specializations = Array.from(new Set((plain.doctors ?? []).map((d) => d.specialization)));
            return {
                ...plain,
                specializations,
            };
        });
    },
    async getClinicDetails(clinicId) {
        const clinic = await clinicRepository_1.clinicRepository.findByIdWithDetails(clinicId);
        if (!clinic || !clinic.isActive) {
            throw new errors_1.NotFoundError('Clinic not found');
        }
        const plain = clinic.get({ plain: true });
        const specializations = Array.from(new Set((plain.doctors ?? []).map((d) => d.specialization)));
        return {
            ...plain,
            specializations,
        };
    },
    async createClinic(data) {
        if (!(0, dateTime_1.isValidTimeString)(data.openingTime) || !(0, dateTime_1.isValidTimeString)(data.closingTime)) {
            throw new errors_1.AppError('Invalid openingTime or closingTime format (expected HH:mm)', 400);
        }
        if (data.openingTime >= data.closingTime) {
            throw new errors_1.AppError('closingTime must be after openingTime', 400);
        }
        return clinicRepository_1.clinicRepository.create({
            ...data,
            description: data.description ?? '',
            workingDays: data.workingDays ?? [
                'Monday',
                'Tuesday',
                'Wednesday',
                'Thursday',
                'Friday',
                'Saturday',
            ],
            appointmentDuration: data.appointmentDuration ?? 30,
            bookingPolicies: data.bookingPolicies ?? 'Please arrive 10 minutes before your scheduled appointment time.',
        });
    },
    async updateClinic(clinicId, updates) {
        if (updates.openingTime && !(0, dateTime_1.isValidTimeString)(updates.openingTime)) {
            throw new errors_1.AppError('Invalid openingTime format (expected HH:mm)', 400);
        }
        if (updates.closingTime && !(0, dateTime_1.isValidTimeString)(updates.closingTime)) {
            throw new errors_1.AppError('Invalid closingTime format (expected HH:mm)', 400);
        }
        const updated = await clinicRepository_1.clinicRepository.update(clinicId, updates);
        if (!updated)
            throw new errors_1.NotFoundError('Clinic not found');
        return updated;
    },
    async addHoliday(clinicId, date, reason) {
        if (!(0, dateTime_1.isValidDateString)(date)) {
            throw new errors_1.AppError('Invalid holiday date (expected YYYY-MM-DD)', 400);
        }
        const clinic = await clinicRepository_1.clinicRepository.findByIdWithDetails(clinicId);
        if (!clinic)
            throw new errors_1.NotFoundError('Clinic not found');
        const existing = await clinicRepository_1.clinicRepository.findHoliday(clinicId, date);
        if (existing) {
            throw new errors_1.ConflictError('A holiday is already configured for this clinic on that date');
        }
        return clinicRepository_1.clinicRepository.createHoliday(clinicId, date, reason.trim() || 'Clinic Holiday');
    },
};
//# sourceMappingURL=clinicService.js.map