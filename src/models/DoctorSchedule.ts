import { DataTypes, Model, Optional } from 'sequelize';
import { sequelize } from '../config/database';

export interface DoctorScheduleAttributes {
  id: string;
  doctorId: string;
  dayOfWeek: number; // 0 (Sunday) to 6 (Saturday)
  startTime: string; // HH:mm
  endTime: string;   // HH:mm
  isAvailable: boolean;
  createdAt?: Date;
  updatedAt?: Date;
}

export type DoctorScheduleCreationAttributes = Optional<
  DoctorScheduleAttributes,
  'id' | 'isAvailable' | 'createdAt' | 'updatedAt'
>;

export class DoctorSchedule
  extends Model<DoctorScheduleAttributes, DoctorScheduleCreationAttributes>
  implements DoctorScheduleAttributes
{
  declare id: string;
  declare doctorId: string;
  declare dayOfWeek: number;
  declare startTime: string;
  declare endTime: string;
  declare isAvailable: boolean;
  declare readonly createdAt: Date;
  declare readonly updatedAt: Date;
}

DoctorSchedule.init(
  {
    id: {
      type: DataTypes.UUID,
      defaultValue: DataTypes.UUIDV4,
      primaryKey: true,
    },
    doctorId: {
      type: DataTypes.UUID,
      allowNull: false,
      references: { model: 'doctors', key: 'id' },
      onDelete: 'CASCADE',
    },
    dayOfWeek: {
      type: DataTypes.INTEGER,
      allowNull: false,
      validate: { min: 0, max: 6 },
    },
    startTime: {
      type: DataTypes.STRING(10),
      allowNull: false,
    },
    endTime: {
      type: DataTypes.STRING(10),
      allowNull: false,
    },
    isAvailable: {
      type: DataTypes.BOOLEAN,
      allowNull: false,
      defaultValue: true,
    },
  },
  {
    sequelize,
    tableName: 'doctor_schedules',
    timestamps: true,
    indexes: [{ unique: true, fields: ['doctorId', 'dayOfWeek'] }],
  }
);

