import { NextFunction, Response } from 'express';
import { AuthenticatedRequest } from '../middleware/auth';
import { calendarService } from '../services/calendarService';
import { availabilityService } from '../services/availabilityService';

export const calendarController = {
  async getEvents(req: AuthenticatedRequest, res: Response, next: NextFunction) {
    try {
      const query = res.locals.validatedQuery as {
        start: string;
        end: string;
        clinicId?: string;
        doctorId?: string;
      };
      const data = await calendarService.getCalendarEvents({
        userId: req.user!.id,
        start: query.start,
        end: query.end,
        clinicId: query.clinicId,
        doctorId: query.doctorId,
        timezone: req.user?.timezone,
      });
      res.json({ success: true, data });
    } catch (error) {
      next(error);
    }
  },

  async getDayAvailability(req: AuthenticatedRequest, res: Response, next: NextFunction) {
    try {
      const query = res.locals.validatedQuery as {
        clinicId?: string;
        doctorId?: string;
        date: string;
      };
      const data = await availabilityService.checkAvailability({
        clinicId: query.clinicId,
        doctorId: query.doctorId,
        date: query.date,
        timezone: req.user?.timezone,
      });
      res.json({ success: true, data });
    } catch (error) {
      next(error);
    }
  },
};

