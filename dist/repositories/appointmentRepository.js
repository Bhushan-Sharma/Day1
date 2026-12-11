"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.appointmentRepository = void 0;
const sequelize_1 = require("sequelize");
const models_1 = require("../models");
exports.appointmentRepository = {
    findByPatient(patientId, status) {
        const where = { patientId };
        if (status)
            where.status = status;
        return models_1.Appointment.findAll({
            where,
            include: [
                { model: models_1.Clinic, as: 'clinic', attributes: ['id', 'name', 'address', 'city', 'phone'] },
                { model: models_1.Doctor, as: 'doctor', attributes: ['id', 'name', 'specialization'] },
            ],
            order: [
                ['appointmentDate', 'ASC'],
                ['startTime', 'ASC'],
            ],
        });
    },
    findById(id, transaction) {
        return models_1.Appointment.findByPk(id, {
            include: [
                { model: models_1.Clinic, as: 'clinic', attributes: ['id', 'name', 'address', 'city', 'phone', 'appointmentDuration', 'openingTime', 'closingTime', 'workingDays'] },
                { model: models_1.Doctor, as: 'doctor', attributes: ['id', 'name', 'specialization'] },
                { model: models_1.User, as: 'patient', attributes: ['id', 'fullName', 'email', 'phone', 'timezone'] },
            ],
            transaction,
        });
    },
    findConfirmedForDoctorOnDate(doctorId, appointmentDate, transaction) {
        return models_1.Appointment.findAll({
            where: {
                doctorId,
                appointmentDate,
                status: 'confirmed',
            },
            order: [['startTime', 'ASC']],
            transaction,
            lock: transaction ? sequelize_1.Transaction.LOCK.UPDATE : undefined,
        });
    },
    findConfirmedInRange(params) {
        const where = {
            appointmentDate: { [sequelize_1.Op.between]: [params.startDate, params.endDate] },
            status: 'confirmed',
        };
        if (params.patientId)
            where.patientId = params.patientId;
        if (params.clinicId)
            where.clinicId = params.clinicId;
        if (params.doctorId)
            where.doctorId = params.doctorId;
        return models_1.Appointment.findAll({
            where,
            include: [
                { model: models_1.Clinic, as: 'clinic', attributes: ['id', 'name', 'address', 'city'] },
                { model: models_1.Doctor, as: 'doctor', attributes: ['id', 'name', 'specialization'] },
            ],
            order: [
                ['appointmentDate', 'ASC'],
                ['startTime', 'ASC'],
            ],
        });
    },
    create(data, transaction) {
        return models_1.Appointment.create({
            ...data,
            status: 'confirmed',
        }, { transaction });
    },
};
//# sourceMappingURL=appointmentRepository.js.map