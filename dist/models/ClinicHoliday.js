"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.ClinicHoliday = void 0;
const sequelize_1 = require("sequelize");
const database_1 = require("../config/database");
class ClinicHoliday extends sequelize_1.Model {
}
exports.ClinicHoliday = ClinicHoliday;
ClinicHoliday.init({
    id: {
        type: sequelize_1.DataTypes.UUID,
        defaultValue: sequelize_1.DataTypes.UUIDV4,
        primaryKey: true,
    },
    clinicId: {
        type: sequelize_1.DataTypes.UUID,
        allowNull: false,
        references: { model: 'clinics', key: 'id' },
        onDelete: 'CASCADE',
    },
    date: {
        type: sequelize_1.DataTypes.DATEONLY,
        allowNull: false,
    },
    reason: {
        type: sequelize_1.DataTypes.STRING(255),
        allowNull: false,
        defaultValue: 'Clinic Holiday',
    },
}, {
    sequelize: database_1.sequelize,
    tableName: 'clinic_holidays',
    timestamps: true,
    indexes: [{ unique: true, fields: ['clinicId', 'date'] }],
});
//# sourceMappingURL=ClinicHoliday.js.map