"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.agentConfigService = exports.DEFAULT_CUSTOM_INSTRUCTIONS = void 0;
const agentConfigRepository_1 = require("../repositories/agentConfigRepository");
exports.DEFAULT_CUSTOM_INSTRUCTIONS = 'You are a friendly and concise clinic appointment assistant. Speak politely, keep responses brief and easy to follow (especially for voice users), and ask one question at a time when gathering missing booking details.';
exports.agentConfigService = {
    async getConfig(userId, domain = 'clinic') {
        const config = await agentConfigRepository_1.agentConfigRepository.findByUser(userId, domain);
        return {
            domain,
            customInstructions: config?.customInstructions || exports.DEFAULT_CUSTOM_INSTRUCTIONS,
            defaultInstructions: exports.DEFAULT_CUSTOM_INSTRUCTIONS,
            isCustomized: Boolean(config && config.customInstructions.trim() !== ''),
            updatedAt: config?.updatedAt ?? null,
        };
    },
    async updateConfig(userId, customInstructions, domain = 'clinic') {
        const cleaned = customInstructions.trim();
        const saved = await agentConfigRepository_1.agentConfigRepository.upsert(userId, cleaned || exports.DEFAULT_CUSTOM_INSTRUCTIONS, domain);
        return {
            domain: saved.domain,
            customInstructions: saved.customInstructions,
            defaultInstructions: exports.DEFAULT_CUSTOM_INSTRUCTIONS,
            isCustomized: saved.customInstructions !== exports.DEFAULT_CUSTOM_INSTRUCTIONS,
            updatedAt: saved.updatedAt,
        };
    },
    async resetConfig(userId, domain = 'clinic') {
        const saved = await agentConfigRepository_1.agentConfigRepository.upsert(userId, exports.DEFAULT_CUSTOM_INSTRUCTIONS, domain);
        return {
            domain: saved.domain,
            customInstructions: saved.customInstructions,
            defaultInstructions: exports.DEFAULT_CUSTOM_INSTRUCTIONS,
            isCustomized: false,
            updatedAt: saved.updatedAt,
        };
    },
};
//# sourceMappingURL=agentConfigService.js.map