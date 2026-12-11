import { Transaction } from 'sequelize';
import { Clinic, Doctor, DoctorSchedule } from '../models';
import { appointmentRepository } from '../repositories/appointmentRepository';
import { clinicRepository } from '../repositories/clinicRepository';
import { doctorRepository } from '../repositories/doctorRepository';
import { AppError, NotFoundError } from '../utils/errors';
import {
  generateTimeSlots,
  getCurrentDateInTimezone,
  getCurrentTimeInTimezone,
  getDayOfWeekFromDate,
  getSafeTimezone,
  getWeekdayNameFromDate,
  isValidDateString,
  timeToMinutes,
} from '../utils/dateTime';

export interface DoctorAvailabilityResult {
  clinicId: string;
  clinicName: string;
  doctorId: string;
  doctorName: string;
  specialization: string;
  date: string;
  weekday: string;
  isClinicOpen: boolean;
  isHoliday: boolean;
  holidayReason?: string;
  isDoctorWorking: boolean;
  unavailableReason?: string;
  appointmentDuration: number;
  availableSlots: Array<{ startTime: string; endTime: string }>;
  bookedSlots: Array<{ startTime: string; endTime: string }>;
}

function computeIntersection(aStart: string, aEnd: string, bStart: string, bEnd: string) {
  const start = timeToMinutes(aStart) > timeToMinutes(bStart) ? aStart : bStart;
  const end = timeToMinutes(aEnd) < timeToMinutes(bEnd) ? aEnd : bEnd;
  if (timeToMinutes(start) >= timeToMinutes(end)) return null;
  return { start, end };
}

export const availabilityService = {
  async getDoctorAvailability(params: {
    clinicId: string;
    doctorId: string;
    date: string;
    timezone?: string;
    transaction?: Transaction;
  }): Promise<DoctorAvailabilityResult> {
    if (!isValidDateString(params.date)) {
      throw new AppError('Invalid date format. Expected YYYY-MM-DD.', 400, 'INVALID_DATE');
    }

    const clinic = await Clinic.findByPk(params.clinicId, { transaction: params.transaction });
    if (!clinic || !clinic.isActive) {
      throw new NotFoundError('Clinic not found');
    }

    const doctor = await Doctor.findOne({
      where: { id: params.doctorId, clinicId: params.clinicId, isActive: true },
      include: [{ model: DoctorSchedule, as: 'schedules' }],
      transaction: params.transaction,
    });
    if (!doctor) {
      throw new NotFoundError('Doctor not found at the specified clinic');
    }

    const tz = getSafeTimezone(params.timezone);
    const todayInTz = getCurrentDateInTimezone(tz);
    const currentTimeInTz = getCurrentTimeInTimezone(tz);
    const weekday = getWeekdayNameFromDate(params.date);
    const dayOfWeek = getDayOfWeekFromDate(params.date);

    if (params.date < todayInTz) {
      return {
        clinicId: clinic.id,
        clinicName: clinic.name,
        doctorId: doctor.id,
        doctorName: doctor.name,
        specialization: doctor.specialization,
        date: params.date,
        weekday,
        isClinicOpen: false,
        isHoliday: false,
        isDoctorWorking: false,
        unavailableReason: 'Cannot book appointments in the past.',
        appointmentDuration: clinic.appointmentDuration,
        availableSlots: [],
        bookedSlots: [],
      };
    }

    const holiday = await clinicRepository.findHoliday(clinic.id, params.date);
    if (holiday) {
      return {
        clinicId: clinic.id,
        clinicName: clinic.name,
        doctorId: doctor.id,
        doctorName: doctor.name,
        specialization: doctor.specialization,
        date: params.date,
        weekday,
        isClinicOpen: false,
        isHoliday: true,
        holidayReason: holiday.reason,
        isDoctorWorking: false,
        unavailableReason: `${clinic.name} is closed on ${params.date} for ${holiday.reason}.`,
        appointmentDuration: clinic.appointmentDuration,
        availableSlots: [],
        bookedSlots: [],
      };
    }

    const isClinicOpen = clinic.workingDays.includes(weekday);
    if (!isClinicOpen) {
      return {
        clinicId: clinic.id,
        clinicName: clinic.name,
        doctorId: doctor.id,
        doctorName: doctor.name,
        specialization: doctor.specialization,
        date: params.date,
        weekday,
        isClinicOpen: false,
        isHoliday: false,
        isDoctorWorking: false,
        unavailableReason: `${clinic.name} is closed on ${weekday}s.`,
        appointmentDuration: clinic.appointmentDuration,
        availableSlots: [],
        bookedSlots: [],
      };
    }

    const schedules = (doctor.get('schedules') as DoctorSchedule[] | undefined) ?? [];
    const daySchedule = schedules.find((s) => s.dayOfWeek === dayOfWeek);

    if (!daySchedule || !daySchedule.isAvailable) {
      return {
        clinicId: clinic.id,
        clinicName: clinic.name,
        doctorId: doctor.id,
        doctorName: doctor.name,
        specialization: doctor.specialization,
        date: params.date,
        weekday,
        isClinicOpen: true,
        isHoliday: false,
        isDoctorWorking: false,
        unavailableReason: `${doctor.name} is not scheduled on ${weekday}s.`,
        appointmentDuration: clinic.appointmentDuration,
        availableSlots: [],
        bookedSlots: [],
      };
    }

    const window = computeIntersection(
      clinic.openingTime,
      clinic.closingTime,
      daySchedule.startTime,
      daySchedule.endTime
    );

    if (!window) {
      return {
        clinicId: clinic.id,
        clinicName: clinic.name,
        doctorId: doctor.id,
        doctorName: doctor.name,
        specialization: doctor.specialization,
        date: params.date,
        weekday,
        isClinicOpen: true,
        isHoliday: false,
        isDoctorWorking: false,
        unavailableReason: `No overlapping working hours for ${doctor.name} on ${weekday}.`,
        appointmentDuration: clinic.appointmentDuration,
        availableSlots: [],
        bookedSlots: [],
      };
    }

    const allSlots = generateTimeSlots(window.start, window.end, clinic.appointmentDuration);
    const existingAppointments = await appointmentRepository.findConfirmedForDoctorOnDate(
      doctor.id,
      params.date,
      params.transaction
    );

    const bookedTimes = new Set(existingAppointments.map((a) => a.startTime));
    const bookedSlots = existingAppointments.map((a) => ({
      startTime: a.startTime,
      endTime: a.endTime,
    }));

    const availableSlots = allSlots.filter((slot) => {
      if (bookedTimes.has(slot.startTime)) return false;
      if (params.date === todayInTz && slot.startTime <= currentTimeInTz) return false;
      return true;
    });

    return {
      clinicId: clinic.id,
      clinicName: clinic.name,
      doctorId: doctor.id,
      doctorName: doctor.name,
      specialization: doctor.specialization,
      date: params.date,
      weekday,
      isClinicOpen: true,
      isHoliday: false,
      isDoctorWorking: true,
      unavailableReason:
        availableSlots.length === 0 ? 'All appointment slots for this date are booked or past.' : undefined,
      appointmentDuration: clinic.appointmentDuration,
      availableSlots,
      bookedSlots,
    };
  },

  async checkAvailability(params: {
    clinicId?: string;
    doctorId?: string;
    date: string;
    timezone?: string;
  }) {
    if (!isValidDateString(params.date)) {
      throw new AppError('Invalid date format. Expected YYYY-MM-DD.', 400, 'INVALID_DATE');
    }

    if (params.doctorId && params.clinicId) {
      return {
        date: params.date,
        doctors: [
          await this.getDoctorAvailability({
            clinicId: params.clinicId,
            doctorId: params.doctorId,
            date: params.date,
            timezone: params.timezone,
          }),
        ],
      };
    }

    if (params.doctorId && !params.clinicId) {
      const doctor = await doctorRepository.findById(params.doctorId);
      if (!doctor) throw new NotFoundError('Doctor not found');
      return {
        date: params.date,
        doctors: [
          await this.getDoctorAvailability({
            clinicId: doctor.clinicId,
            doctorId: doctor.id,
            date: params.date,
            timezone: params.timezone,
          }),
        ],
      };
    }

    if (params.clinicId) {
      const doctors = await doctorRepository.findAll({ clinicId: params.clinicId });
      const results = await Promise.all(
        doctors.map((d) =>
          this.getDoctorAvailability({
            clinicId: params.clinicId!,
            doctorId: d.id,
            date: params.date,
            timezone: params.timezone,
          })
        )
      );
      return { date: params.date, doctors: results };
    }

    throw new AppError('Either clinicId or doctorId is required to check availability', 400);
  },
};

