import { DataTypes, Model, Optional } from 'sequelize';
import { sequelize } from '../config/database';

export interface ClinicAttributes {
  id: string;
  name: string;
  description: string;
  address: string;
  city: string;
  phone: string;
  workingDays: string[];
  openingTime: string;
  closingTime: string;
  appointmentDuration: number;
  bookingPolicies: string;
  isActive: boolean;
  createdAt?: Date;
  updatedAt?: Date;
}

export type ClinicCreationAttributes = Optional<
  ClinicAttributes,
  'id' | 'description' | 'workingDays' | 'appointmentDuration' | 'bookingPolicies' | 'isActive' | 'createdAt' | 'updatedAt'
>;

export class Clinic extends Model<ClinicAttributes, ClinicCreationAttributes> implements ClinicAttributes {
  declare id: string;
  declare name: string;
  declare description: string;
  declare address: string;
  declare city: string;
  declare phone: string;
  declare workingDays: string[];
  declare openingTime: string;
  declare closingTime: string;
  declare appointmentDuration: number;
  declare bookingPolicies: string;
  declare isActive: boolean;
  declare readonly createdAt: Date;
  declare readonly updatedAt: Date;
}

Clinic.init(
  {
    id: {
      type: DataTypes.UUID,
      defaultValue: DataTypes.UUIDV4,
      primaryKey: true,
    },
    name: {
      type: DataTypes.STRING(200),
      allowNull: false,
    },
    description: {
      type: DataTypes.TEXT,
      allowNull: false,
      defaultValue: '',
    },
    address: {
      type: DataTypes.STRING(300),
      allowNull: false,
    },
    city: {
      type: DataTypes.STRING(120),
      allowNull: false,
    },
    phone: {
      type: DataTypes.STRING(30),
      allowNull: false,
    },
    workingDays: {
      type: DataTypes.JSONB,
      allowNull: false,
      defaultValue: ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'],
    },
    openingTime: {
      type: DataTypes.STRING(10),
      allowNull: false,
      defaultValue: '09:00',
    },
    closingTime: {
      type: DataTypes.STRING(10),
      allowNull: false,
      defaultValue: '18:00',
    },
    appointmentDuration: {
      type: DataTypes.INTEGER,
      allowNull: false,
      defaultValue: 30,
    },
    bookingPolicies: {
      type: DataTypes.TEXT,
      allowNull: false,
      defaultValue: 'Please arrive 10 minutes before your scheduled appointment time.',
    },
    isActive: {
      type: DataTypes.BOOLEAN,
      allowNull: false,
      defaultValue: true,
    },
  },
  {
    sequelize,
    tableName: 'clinics',
    timestamps: true,
    indexes: [{ fields: ['city'] }, { fields: ['isActive'] }],
  }
);

