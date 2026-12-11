"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.agentConfigRepository = void 0;
const models_1 = require("../models");
exports.agentConfigRepository = {
    findByUser(userId, domain = 'clinic') {
        return models_1.AgentConfiguration.findOne({ where: { userId, domain } });
    },
    async upsert(userId, customInstructions, domain = 'clinic') {
        const existing = await models_1.AgentConfiguration.findOne({ where: { userId, domain } });
        if (existing) {
            await existing.update({ customInstructions });
            return existing;
        }
        return models_1.AgentConfiguration.create({ userId, domain, customInstructions });
    },
};
//# sourceMappingURL=agentConfigRepository.js.map