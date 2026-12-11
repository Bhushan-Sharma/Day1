import { Router } from 'express';
import authRoutes from './authRoutes';
import agentRoutes from './agentRoutes';
import clinicRoutes from './clinicRoutes';
import doctorRoutes from './doctorRoutes';
import availabilityRoutes from './availabilityRoutes';
import appointmentRoutes from './appointmentRoutes';
import calendarRoutes from './calendarRoutes';

const router = Router();

router.get('/health', (_req, res) => {
  res.json({ success: true, status: 'ok', timestamp: new Date().toISOString() });
});

router.use('/auth', authRoutes);
router.use('/agent', agentRoutes);
router.use('/clinics', clinicRoutes);
router.use('/doctors', doctorRoutes);
router.use('/availability', availabilityRoutes);
router.use('/appointments', appointmentRoutes);
router.use('/calendar', calendarRoutes);

export default router;

