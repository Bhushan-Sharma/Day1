"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
const express_1 = require("express");
const zod_1 = require("zod");
const authController_1 = require("../controllers/authController");
const auth_1 = require("../middleware/auth");
const rateLimiter_1 = require("../middleware/rateLimiter");
const validate_1 = require("../middleware/validate");
const registerSchema = zod_1.z.object({
    fullName: zod_1.z.string().min(2).max(150),
    email: zod_1.z.string().email(),
    password: zod_1.z.string().min(6).max(128),
    phone: zod_1.z.string().max(30).optional(),
    preferredLocation: zod_1.z.string().max(150).nullable().optional(),
    timezone: zod_1.z.string().max(100).optional(),
});
const loginSchema = zod_1.z.object({
    email: zod_1.z.string().email(),
    password: zod_1.z.string().min(1),
});
const updateProfileSchema = zod_1.z.object({
    fullName: zod_1.z.string().min(2).max(150).optional(),
    phone: zod_1.z.string().max(30).optional(),
    preferredLocation: zod_1.z.string().max(150).nullable().optional(),
    timezone: zod_1.z.string().max(100).optional(),
});
const router = (0, express_1.Router)();
router.post('/register', rateLimiter_1.authRateLimiter, (0, validate_1.validateBody)(registerSchema), authController_1.authController.register);
router.post('/login', rateLimiter_1.authRateLimiter, (0, validate_1.validateBody)(loginSchema), authController_1.authController.login);
router.get('/me', auth_1.authenticate, authController_1.authController.me);
router.put('/me', auth_1.authenticate, (0, validate_1.validateBody)(updateProfileSchema), authController_1.authController.updateProfile);
exports.default = router;
//# sourceMappingURL=authRoutes.js.map