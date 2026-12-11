"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.doctorController = void 0;
const doctorService_1 = require("../services/doctorService");
exports.doctorController = {
    async list(req, res, next) {
        try {
            const clinicId = typeof req.query.clinicId === 'string' ? req.query.clinicId : undefined;
            const specialization = typeof req.query.specialization === 'string' ? req.query.specialization : undefined;
            const doctors = await doctorService_1.doctorService.searchDoctors({ clinicId, specialization });
            res.json({ success: true, data: doctors });
        }
        catch (error) {
            next(error);
        }
    },
    async getById(req, res, next) {
        try {
            const doctor = await doctorService_1.doctorService.getDoctorDetails(String(req.params.id));
            res.json({ success: true, data: doctor });
        }
        catch (error) {
            next(error);
        }
    },
    async create(req, res, next) {
        try {
            const doctor = await doctorService_1.doctorService.createDoctor(req.body);
            res.status(201).json({ success: true, data: doctor });
        }
        catch (error) {
            next(error);
        }
    },
    async setSchedule(req, res, next) {
        try {
            const doctor = await doctorService_1.doctorService.setSchedule(String(req.params.id), req.body.schedules);
            res.json({ success: true, data: doctor });
        }
        catch (error) {
            next(error);
        }
    },
};
//# sourceMappingURL=doctorController.js.map