import { NextFunction, Request, Response } from 'express';
import { ZodType } from 'zod';
import { AppError } from '../utils/errors';

export function validateBody<T>(schema: ZodType<T>) {
  return (req: Request, _res: Response, next: NextFunction): void => {
    const result = schema.safeParse(req.body);
    if (!result.success) {
      next(
        new AppError('Validation failed', 400, 'VALIDATION_ERROR', result.error.flatten().fieldErrors)
      );
      return;
    }
    req.body = result.data;
    next();
  };
}

export function validateQuery<T>(schema: ZodType<T>) {
  return (req: Request, res: Response, next: NextFunction): void => {
    const result = schema.safeParse(req.query);
    if (!result.success) {
      next(
        new AppError('Invalid query parameters', 400, 'VALIDATION_ERROR', result.error.flatten().fieldErrors)
      );
      return;
    }
    res.locals.validatedQuery = result.data;
    next();
  };
}

