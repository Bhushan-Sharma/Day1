import { DataTypes, Model, Optional } from 'sequelize';
import { sequelize } from '../config/database';

export type AppointmentStatus = 'confirmed' | 'cancelled' | 'completed';

export interface AppointmentAttributes {
  id: string;
  patientId: string;
  clinicId: string;
  doctorId: string;
  appointmentDate: string; // YYYY-MM-DD
  startTime: string;       // HH:mm
  endTime: string;         // HH:mm
  reason: string;
  status: AppointmentStatus;
  createdAt?: Date;
  updatedAt?: Date;
}

export type AppointmentCreationAttributes = Optional<
  AppointmentAttributes,
  'id' | 'reason' | 'status' | 'createdAt' | 'updatedAt'
>;

export class Appointment
  extends Model<AppointmentAttributes, AppointmentCreationAttributes>
  implements AppointmentAttributes
{
  declare id: string;
  declare patientId: string;
  declare clinicId: string;
  declare doctorId: string;
  declare appointmentDate: string;
  declare startTime: string;
  declare endTime: string;
  declare reason: string;
  declare status: AppointmentStatus;
  declare readonly createdAt: Date;
  declare readonly updatedAt: Date;
}

Appointment.init(
  {
    id: {
      type: DataTypes.UUID,
      defaultValue: DataTypes.UUIDV4,
      primaryKey: true,
    },
    patientId: {
      type: DataTypes.UUID,
      allowNull: false,
      references: { model: 'users', key: 'id' },
      onDelete: 'CASCADE',
    },
    clinicId: {
      type: DataTypes.UUID,
      allowNull: false,
      references: { model: 'clinics', key: 'id' },
      onDelete: 'CASCADE',
    },
    doctorId: {
      type: DataTypes.UUID,
      allowNull: false,
      references: { model: 'doctors', key: 'id' },
      onDelete: 'CASCADE',
    },
    appointmentDate: {
      type: DataTypes.DATEONLY,
      allowNull: false,
    },
    startTime: {
      type: DataTypes.STRING(10),
      allowNull: false,
    },
    endTime: {
      type: DataTypes.STRING(10),
      allowNull: false,
    },
    reason: {
      type: DataTypes.STRING(500),
      allowNull: false,
      defaultValue: '',
    },
    status: {
      type: DataTypes.ENUM('confirmed', 'cancelled', 'completed'),
      allowNull: false,
      defaultValue: 'confirmed',
    },
  },
  {
    sequelize,
    tableName: 'appointments',
    timestamps: true,
    indexes: [
      { fields: ['patientId', 'appointmentDate'] },
      { fields: ['clinicId', 'appointmentDate'] },
      {
        name: 'unique_confirmed_doctor_slot',
        unique: true,
        fields: ['doctorId', 'appointmentDate', 'startTime'],
        where: { status: 'confirmed' },
      },
    ],
  }
);

