import { apiClient } from './client';
import type {
  AgentConfig,
  Appointment,
  AppointmentStatus,
  CalendarEventsResponse,
  ChatResponse,
  Clinic,
  Conversation,
  Doctor,
  DoctorAvailability,
  User,
} from '../types';

export const authApi = {
  async register(payload: {
    fullName: string;
    email: string;
    password: string;
    phone?: string;
    preferredLocation?: string;
    timezone?: string;
  }): Promise<{ token: string; user: User }> {
    const res = await apiClient.post('/auth/register', payload);
    return res.data.data;
  },

  async login(payload: { email: string; password: string }): Promise<{ token: string; user: User }> {
    const res = await apiClient.post('/auth/login', payload);
    return res.data.data;
  },

  async me(): Promise<User> {
    const res = await apiClient.get('/auth/me');
    return res.data.data;
  },

  async updateProfile(payload: {
    fullName?: string;
    phone?: string;
    preferredLocation?: string | null;
    timezone?: string;
  }): Promise<User> {
    const res = await apiClient.put('/auth/me', payload);
    return res.data.data;
  },
};

export const agentApi = {
  async chat(payload: {
    message: string;
    conversationId?: string;
    selectedDate?: string;
  }): Promise<ChatResponse> {
    const res = await apiClient.post('/agent/chat', payload);
    return res.data.data;
  },

  async listConversations(): Promise<Conversation[]> {
    const res = await apiClient.get('/agent/conversations');
    return res.data.data;
  },

  async getConversation(id: string): Promise<Conversation> {
    const res = await apiClient.get(`/agent/conversations/${id}`);
    return res.data.data;
  },

  async deleteConversation(id: string): Promise<void> {
    await apiClient.delete(`/agent/conversations/${id}`);
  },

  async getConfig(): Promise<AgentConfig> {
    const res = await apiClient.get('/agent/config');
    return res.data.data;
  },

  async updateConfig(payload: {
    customInstructions?: string;
    resetToDefault?: boolean;
  }): Promise<AgentConfig> {
    const res = await apiClient.put('/agent/config', payload);
    return res.data.data;
  },
};

export const clinicApi = {
  async list(params?: { location?: string; specialization?: string }): Promise<Clinic[]> {
    const res = await apiClient.get('/clinics', { params });
    return res.data.data;
  },

  async getById(id: string): Promise<Clinic> {
    const res = await apiClient.get(`/clinics/${id}`);
    return res.data.data;
  },

  async create(payload: {
    name: string;
    description?: string;
    address: string;
    city: string;
    phone: string;
    workingDays: string[];
    openingTime: string;
    closingTime: string;
    appointmentDuration: number;
    bookingPolicies?: string;
  }): Promise<Clinic> {
    const res = await apiClient.post('/clinics', payload);
    return res.data.data;
  },

  async update(id: string, payload: Partial<Clinic>): Promise<Clinic> {
    const res = await apiClient.put(`/clinics/${id}`, payload);
    return res.data.data;
  },

  async addHoliday(clinicId: string, payload: { date: string; reason: string }) {
    const res = await apiClient.post(`/clinics/${clinicId}/holidays`, payload);
    return res.data.data;
  },
};

export const doctorApi = {
  async list(params?: { clinicId?: string; specialization?: string }): Promise<Doctor[]> {
    const res = await apiClient.get('/doctors', { params });
    return res.data.data;
  },

  async create(payload: {
    clinicId: string;
    name: string;
    specialization: string;
    description?: string;
  }): Promise<Doctor> {
    const res = await apiClient.post('/doctors', payload);
    return res.data.data;
  },

  async setSchedule(
    doctorId: string,
    schedules: Array<{
      dayOfWeek: number;
      startTime: string;
      endTime: string;
      isAvailable: boolean;
    }>
  ): Promise<Doctor> {
    const res = await apiClient.put(`/doctors/${doctorId}/schedule`, { schedules });
    return res.data.data;
  },
};

export const appointmentApi = {
  async list(status?: AppointmentStatus): Promise<Appointment[]> {
    const res = await apiClient.get('/appointments', { params: status ? { status } : undefined });
    return res.data.data;
  },

  async create(payload: {
    clinicId: string;
    doctorId: string;
    date: string;
    time: string;
    reason?: string;
  }): Promise<Appointment> {
    const res = await apiClient.post('/appointments', payload);
    return res.data.data;
  },

  async cancel(id: string): Promise<Appointment> {
    const res = await apiClient.patch(`/appointments/${id}/cancel`);
    return res.data.data;
  },

  async reschedule(id: string, payload: { newDate: string; newTime: string }): Promise<Appointment> {
    const res = await apiClient.patch(`/appointments/${id}/reschedule`, payload);
    return res.data.data;
  },
};

export const calendarApi = {
  async getEvents(params: {
    start: string;
    end: string;
    clinicId?: string;
    doctorId?: string;
  }): Promise<CalendarEventsResponse> {
    const res = await apiClient.get('/calendar/events', { params });
    return res.data.data;
  },

  async getAvailability(params: {
    clinicId?: string;
    doctorId?: string;
    date: string;
  }): Promise<{ date: string; doctors: DoctorAvailability[] }> {
    const res = await apiClient.get('/calendar/availability', { params });
    return res.data.data;
  },
};

