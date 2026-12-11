"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.agentController = void 0;
const agentChatService_1 = require("../services/agentChatService");
const agentConfigService_1 = require("../services/agentConfigService");
const AgentPlatform_1 = require("../agents/domains/AgentPlatform");
exports.agentController = {
    async chat(req, res, next) {
        try {
            const result = await agentChatService_1.agentChatService.chat({
                userId: req.user.id,
                message: req.body.message,
                conversationId: req.body.conversationId,
                selectedDate: req.body.selectedDate,
                domain: req.body.domain,
            });
            res.json({ success: true, data: result });
        }
        catch (error) {
            next(error);
        }
    },
    async listConversations(req, res, next) {
        try {
            const domain = typeof req.query.domain === 'string' ? req.query.domain : 'clinic';
            const conversations = await agentChatService_1.agentChatService.listConversations(req.user.id, domain);
            res.json({ success: true, data: conversations });
        }
        catch (error) {
            next(error);
        }
    },
    async getConversation(req, res, next) {
        try {
            const conversation = await agentChatService_1.agentChatService.getConversation(String(req.params.id), req.user.id);
            res.json({ success: true, data: conversation });
        }
        catch (error) {
            next(error);
        }
    },
    async deleteConversation(req, res, next) {
        try {
            await agentChatService_1.agentChatService.deleteConversation(String(req.params.id), req.user.id);
            res.json({ success: true, data: { deleted: true } });
        }
        catch (error) {
            next(error);
        }
    },
    async getConfig(req, res, next) {
        try {
            const domain = typeof req.query.domain === 'string' ? req.query.domain : 'clinic';
            const config = await agentConfigService_1.agentConfigService.getConfig(req.user.id, domain);
            res.json({ success: true, data: config });
        }
        catch (error) {
            next(error);
        }
    },
    async updateConfig(req, res, next) {
        try {
            const domain = req.body.domain || 'clinic';
            const config = req.body.resetToDefault
                ? await agentConfigService_1.agentConfigService.resetConfig(req.user.id, domain)
                : await agentConfigService_1.agentConfigService.updateConfig(req.user.id, req.body.customInstructions || '', domain);
            res.json({ success: true, data: config });
        }
        catch (error) {
            next(error);
        }
    },
    async listDomains(_req, res) {
        res.json({ success: true, data: AgentPlatform_1.agentPlatform.listDomains() });
    },
};
//# sourceMappingURL=agentController.js.map