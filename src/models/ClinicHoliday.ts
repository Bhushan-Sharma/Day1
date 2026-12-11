import { DataTypes, Model, Optional } from 'sequelize';
import { sequelize } from '../config/database';

export interface ClinicHolidayAttributes {
  id: string;
  clinicId: string;
  date: string; // YYYY-MM-DD
  reason: string;
  createdAt?: Date;
  updatedAt?: Date;
}

export type ClinicHolidayCreationAttributes = Optional<
  ClinicHolidayAttributes,
  'id' | 'createdAt' | 'updatedAt'
>;

export class ClinicHoliday
  extends Model<ClinicHolidayAttributes, ClinicHolidayCreationAttributes>
  implements ClinicHolidayAttributes
{
  declare id: string;
  declare clinicId: string;
  declare date: string;
  declare reason: string;
  declare readonly createdAt: Date;
  declare readonly updatedAt: Date;
}

ClinicHoliday.init(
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
    date: {
      type: DataTypes.DATEONLY,
      allowNull: false,
    },
    reason: {
      type: DataTypes.STRING(255),
      allowNull: false,
      defaultValue: 'Clinic Holiday',
    },
  },
  {
    sequelize,
    tableName: 'clinic_holidays',
    timestamps: true,
    indexes: [{ unique: true, fields: ['clinicId', 'date'] }],
  }
);

