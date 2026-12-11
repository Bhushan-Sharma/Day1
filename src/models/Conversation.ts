import { DataTypes, Model, Optional } from 'sequelize';
import { sequelize } from '../config/database';

export interface ConversationAttributes {
  id: string;
  userId: string;
  domain: string;
  title: string;
  createdAt?: Date;
  updatedAt?: Date;
}

export type ConversationCreationAttributes = Optional<
  ConversationAttributes,
  'id' | 'domain' | 'title' | 'createdAt' | 'updatedAt'
>;

export class Conversation
  extends Model<ConversationAttributes, ConversationCreationAttributes>
  implements ConversationAttributes
{
  declare id: string;
  declare userId: string;
  declare domain: string;
  declare title: string;
  declare readonly createdAt: Date;
  declare readonly updatedAt: Date;
}

Conversation.init(
  {
    id: {
      type: DataTypes.UUID,
      defaultValue: DataTypes.UUIDV4,
      primaryKey: true,
    },
    userId: {
      type: DataTypes.UUID,
      allowNull: false,
      references: { model: 'users', key: 'id' },
      onDelete: 'CASCADE',
    },
    domain: {
      type: DataTypes.STRING(50),
      allowNull: false,
      defaultValue: 'clinic',
    },
    title: {
      type: DataTypes.STRING(200),
      allowNull: false,
      defaultValue: 'New Clinic Consultation',
    },
  },
  {
    sequelize,
    tableName: 'conversations',
    timestamps: true,
    indexes: [{ fields: ['userId', 'updatedAt'] }],
  }
);

