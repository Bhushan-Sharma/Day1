import { AppointmentStorageService } from '../services/appointment-storage.service';
import { AgentTool, input, ToolArguments } from './agent-tool';

function dateInput(args: ToolArguments, optional = false): string {
  const date = input(args, 'date', optional);
  if (!date && optional) return '';
  const parsed = new Date(`${date}T00:00:00Z`);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || !Number.isFinite(parsed.getTime()) ||
      parsed.toISOString().slice(0, 10) !== date) {
    throw new Error('Enter a valid date in YYYY-MM-DD format.');
  }
  return date;
}

export function bookingTool(storage: AppointmentStorageService): AgentTool {
  return {
    description: 'Book an appointment in local browser storage. Use only when the user asks to book and all required details are known.',
    properties: {
      title: { type: 'string', description: 'Appointment title' },
      attendeeName: { type: 'string', description: 'Name of the attendee' },
      date: { type: 'string', description: 'IST date in YYYY-MM-DD' },
      timeSlot: { type: 'string', description: 'IST start time in 24-hour HH:mm' },
      notes: { type: 'string', description: 'Optional appointment notes' },
    },
    required: ['title', 'attendeeName', 'date', 'timeSlot'],
    status: () => 'Checking the slot and saving your appointment…',
    async execute(args) {
      const timeSlot = input(args, 'timeSlot');
      if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(timeSlot)) {
        throw new Error('Enter the start time in 24-hour HH:mm format.');
      }
      return storage.book({
        title: input(args, 'title'),
        attendeeName: input(args, 'attendeeName'),
        date: dateInput(args),
        timeSlot,
        notes: input(args, 'notes', true),
      });
    },
  };
}

export function appointmentsTool(storage: AppointmentStorageService): AgentTool {
  return {
    description: 'List saved appointments, optionally for one IST date.',
    properties: { date: { type: 'string', description: 'Optional IST date in YYYY-MM-DD' } },
    required: [],
    status: () => 'Looking up your appointments…',
    async execute(args) {
      return { appointments: storage.list(dateInput(args, true)) };
    },
  };
}
