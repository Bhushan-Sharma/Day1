import { NextFunction, Request, Response } from 'express';
import { doctorService } from '../services/doctorService';

export const doctorController = {
  async list(req: Request, res: Response, next: NextFunction) {
    try {
      const clinicId = typeof req.query.clinicId === 'string' ? req.query.clinicId : undefined;
      const specialization =
        typeof req.query.specialization === 'string' ? req.query.specialization : undefined;
      const doctors = await doctorService.searchDoctors({ clinicId, specialization });
      res.json({ success: true, data: doctors });
    } catch (error) {
      next(error);
    }
  },

  async getById(req: Request, res: Response, next: NextFunction) {
    try {
      const doctor = await doctorService.getDoctorDetails(String(req.params.id));
      res.json({ success: true, data: doctor });
    } catch (error) {
      next(error);
    }
  },

  async create(req: Request, res: Response, next: NextFunction) {
    try {
      const doctor = await doctorService.createDoctor(req.body);
      res.status(201).json({ success: true, data: doctor });
    } catch (error) {
      next(error);
    }
  },

  async setSchedule(req: Request, res: Response, next: NextFunction) {
    try {
      const doctor = await doctorService.setSchedule(
        String(req.params.id),
        req.body.schedules
      );
      res.json({ success: true, data: doctor });
    } catch (error) {
      next(error);
    }
  },
};

