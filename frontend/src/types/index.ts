export interface User {
  id: string;
  fullName: string;
  email: string;
  phone: string;
  preferredLocation: string | null;
  timezone: string;
  createdAt?: string;
}

export interface DoctorSchedule {
  id: string;
  doctorId: string;
  dayOfWeek: number;
  startTime: string;
  endTime: string;
  isAvailable: boolean;
}

export interface Doctor {
  id: string;
  clinicId: string;
  name: string;
  specialization: string;
  description: string;
  isActive: boolean;
  clinic?: Clinic;
  schedules?: DoctorSchedule[];
}

export interface ClinicHoliday {
  id: string;
  clinicId: string;
  date: string;
  reason: string;
  clinic?: { id: string; name: string; city: string };
}

export interface Clinic {
  id: string;
  name: string;
  description: string;
  address: string;
  city: string;
  phone: string;
  workingDays: string[];
  openingTime: string;
  closingTime: string;
  appointmentDuration: number;
  bookingPolicies: string;
  isActive: boolean;
  specializations?: string[];
  doctors?: Doctor[];
  holidays?: ClinicHoliday[];
}

export type AppointmentStatus = 'confirmed' | 'cancelled' | 'completed';

export interface Appointment {
  id: string;
  patientId: string;
  clinicId: string;
  doctorId: string;
  appointmentDate: string;
  startTime: string;
  endTime: string;
  reason: string;
  status: AppointmentStatus;
  createdAt: string;
  clinic?: { id: string; name: string; address: string; city: string; phone?: string };
  doctor?: { id: string; name: string; specialization: string };
}

export interface CalendarDayStatus {
  date: string;
  status: 'available' | 'unavailable' | 'holiday';
  availableSlotCount: number;
  holidayReason?: string;
}

export interface CalendarEventsResponse {
  appointments: Appointment[];
  holidays: ClinicHoliday[];
  dayStatuses: CalendarDayStatus[];
}

export interface DoctorAvailability {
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

export interface ConversationMessage {
  id: string;
  conversationId: string;
  role: 'user' | 'assistant' | 'system' | 'tool';
  content: string;
  createdAt: string;
}

export interface Conversation {
  id: string;
  userId: string;
  domain: string;
  title: string;
  createdAt: string;
  updatedAt: string;
  messages?: ConversationMessage[];
}

export interface AgentConfig {
  domain: string;
  customInstructions: string;
  defaultInstructions: string;
  isCustomized: boolean;
  updatedAt: string | null;
}

export interface ChatResponse {
  conversationId: string;
  title: string;
  userMessage: ConversationMessage;
  assistantMessage: ConversationMessage;
  reply: string;
  sideEffects: {
    calendarUpdated: boolean;
    highlightedDates: string[];
    bookedAppointmentId?: string;
    toolsExecuted: Array<{ name: string; success: boolean }>;
  };
}

export type VoiceState = 'idle' | 'listening' | 'processing' | 'speaking' | 'error';

