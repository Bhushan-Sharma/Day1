import { Router } from 'express';
import { z } from 'zod';
import { authController } from '../controllers/authController';
import { authenticate } from '../middleware/auth';
import { authRateLimiter } from '../middleware/rateLimiter';
import { validateBody } from '../middleware/validate';

const registerSchema = z.object({
  fullName: z.string().min(2).max(150),
  email: z.string().email(),
  password: z.string().min(6).max(128),
  phone: z.string().max(30).optional(),
  preferredLocation: z.string().max(150).nullable().optional(),
  timezone: z.string().max(100).optional(),
});

const loginSchema = z.object({
  email: z.string().email(),
  password: z.string().min(1),
});

const updateProfileSchema = z.object({
  fullName: z.string().min(2).max(150).optional(),
  phone: z.string().max(30).optional(),
  preferredLocation: z.string().max(150).nullable().optional(),
  timezone: z.string().max(100).optional(),
});

const router = Router();

router.post('/register', authRateLimiter, validateBody(registerSchema), authController.register);
router.post('/login', authRateLimiter, validateBody(loginSchema), authController.login);
router.get('/me', authenticate, authController.me);
router.put('/me', authenticate, validateBody(updateProfileSchema), authController.updateProfile);

export default router;

