import { Router } from 'express';
import { z } from 'zod';
import { appointmentController } from '../controllers/appointmentController';
import { authenticate } from '../middleware/auth';
import { validateBody } from '../middleware/validate';

const createAppointmentSchema = z.object({
  clinicId: z.string().uuid(),
  doctorId: z.string().uuid(),
  date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
  time: z.string().min(4).max(10),
  reason: z.string().max(500).optional(),
});

const rescheduleSchema = z.object({
  newDate: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
  newTime: z.string().min(4).max(10),
});

const router = Router();

router.use(authenticate);

router.post('/', validateBody(createAppointmentSchema), appointmentController.create);
router.get('/', appointmentController.list);
router.get('/:id', appointmentController.getById);
router.patch('/:id/cancel', appointmentController.cancel);
router.patch('/:id/reschedule', validateBody(rescheduleSchema), appointmentController.reschedule);

export default router;

