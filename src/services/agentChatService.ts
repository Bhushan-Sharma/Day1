import { conversationRepository } from '../repositories/conversationRepository';
import { authService } from './authService';
import { agentConfigService } from './agentConfigService';
import { agentPlatform } from '../agents/domains/AgentPlatform';
import { agentOrchestrator } from '../agents/core/AgentOrchestrator';
import { openAIResponsesProvider } from '../integrations/ai/openaiResponsesProvider';
import { ToolExecutionContext } from '../agents/core/ToolRegistry';
import { NotFoundError } from '../utils/errors';

export const agentChatService = {
  async listConversations(userId: string, domain = 'clinic') {
    return conversationRepository.findAllByUser(userId, domain);
  },

  async getConversation(conversationId: string, userId: string) {
    const conv = await conversationRepository.findByIdForUser(conversationId, userId);
    if (!conv) throw new NotFoundError('Conversation not found');
    return conv;
  },

  async deleteConversation(conversationId: string, userId: string) {
    const deleted = await conversationRepository.deleteForUser(conversationId, userId);
    if (!deleted) throw new NotFoundError('Conversation not found');
  },

  async chat(params: {
    userId: string;
    message: string;
    conversationId?: string;
    selectedDate?: string;
    domain?: string;
  }) {
    const domainId = params.domain || 'clinic';
    const domain = agentPlatform.getDomain(domainId);
    const user = await authService.getMe(params.userId);
    const config = await agentConfigService.getConfig(params.userId, domainId);

    let conversation = params.conversationId
      ? await conversationRepository.findByIdForUser(params.conversationId, params.userId)
      : null;

    if (params.conversationId && !conversation) {
      throw new NotFoundError('Conversation not found');
    }

    if (!conversation) {
      const initialTitle =
        params.message.trim().slice(0, 55) + (params.message.trim().length > 55 ? '...' : '');
      conversation = await conversationRepository.create(
        params.userId,
        initialTitle || 'Clinic Consultation',
        domainId
      );
    }

    const previousMessages = await conversationRepository.getMessages(conversation.id, 40);
    const history = previousMessages
      .filter((m) => m.role === 'user' || m.role === 'assistant')
      .map((m) => ({
        role: m.role as 'user' | 'assistant',
        content: m.content,
      }));

    const instructions = await domain.buildSystemPrompt({
      user,
      customInstructions: config.customInstructions,
      selectedDate: params.selectedDate,
    });

    const toolRegistry = domain.createToolRegistry();
    const context: ToolExecutionContext = {
      userId: user.id,
      userTimezone: user.timezone,
      selectedDate: params.selectedDate,
      sideEffects: {
        calendarUpdated: false,
        highlightedDates: [],
        toolsExecuted: [],
      },
    };

    const result = await agentOrchestrator.run({
      provider: openAIResponsesProvider,
      instructions,
      history,
      userMessage: params.message.trim(),
      toolRegistry,
      context,
    });

    const savedUserMsg = await conversationRepository.addMessage({
      conversationId: conversation.id,
      role: 'user',
      content: params.message.trim(),
    });

    const savedAssistantMsg = await conversationRepository.addMessage({
      conversationId: conversation.id,
      role: 'assistant',
      content: result.reply,
    });

    return {
      conversationId: conversation.id,
      title: conversation.title,
      userMessage: savedUserMsg,
      assistantMessage: savedAssistantMsg,
      reply: result.reply,
      sideEffects: result.sideEffects,
    };
  },
};
