import { Router } from 'express';
import { z } from 'zod';
import { clinicController } from '../controllers/clinicController';
import { authenticate } from '../middleware/auth';
import { validateBody } from '../middleware/validate';

const createClinicSchema = z.object({
  name: z.string().min(2).max(200),
  description: z.string().max(2000).optional(),
  address: z.string().min(3).max(300),
  city: z.string().min(2).max(120),
  phone: z.string().min(5).max(30),
  workingDays: z.array(z.string()).min(1).optional(),
  openingTime: z.string().regex(/^\d{2}:\d{2}$/),
  closingTime: z.string().regex(/^\d{2}:\d{2}$/),
  appointmentDuration: z.number().int().min(10).max(180).optional(),
  bookingPolicies: z.string().max(2000).optional(),
});

const updateClinicSchema = createClinicSchema.partial().extend({
  isActive: z.boolean().optional(),
});

const holidaySchema = z.object({
  date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
  reason: z.string().min(2).max(255),
});

const router = Router();

router.use(authenticate);

router.get('/', clinicController.list);
router.get('/:id', clinicController.getById);
router.post('/', validateBody(createClinicSchema), clinicController.create);
router.put('/:id', validateBody(updateClinicSchema), clinicController.update);
router.post('/:id/holidays', validateBody(holidaySchema), clinicController.addHoliday);

export default router;

