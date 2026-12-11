import { DataTypes, Model, Optional } from 'sequelize';
import { sequelize } from '../config/database';

export type MessageRole = 'user' | 'assistant' | 'system' | 'tool';

export interface ConversationMessageAttributes {
  id: string;
  conversationId: string;
  role: MessageRole;
  content: string;
  toolName: string | null;
  toolCallId: string | null;
  createdAt?: Date;
}

export type ConversationMessageCreationAttributes = Optional<
  ConversationMessageAttributes,
  'id' | 'toolName' | 'toolCallId' | 'createdAt'
>;

export class ConversationMessage
  extends Model<ConversationMessageAttributes, ConversationMessageCreationAttributes>
  implements ConversationMessageAttributes
{
  declare id: string;
  declare conversationId: string;
  declare role: MessageRole;
  declare content: string;
  declare toolName: string | null;
  declare toolCallId: string | null;
  declare readonly createdAt: Date;
}

ConversationMessage.init(
  {
    id: {
      type: DataTypes.UUID,
      defaultValue: DataTypes.UUIDV4,
      primaryKey: true,
    },
    conversationId: {
      type: DataTypes.UUID,
      allowNull: false,
      references: { model: 'conversations', key: 'id' },
      onDelete: 'CASCADE',
    },
    role: {
      type: DataTypes.ENUM('user', 'assistant', 'system', 'tool'),
      allowNull: false,
    },
    content: {
      type: DataTypes.TEXT,
      allowNull: false,
    },
    toolName: {
      type: DataTypes.STRING(100),
      allowNull: true,
    },
    toolCallId: {
      type: DataTypes.STRING(150),
      allowNull: true,
    },
  },
  {
    sequelize,
    tableName: 'conversation_messages',
    timestamps: true,
    updatedAt: false,
    indexes: [{ fields: ['conversationId', 'createdAt'] }],
  }
);

