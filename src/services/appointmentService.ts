import { UniqueConstraintError } from 'sequelize';
import { sequelize, AppointmentStatus } from '../models';
import { appointmentRepository } from '../repositories/appointmentRepository';
import { userRepository } from '../repositories/userRepository';
import { availabilityService } from './availabilityService';
import { AppError, ConflictError, ForbiddenError, NotFoundError } from '../utils/errors';
import {
  addMinutesToTime,
  isValidDateString,
  isValidTimeString,
  normalizeTimeString,
} from '../utils/dateTime';

export const appointmentService = {
  async bookAppointment(params: {
    patientId: string;
    clinicId: string;
    doctorId: string;
    date: string;
    time: string;
    reason?: string;
  }) {
    if (!isValidDateString(params.date)) {
      throw new AppError('Invalid appointment date. Expected YYYY-MM-DD.', 400, 'INVALID_DATE');
    }

    const normalizedTime = normalizeTimeString(params.time);
    if (!isValidTimeString(normalizedTime)) {
      throw new AppError('Invalid appointment time. Expected HH:mm.', 400, 'INVALID_TIME');
    }

    const user = await userRepository.findById(params.patientId);
    if (!user) throw new NotFoundError('Patient account not found');

    try {
      const createdId = await sequelize.transaction(async (transaction) => {
        const availability = await availabilityService.getDoctorAvailability({
          clinicId: params.clinicId,
          doctorId: params.doctorId,
          date: params.date,
          timezone: user.timezone,
          transaction,
        });

        const matchingSlot = availability.availableSlots.find(
          (slot) => slot.startTime === normalizedTime
        );

        if (!matchingSlot) {
          throw new ConflictError(
            availability.unavailableReason ||
              `The ${normalizedTime} slot on ${params.date} is no longer available. Please choose another available slot.`,
            'SLOT_UNAVAILABLE'
          );
        }

        const endTime = addMinutesToTime(normalizedTime, availability.appointmentDuration);

        const appointment = await appointmentRepository.create(
          {
            patientId: params.patientId,
            clinicId: params.clinicId,
            doctorId: params.doctorId,
            appointmentDate: params.date,
            startTime: normalizedTime,
            endTime,
            reason: params.reason?.trim() ?? '',
          },
          transaction
        );

        return appointment.id;
      });

      return appointmentRepository.findById(createdId);
    } catch (error) {
      if (error instanceof UniqueConstraintError) {
        throw new ConflictError(
          'That appointment slot was just booked by another patient. Please select another available time.',
          'SLOT_ALREADY_BOOKED'
        );
      }
      throw error;
    }
  },

  async getUserAppointments(patientId: string, status?: AppointmentStatus) {
    return appointmentRepository.findByPatient(patientId, status);
  },

  async getAppointmentById(appointmentId: string, requestingUserId: string) {
    const appointment = await appointmentRepository.findById(appointmentId);
    if (!appointment) throw new NotFoundError('Appointment not found');
    if (appointment.patientId !== requestingUserId) {
      throw new ForbiddenError('You can only access your own appointments');
    }
    return appointment;
  },

  async cancelAppointment(appointmentId: string, requestingUserId: string) {
    const appointment = await appointmentRepository.findById(appointmentId);
    if (!appointment) throw new NotFoundError('Appointment not found');
    if (appointment.patientId !== requestingUserId) {
      throw new ForbiddenError('You can only cancel your own appointments');
    }
    if (appointment.status === 'cancelled') {
      throw new AppError('This appointment is already cancelled', 400, 'ALREADY_CANCELLED');
    }
    if (appointment.status === 'completed') {
      throw new AppError('Completed appointments cannot be cancelled', 400, 'ALREADY_COMPLETED');
    }

    await appointment.update({ status: 'cancelled' });
    return appointmentRepository.findById(appointment.id);
  },

  async rescheduleAppointment(params: {
    appointmentId: string;
    requestingUserId: string;
    newDate: string;
    newTime: string;
  }) {
    if (!isValidDateString(params.newDate)) {
      throw new AppError('Invalid newDate. Expected YYYY-MM-DD.', 400, 'INVALID_DATE');
    }
    const normalizedTime = normalizeTimeString(params.newTime);
    if (!isValidTimeString(normalizedTime)) {
      throw new AppError('Invalid newTime. Expected HH:mm.', 400, 'INVALID_TIME');
    }

    const user = await userRepository.findById(params.requestingUserId);
    if (!user) throw new NotFoundError('User account not found');

    try {
      await sequelize.transaction(async (transaction) => {
        const appointment = await appointmentRepository.findById(params.appointmentId, transaction);
        if (!appointment) throw new NotFoundError('Appointment not found');
        if (appointment.patientId !== params.requestingUserId) {
          throw new ForbiddenError('You can only reschedule your own appointments');
        }
        if (appointment.status !== 'confirmed') {
          throw new AppError(
            `Cannot reschedule an appointment with status "${appointment.status}"`,
            400,
            'INVALID_STATUS'
          );
        }

        if (
          appointment.appointmentDate === params.newDate &&
          appointment.startTime === normalizedTime
        ) {
          throw new AppError(
            'New date and time are the same as the current appointment.',
            400,
            'SAME_SLOT'
          );
        }

        const availability = await availabilityService.getDoctorAvailability({
          clinicId: appointment.clinicId,
          doctorId: appointment.doctorId,
          date: params.newDate,
          timezone: user.timezone,
          transaction,
        });

        const matchingSlot = availability.availableSlots.find(
          (slot) => slot.startTime === normalizedTime
        );

        if (!matchingSlot) {
          throw new ConflictError(
            availability.unavailableReason ||
              `The ${normalizedTime} slot on ${params.newDate} is unavailable.`,
            'SLOT_UNAVAILABLE'
          );
        }

        const endTime = addMinutesToTime(normalizedTime, availability.appointmentDuration);

        await appointment.update(
          {
            appointmentDate: params.newDate,
            startTime: normalizedTime,
            endTime,
          },
          { transaction }
        );
      });

      return appointmentRepository.findById(params.appointmentId);
    } catch (error) {
      if (error instanceof UniqueConstraintError) {
        throw new ConflictError(
          'That new appointment slot was just booked. Please select another available time.',
          'SLOT_ALREADY_BOOKED'
        );
      }
      throw error;
    }
  },
};

