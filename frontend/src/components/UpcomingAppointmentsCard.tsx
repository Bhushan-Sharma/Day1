import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CalendarCheck, Clock, MapPin, ArrowRight } from 'lucide-react';
import { appointmentApi } from '../api/services';
import { useConversation } from '../context/ConversationContext';
import type { Appointment } from '../types';

export const UpcomingAppointmentsCard: React.FC = () => {
  const { calendarRefreshKey, triggerCalendarRefresh } = useConversation();
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const list = await appointmentApi.list();
      setAppointments(list);
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load, calendarRefreshKey]);

  const upcoming = appointments.filter((a) => a.status === 'confirmed');
  const cancelledCount = appointments.filter((a) => a.status === 'cancelled').length;

  const handleQuickCancel = async (id: string) => {
    if (!window.confirm('Are you sure you want to cancel this appointment?')) return;
    await appointmentApi.cancel(id);
    await load();
    triggerCalendarRefresh();
  };

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-4 sm:p-5 space-y-4">
      {/* Stats Row */}
      <div className="grid grid-cols-3 gap-2.5">
        <div className="p-3 rounded-xl bg-blue-50 border border-blue-100">
          <p className="text-xs text-blue-700 font-medium">Upcoming</p>
          <p className="text-xl font-bold text-blue-900">{upcoming.length}</p>
        </div>
        <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-100">
          <p className="text-xs text-emerald-700 font-medium">Total Booked</p>
          <p className="text-xl font-bold text-emerald-900">{appointments.length}</p>
        </div>
        <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
          <p className="text-xs text-slate-600 font-medium">Cancelled</p>
          <p className="text-xl font-bold text-slate-800">{cancelledCount}</p>
        </div>
      </div>

      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
          <CalendarCheck className="w-4 h-4 text-emerald-600" />
          <span>Upcoming Appointments</span>
        </h2>
        <Link
          to="/appointments"
          className="text-xs font-medium text-blue-600 hover:text-blue-700 inline-flex items-center gap-1"
        >
          <span>View all</span>
          <ArrowRight className="w-3 h-3" />
        </Link>
      </div>

      {loading ? (
        <p className="text-xs text-slate-500">Loading appointments...</p>
      ) : upcoming.length === 0 ? (
        <p className="text-xs text-slate-500 py-3 text-center bg-slate-50 rounded-xl">
          No upcoming appointments yet. Ask the AI assistant to book one!
        </p>
      ) : (
        <div className="space-y-2.5 max-h-60 overflow-y-auto pr-1">
          {upcoming.slice(0, 4).map((appt) => (
            <div
              key={appt.id}
              className="p-3 rounded-xl border border-slate-200 bg-slate-50/60 flex items-start justify-between gap-2"
            >
              <div className="space-y-1 min-w-0">
                <p className="text-xs font-semibold text-slate-900 truncate">
                  {appt.doctor?.name} ·{' '}
                  <span className="text-blue-700">{appt.doctor?.specialization}</span>
                </p>
                <p className="text-xs text-slate-600 flex items-center gap-1 truncate">
                  <MapPin className="w-3 h-3 text-emerald-600 shrink-0" />
                  <span>{appt.clinic?.name}</span>
                </p>
                <p className="text-xs text-slate-600 flex items-center gap-1">
                  <Clock className="w-3 h-3 text-slate-400 shrink-0" />
                  <span>
                    {appt.appointmentDate} at {appt.startTime}
                  </span>
                </p>
              </div>
              <button
                onClick={() => handleQuickCancel(appt.id)}
                className="text-[11px] font-medium text-red-600 hover:bg-red-50 px-2 py-1 rounded-lg border border-red-200 shrink-0"
              >
                Cancel
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

