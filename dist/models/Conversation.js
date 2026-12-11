"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.Conversation = void 0;
const sequelize_1 = require("sequelize");
const database_1 = require("../config/database");
class Conversation extends sequelize_1.Model {
}
exports.Conversation = Conversation;
Conversation.init({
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
    title: {
        type: sequelize_1.DataTypes.STRING(200),
        allowNull: false,
        defaultValue: 'New Clinic Consultation',
    },
}, {
    sequelize: database_1.sequelize,
    tableName: 'conversations',
    timestamps: true,
    indexes: [{ fields: ['userId', 'updatedAt'] }],
});
//# sourceMappingURL=Conversation.js.map