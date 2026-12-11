import { ToolRegistry } from '../core/ToolRegistry';
import { createClinicToolRegistry } from './clinic/clinicTools';
import { buildClinicSystemPrompt } from './clinic/clinicPromptBuilder';
import { PublicUser } from '../../services/authService';
import { AppError } from '../../utils/errors';

export interface AgentDomain {
  id: string;
  name: string;
  description: string;
  createToolRegistry: () => ToolRegistry;
  buildSystemPrompt: (params: {
    user: PublicUser;
    customInstructions: string;
    selectedDate?: string;
  }) => Promise<string>;
}

const domains = new Map<string, AgentDomain>();

domains.set('clinic', {
  id: 'clinic',
  name: 'Clinic Appointment Assistant',
  description: 'Conversational clinic search, availability checking, and appointment scheduling.',
  createToolRegistry: createClinicToolRegistry,
  buildSystemPrompt: buildClinicSystemPrompt,
});

export const agentPlatform = {
  getDomain(domainId = 'clinic'): AgentDomain {
    const domain = domains.get(domainId);
    if (!domain) {
      throw new AppError(`Agent domain "${domainId}" is not registered`, 400, 'UNKNOWN_DOMAIN');
    }
    return domain;
  },

  registerDomain(domain: AgentDomain): void {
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

