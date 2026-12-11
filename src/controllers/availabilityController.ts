import { NextFunction, Response } from 'express';
import { AuthenticatedRequest } from '../middleware/auth';
import { availabilityService } from '../services/availabilityService';

export const availabilityController = {
  async check(req: AuthenticatedRequest, res: Response, next: NextFunction) {
    try {
      const query = res.locals.validatedQuery as {
        clinicId?: string;
        doctorId?: string;
        date: string;
      };
      const result = await availabilityService.checkAvailability({
        clinicId: query.clinicId,
        doctorId: query.doctorId,
        date: query.date,
        timezone: req.user?.timezone,
      });
      res.json({ success: true, data: result });
    } catch (error) {
      next(error);
    }
  },
};

