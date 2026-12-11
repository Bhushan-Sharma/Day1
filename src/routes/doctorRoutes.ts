import { Router } from 'express';
import { z } from 'zod';
import { doctorController } from '../controllers/doctorController';
import { authenticate } from '../middleware/auth';
import { validateBody } from '../middleware/validate';

const createDoctorSchema = z.object({
  clinicId: z.string().uuid(),
  name: z.string().min(2).max(150),
  specialization: z.string().min(2).max(120),
  description: z.string().max(1000).optional(),
});

const setScheduleSchema = z.object({
  schedules: z
    .array(
      z.object({
        dayOfWeek: z.number().int().min(0).max(6),
        startTime: z.string().regex(/^\d{2}:\d{2}$/),
        endTime: z.string().regex(/^\d{2}:\d{2}$/),
        isAvailable: z.boolean(),
      })
    )
    .min(1),
});

const router = Router();

router.use(authenticate);

router.get('/', doctorController.list);
router.get('/:id', doctorController.getById);
router.post('/', validateBody(createDoctorSchema), doctorController.create);
router.put('/:id/schedule', validateBody(setScheduleSchema), doctorController.setSchedule);

export default router;

