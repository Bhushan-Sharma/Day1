import { DataTypes, Model, Optional } from 'sequelize';
import { sequelize } from '../config/database';

export interface AgentConfigurationAttributes {
  id: string;
  userId: string;
  domain: string;
  customInstructions: string;
  createdAt?: Date;
  updatedAt?: Date;
}

export type AgentConfigurationCreationAttributes = Optional<
  AgentConfigurationAttributes,
  'id' | 'domain' | 'customInstructions' | 'createdAt' | 'updatedAt'
>;

export class AgentConfiguration
  extends Model<AgentConfigurationAttributes, AgentConfigurationCreationAttributes>
  implements AgentConfigurationAttributes
{
  declare id: string;
  declare userId: string;
  declare domain: string;
  declare customInstructions: string;
  declare readonly createdAt: Date;
  declare readonly updatedAt: Date;
}

AgentConfiguration.init(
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
    customInstructions: {
      type: DataTypes.TEXT,
      allowNull: false,
      defaultValue: '',
    },
  },
  {
    sequelize,
    tableName: 'agent_configurations',
    timestamps: true,
    indexes: [{ unique: true, fields: ['userId', 'domain'] }],
  }
);

