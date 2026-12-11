"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.errorHandler = errorHandler;
const sequelize_1 = require("sequelize");
const errors_1 = require("../utils/errors");
const env_1 = require("../config/env");
function errorHandler(err, _req, res, _next) {
    if (err instanceof errors_1.AppError) {
        res.status(err.statusCode).json({
            success: false,
            error: {
                code: err.code,
                message: err.message,
                details: err.details,
            },
        });
        return;
    }
    if (err instanceof sequelize_1.UniqueConstraintError) {
        res.status(409).json({
            success: false,
            error: {
                code: 'CONFLICT',
                message: 'A conflicting record already exists for the requested slot or identifier.',
            },
        });
        return;
    }
    console.error('[Unhandled Error]', err);
    res.status(500).json({
        success: false,
        error: {
            code: 'INTERNAL_SERVER_ERROR',
            message: env_1.env.NODE_ENV === 'development' && err instanceof Error
                ? err.message
                : 'An unexpected error occurred. Please try again later.',
        },
    });
}
//# sourceMappingURL=errorHandler.js.map