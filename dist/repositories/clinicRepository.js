"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.clinicRepository = void 0;
const sequelize_1 = require("sequelize");
const models_1 = require("../models");
exports.clinicRepository = {
    async findAllActive(filters) {
        const where = { isActive: true };
        if (filters?.location) {
            const loc = filters.location.trim();
            Object.assign(where, {
                [sequelize_1.Op.or]: [
                    { city: { [sequelize_1.Op.iLike]: `%${loc}%` } },
                    { address: { [sequelize_1.Op.iLike]: `%${loc}%` } },
                    { name: { [sequelize_1.Op.iLike]: `%${loc}%` } },
                ],
            });
        }
        const doctorInclude = {
            model: models_1.Doctor,
            as: 'doctors',
            where: { isActive: true },
            required: false,
        };
        if (filters?.specialization) {
            doctorInclude.where = {
                isActive: true,
                specialization: { [sequelize_1.Op.iLike]: `%${filters.specialization.trim()}%` },
            };
            doctorInclude.required = true;
        }
        return models_1.Clinic.findAll({
            where,
            include: [
                doctorInclude,
                {
                    model: models_1.ClinicHoliday,
                    as: 'holidays',
                    required: false,
                },
            ],
            order: [['name', 'ASC']],
        });
    },
    findByIdWithDetails(id) {
        return models_1.Clinic.findByPk(id, {
            include: [
                {
                    model: models_1.Doctor,
                    as: 'doctors',
                    where: { isActive: true },
                    required: false,
                    include: [
                        {
                            model: models_1.DoctorSchedule,
                            as: 'schedules',
                            required: false,
                        },
                    ],
                },
                {
                    model: models_1.ClinicHoliday,
                    as: 'holidays',
                    required: false,
                    order: [['date', 'ASC']],
                },
            ],
        });
    },
    create(data) {
        return models_1.Clinic.create(data);
    },
    async update(id, updates) {
        const clinic = await models_1.Clinic.findByPk(id);
        if (!clinic)
            return null;
        await clinic.update(updates);
        return clinic;
    },
    findHoliday(clinicId, date) {
        return models_1.ClinicHoliday.findOne({ where: { clinicId, date } });
    },
    findHolidaysInRange(start, end, clinicId) {
        const where = {
            date: { [sequelize_1.Op.between]: [start, end] },
        };
        if (clinicId)
            where.clinicId = clinicId;
        return models_1.ClinicHoliday.findAll({
            where,
            include: [{ model: models_1.Clinic, as: 'clinic', attributes: ['id', 'name', 'city'] }],
            order: [['date', 'ASC']],
        });
    },
    createHoliday(clinicId, date, reason) {
        return models_1.ClinicHoliday.create({ clinicId, date, reason });
    },
};
//# sourceMappingURL=clinicRepository.js.map