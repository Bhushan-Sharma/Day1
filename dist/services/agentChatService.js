"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.agentChatService = void 0;
const conversationRepository_1 = require("../repositories/conversationRepository");
const authService_1 = require("./authService");
const agentConfigService_1 = require("./agentConfigService");
const AgentPlatform_1 = require("../agents/domains/AgentPlatform");
const AgentOrchestrator_1 = require("../agents/core/AgentOrchestrator");
const openaiResponsesProvider_1 = require("../integrations/ai/openaiResponsesProvider");
const errors_1 = require("../utils/errors");
exports.agentChatService = {
    async listConversations(userId, domain = 'clinic') {
        return conversationRepository_1.conversationRepository.findAllByUser(userId, domain);
    },
    async getConversation(conversationId, userId) {
        const conv = await conversationRepository_1.conversationRepository.findByIdForUser(conversationId, userId);
        if (!conv)
            throw new errors_1.NotFoundError('Conversation not found');
        return conv;
    },
    async deleteConversation(conversationId, userId) {
        const deleted = await conversationRepository_1.conversationRepository.deleteForUser(conversationId, userId);
        if (!deleted)
            throw new errors_1.NotFoundError('Conversation not found');
    },
    async chat(params) {
        const domainId = params.domain || 'clinic';
        const domain = AgentPlatform_1.agentPlatform.getDomain(domainId);
        const user = await authService_1.authService.getMe(params.userId);
        const config = await agentConfigService_1.agentConfigService.getConfig(params.userId, domainId);
        let conversation = params.conversationId
            ? await conversationRepository_1.conversationRepository.findByIdForUser(params.conversationId, params.userId)
            : null;
        if (params.conversationId && !conversation) {
            throw new errors_1.NotFoundError('Conversation not found');
        }
        if (!conversation) {
            const initialTitle = params.message.trim().slice(0, 55) + (params.message.trim().length > 55 ? '...' : '');
            conversation = await conversationRepository_1.conversationRepository.create(params.userId, initialTitle || 'Clinic Consultation', domainId);
        }
        const previousMessages = await conversationRepository_1.conversationRepository.getMessages(conversation.id, 40);
        const history = previousMessages
            .filter((m) => m.role === 'user' || m.role === 'assistant')
            .map((m) => ({
            role: m.role,
            content: m.content,
        }));
        const instructions = await domain.buildSystemPrompt({
            user,
            customInstructions: config.customInstructions,
            selectedDate: params.selectedDate,
        });
        const toolRegistry = domain.createToolRegistry();
        const context = {
            userId: user.id,
            userTimezone: user.timezone,
            selectedDate: params.selectedDate,
            sideEffects: {
                calendarUpdated: false,
                highlightedDates: [],
                toolsExecuted: [],
            },
        };
        const result = await AgentOrchestrator_1.agentOrchestrator.run({
            provider: openaiResponsesProvider_1.openAIResponsesProvider,
            instructions,
            history,
            userMessage: params.message.trim(),
            toolRegistry,
            context,
        });
        const savedUserMsg = await conversationRepository_1.conversationRepository.addMessage({
            conversationId: conversation.id,
            role: 'user',
            content: params.message.trim(),
        });
        const savedAssistantMsg = await conversationRepository_1.conversationRepository.addMessage({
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
//# sourceMappingURL=agentChatService.js.map