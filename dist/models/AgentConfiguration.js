"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.AgentConfiguration = void 0;
const sequelize_1 = require("sequelize");
const database_1 = require("../config/database");
class AgentConfiguration extends sequelize_1.Model {
}
exports.AgentConfiguration = AgentConfiguration;
AgentConfiguration.init({
    id: {
        type: sequelize_1.DataTypes.UUID,
        defaultValue: sequelize_1.DataTypes.UUIDV4,
        primaryKey: true,
    },
    userId: {
        type: sequelize_1.DataTypes.UUID,
        allowNull: false,
        references: { model: 'users', key: 'id' },
        onDelete: 'CASCADE',
    },
    domain: {
        type: sequelize_1.DataTypes.STRING(50),
        allowNull: false,
        defaultValue: 'clinic',
    },
    customInstructions: {
        type: sequelize_1.DataTypes.TEXT,
        allowNull: false,
        defaultValue: '',
    },
}, {
    sequelize: database_1.sequelize,
    tableName: 'agent_configurations',
    timestamps: true,
    indexes: [{ unique: true, fields: ['userId', 'domain'] }],
});
//# sourceMappingURL=AgentConfiguration.js.map