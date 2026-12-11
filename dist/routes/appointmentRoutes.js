"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
const express_1 = require("express");
const zod_1 = require("zod");
const appointmentController_1 = require("../controllers/appointmentController");
const auth_1 = require("../middleware/auth");
const validate_1 = require("../middleware/validate");
const createAppointmentSchema = zod_1.z.object({
    clinicId: zod_1.z.string().uuid(),
    doctorId: zod_1.z.string().uuid(),
    date: zod_1.z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
    time: zod_1.z.string().min(4).max(10),
    reason: zod_1.z.string().max(500).optional(),
});
const rescheduleSchema = zod_1.z.object({
    newDate: zod_1.z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
    newTime: zod_1.z.string().min(4).max(10),
});
const router = (0, express_1.Router)();
router.use(auth_1.authenticate);
router.post('/', (0, validate_1.validateBody)(createAppointmentSchema), appointmentController_1.appointmentController.create);
router.get('/', appointmentController_1.appointmentController.list);
router.get('/:id', appointmentController_1.appointmentController.getById);
router.patch('/:id/cancel', appointmentController_1.appointmentController.cancel);
router.patch('/:id/reschedule', (0, validate_1.validateBody)(rescheduleSchema), appointmentController_1.appointmentController.reschedule);
exports.default = router;
//# sourceMappingURL=appointmentRoutes.js.map