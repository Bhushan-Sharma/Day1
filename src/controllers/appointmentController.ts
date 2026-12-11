import { NextFunction, Response } from 'express';
import { AuthenticatedRequest } from '../middleware/auth';
import { appointmentService } from '../services/appointmentService';
import { AppointmentStatus } from '../models';

export const appointmentController = {
  async create(req: AuthenticatedRequest, res: Response, next: NextFunction) {
    try {
      const appointment = await appointmentService.bookAppointment({
        patientId: req.user!.id,
        clinicId: req.body.clinicId,
        doctorId: req.body.doctorId,
        date: req.body.date,
        time: req.body.time,
        reason: req.body.reason,
      });
      res.status(201).json({ success: true, data: appointment });
    } catch (error) {
      next(error);
    }
  },

  async list(req: AuthenticatedRequest, res: Response, next: NextFunction) {
    try {
      const status =
        typeof req.query.status === 'string'
          ? (req.query.status as AppointmentStatus)
          : undefined;
      const appointments = await appointmentService.getUserAppointments(req.user!.id, status);
      res.json({ success: true, data: appointments });
    } catch (error) {
      next(error);
    }
  },

  async getById(req: AuthenticatedRequest, res: Response, next: NextFunction) {
    try {
      const appointment = await appointmentService.getAppointmentById(
        String(req.params.id),
        req.user!.id
      );
      res.json({ success: true, data: appointment });
    } catch (error) {
      next(error);
    }
  },

  async cancel(req: AuthenticatedRequest, res: Response, next: NextFunction) {
    try {
      const appointment = await appointmentService.cancelAppointment(
        String(req.params.id),
        req.user!.id
      );
      res.json({ success: true, data: appointment });
    } catch (error) {
      next(error);
    }
  },

  async reschedule(req: AuthenticatedRequest, res: Response, next: NextFunction) {
    try {
      const appointment = await appointmentService.rescheduleAppointment({
        appointmentId: String(req.params.id),
        requestingUserId: req.user!.id,
        newDate: req.body.newDate,
        newTime: req.body.newTime,
      });
      res.json({ success: true, data: appointment });
    } catch (error) {
      next(error);
    }
  },
};

