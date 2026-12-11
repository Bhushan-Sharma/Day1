import { NextFunction, Request, Response } from 'express';
import jwt from 'jsonwebtoken';
import { env } from '../config/env';
import { User } from '../models';
import { UnauthorizedError } from '../utils/errors';

export interface AuthenticatedRequest extends Request {
  user?: {
    id: string;
    email: string;
    fullName: string;
    timezone: string;
  };
}

interface JwtPayload {
  sub: string;
  email: string;
}

export async function authenticate(
  req: AuthenticatedRequest,
  _res: Response,
  next: NextFunction
): Promise<void> {
  try {
    const header = req.headers.authorization;
    if (!header || !header.startsWith('Bearer ')) {
      throw new UnauthorizedError('Missing or invalid authorization token');
    }

    const token = header.slice('Bearer '.length).trim();
    const decoded = jwt.verify(token, env.JWT_SECRET) as JwtPayload;
    const user = await User.findByPk(decoded.sub);
    if (!user) {
      throw new UnauthorizedError('User account no longer exists');
    }

    req.user = {
      id: user.id,
      email: user.email,
      fullName: user.fullName,
      timezone: user.timezone,
    };
    next();
  } catch (error) {
    if (error instanceof UnauthorizedError) {
      next(error);
    } else {
      next(new UnauthorizedError('Invalid or expired session token'));
    }
  }
}

