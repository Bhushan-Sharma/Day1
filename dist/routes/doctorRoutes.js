"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
const express_1 = require("express");
const zod_1 = require("zod");
const doctorController_1 = require("../controllers/doctorController");
const auth_1 = require("../middleware/auth");
const validate_1 = require("../middleware/validate");
const createDoctorSchema = zod_1.z.object({
    clinicId: zod_1.z.string().uuid(),
    name: zod_1.z.string().min(2).max(150),
    specialization: zod_1.z.string().min(2).max(120),
    description: zod_1.z.string().max(1000).optional(),
});
const setScheduleSchema = zod_1.z.object({
    schedules: zod_1.z
        .array(zod_1.z.object({
        dayOfWeek: zod_1.z.number().int().min(0).max(6),
        startTime: zod_1.z.string().regex(/^\d{2}:\d{2}$/),
        endTime: zod_1.z.string().regex(/^\d{2}:\d{2}$/),
        isAvailable: zod_1.z.boolean(),
    }))
        .min(1),
});
const router = (0, express_1.Router)();
router.use(auth_1.authenticate);
router.get('/', doctorController_1.doctorController.list);
router.get('/:id', doctorController_1.doctorController.getById);
router.post('/', (0, validate_1.validateBody)(createDoctorSchema), doctorController_1.doctorController.create);
router.put('/:id/schedule', (0, validate_1.validateBody)(setScheduleSchema), doctorController_1.doctorController.setSchedule);
exports.default = router;
//# sourceMappingURL=doctorRoutes.js.map