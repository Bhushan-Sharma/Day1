"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.authService = void 0;
const bcryptjs_1 = __importDefault(require("bcryptjs"));
const jsonwebtoken_1 = __importDefault(require("jsonwebtoken"));
const env_1 = require("../config/env");
const userRepository_1 = require("../repositories/userRepository");
const errors_1 = require("../utils/errors");
const dateTime_1 = require("../utils/dateTime");
function toPublicUser(user) {
    return {
        id: user.id,
        fullName: user.fullName,
        email: user.email,
        phone: user.phone,
        preferredLocation: user.preferredLocation,
        timezone: user.timezone,
        createdAt: user.createdAt,
    };
}
function signToken(user) {
    return jsonwebtoken_1.default.sign({ sub: user.id, email: user.email }, env_1.env.JWT_SECRET, {
        expiresIn: env_1.env.JWT_EXPIRES_IN,
    });
}
exports.authService = {
    async register(input) {
        const existing = await userRepository_1.userRepository.findByEmail(input.email);
        if (existing) {
            throw new errors_1.ConflictError('An account with this email address already exists', 'EMAIL_EXISTS');
        }
        const passwordHash = await bcryptjs_1.default.hash(input.password, 10);
        const timezone = input.timezone && (0, dateTime_1.isValidTimezone)(input.timezone) ? input.timezone : 'Asia/Kolkata';
        const user = await userRepository_1.userRepository.create({
            fullName: input.fullName.trim(),
            email: input.email.toLowerCase().trim(),
            passwordHash,
            phone: input.phone?.trim() ?? '',
            preferredLocation: input.preferredLocation?.trim() || null,
            timezone,
        });
        const token = signToken(user);
        return { token, user: toPublicUser(user) };
    },
    async login(input) {
        const user = await userRepository_1.userRepository.findByEmail(input.email);
        if (!user) {
            throw new errors_1.UnauthorizedError('Invalid email or password');
        }
        const matches = await bcryptjs_1.default.compare(input.password, user.passwordHash);
        if (!matches) {
            throw new errors_1.UnauthorizedError('Invalid email or password');
        }
        const token = signToken(user);
        return { token, user: toPublicUser(user) };
    },
    async getMe(userId) {
        const user = await userRepository_1.userRepository.findById(userId);
        if (!user)
            throw new errors_1.NotFoundError('User not found');
        return toPublicUser(user);
    },
    async updateProfile(userId, updates) {
        if (updates.timezone && !(0, dateTime_1.isValidTimezone)(updates.timezone)) {
            throw new errors_1.AppError('Invalid IANA timezone identifier', 400, 'INVALID_TIMEZONE');
        }
        const updated = await userRepository_1.userRepository.updateProfile(userId, {
            ...(updates.fullName !== undefined ? { fullName: updates.fullName.trim() } : {}),
            ...(updates.phone !== undefined ? { phone: updates.phone.trim() } : {}),
            ...(updates.preferredLocation !== undefined
                ? { preferredLocation: updates.preferredLocation ? updates.preferredLocation.trim() : null }
                : {}),
            ...(updates.timezone !== undefined ? { timezone: (0, dateTime_1.getSafeTimezone)(updates.timezone) } : {}),
        });
        if (!updated)
            throw new errors_1.NotFoundError('User not found');
        return toPublicUser(updated);
    },
};
//# sourceMappingURL=authService.js.map