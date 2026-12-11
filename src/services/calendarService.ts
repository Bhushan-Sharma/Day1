import { appointmentRepository } from '../repositories/appointmentRepository';
import { clinicRepository } from '../repositories/clinicRepository';
import { doctorRepository } from '../repositories/doctorRepository';
import { availabilityService } from './availabilityService';
import { AppError } from '../utils/errors';
import {
  getCurrentDateInTimezone,
  getDatesBetween,
  isValidDateString,
} from '../utils/dateTime';

export interface CalendarDayStatus {
  date: string;
  status: 'available' | 'unavailable' | 'holiday';
  availableSlotCount: number;
  holidayReason?: string;
}

export const calendarService = {
  async getCalendarEvents(params: {
    userId: string;
    start: string;
    end: string;
    clinicId?: string;
    doctorId?: string;
    timezone?: string;
  }) {
    if (!isValidDateString(params.start) || !isValidDateString(params.end)) {
      throw new AppError('Invalid start or end date. Expected YYYY-MM-DD.', 400, 'INVALID_DATE');
    }

    const appointments = await appointmentRepository.findConfirmedInRange({
      startDate: params.start,
      endDate: params.end,
      patientId: params.userId,
    });

    const holidays = await clinicRepository.findHolidaysInRange(
      params.start,
      params.end,
      params.clinicId
    );

    const doctors = await doctorRepository.findAll({
      clinicId: params.clinicId,
    });
    const targetDoctors = params.doctorId
      ? doctors.filter((d) => d.id === params.doctorId)
      : doctors;

    const dates = getDatesBetween(params.start, params.end, 62);
    const todayInTz = getCurrentDateInTimezone(params.timezone);

    const dayStatuses: CalendarDayStatus[] = [];

    for (const date of dates) {
      if (date < todayInTz) {
        dayStatuses.push({
          date,
          status: 'unavailable',
          availableSlotCount: 0,
        });
        continue;
      }

      if (targetDoctors.length === 0) {
        const holidayForDate = holidays.find((h) => h.date === date);
        dayStatuses.push({
          date,
          status: holidayForDate ? 'holiday' : 'unavailable',
          availableSlotCount: 0,
          holidayReason: holidayForDate?.reason,
        });
        continue;
      }

      let totalAvailableSlots = 0;
      let allHolidays = true;
      let holidayReason: string | undefined;

      for (const doc of targetDoctors) {
        const docAvail = await availabilityService.getDoctorAvailability({
          clinicId: doc.clinicId,
          doctorId: doc.id,
          date,
          timezone: params.timezone,
        });
        totalAvailableSlots += docAvail.availableSlots.length;
        if (!docAvail.isHoliday) {
          allHolidays = false;
        } else if (!holidayReason) {
          holidayReason = docAvail.holidayReason;
        }
      }

      if (allHolidays) {
        dayStatuses.push({
          date,
          status: 'holiday',
          availableSlotCount: 0,
          holidayReason,
        });
      } else if (totalAvailableSlots > 0) {
        dayStatuses.push({
          date,
          status: 'available',
          availableSlotCount: totalAvailableSlots,
        });
      } else {
        dayStatuses.push({
          date,
          status: 'unavailable',
          availableSlotCount: 0,
        });
      }
    }

    return {
      appointments,
      holidays,
      dayStatuses,
    };
  },
};

