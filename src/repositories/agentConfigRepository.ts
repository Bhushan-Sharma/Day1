import { AgentConfiguration } from '../models';

export const agentConfigRepository = {
  findByUser(userId: string, domain = 'clinic') {
    return AgentConfiguration.findOne({ where: { userId, domain } });
  },

  async upsert(userId: string, customInstructions: string, domain = 'clinic') {
    const existing = await AgentConfiguration.findOne({ where: { userId, domain } });
    if (existing) {
      await existing.update({ customInstructions });
      return existing;
    }
    return AgentConfiguration.create({ userId, domain, customInstructions });
  },
};

