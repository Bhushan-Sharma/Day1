import { HttpClient } from '@angular/common/http';
import { AppointmentStorageService } from '../services/appointment-storage.service';
import { AgentTool } from './agent-tool';
import { appointmentsTool, bookingTool } from './appointment.tool';
import { customUrlTool } from './custom-url.tool';
import { weatherTool } from './weather.tool';

export function createToolRegistry(http: HttpClient, storage: AppointmentStorageService): Record<string, AgentTool> {
  return {
    getIndiaTemperature: weatherTool(http),
    bookAppointment: bookingTool(storage),
    getAppointments: appointmentsTool(storage),
    fetchCustomUrlData: customUrlTool,
  };
}
