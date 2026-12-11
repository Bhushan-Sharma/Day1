import { describe, expect, it, vi } from 'vitest';
import { AgentOrchestrator } from '../agents/core/AgentOrchestrator';
import { ToolExecutionContext, ToolRegistry } from '../agents/core/ToolRegistry';
import { createClinicToolRegistry } from '../agents/domains/clinic/clinicTools';
import type { LLMInputItem, LLMProvider, LLMResponse } from '../integrations/ai/types';
import { appointmentService } from '../services/appointmentService';
import { availabilityService } from '../services/availabilityService';
import { clinicService } from '../services/clinicService';

describe('Clinic ToolRegistry & AgentOrchestrator', () => {
  it('registers all 8 required clinic tools', () => {
    const registry = createClinicToolRegistry();
    const names = registry.getDefinitions().map((d) => d.name);
    expect(names).toEqual([
      'search_clinics',
      'get_clinic_details',
      'search_doctors',
      'check_availability',
      'book_appointment',
      'get_user_appointments',
      'cancel_appointment',
      'reschedule_appointment',
    ]);
  });

  it('rejects unconfirmed bookings and derives patientId from authenticated context', async () => {
    const registry = createClinicToolRegistry();
    const context: ToolExecutionContext = {
      userId: '11111111-1111-4111-8111-111111111111',
      userTimezone: 'Asia/Kolkata',
      sideEffects: {
        calendarUpdated: false,
        highlightedDates: [],
        toolsExecuted: [],
      },
    };

    const unconfirmedResult = JSON.parse(
      await registry.execute(
        'book_appointment',
        JSON.stringify({
          clinicId: '22222222-2222-4222-8222-222222222222',
          doctorId: '33333333-3333-4333-8333-333333333333',
          patientId: '99999999-9999-4999-8999-999999999999', // spoofed by LLM
          date: '2026-12-12',
          time: '11:30',
          userConfirmed: false,
        }),
        context
      )
    );
    expect(unconfirmedResult.success).toBe(false);
    expect(unconfirmedResult.code).toBe('CONFIRMATION_REQUIRED');

    const bookSpy = vi
      .spyOn(appointmentService, 'bookAppointment')
      .mockResolvedValueOnce({ id: 'appt-123' } as any);

    const confirmedResult = JSON.parse(
      await registry.execute(
        'book_appointment',
        JSON.stringify({
          clinicId: '22222222-2222-4222-8222-222222222222',
          doctorId: '33333333-3333-4333-8333-333333333333',
          patientId: '99999999-9999-4999-8999-999999999999', // must be ignored
          date: '2026-12-12',
          time: '11:30',
          reason: 'Dental checkup',
          userConfirmed: true,
        }),
        context
      )
    );

    expect(confirmedResult.success).toBe(true);
    expect(bookSpy).toHaveBeenCalledWith({
      patientId: '11111111-1111-4111-8111-111111111111',
      clinicId: '22222222-2222-4222-8222-222222222222',
      doctorId: '33333333-3333-4333-8333-333333333333',
      date: '2026-12-12',
      time: '11:30',
      reason: 'Dental checkup',
    });
    expect(context.sideEffects.calendarUpdated).toBe(true);
    expect(context.sideEffects.highlightedDates).toContain('2026-12-12');
    bookSpy.mockRestore();
  });

  it('executes multi-turn tool loop from search_clinics -> check_availability -> final response', async () => {
    const clinicId = '22222222-2222-4222-8222-222222222222';
    const doctorId = '33333333-3333-4333-8333-333333333333';

    const searchSpy = vi.spyOn(clinicService, 'searchClinics').mockResolvedValueOnce([
      {
        id: clinicId,
        name: 'ABC Dental Clinic',
        city: 'Chandigarh',
        address: 'SCO 245, Sector 35-C',
        phone: '+91-172-4012200',
        workingDays: ['Monday', 'Saturday'],
        openingTime: '09:00',
        closingTime: '18:00',
        appointmentDuration: 30,
        specializations: ['Dentist'],
        doctors: [{ id: doctorId, name: 'Dr. Ananya Sharma', specialization: 'Dentist' }],
      } as any,
    ]);

    const availSpy = vi.spyOn(availabilityService, 'checkAvailability').mockResolvedValueOnce({
      date: '2026-12-12',
      doctors: [
        {
          clinicId,
          clinicName: 'ABC Dental Clinic',
          doctorId,
          doctorName: 'Dr. Ananya Sharma',
          specialization: 'Dentist',
          date: '2026-12-12',
          weekday: 'Saturday',
          isClinicOpen: true,
          isHoliday: false,
          isDoctorWorking: true,
          appointmentDuration: 30,
          availableSlots: [
            { startTime: '10:30', endTime: '11:00' },
            { startTime: '11:30', endTime: '12:00' },
          ],
          bookedSlots: [],
        },
      ],
    });

    let callCount = 0;
    const mockProvider: LLMProvider = {
      name: 'mock-openai',
      isConfigured: () => true,
      async createResponse(params: { input: LLMInputItem[] }): Promise<LLMResponse> {
        callCount++;
        if (callCount === 1) {
          const fc = {
            type: 'function_call' as const,
            call_id: 'call_1',
            name: 'search_clinics',
            arguments: JSON.stringify({ location: 'Chandigarh', specialization: 'Dentist' }),
          };
          return { id: 'resp_1', outputText: '', functionCalls: [fc], rawOutputItems: [fc] };
        }
        if (callCount === 2) {
          const fc = {
            type: 'function_call' as const,
            call_id: 'call_2',
            name: 'check_availability',
            arguments: JSON.stringify({ clinicId, doctorId, date: '2026-12-12' }),
          };
          return { id: 'resp_2', outputText: '', functionCalls: [fc], rawOutputItems: [fc] };
        }
        return {
          id: 'resp_3',
          outputText: 'I found slots at ABC Dental Clinic tomorrow: 10:30 AM and 11:30 AM. Which would you prefer?',
          functionCalls: [],
          rawOutputItems: [],
        };
      },
    };

    const orchestrator = new AgentOrchestrator();
    const registry: ToolRegistry = createClinicToolRegistry();
    const context: ToolExecutionContext = {
      userId: '11111111-1111-4111-8111-111111111111',
      userTimezone: 'Asia/Kolkata',
      sideEffects: { calendarUpdated: false, highlightedDates: [], toolsExecuted: [] },
    };

    const result = await orchestrator.run({
      provider: mockProvider,
      instructions: 'Core instructions',
      history: [],
      userMessage: 'I want to book a dentist in Chandigarh tomorrow',
      toolRegistry: registry,
      context,
    });

    expect(callCount).toBe(3);
    expect(result.reply).toContain('10:30 AM and 11:30 AM');
    expect(result.sideEffects.highlightedDates).toEqual(['2026-12-12']);
    expect(result.sideEffects.toolsExecuted).toEqual([
      { name: 'search_clinics', success: true },
      { name: 'check_availability', success: true },
    ]);

    searchSpy.mockRestore();
    availSpy.mockRestore();
  });

  it('rejects invalid tool arguments gracefully via Zod without crashing orchestration', async () => {
    const registry = createClinicToolRegistry();
    const context: ToolExecutionContext = {
      userId: '11111111-1111-4111-8111-111111111111',
      userTimezone: 'Asia/Kolkata',
      sideEffects: { calendarUpdated: false, highlightedDates: [], toolsExecuted: [] },
    };

    const res = JSON.parse(
      await registry.execute(
        'check_availability',
        JSON.stringify({ clinicId: 'not-a-uuid', date: 'tomorrow' }),
        context
      )
    );
    expect(res.success).toBe(false);
    expect(res.error).toBe('Invalid tool arguments.');
  });
});

