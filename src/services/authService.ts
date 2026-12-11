import bcrypt from 'bcryptjs';
import jwt from 'jsonwebtoken';
import { env } from '../config/env';
import { User } from '../models';
import { userRepository } from '../repositories/userRepository';
import { AppError, ConflictError, NotFoundError, UnauthorizedError } from '../utils/errors';
import { getSafeTimezone, isValidTimezone } from '../utils/dateTime';

export interface PublicUser {
  id: string;
  fullName: string;
  email: string;
  phone: string;
  preferredLocation: string | null;
  timezone: string;
  createdAt: Date;
}

function toPublicUser(user: User): PublicUser {
  return {
    id: user.id,
    fullName: user.fullName,
    email: user.email,
    phone: user.phone,
    preferredLocation: user.preferredLocation,
    timezone: user.timezone,
    createdAt: user.createdAt,
  };
}

function signToken(user: User): string {
  return jwt.sign({ sub: user.id, email: user.email }, env.JWT_SECRET, {
    expiresIn: env.JWT_EXPIRES_IN as jwt.SignOptions['expiresIn'],
  });
}

export const authService = {
  async register(input: {
    fullName: string;
    email: string;
    password: string;
    phone?: string;
    preferredLocation?: string | null;
    timezone?: string;
  }) {
    const existing = await userRepository.findByEmail(input.email);
    if (existing) {
      throw new ConflictError('An account with this email address already exists', 'EMAIL_EXISTS');
    }

    const passwordHash = await bcrypt.hash(input.password, 10);
    const timezone = input.timezone && isValidTimezone(input.timezone) ? input.timezone : 'Asia/Kolkata';

    const user = await userRepository.create({
      fullName: input.fullName.trim(),
      email: input.email.toLowerCase().trim(),
      passwordHash,
      phone: input.phone?.trim() ?? '',
      preferredLocation: input.preferredLocation?.trim() || null,
      timezone,
    });

    const token = signToken(user);
    return { token, user: toPublicUser(user) };
  },

  async login(input: { email: string; password: string }) {
    const user = await userRepository.findByEmail(input.email);
    if (!user) {
      throw new UnauthorizedError('Invalid email or password');
    }

    const matches = await bcrypt.compare(input.password, user.passwordHash);
    if (!matches) {
      throw new UnauthorizedError('Invalid email or password');
    }

    const token = signToken(user);
    return { token, user: toPublicUser(user) };
  },

  async getMe(userId: string) {
    const user = await userRepository.findById(userId);
    if (!user) throw new NotFoundError('User not found');
    return toPublicUser(user);
  },

  async updateProfile(
    userId: string,
    updates: {
      fullName?: string;
      phone?: string;
      preferredLocation?: string | null;
      timezone?: string;
    }
  ) {
    if (updates.timezone && !isValidTimezone(updates.timezone)) {
      throw new AppError('Invalid IANA timezone identifier', 400, 'INVALID_TIMEZONE');
    }

    const updated = await userRepository.updateProfile(userId, {
      ...(updates.fullName !== undefined ? { fullName: updates.fullName.trim() } : {}),
      ...(updates.phone !== undefined ? { phone: updates.phone.trim() } : {}),
      ...(updates.preferredLocation !== undefined
        ? { preferredLocation: updates.preferredLocation ? updates.preferredLocation.trim() : null }
        : {}),
      ...(updates.timezone !== undefined ? { timezone: getSafeTimezone(updates.timezone) } : {}),
    });

    if (!updated) throw new NotFoundError('User not found');
    return toPublicUser(updated);
  },
};

