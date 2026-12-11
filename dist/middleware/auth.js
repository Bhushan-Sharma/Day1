"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.authenticate = authenticate;
const jsonwebtoken_1 = __importDefault(require("jsonwebtoken"));
const env_1 = require("../config/env");
const models_1 = require("../models");
const errors_1 = require("../utils/errors");
async function authenticate(req, _res, next) {
    try {
        const header = req.headers.authorization;
        if (!header || !header.startsWith('Bearer ')) {
            throw new errors_1.UnauthorizedError('Missing or invalid authorization token');
        }
        const token = header.slice('Bearer '.length).trim();
        const decoded = jsonwebtoken_1.default.verify(token, env_1.env.JWT_SECRET);
        const user = await models_1.User.findByPk(decoded.sub);
        if (!user) {
            throw new errors_1.UnauthorizedError('User account no longer exists');
        }
        req.user = {
            id: user.id,
            email: user.email,
            fullName: user.fullName,
            timezone: user.timezone,
        };
        next();
    }
    catch (error) {
        if (error instanceof errors_1.UnauthorizedError) {
            next(error);
        }
        else {
            next(new errors_1.UnauthorizedError('Invalid or expired session token'));
        }
    }
}
//# sourceMappingURL=auth.js.map