"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.Appointment = void 0;
const sequelize_1 = require("sequelize");
const database_1 = require("../config/database");
class Appointment extends sequelize_1.Model {
}
exports.Appointment = Appointment;
Appointment.init({
    id: {
        type: sequelize_1.DataTypes.UUID,
        defaultValue: sequelize_1.DataTypes.UUIDV4,
        primaryKey: true,
    },
    patientId: {
        type: sequelize_1.DataTypes.UUID,
        allowNull: false,
        references: { model: 'users', key: 'id' },
        onDelete: 'CASCADE',
    },
    clinicId: {
        type: sequelize_1.DataTypes.UUID,
        allowNull: false,
        references: { model: 'clinics', key: 'id' },
        onDelete: 'CASCADE',
    },
    doctorId: {
        type: sequelize_1.DataTypes.UUID,
        allowNull: false,
        references: { model: 'doctors', key: 'id' },
        onDelete: 'CASCADE',
    },
    appointmentDate: {
        type: sequelize_1.DataTypes.DATEONLY,
        allowNull: false,
    },
    startTime: {
        type: sequelize_1.DataTypes.STRING(10),
        allowNull: false,
    },
    endTime: {
        type: sequelize_1.DataTypes.STRING(10),
        allowNull: false,
    },
    reason: {
        type: sequelize_1.DataTypes.STRING(500),
        allowNull: false,
        defaultValue: '',
    },
    status: {
        type: sequelize_1.DataTypes.ENUM('confirmed', 'cancelled', 'completed'),
        allowNull: false,
        defaultValue: 'confirmed',
    },
}, {
    sequelize: database_1.sequelize,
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
});
//# sourceMappingURL=Appointment.js.map