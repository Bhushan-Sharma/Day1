"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.conversationRepository = void 0;
const models_1 = require("../models");
exports.conversationRepository = {
    findAllByUser(userId, domain = 'clinic') {
        return models_1.Conversation.findAll({
            where: { userId, domain },
            order: [['updatedAt', 'DESC']],
        });
    },
    findByIdForUser(id, userId) {
        return models_1.Conversation.findOne({
            where: { id, userId },
            include: [
                {
                    model: models_1.ConversationMessage,
                    as: 'messages',
                    order: [['createdAt', 'ASC']],
                },
            ],
            order: [[{ model: models_1.ConversationMessage, as: 'messages' }, 'createdAt', 'ASC']],
        });
    },
    create(userId, title, domain = 'clinic') {
        return models_1.Conversation.create({ userId, title, domain });
    },
    async touchTitle(id, title) {
        await models_1.Conversation.update({ title }, { where: { id } });
    },
    addMessage(data) {
        return models_1.ConversationMessage.create({
            conversationId: data.conversationId,
            role: data.role,
            content: data.content,
            toolName: data.toolName ?? null,
            toolCallId: data.toolCallId ?? null,
        });
    },
    getMessages(conversationId, limit = 40) {
        return models_1.ConversationMessage.findAll({
            where: { conversationId },
            order: [['createdAt', 'ASC']],
            limit,
        });
    },
    async deleteForUser(id, userId) {
        return models_1.Conversation.destroy({ where: { id, userId } });
    },
};
//# sourceMappingURL=conversationRepository.js.map