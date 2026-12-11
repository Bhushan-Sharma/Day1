"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.authController = void 0;
const authService_1 = require("../services/authService");
exports.authController = {
    async register(req, res, next) {
        try {
            const result = await authService_1.authService.register(req.body);
            res.status(201).json({ success: true, data: result });
        }
        catch (error) {
            next(error);
        }
    },
    async login(req, res, next) {
        try {
            const result = await authService_1.authService.login(req.body);
            res.json({ success: true, data: result });
        }
        catch (error) {
            next(error);
        }
    },
    async me(req, res, next) {
        try {
            const user = await authService_1.authService.getMe(req.user.id);
            res.json({ success: true, data: user });
        }
        catch (error) {
            next(error);
        }
    },
    async updateProfile(req, res, next) {
        try {
            const user = await authService_1.authService.updateProfile(req.user.id, req.body);
            res.json({ success: true, data: user });
        }
        catch (error) {
            next(error);
        }
    },
};
//# sourceMappingURL=authController.js.map