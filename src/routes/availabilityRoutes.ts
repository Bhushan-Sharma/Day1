import { Router } from 'express';
import { z } from 'zod';
import { availabilityController } from '../controllers/availabilityController';
import { authenticate } from '../middleware/auth';
import { validateQuery } from '../middleware/validate';

const availabilityQuerySchema = z
  .object({
    clinicId: z.string().uuid().optional(),
    doctorId: z.string().uuid().optional(),
    date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'date must be YYYY-MM-DD'),
  })
  .refine((val) => Boolean(val.clinicId || val.doctorId), {
    message: 'Either clinicId or doctorId is required',
  });

const router = Router();

router.use(authenticate);

router.get('/', validateQuery(availabilityQuerySchema), availabilityController.check);

export default router;

