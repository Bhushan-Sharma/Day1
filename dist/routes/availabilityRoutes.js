"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
const express_1 = require("express");
const zod_1 = require("zod");
const availabilityController_1 = require("../controllers/availabilityController");
const auth_1 = require("../middleware/auth");
const validate_1 = require("../middleware/validate");
const availabilityQuerySchema = zod_1.z
    .object({
    clinicId: zod_1.z.string().uuid().optional(),
    doctorId: zod_1.z.string().uuid().optional(),
    date: zod_1.z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'date must be YYYY-MM-DD'),
})
    .refine((val) => Boolean(val.clinicId || val.doctorId), {
    message: 'Either clinicId or doctorId is required',
});
const router = (0, express_1.Router)();
router.use(auth_1.authenticate);
router.get('/', (0, validate_1.validateQuery)(availabilityQuerySchema), availabilityController_1.availabilityController.check);
exports.default = router;
//# sourceMappingURL=availabilityRoutes.js.map