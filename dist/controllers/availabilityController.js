"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.availabilityController = void 0;
const availabilityService_1 = require("../services/availabilityService");
exports.availabilityController = {
    async check(req, res, next) {
        try {
            const query = res.locals.validatedQuery;
            const result = await availabilityService_1.availabilityService.checkAvailability({
                clinicId: query.clinicId,
                doctorId: query.doctorId,
                date: query.date,
                timezone: req.user?.timezone,
            });
            res.json({ success: true, data: result });
        }
        catch (error) {
            next(error);
        }
    },
};
//# sourceMappingURL=availabilityController.js.map