import { Conversation, ConversationMessage, MessageRole } from '../models';

export const conversationRepository = {
  findAllByUser(userId: string, domain = 'clinic') {
    return Conversation.findAll({
      where: { userId, domain },
      order: [['updatedAt', 'DESC']],
    });
  },

  findByIdForUser(id: string, userId: string) {
    return Conversation.findOne({
      where: { id, userId },
      include: [
        {
          model: ConversationMessage,
          as: 'messages',
          order: [['createdAt', 'ASC']],
        },
      ],
      order: [[{ model: ConversationMessage, as: 'messages' }, 'createdAt', 'ASC']],
    });
  },

  create(userId: string, title: string, domain = 'clinic') {
    return Conversation.create({ userId, title, domain });
  },

  async touchTitle(id: string, title: string) {
    await Conversation.update({ title }, { where: { id } });
  },

  addMessage(data: {
    conversationId: string;
    role: MessageRole;
    content: string;
    toolName?: string | null;
    toolCallId?: string | null;
  }) {
    return ConversationMessage.create({
      conversationId: data.conversationId,
      role: data.role,
      content: data.content,
      toolName: data.toolName ?? null,
      toolCallId: data.toolCallId ?? null,
    });
  },

  getMessages(conversationId: string, limit = 40) {
    return ConversationMessage.findAll({
      where: { conversationId },
      order: [['createdAt', 'ASC']],
      limit,
    });
  },

  async deleteForUser(id: string, userId: string) {
    return Conversation.destroy({ where: { id, userId } });
  },
};

