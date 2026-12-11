import { DataTypes, Model, Optional } from 'sequelize';
import { sequelize } from '../config/database';

export interface DoctorAttributes {
  id: string;
  clinicId: string;
  name: string;
  specialization: string;
  description: string;
  isActive: boolean;
  createdAt?: Date;
  updatedAt?: Date;
}

export type DoctorCreationAttributes = Optional<
  DoctorAttributes,
  'id' | 'description' | 'isActive' | 'createdAt' | 'updatedAt'
>;

export class Doctor extends Model<DoctorAttributes, DoctorCreationAttributes> implements DoctorAttributes {
  declare id: string;
  declare clinicId: string;
  declare name: string;
  declare specialization: string;
  declare description: string;
  declare isActive: boolean;
  declare readonly createdAt: Date;
  declare readonly updatedAt: Date;
}

Doctor.init(
  {
    id: {
      type: DataTypes.UUID,
      defaultValue: DataTypes.UUIDV4,
      primaryKey: true,
    },
    clinicId: {
      type: DataTypes.UUID,
      allowNull: false,
      references: { model: 'clinics', key: 'id' },
      onDelete: 'CASCADE',
    },
    name: {
      type: DataTypes.STRING(150),
      allowNull: false,
    },
    specialization: {
      type: DataTypes.STRING(120),
      allowNull: false,
    },
    description: {
      type: DataTypes.TEXT,
      allowNull: false,
      defaultValue: '',
    },
    isActive: {
      type: DataTypes.BOOLEAN,
      allowNull: false,
      defaultValue: true,
    },
  },
  {
    sequelize,
    tableName: 'doctors',
    timestamps: true,
    indexes: [{ fields: ['clinicId'] }, { fields: ['specialization'] }],
  }
);

