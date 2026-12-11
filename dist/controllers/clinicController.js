"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.clinicController = void 0;
const clinicService_1 = require("../services/clinicService");
exports.clinicController = {
    async list(req, res, next) {
        try {
            const location = typeof req.query.location === 'string' ? req.query.location : undefined;
            const specialization = typeof req.query.specialization === 'string' ? req.query.specialization : undefined;
            const clinics = await clinicService_1.clinicService.searchClinics({ location, specialization });
            res.json({ success: true, data: clinics });
        }
        catch (error) {
            next(error);
        }
    },
    async getById(req, res, next) {
        try {
            const clinic = await clinicService_1.clinicService.getClinicDetails(String(req.params.id));
            res.json({ success: true, data: clinic });
        }
        catch (error) {
            next(error);
        }
    },
    async create(req, res, next) {
        try {
            const clinic = await clinicService_1.clinicService.createClinic(req.body);
            res.status(201).json({ success: true, data: clinic });
        }
        catch (error) {
            next(error);
        }
    },
    async update(req, res, next) {
        try {
            const clinic = await clinicService_1.clinicService.updateClinic(String(req.params.id), req.body);
            res.json({ success: true, data: clinic });
        }
        catch (error) {
            next(error);
        }
    },
    async addHoliday(req, res, next) {
        try {
            const holiday = await clinicService_1.clinicService.addHoliday(String(req.params.id), req.body.date, req.body.reason);
            res.status(201).json({ success: true, data: holiday });
        }
        catch (error) {
            next(error);
        }
    },
};
//# sourceMappingURL=clinicController.js.map