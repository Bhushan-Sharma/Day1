"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.DoctorSchedule = void 0;
const sequelize_1 = require("sequelize");
const database_1 = require("../config/database");
class DoctorSchedule extends sequelize_1.Model {
}
exports.DoctorSchedule = DoctorSchedule;
DoctorSchedule.init({
    id: {
        type: sequelize_1.DataTypes.UUID,
        defaultValue: sequelize_1.DataTypes.UUIDV4,
        primaryKey: true,
    },
    doctorId: {
        type: sequelize_1.DataTypes.UUID,
        allowNull: false,
        references: { model: 'doctors', key: 'id' },
        onDelete: 'CASCADE',
    },
    dayOfWeek: {
        type: sequelize_1.DataTypes.INTEGER,
        allowNull: false,
        validate: { min: 0, max: 6 },
    },
    startTime: {
        type: sequelize_1.DataTypes.STRING(10),
        allowNull: false,
    },
    endTime: {
        type: sequelize_1.DataTypes.STRING(10),
        allowNull: false,
    },
    isAvailable: {
        type: sequelize_1.DataTypes.BOOLEAN,
        allowNull: false,
        defaultValue: true,
    },
}, {
    sequelize: database_1.sequelize,
    tableName: 'doctor_schedules',
    timestamps: true,
    indexes: [{ unique: true, fields: ['doctorId', 'dayOfWeek'] }],
});
//# sourceMappingURL=DoctorSchedule.js.map