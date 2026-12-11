import { Router } from 'express';
import { z } from 'zod';
import { agentController } from '../controllers/agentController';
import { authenticate } from '../middleware/auth';
import { aiRateLimiter } from '../middleware/rateLimiter';
import { validateBody } from '../middleware/validate';

const chatSchema = z.object({
  message: z.string().min(1, 'Message cannot be empty').max(4000),
  conversationId: z.string().uuid().optional(),
  selectedDate: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional(),
  domain: z.string().min(1).max(50).optional(),
});

const configSchema = z.object({
  customInstructions: z.string().max(4000).optional(),
  resetToDefault: z.boolean().optional(),
  domain: z.string().min(1).max(50).optional(),
});

const router = Router();

router.use(authenticate);

router.post('/chat', aiRateLimiter, validateBody(chatSchema), agentController.chat);
router.get('/conversations', agentController.listConversations);
router.get('/conversations/:id', agentController.getConversation);
router.delete('/conversations/:id', agentController.deleteConversation);
router.get('/config', agentController.getConfig);
router.put('/config', validateBody(configSchema), agentController.updateConfig);
router.get('/domains', agentController.listDomains);

export default router;

