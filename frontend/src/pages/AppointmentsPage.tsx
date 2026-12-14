import React, { useCallback, useEffect, useState } from 'react';
import { Calendar, Clock, MapPin, Stethoscope, X, Loader2, RefreshCw } from 'lucide-react';
import { appointmentApi, calendarApi } from '../api/services';
import { getApiErrorMessage } from '../api/client';
import { useConversation } from '../context/ConversationContext';
import type { Appointment, AppointmentStatus } from '../types';

export const AppointmentsPage: React.FC = () => {
  const { triggerCalendarRefresh } = useConversation();
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [filter, setFilter] = useState<'all' | AppointmentStatus>('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Reschedule modal state
  const [rescheduleTarget, setRescheduleTarget] = useState<Appointment | null>(null);
  const [newDate, setNewDate] = useState('');
  const [availableSlots, setAvailableSlots] = useState<Array<{ startTime: string; endTime: string }>>([]);
  const [selectedTime, setSelectedTime] = useState('');
  const [loadingSlots, setLoadingSlots] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const loadAppointments = useCallback(async () => {
    setLoading(true);
    try {
      const list = await appointmentApi.list(filter === 'all' ? undefined : filter);
      setAppointments(list);
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    loadAppointments();
  }, [loadAppointments]);

  const handleCancel = async (id: string) => {
    if (!window.confirm('Are you sure you want to cancel this appointment?')) return;
    setError(null);
    try {
      await appointmentApi.cancel(id);
      await loadAppointments();
      triggerCalendarRefresh();
    } catch (err) {
      setError(getApiErrorMessage(err));
    }
  };

  const openReschedule = (appt: Appointment) => {
    setRescheduleTarget(appt);
    setNewDate(appt.appointmentDate);
    setSelectedTime('');
    setAvailableSlots([]);
    loadSlotsForReschedule(appt, appt.appointmentDate);
  };

  const loadSlotsForReschedule = async (appt: Appointment, dateStr: string) => {
    if (!dateStr) return;
    setLoadingSlots(true);
    try {
      const res = await calendarApi.getAvailability({
        clinicId: appt.clinicId,
        doctorId: appt.doctorId,
        date: dateStr,
      });
      setAvailableSlots(res.doctors[0]?.availableSlots ?? []);
    } catch {
      setAvailableSlots([]);
    } finally {
      setLoadingSlots(false);
    }
  };

  const handleRescheduleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rescheduleTarget || !newDate || !selectedTime) return;
    setSubmitting(true);
    setError(null);
    try {
      await appointmentApi.reschedule(rescheduleTarget.id, {
        newDate,
        newTime: selectedTime,
      });
      setRescheduleTarget(null);
      await loadAppointments();
      triggerCalendarRefresh();
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-bold text-slate-900">My Appointments</h1>
          <p className="text-sm text-slate-500">
            Manage, reschedule, or cancel your clinic bookings
          </p>
        </div>

        <div className="flex items-center gap-1.5 bg-white p-1 rounded-xl border border-slate-200">
          {(['all', 'confirmed', 'cancelled', 'completed'] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => setFilter(tab)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium capitalize transition-colors ${
                filter === tab
                  ? 'bg-blue-600 text-white'
                  : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              {tab}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-sm text-red-700">
          {error}
        </div>
      )}

      {loading ? (
        <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center text-slate-500 text-sm">
          Loading appointments...
        </div>
      ) : appointments.length === 0 ? (
        <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center text-slate-500 text-sm">
          No appointments found for this filter.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {appointments.map((appt) => (
            <div
              key={appt.id}
              className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="font-semibold text-slate-900 flex items-center gap-2">
                    <Stethoscope className="w-4 h-4 text-blue-600" />
                    <span>{appt.doctor?.name}</span>
                  </h3>
                  <p className="text-xs text-blue-700 font-medium">{appt.doctor?.specialization}</p>
                </div>

                <span
                  className={`px-2.5 py-0.5 rounded-full text-xs font-medium capitalize ${
                    appt.status === 'confirmed'
                      ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                      : appt.status === 'cancelled'
                        ? 'bg-red-50 text-red-700 border border-red-200'
                        : 'bg-slate-100 text-slate-700'
                  }`}
                >
                  {appt.status}
                </span>
              </div>

              <div className="space-y-1.5 text-xs text-slate-600">
                <p className="flex items-center gap-2">
                  <MapPin className="w-3.5 h-3.5 text-emerald-600" />
                  <span>
                    {appt.clinic?.name} — {appt.clinic?.address}, {appt.clinic?.city}
                  </span>
                </p>
                <p className="flex items-center gap-2">
                  <Calendar className="w-3.5 h-3.5 text-blue-600" />
                  <span>{appt.appointmentDate}</span>
                  <Clock className="w-3.5 h-3.5 text-slate-400 ml-2" />
                  <span>
                    {appt.startTime} – {appt.endTime}
                  </span>
                </p>
                {appt.reason && (
                  <p className="bg-slate-50 p-2 rounded-lg border border-slate-100 text-slate-700">
                    Reason: {appt.reason}
                  </p>
                )}
              </div>

              {appt.status === 'confirmed' && (
                <div className="pt-2 flex items-center gap-2">
                  <button
                    onClick={() => openReschedule(appt)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-blue-200 bg-blue-50 text-blue-700 text-xs font-medium hover:bg-blue-100"
                  >
                    <RefreshCw className="w-3.5 h-3.5" />
                    <span>Reschedule</span>
                  </button>
                  <button
                    onClick={() => handleCancel(appt.id)}
                    className="px-3 py-1.5 rounded-xl border border-red-200 text-red-600 text-xs font-medium hover:bg-red-50"
                  >
                    Cancel Appointment
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Reschedule Modal */}
      {rescheduleTarget && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <form
            onSubmit={handleRescheduleSubmit}
            className="bg-white rounded-2xl max-w-md w-full p-5 shadow-xl space-y-4"
          >
            <div className="flex items-center justify-between">
              <h3 className="font-semibold text-slate-900">Reschedule Appointment</h3>
              <button
                type="button"
                onClick={() => setRescheduleTarget(null)}
                className="p-1 rounded-lg hover:bg-slate-100 text-slate-500"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <p className="text-xs text-slate-600">
              {rescheduleTarget.doctor?.name} at {rescheduleTarget.clinic?.name}
            </p>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">New Date</label>
              <input
                type="date"
                required
                value={newDate}
                onChange={(e) => {
                  setNewDate(e.target.value);
                  setSelectedTime('');
                  loadSlotsForReschedule(rescheduleTarget, e.target.value);
                }}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1.5">
                Available Slots
              </label>
              {loadingSlots ? (
                <p className="text-xs text-slate-500 flex items-center gap-1.5">
                  <Loader2 className="w-3.5 h-3.5 animate-spin" /> Loading slots...
                </p>
              ) : availableSlots.length === 0 ? (
                <p className="text-xs text-red-600">No slots available on this date.</p>
              ) : (
                <div className="grid grid-cols-4 gap-2 max-h-40 overflow-y-auto">
                  {availableSlots.map((slot) => (
                    <button
                      type="button"
                      key={slot.startTime}
                      onClick={() => setSelectedTime(slot.startTime)}
                      className={`py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                        selectedTime === slot.startTime
                          ? 'bg-blue-600 text-white border-blue-600'
                          : 'bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100'
                      }`}
                    >
                      {slot.startTime}
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setRescheduleTarget(null)}
                className="px-4 py-2 rounded-xl border border-slate-200 text-xs font-medium text-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting || !selectedTime}
                className="px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-semibold hover:bg-blue-700 disabled:opacity-50"
              >
                {submitting ? 'Updating...' : 'Confirm Reschedule'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};

