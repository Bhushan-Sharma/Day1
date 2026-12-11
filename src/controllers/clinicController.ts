import { NextFunction, Request, Response } from 'express';
import { clinicService } from '../services/clinicService';

export const clinicController = {
  async list(req: Request, res: Response, next: NextFunction) {
    try {
      const location = typeof req.query.location === 'string' ? req.query.location : undefined;
      const specialization =
        typeof req.query.specialization === 'string' ? req.query.specialization : undefined;
      const clinics = await clinicService.searchClinics({ location, specialization });
      res.json({ success: true, data: clinics });
    } catch (error) {
      next(error);
    }
  },

  async getById(req: Request, res: Response, next: NextFunction) {
    try {
      const clinic = await clinicService.getClinicDetails(String(req.params.id));
      res.json({ success: true, data: clinic });
    } catch (error) {
      next(error);
    }
  },

  async create(req: Request, res: Response, next: NextFunction) {
    try {
      const clinic = await clinicService.createClinic(req.body);
      res.status(201).json({ success: true, data: clinic });
    } catch (error) {
      next(error);
    }
  },

  async update(req: Request, res: Response, next: NextFunction) {
    try {
      const clinic = await clinicService.updateClinic(String(req.params.id), req.body);
      res.json({ success: true, data: clinic });
    } catch (error) {
      next(error);
    }
  },

  async addHoliday(req: Request, res: Response, next: NextFunction) {
    try {
      const holiday = await clinicService.addHoliday(
        String(req.params.id),
        req.body.date,
        req.body.reason
      );
      res.status(201).json({ success: true, data: holiday });
    } catch (error) {
      next(error);
    }
  },
};

