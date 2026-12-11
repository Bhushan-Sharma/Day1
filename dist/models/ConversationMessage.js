"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.ConversationMessage = void 0;
const sequelize_1 = require("sequelize");
const database_1 = require("../config/database");
class ConversationMessage extends sequelize_1.Model {
}
exports.ConversationMessage = ConversationMessage;
ConversationMessage.init({
    id: {
        type: sequelize_1.DataTypes.UUID,
        defaultValue: sequelize_1.DataTypes.UUIDV4,
        primaryKey: true,
    },
    conversationId: {
        type: sequelize_1.DataTypes.UUID,
        allowNull: false,
        references: { model: 'conversations', key: 'id' },
        onDelete: 'CASCADE',
    },
    role: {
        type: sequelize_1.DataTypes.ENUM('user', 'assistant', 'system', 'tool'),
        allowNull: false,
    },
    content: {
        type: sequelize_1.DataTypes.TEXT,
        allowNull: false,
    },
    toolName: {
        type: sequelize_1.DataTypes.STRING(100),
        allowNull: true,
    },
    toolCallId: {
        type: sequelize_1.DataTypes.STRING(150),
        allowNull: true,
    },
}, {
    sequelize: database_1.sequelize,
    tableName: 'conversation_messages',
    timestamps: true,
    updatedAt: false,
    indexes: [{ fields: ['conversationId', 'createdAt'] }],
});
//# sourceMappingURL=ConversationMessage.js.map