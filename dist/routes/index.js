"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
const express_1 = require("express");
const authRoutes_1 = __importDefault(require("./authRoutes"));
const agentRoutes_1 = __importDefault(require("./agentRoutes"));
const clinicRoutes_1 = __importDefault(require("./clinicRoutes"));
const doctorRoutes_1 = __importDefault(require("./doctorRoutes"));
const availabilityRoutes_1 = __importDefault(require("./availabilityRoutes"));
const appointmentRoutes_1 = __importDefault(require("./appointmentRoutes"));
const calendarRoutes_1 = __importDefault(require("./calendarRoutes"));
const router = (0, express_1.Router)();
router.get('/health', (_req, res) => {
    res.json({ success: true, status: 'ok', timestamp: new Date().toISOString() });
});
router.use('/auth', authRoutes_1.default);
router.use('/agent', agentRoutes_1.default);
router.use('/clinics', clinicRoutes_1.default);
router.use('/doctors', doctorRoutes_1.default);
router.use('/availability', availabilityRoutes_1.default);
router.use('/appointments', appointmentRoutes_1.default);
router.use('/calendar', calendarRoutes_1.default);
exports.default = router;
//# sourceMappingURL=index.js.map