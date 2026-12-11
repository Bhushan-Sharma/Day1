"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.validateBody = validateBody;
exports.validateQuery = validateQuery;
const errors_1 = require("../utils/errors");
function validateBody(schema) {
    return (req, _res, next) => {
        const result = schema.safeParse(req.body);
        if (!result.success) {
            next(new errors_1.AppError('Validation failed', 400, 'VALIDATION_ERROR', result.error.flatten().fieldErrors));
            return;
        }
        req.body = result.data;
        next();
    };
}
function validateQuery(schema) {
    return (req, res, next) => {
        const result = schema.safeParse(req.query);
        if (!result.success) {
            next(new errors_1.AppError('Invalid query parameters', 400, 'VALIDATION_ERROR', result.error.flatten().fieldErrors));
            return;
        }
        res.locals.validatedQuery = result.data;
        next();
    };
}
//# sourceMappingURL=validate.js.map