import { z } from 'zod';
import { ToolRegistry } from '../../core/ToolRegistry';
import { clinicService } from '../../../services/clinicService';
import { doctorService } from '../../../services/doctorService';
import { availabilityService } from '../../../services/availabilityService';
import { appointmentService } from '../../../services/appointmentService';
import { AppError } from '../../../utils/errors';

export function createClinicToolRegistry(): ToolRegistry {
  const registry = new ToolRegistry();

  // Tool 1: search_clinics
  registry.register({
    name: 'search_clinics',
    description:
      'Find active clinics based on city/location and/or doctor specialization.',
    parameters: {
      type: 'object',
      properties: {
        location: {
          type: 'string',
          description: 'City, area, or clinic name (e.g. "Chandigarh", "Sector 35", "Mohali").',
        },
        specialization: {
          type: 'string',
          description: 'Doctor specialization (e.g. "Dentist", "Cardiologist", "Dermatologist").',
        },
      },
      additionalProperties: false,
    },
    schema: z.object({
      location: z.string().optional(),
      specialization: z.string().optional(),
    }),
    async execute(args) {
      const clinics = await clinicService.searchClinics({
        location: args.location,
        specialization: args.specialization,
      });
      return clinics.map((c: any) => ({
        id: c.id,
        name: c.name,
        description: c.description,
        address: c.address,
        city: c.city,
        phone: c.phone,
        workingDays: c.workingDays,
        openingTime: c.openingTime,
        closingTime: c.closingTime,
        appointmentDuration: c.appointmentDuration,
        specializations: c.specializations,
        doctors: (c.doctors ?? []).map((d: any) => ({
          id: d.id,
          name: d.name,
          specialization: d.specialization,
        })),
      }));
    },
  });

  // Tool 2: get_clinic_details
  registry.register({
    name: 'get_clinic_details',
    description:
      'Retrieve detailed clinic information including doctors, schedules, timings, holidays, and booking policies.',
    parameters: {
      type: 'object',
      properties: {
        clinicId: {
          type: 'string',
          description: 'UUID of the clinic.',
        },
      },
      required: ['clinicId'],
      additionalProperties: false,
    },
    schema: z.object({
      clinicId: z.string().uuid('clinicId must be a valid UUID'),
    }),
    async execute(args) {
      return clinicService.getClinicDetails(args.clinicId);
    },
  });

  // Tool 3: search_doctors
  registry.register({
    name: 'search_doctors',
    description:
      'Find active doctors filtered by clinicId and/or specialization.',
    parameters: {
      type: 'object',
      properties: {
        clinicId: {
          type: 'string',
          description: 'Optional UUID of the clinic.',
        },
        specialization: {
          type: 'string',
          description: 'Doctor specialization (e.g. "Dentist", "Orthodontist").',
        },
      },
      additionalProperties: false,
    },
    schema: z.object({
      clinicId: z.string().uuid().optional(),
      specialization: z.string().optional(),
    }),
    async execute(args) {
      const doctors = await doctorService.searchDoctors(args);
      return doctors.map((d: any) => ({
        id: d.id,
        name: d.name,
        specialization: d.specialization,
        description: d.description,
        clinicId: d.clinicId,
        clinicName: d.clinic?.name,
        clinicCity: d.clinic?.city,
        schedules: d.schedules,
      }));
    },
  });

  // Tool 4: check_availability
  registry.register({
    name: 'check_availability',
    description:
      'Check actual available appointment time slots for a clinic and optional doctor on a specific date (YYYY-MM-DD). Always call this before offering slots.',
    parameters: {
      type: 'object',
      properties: {
        clinicId: {
          type: 'string',
          description: 'UUID of the clinic.',
        },
        doctorId: {
          type: 'string',
          description: 'Optional UUID of the doctor. If omitted, checks all doctors at the clinic.',
        },
        date: {
          type: 'string',
          description: 'Target date in YYYY-MM-DD format.',
        },
      },
      required: ['clinicId', 'date'],
      additionalProperties: false,
    },
    schema: z.object({
      clinicId: z.string().uuid('clinicId must be a valid UUID'),
      doctorId: z.string().uuid().optional(),
      date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'date must be in YYYY-MM-DD format'),
    }),
    async execute(args, context) {
      const result = await availabilityService.checkAvailability({
        clinicId: args.clinicId,
        doctorId: args.doctorId,
        date: args.date,
        timezone: context.userTimezone,
      });
      if (!context.sideEffects.highlightedDates.includes(args.date)) {
        context.sideEffects.highlightedDates.push(args.date);
      }
      return result;
    },
  });

  // Tool 5: book_appointment
  registry.register({
    name: 'book_appointment',
    description:
      'Book a clinic appointment. ONLY call this tool AFTER the user has explicitly confirmed the booking summary (clinic, doctor, date, time).',
    parameters: {
      type: 'object',
      properties: {
        clinicId: { type: 'string', description: 'UUID of the clinic.' },
        doctorId: { type: 'string', description: 'UUID of the doctor.' },
        patientId: {
          type: 'string',
          description: 'Ignored on backend; patient identity is always derived from the authenticated session.',
        },
        date: { type: 'string', description: 'Appointment date in YYYY-MM-DD format.' },
        time: { type: 'string', description: 'Start time in HH:mm (24-hour) format.' },
        reason: { type: 'string', description: 'Optional reason for the appointment.' },
        userConfirmed: {
          type: 'boolean',
          description: 'Must be true ONLY if the user explicitly confirmed this exact booking.',
        },
      },
      required: ['clinicId', 'doctorId', 'date', 'time', 'userConfirmed'],
      additionalProperties: false,
    },
    schema: z.object({
      clinicId: z.string().uuid(),
      doctorId: z.string().uuid(),
      patientId: z.string().optional(),
      date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
      time: z.string().min(4),
      reason: z.string().max(500).optional(),
      userConfirmed: z.boolean(),
    }),
    async execute(args, context) {
      if (!args.userConfirmed) {
        throw new AppError(
          'Explicit user confirmation is required before booking an appointment.',
          400,
          'CONFIRMATION_REQUIRED'
        );
      }

      // Security: always derive patientId from authenticated session context
      const appointment = await appointmentService.bookAppointment({
        patientId: context.userId,
        clinicId: args.clinicId,
        doctorId: args.doctorId,
        date: args.date,
        time: args.time,
        reason: args.reason,
      });

      context.sideEffects.calendarUpdated = true;
      context.sideEffects.bookedAppointmentId = appointment?.id;
      if (!context.sideEffects.highlightedDates.includes(args.date)) {
        context.sideEffects.highlightedDates.push(args.date);
      }
      return appointment;
    },
  });

  // Tool 6: get_user_appointments
  registry.register({
    name: 'get_user_appointments',
    description:
      'Retrieve upcoming and past appointments for the currently authenticated patient.',
    parameters: {
      type: 'object',
      properties: {
        patientId: {
          type: 'string',
          description: 'Ignored on backend; always derived from authenticated user.',
        },
        status: {
          type: 'string',
          enum: ['confirmed', 'cancelled', 'completed'],
          description: 'Optional status filter.',
        },
      },
      additionalProperties: false,
    },
    schema: z.object({
      patientId: z.string().optional(),
      status: z.enum(['confirmed', 'cancelled', 'completed']).optional(),
    }),
    async execute(args, context) {
      return appointmentService.getUserAppointments(context.userId, args.status);
    },
  });

  // Tool 7: cancel_appointment
  registry.register({
    name: 'cancel_appointment',
    description:
      'Cancel an existing appointment belonging to the authenticated user. ONLY call AFTER explicit user confirmation.',
    parameters: {
      type: 'object',
      properties: {
        appointmentId: { type: 'string', description: 'UUID of the appointment to cancel.' },
        userConfirmed: {
          type: 'boolean',
          description: 'Must be true ONLY if the user explicitly confirmed cancelling this appointment.',
        },
      },
      required: ['appointmentId', 'userConfirmed'],
      additionalProperties: false,
    },
    schema: z.object({
      appointmentId: z.string().uuid(),
      userConfirmed: z.boolean(),
    }),
    async execute(args, context) {
      if (!args.userConfirmed) {
        throw new AppError(
          'Explicit user confirmation is required before cancelling an appointment.',
          400,
          'CONFIRMATION_REQUIRED'
        );
      }
      const cancelled = await appointmentService.cancelAppointment(
        args.appointmentId,
        context.userId
      );
      context.sideEffects.calendarUpdated = true;
      return cancelled;
    },
  });

  // Tool 8: reschedule_appointment
  registry.register({
    name: 'reschedule_appointment',
    description:
      'Reschedule an existing appointment belonging to the authenticated user. Check new slot availability first and ONLY call AFTER explicit user confirmation.',
    parameters: {
      type: 'object',
      properties: {
        appointmentId: { type: 'string', description: 'UUID of the appointment to reschedule.' },
        newDate: { type: 'string', description: 'New date in YYYY-MM-DD format.' },
        newTime: { type: 'string', description: 'New start time in HH:mm (24-hour) format.' },
        userConfirmed: {
          type: 'boolean',
          description: 'Must be true ONLY if the user explicitly confirmed the new date and time.',
        },
      },
      required: ['appointmentId', 'newDate', 'newTime', 'userConfirmed'],
      additionalProperties: false,
    },
    schema: z.object({
      appointmentId: z.string().uuid(),
      newDate: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
      newTime: z.string().min(4),
      userConfirmed: z.boolean(),
    }),
    async execute(args, context) {
      if (!args.userConfirmed) {
        throw new AppError(
          'Explicit user confirmation is required before rescheduling an appointment.',
          400,
          'CONFIRMATION_REQUIRED'
        );
      }
      const updated = await appointmentService.rescheduleAppointment({
        appointmentId: args.appointmentId,
        requestingUserId: context.userId,
        newDate: args.newDate,
        newTime: args.newTime,
      });
      context.sideEffects.calendarUpdated = true;
      if (!context.sideEffects.highlightedDates.includes(args.newDate)) {
        context.sideEffects.highlightedDates.push(args.newDate);
      }
      return updated;
    },
  });

  return registry;
}

