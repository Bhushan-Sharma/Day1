import { NextFunction, Response } from 'express';
import { AuthenticatedRequest } from '../middleware/auth';
import { agentChatService } from '../services/agentChatService';
import { agentConfigService } from '../services/agentConfigService';
import { agentPlatform } from '../agents/domains/AgentPlatform';

export const agentController = {
  async chat(req: AuthenticatedRequest, res: Response, next: NextFunction) {
    try {
      const result = await agentChatService.chat({
        userId: req.user!.id,
        message: req.body.message,
        conversationId: req.body.conversationId,
        selectedDate: req.body.selectedDate,
        domain: req.body.domain,
      });
      res.json({ success: true, data: result });
    } catch (error) {
      next(error);
    }
  },

  async listConversations(req: AuthenticatedRequest, res: Response, next: NextFunction) {
    try {
      const domain = typeof req.query.domain === 'string' ? req.query.domain : 'clinic';
      const conversations = await agentChatService.listConversations(req.user!.id, domain);
      res.json({ success: true, data: conversations });
    } catch (error) {
      next(error);
    }
  },

  async getConversation(req: AuthenticatedRequest, res: Response, next: NextFunction) {
    try {
      const conversation = await agentChatService.getConversation(
        String(req.params.id),
        req.user!.id
      );
      res.json({ success: true, data: conversation });
    } catch (error) {
      next(error);
    }
  },

  async deleteConversation(req: AuthenticatedRequest, res: Response, next: NextFunction) {
    try {
      await agentChatService.deleteConversation(String(req.params.id), req.user!.id);
      res.json({ success: true, data: { deleted: true } });
    } catch (error) {
      next(error);
    }
  },

  async getConfig(req: AuthenticatedRequest, res: Response, next: NextFunction) {
    try {
      const domain = typeof req.query.domain === 'string' ? req.query.domain : 'clinic';
      const config = await agentConfigService.getConfig(req.user!.id, domain);
      res.json({ success: true, data: config });
    } catch (error) {
      next(error);
    }
  },

  async updateConfig(req: AuthenticatedRequest, res: Response, next: NextFunction) {
    try {
      const domain = req.body.domain || 'clinic';
      const config = req.body.resetToDefault
        ? await agentConfigService.resetConfig(req.user!.id, domain)
        : await agentConfigService.updateConfig(
            req.user!.id,
            req.body.customInstructions || '',
            domain
          );
      res.json({ success: true, data: config });
    } catch (error) {
      next(error);
    }
  },

  async listDomains(_req: AuthenticatedRequest, res: Response) {
    res.json({ success: true, data: agentPlatform.listDomains() });
  },
};

