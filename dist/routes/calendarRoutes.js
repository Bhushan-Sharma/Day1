"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
const express_1 = require("express");
const zod_1 = require("zod");
const calendarController_1 = require("../controllers/calendarController");
const auth_1 = require("../middleware/auth");
const validate_1 = require("../middleware/validate");
const eventsQuerySchema = zod_1.z.object({
    start: zod_1.z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
    end: zod_1.z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
    clinicId: zod_1.z.string().uuid().optional(),
    doctorId: zod_1.z.string().uuid().optional(),
});
const availabilityQuerySchema = zod_1.z
    .object({
    clinicId: zod_1.z.string().uuid().optional(),
    doctorId: zod_1.z.string().uuid().optional(),
    date: zod_1.z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
})
    .refine((val) => Boolean(val.clinicId || val.doctorId), {
    message: 'Either clinicId or doctorId is required',
});
const router = (0, express_1.Router)();
router.use(auth_1.authenticate);
router.get('/events', (0, validate_1.validateQuery)(eventsQuerySchema), calendarController_1.calendarController.getEvents);
router.get('/availability', (0, validate_1.validateQuery)(availabilityQuerySchema), calendarController_1.calendarController.getDayAvailability);
exports.default = router;
//# sourceMappingURL=calendarRoutes.js.map