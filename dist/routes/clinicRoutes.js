"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
const express_1 = require("express");
const zod_1 = require("zod");
const clinicController_1 = require("../controllers/clinicController");
const auth_1 = require("../middleware/auth");
const validate_1 = require("../middleware/validate");
const createClinicSchema = zod_1.z.object({
    name: zod_1.z.string().min(2).max(200),
    description: zod_1.z.string().max(2000).optional(),
    address: zod_1.z.string().min(3).max(300),
    city: zod_1.z.string().min(2).max(120),
    phone: zod_1.z.string().min(5).max(30),
    workingDays: zod_1.z.array(zod_1.z.string()).min(1).optional(),
    openingTime: zod_1.z.string().regex(/^\d{2}:\d{2}$/),
    closingTime: zod_1.z.string().regex(/^\d{2}:\d{2}$/),
    appointmentDuration: zod_1.z.number().int().min(10).max(180).optional(),
    bookingPolicies: zod_1.z.string().max(2000).optional(),
});
const updateClinicSchema = createClinicSchema.partial().extend({
    isActive: zod_1.z.boolean().optional(),
});
const holidaySchema = zod_1.z.object({
    date: zod_1.z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
    reason: zod_1.z.string().min(2).max(255),
});
const router = (0, express_1.Router)();
router.use(auth_1.authenticate);
router.get('/', clinicController_1.clinicController.list);
router.get('/:id', clinicController_1.clinicController.getById);
router.post('/', (0, validate_1.validateBody)(createClinicSchema), clinicController_1.clinicController.create);
router.put('/:id', (0, validate_1.validateBody)(updateClinicSchema), clinicController_1.clinicController.update);
router.post('/:id/holidays', (0, validate_1.validateBody)(holidaySchema), clinicController_1.clinicController.addHoliday);
exports.default = router;
//# sourceMappingURL=clinicRoutes.js.map