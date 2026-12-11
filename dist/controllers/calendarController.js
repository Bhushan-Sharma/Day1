"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.calendarController = void 0;
const calendarService_1 = require("../services/calendarService");
const availabilityService_1 = require("../services/availabilityService");
exports.calendarController = {
    async getEvents(req, res, next) {
        try {
            const query = res.locals.validatedQuery;
            const data = await calendarService_1.calendarService.getCalendarEvents({
                userId: req.user.id,
                start: query.start,
                end: query.end,
                clinicId: query.clinicId,
                doctorId: query.doctorId,
                timezone: req.user?.timezone,
            });
            res.json({ success: true, data });
        }
        catch (error) {
            next(error);
        }
    },
    async getDayAvailability(req, res, next) {
        try {
            const query = res.locals.validatedQuery;
            const data = await availabilityService_1.availabilityService.checkAvailability({
                clinicId: query.clinicId,
                doctorId: query.doctorId,
                date: query.date,
                timezone: req.user?.timezone,
            });
            res.json({ success: true, data });
        }
        catch (error) {
            next(error);
        }
    },
};
//# sourceMappingURL=calendarController.js.map