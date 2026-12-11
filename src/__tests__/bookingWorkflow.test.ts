import { describe, expect, it, vi } from 'vitest';
import { createClinicToolRegistry } from '../agents/domains/clinic/clinicTools';
import { ToolExecutionContext } from '../agents/core/ToolRegistry';
import { appointmentService } from '../services/appointmentService';
import { ConflictError, ForbiddenError } from '../utils/errors';

describe('Cancellation, Rescheduling, and Double-Booking Error Handling', () => {
  it('requires confirmation before cancelling or rescheduling appointments', async () => {
    const registry = createClinicToolRegistry();
    const context: ToolExecutionContext = {
      userId: '11111111-1111-4111-8111-111111111111',
      userTimezone: 'Asia/Kolkata',
      sideEffects: { calendarUpdated: false, highlightedDates: [], toolsExecuted: [] },
    };

    const cancelUnconfirmed = JSON.parse(
      await registry.execute(
        'cancel_appointment',
        JSON.stringify({
          appointmentId: '44444444-4444-4444-8444-444444444444',
          userConfirmed: false,
        }),
        context
      )
    );
    expect(cancelUnconfirmed.success).toBe(false);
    expect(cancelUnconfirmed.code).toBe('CONFIRMATION_REQUIRED');

    const reschedUnconfirmed = JSON.parse(
      await registry.execute(
        'reschedule_appointment',
        JSON.stringify({
          appointmentId: '44444444-4444-4444-8444-444444444444',
          newDate: '2026-12-14',
          newTime: '14:00',
          userConfirmed: false,
        }),
        context
      )
    );
    expect(reschedUnconfirmed.success).toBe(false);
    expect(reschedUnconfirmed.code).toBe('CONFIRMATION_REQUIRED');
  });

  it('surfaces friendly slot conflict error when slot is taken concurrently', async () => {
    const registry = createClinicToolRegistry();
    const context: ToolExecutionContext = {
      userId: '11111111-1111-4111-8111-111111111111',
      userTimezone: 'Asia/Kolkata',
      sideEffects: { calendarUpdated: false, highlightedDates: [], toolsExecuted: [] },
    };

    const bookSpy = vi
      .spyOn(appointmentService, 'bookAppointment')
      .mockRejectedValueOnce(
        new ConflictError(
          'That appointment slot was just booked by another patient. Please select another available time.',
          'SLOT_ALREADY_BOOKED'
        )
      );

    const res = JSON.parse(
      await registry.execute(
        'book_appointment',
        JSON.stringify({
          clinicId: '22222222-2222-4222-8222-222222222222',
          doctorId: '33333333-3333-4333-8333-333333333333',
          date: '2026-12-12',
          time: '11:30',
          userConfirmed: true,
        }),
        context
      )
    );

    expect(res.success).toBe(false);
    expect(res.code).toBe('SLOT_ALREADY_BOOKED');
    expect(res.error).toContain('just booked');
    bookSpy.mockRestore();
  });

  it('prevents cancelling another user appointment via authorization error', async () => {
    const registry = createClinicToolRegistry();
    const context: ToolExecutionContext = {
      userId: '11111111-1111-4111-8111-111111111111',
      userTimezone: 'Asia/Kolkata',
      sideEffects: { calendarUpdated: false, highlightedDates: [], toolsExecuted: [] },
    };

    const cancelSpy = vi
      .spyOn(appointmentService, 'cancelAppointment')
      .mockRejectedValueOnce(new ForbiddenError('You can only cancel your own appointments'));

    const res = JSON.parse(
      await registry.execute(
        'cancel_appointment',
        JSON.stringify({
          appointmentId: '44444444-4444-4444-8444-444444444444',
          userConfirmed: true,
        }),
        context
      )
    );

    expect(res.success).toBe(false);
    expect(res.code).toBe('FORBIDDEN');
    cancelSpy.mockRestore();
  });
});

