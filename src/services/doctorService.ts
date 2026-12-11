import { clinicRepository } from '../repositories/clinicRepository';
import { doctorRepository } from '../repositories/doctorRepository';
import { AppError, NotFoundError } from '../utils/errors';
import { isValidTimeString } from '../utils/dateTime';

export const doctorService = {
  async searchDoctors(filters?: { clinicId?: string; specialization?: string }) {
    return doctorRepository.findAll(filters);
  },

  async getDoctorDetails(doctorId: string) {
    const doctor = await doctorRepository.findById(doctorId);
    if (!doctor || !doctor.isActive) {
      throw new NotFoundError('Doctor not found');
    }
    return doctor;
  },

  async createDoctor(data: {
    clinicId: string;
    name: string;
    specialization: string;
    description?: string;
  }) {
    const clinic = await clinicRepository.findByIdWithDetails(data.clinicId);
    if (!clinic) throw new NotFoundError('Clinic not found');
    return doctorRepository.create(data);
  },

  async setSchedule(
    doctorId: string,
    schedules: Array<{
      dayOfWeek: number;
      startTime: string;
      endTime: string;
      isAvailable: boolean;
    }>
  ) {
    const doctor = await doctorRepository.findById(doctorId);
    if (!doctor) throw new NotFoundError('Doctor not found');

    for (const s of schedules) {
      if (!isValidTimeString(s.startTime) || !isValidTimeString(s.endTime)) {
        throw new AppError('Invalid schedule time format (expected HH:mm)', 400);
      }
      if (s.isAvailable && s.startTime >= s.endTime) {
        throw new AppError('Schedule endTime must be after startTime', 400);
      }
      await doctorRepository.upsertSchedule(
        doctorId,
        s.dayOfWeek,
        s.startTime,
        s.endTime,
        s.isAvailable
      );
    }

    return doctorRepository.findById(doctorId);
  },
};

