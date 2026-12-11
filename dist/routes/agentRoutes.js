"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
const express_1 = require("express");
const zod_1 = require("zod");
const agentController_1 = require("../controllers/agentController");
const auth_1 = require("../middleware/auth");
const rateLimiter_1 = require("../middleware/rateLimiter");
const validate_1 = require("../middleware/validate");
const chatSchema = zod_1.z.object({
    message: zod_1.z.string().min(1, 'Message cannot be empty').max(4000),
    conversationId: zod_1.z.string().uuid().optional(),
    selectedDate: zod_1.z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional(),
    domain: zod_1.z.string().min(1).max(50).optional(),
});
const configSchema = zod_1.z.object({
    customInstructions: zod_1.z.string().max(4000).optional(),
    resetToDefault: zod_1.z.boolean().optional(),
    domain: zod_1.z.string().min(1).max(50).optional(),
});
const router = (0, express_1.Router)();
router.use(auth_1.authenticate);
router.post('/chat', rateLimiter_1.aiRateLimiter, (0, validate_1.validateBody)(chatSchema), agentController_1.agentController.chat);
router.get('/conversations', agentController_1.agentController.listConversations);
router.get('/conversations/:id', agentController_1.agentController.getConversation);
router.delete('/conversations/:id', agentController_1.agentController.deleteConversation);
router.get('/config', agentController_1.agentController.getConfig);
router.put('/config', (0, validate_1.validateBody)(configSchema), agentController_1.agentController.updateConfig);
router.get('/domains', agentController_1.agentController.listDomains);
exports.default = router;
//# sourceMappingURL=agentRoutes.js.map