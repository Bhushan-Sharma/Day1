import { agentConfigRepository } from '../repositories/agentConfigRepository';

export const DEFAULT_CUSTOM_INSTRUCTIONS =
  'You are a friendly and concise clinic appointment assistant. Speak politely, keep responses brief and easy to follow (especially for voice users), and ask one question at a time when gathering missing booking details.';

export const agentConfigService = {
  async getConfig(userId: string, domain = 'clinic') {
    const config = await agentConfigRepository.findByUser(userId, domain);
    return {
      domain,
      customInstructions: config?.customInstructions || DEFAULT_CUSTOM_INSTRUCTIONS,
      defaultInstructions: DEFAULT_CUSTOM_INSTRUCTIONS,
      isCustomized: Boolean(config && config.customInstructions.trim() !== ''),
      updatedAt: config?.updatedAt ?? null,
    };
  },

  async updateConfig(userId: string, customInstructions: string, domain = 'clinic') {
    const cleaned = customInstructions.trim();
    const saved = await agentConfigRepository.upsert(
      userId,
      cleaned || DEFAULT_CUSTOM_INSTRUCTIONS,
      domain
    );
    return {
      domain: saved.domain,
      customInstructions: saved.customInstructions,
      defaultInstructions: DEFAULT_CUSTOM_INSTRUCTIONS,
      isCustomized: saved.customInstructions !== DEFAULT_CUSTOM_INSTRUCTIONS,
      updatedAt: saved.updatedAt,
    };
  },

  async resetConfig(userId: string, domain = 'clinic') {
    const saved = await agentConfigRepository.upsert(userId, DEFAULT_CUSTOM_INSTRUCTIONS, domain);
    return {
      domain: saved.domain,
      customInstructions: saved.customInstructions,
      defaultInstructions: DEFAULT_CUSTOM_INSTRUCTIONS,
      isCustomized: false,
      updatedAt: saved.updatedAt,
    };
  },
};

