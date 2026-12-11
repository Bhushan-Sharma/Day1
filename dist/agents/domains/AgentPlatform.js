"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.agentPlatform = void 0;
const clinicTools_1 = require("./clinic/clinicTools");
const clinicPromptBuilder_1 = require("./clinic/clinicPromptBuilder");
const errors_1 = require("../../utils/errors");
const domains = new Map();
domains.set('clinic', {
    id: 'clinic',
    name: 'Clinic Appointment Assistant',
    description: 'Conversational clinic search, availability checking, and appointment scheduling.',
    createToolRegistry: clinicTools_1.createClinicToolRegistry,
    buildSystemPrompt: clinicPromptBuilder_1.buildClinicSystemPrompt,
});
exports.agentPlatform = {
    getDomain(domainId = 'clinic') {
        const domain = domains.get(domainId);
        if (!domain) {
            throw new errors_1.AppError(`Agent domain "${domainId}" is not registered`, 400, 'UNKNOWN_DOMAIN');
        }
        return domain;
    },
    registerDomain(domain) {
        domains.set(domain.id, domain);
    },
    listDomains() {
        return Array.from(domains.values()).map((d) => ({
            id: d.id,
            name: d.name,
            description: d.description,
        }));
    },
};
//# sourceMappingURL=AgentPlatform.js.map