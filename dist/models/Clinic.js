"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.Clinic = void 0;
const sequelize_1 = require("sequelize");
const database_1 = require("../config/database");
class Clinic extends sequelize_1.Model {
}
exports.Clinic = Clinic;
Clinic.init({
    id: {
        type: sequelize_1.DataTypes.UUID,
        defaultValue: sequelize_1.DataTypes.UUIDV4,
        primaryKey: true,
    },
    name: {
        type: sequelize_1.DataTypes.STRING(200),
        allowNull: false,
    },
    description: {
        type: sequelize_1.DataTypes.TEXT,
        allowNull: false,
        defaultValue: '',
    },
    address: {
        type: sequelize_1.DataTypes.STRING(300),
        allowNull: false,
    },
    city: {
        type: sequelize_1.DataTypes.STRING(120),
        allowNull: false,
    },
    phone: {
        type: sequelize_1.DataTypes.STRING(30),
        allowNull: false,
    },
    workingDays: {
        type: sequelize_1.DataTypes.JSONB,
        allowNull: false,
        defaultValue: ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'],
    },
    openingTime: {
        type: sequelize_1.DataTypes.STRING(10),
        allowNull: false,
        defaultValue: '09:00',
    },
    closingTime: {
        type: sequelize_1.DataTypes.STRING(10),
        allowNull: false,
        defaultValue: '18:00',
    },
    appointmentDuration: {
        type: sequelize_1.DataTypes.INTEGER,
        allowNull: false,
        defaultValue: 30,
    },
    bookingPolicies: {
        type: sequelize_1.DataTypes.TEXT,
        allowNull: false,
        defaultValue: 'Please arrive 10 minutes before your scheduled appointment time.',
    },
    isActive: {
        type: sequelize_1.DataTypes.BOOLEAN,
        allowNull: false,
        defaultValue: true,
    },
}, {
    sequelize: database_1.sequelize,
    tableName: 'clinics',
    timestamps: true,
    indexes: [{ fields: ['city'] }, { fields: ['isActive'] }],
});
//# sourceMappingURL=Clinic.js.map