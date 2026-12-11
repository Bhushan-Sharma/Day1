"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.appointmentController = void 0;
const appointmentService_1 = require("../services/appointmentService");
exports.appointmentController = {
    async create(req, res, next) {
        try {
            const appointment = await appointmentService_1.appointmentService.bookAppointment({
                patientId: req.user.id,
                clinicId: req.body.clinicId,
                doctorId: req.body.doctorId,
                date: req.body.date,
                time: req.body.time,
                reason: req.body.reason,
            });
            res.status(201).json({ success: true, data: appointment });
        }
        catch (error) {
            next(error);
        }
    },
    async list(req, res, next) {
        try {
            const status = typeof req.query.status === 'string'
                ? req.query.status
                : undefined;
            const appointments = await appointmentService_1.appointmentService.getUserAppointments(req.user.id, status);
            res.json({ success: true, data: appointments });
        }
        catch (error) {
            next(error);
        }
    },
    async getById(req, res, next) {
        try {
            const appointment = await appointmentService_1.appointmentService.getAppointmentById(String(req.params.id), req.user.id);
            res.json({ success: true, data: appointment });
        }
        catch (error) {
            next(error);
        }
    },
    async cancel(req, res, next) {
        try {
            const appointment = await appointmentService_1.appointmentService.cancelAppointment(String(req.params.id), req.user.id);
            res.json({ success: true, data: appointment });
        }
        catch (error) {
            next(error);
        }
    },
    async reschedule(req, res, next) {
        try {
            const appointment = await appointmentService_1.appointmentService.rescheduleAppointment({
                appointmentId: String(req.params.id),
                requestingUserId: req.user.id,
                newDate: req.body.newDate,
                newTime: req.body.newTime,
            });
            res.json({ success: true, data: appointment });
        }
        catch (error) {
            next(error);
        }
    },
};
//# sourceMappingURL=appointmentController.js.map