import { Router } from 'express';
import { z } from 'zod';
import { calendarController } from '../controllers/calendarController';
import { authenticate } from '../middleware/auth';
import { validateQuery } from '../middleware/validate';

const eventsQuerySchema = z.object({
  start: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
  end: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
  clinicId: z.string().uuid().optional(),
  doctorId: z.string().uuid().optional(),
});

const availabilityQuerySchema = z
  .object({
    clinicId: z.string().uuid().optional(),
    doctorId: z.string().uuid().optional(),
    date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
  })
  .refine((val) => Boolean(val.clinicId || val.doctorId), {
    message: 'Either clinicId or doctorId is required',
  });

const router = Router();

router.use(authenticate);

router.get('/events', validateQuery(eventsQuerySchema), calendarController.getEvents);
router.get(
  '/availability',
  validateQuery(availabilityQuerySchema),
  calendarController.getDayAvailability
);

export default router;

