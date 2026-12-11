import { clinicRepository } from '../repositories/clinicRepository';
import { AppError, ConflictError, NotFoundError } from '../utils/errors';
import { isValidDateString, isValidTimeString } from '../utils/dateTime';

export const clinicService = {
  async searchClinics(filters?: { location?: string; specialization?: string }) {
    const clinics = await clinicRepository.findAllActive(filters);
    return clinics.map((clinic) => {
      const plain = clinic.get({ plain: true }) as unknown as Record<string, unknown> & {
        doctors?: Array<{ id: string; name: string; specialization: string; description: string }>;
      };
      const specializations = Array.from(
        new Set((plain.doctors ?? []).map((d) => d.specialization))
      );
      return {
        ...plain,
        specializations,
      };
    });
  },

  async getClinicDetails(clinicId: string) {
    const clinic = await clinicRepository.findByIdWithDetails(clinicId);
    if (!clinic || !clinic.isActive) {
      throw new NotFoundError('Clinic not found');
    }
    const plain = clinic.get({ plain: true }) as unknown as Record<string, unknown> & {
      doctors?: Array<{ id: string; name: string; specialization: string }>;
    };
    const specializations = Array.from(
      new Set((plain.doctors ?? []).map((d) => d.specialization))
    );
    return {
      ...plain,
      specializations,
    };
  },

  async createClinic(data: {
    name: string;
    description?: string;
    address: string;
    city: string;
    phone: string;
    workingDays?: string[];
    openingTime: string;
    closingTime: string;
    appointmentDuration?: number;
    bookingPolicies?: string;
  }) {
    if (!isValidTimeString(data.openingTime) || !isValidTimeString(data.closingTime)) {
      throw new AppError('Invalid openingTime or closingTime format (expected HH:mm)', 400);
    }
    if (data.openingTime >= data.closingTime) {
      throw new AppError('closingTime must be after openingTime', 400);
    }
    return clinicRepository.create({
      ...data,
      description: data.description ?? '',
      workingDays: data.workingDays ?? [
        'Monday',
        'Tuesday',
        'Wednesday',
        'Thursday',
        'Friday',
        'Saturday',
      ],
      appointmentDuration: data.appointmentDuration ?? 30,
      bookingPolicies:
        data.bookingPolicies ?? 'Please arrive 10 minutes before your scheduled appointment time.',
    });
  },

  async updateClinic(
    clinicId: string,
    updates: {
      name?: string;
      description?: string;
      address?: string;
      city?: string;
      phone?: string;
      workingDays?: string[];
      openingTime?: string;
      closingTime?: string;
      appointmentDuration?: number;
      bookingPolicies?: string;
      isActive?: boolean;
    }
  ) {
    if (updates.openingTime && !isValidTimeString(updates.openingTime)) {
      throw new AppError('Invalid openingTime format (expected HH:mm)', 400);
    }
    if (updates.closingTime && !isValidTimeString(updates.closingTime)) {
      throw new AppError('Invalid closingTime format (expected HH:mm)', 400);
    }
    const updated = await clinicRepository.update(clinicId, updates);
    if (!updated) throw new NotFoundError('Clinic not found');
    return updated;
  },

  async addHoliday(clinicId: string, date: string, reason: string) {
    if (!isValidDateString(date)) {
      throw new AppError('Invalid holiday date (expected YYYY-MM-DD)', 400);
    }
    const clinic = await clinicRepository.findByIdWithDetails(clinicId);
    if (!clinic) throw new NotFoundError('Clinic not found');

    const existing = await clinicRepository.findHoliday(clinicId, date);
    if (existing) {
      throw new ConflictError('A holiday is already configured for this clinic on that date');
    }

    return clinicRepository.createHoliday(clinicId, date, reason.trim() || 'Clinic Holiday');
  },
};

