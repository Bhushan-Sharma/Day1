"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.userRepository = void 0;
const models_1 = require("../models");
exports.userRepository = {
    findById(id) {
        return models_1.User.findByPk(id);
    },
    findByEmail(email) {
        return models_1.User.findOne({ where: { email: email.toLowerCase().trim() } });
    },
    create(data) {
        return models_1.User.create({
            ...data,
            email: data.email.toLowerCase().trim(),
        });
    },
    async updateProfile(id, updates) {
        const user = await models_1.User.findByPk(id);
        if (!user)
            return null;
        await user.update(updates);
        return user;
    },
};
//# sourceMappingURL=userRepository.js.map