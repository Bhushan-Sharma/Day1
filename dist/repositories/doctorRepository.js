"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.doctorRepository = void 0;
const sequelize_1 = require("sequelize");
const models_1 = require("../models");
exports.doctorRepository = {
    findAll(filters) {
        const where = { isActive: true };
        if (filters?.clinicId) {
            where.clinicId = filters.clinicId;
        }
        if (filters?.specialization) {
            where.specialization = { [sequelize_1.Op.iLike]: `%${filters.specialization.trim()}%` };
        }
        return models_1.Doctor.findAll({
            where,
            include: [
                { model: models_1.Clinic, as: 'clinic', where: { isActive: true }, required: true },
                { model: models_1.DoctorSchedule, as: 'schedules', required: false },
            ],
            order: [['name', 'ASC']],
        });
    },
    findById(id) {
        return models_1.Doctor.findByPk(id, {
            include: [
                { model: models_1.Clinic, as: 'clinic' },
                { model: models_1.DoctorSchedule, as: 'schedules', order: [['dayOfWeek', 'ASC']] },
            ],
        });
    },
    create(data) {
        return models_1.Doctor.create(data);
    },
    async upsertSchedule(doctorId, dayOfWeek, startTime, endTime, isAvailable) {
        const [schedule] = await models_1.DoctorSchedule.upsert({
            doctorId,
            dayOfWeek,
            startTime,
            endTime,
            isAvailable,
        });
        return schedule;
    },
};
//# sourceMappingURL=doctorRepository.js.map