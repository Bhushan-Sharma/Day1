import React, { useCallback, useEffect, useMemo, useState } from 'react';
import FullCalendar from '@fullcalendar/react';
import dayGridPlugin from '@fullcalendar/daygrid';
import timeGridPlugin from '@fullcalendar/timegrid';
import interactionPlugin, { DateClickArg } from '@fullcalendar/interaction';
import type { DatesSetArg, EventClickArg, EventInput } from '@fullcalendar/core';
import { Calendar as CalendarIcon, Clock, MapPin, Stethoscope, X, Loader2 } from 'lucide-react';
import { calendarApi, clinicApi } from '../api/services';
import { useConversation } from '../context/ConversationContext';
import type {
  Appointment,
  CalendarDayStatus,
  Clinic,
  ClinicHoliday,
  DoctorAvailability,
} from '../types';

function toDateStr(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

export const CalendarPanel: React.FC<{ compact?: boolean }> = ({ compact = false }) => {
  const { selectedDate, setSelectedDate, calendarRefreshKey } = useConversation();

  const [clinics, setClinics] = useState<Clinic[]>([]);
  const [filterClinicId, setFilterClinicId] = useState<string>('');
  const [range, setRange] = useState<{ start: string; end: string }>(() => {
    const now = new Date();
    const start = new Date(now.getFullYear(), now.getMonth(), 1);
    const end = new Date(now.getFullYear(), now.getMonth() + 1, 0);
    return { start: toDateStr(start), end: toDateStr(end) };
  });

  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [holidays, setHolidays] = useState<ClinicHoliday[]>([]);
  const [dayStatuses, setDayStatuses] = useState<CalendarDayStatus[]>([]);
  const [loading, setLoading] = useState(false);

  const [dayAvailability, setDayAvailability] = useState<DoctorAvailability[]>([]);
  const [loadingSlots, setLoadingSlots] = useState(false);
  const [activeEventModal, setActiveEventModal] = useState<{
    type: 'appointment' | 'holiday';
    appointment?: Appointment;
    holiday?: ClinicHoliday;
  } | null>(null);

  useEffect(() => {
    clinicApi
      .list()
      .then((list) => setClinics(list))
      .catch(() => {});
  }, []);

  const fetchCalendarData = useCallback(async () => {
    setLoading(true);
    try {
      const data = await calendarApi.getEvents({
        start: range.start,
        end: range.end,
        clinicId: filterClinicId || undefined,
      });
      setAppointments(data.appointments);
      setHolidays(data.holidays);
      setDayStatuses(data.dayStatuses);
    } catch {
      // ignore transient error
    } finally {
      setLoading(false);
    }
  }, [range.start, range.end, filterClinicId]);

  useEffect(() => {
    fetchCalendarData();
  }, [fetchCalendarData, calendarRefreshKey]);

  useEffect(() => {
    if (!selectedDate) {
      setDayAvailability([]);
      return;
    }

    const targetClinicId = filterClinicId || clinics[0]?.id;
    if (!targetClinicId) return;

    setLoadingSlots(true);
    calendarApi
      .getAvailability({
        clinicId: targetClinicId,
        date: selectedDate,
      })
      .then((res) => setDayAvailability(res.doctors))
      .catch(() => setDayAvailability([]))
      .finally(() => setLoadingSlots(false));
  }, [selectedDate, filterClinicId, clinics, calendarRefreshKey]);

  const statusMap = useMemo(() => {
    const map = new Map<string, CalendarDayStatus>();
    for (const s of dayStatuses) map.set(s.date, s);
    return map;
  }, [dayStatuses]);

  const events: EventInput[] = useMemo(() => {
    const apptEvents: EventInput[] = appointments.map((appt) => ({
      id: `appt-${appt.id}`,
      title: `${appt.startTime} ${appt.doctor?.name || 'Appointment'}`,
      start: `${appt.appointmentDate}T${appt.startTime}:00`,
      end: `${appt.appointmentDate}T${appt.endTime}:00`,
      backgroundColor: '#2563eb',
      borderColor: '#1d4ed8',
      textColor: '#ffffff',
      extendedProps: { type: 'appointment', appointment: appt },
    }));

    const holidayEvents: EventInput[] = holidays.map((h) => ({
      id: `holiday-${h.id}`,
      title: `Holiday: ${h.reason}`,
      start: h.date,
      allDay: true,
      backgroundColor: '#64748b',
      borderColor: '#475569',
      textColor: '#ffffff',
      extendedProps: { type: 'holiday', holiday: h },
    }));

    return [...apptEvents, ...holidayEvents];
  }, [appointments, holidays]);

  const handleDatesSet = (arg: DatesSetArg) => {
    const s = toDateStr(arg.start);
    // FullCalendar end is exclusive; subtract 1 day
    const endDt = new Date(arg.end.getTime() - 86400000);
    const e = toDateStr(endDt);
    setRange((prev) => (prev.start === s && prev.end === e ? prev : { start: s, end: e }));
  };

  const handleDateClick = (arg: DateClickArg) => {
    setSelectedDate(arg.dateStr);
  };

  const handleEventClick = (arg: EventClickArg) => {
    const props = arg.event.extendedProps as {
      type: 'appointment' | 'holiday';
      appointment?: Appointment;
      holiday?: ClinicHoliday;
    };
    setActiveEventModal(props);
  };

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-4 sm:p-5 flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm sm:text-base font-semibold text-slate-900 flex items-center gap-2">
            <CalendarIcon className="w-4 h-4 text-blue-600" />
            <span>Appointment & Availability Calendar</span>
            {loading && <Loader2 className="w-3.5 h-3.5 animate-spin text-slate-400" />}
          </h2>
          <p className="text-xs text-slate-500">
            Click any date to inspect slots and provide date context to the AI assistant
          </p>
        </div>

        <select
          value={filterClinicId}
          onChange={(e) => setFilterClinicId(e.target.value)}
          className="px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-medium text-slate-700 bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
        >
          <option value="">All Clinics (Combined Availability)</option>
          {clinics.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name} ({c.city})
            </option>
          ))}
        </select>
      </div>

      {/* Color Legend */}
      <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600">
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3 h-3 rounded-sm bg-emerald-400/50 border border-emerald-500" />
          Available
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3 h-3 rounded-sm bg-red-400/40 border border-red-400" />
          Full / Unavailable
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3 h-3 rounded-sm bg-blue-600" />
          Confirmed Appointment
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3 h-3 rounded-sm bg-slate-500" />
          Clinic Holiday
        </span>
      </div>

      {/* FullCalendar */}
      <div className={compact ? 'text-xs' : 'text-sm'}>
        <FullCalendar
          plugins={[dayGridPlugin, timeGridPlugin, interactionPlugin]}
          initialView="dayGridMonth"
          headerToolbar={{
            left: 'prev,next today',
            center: 'title',
            right: 'dayGridMonth,timeGridWeek,timeGridDay',
          }}
          height={compact ? 380 : 560}
          events={events}
          datesSet={handleDatesSet}
          dateClick={handleDateClick}
          eventClick={handleEventClick}
          dayCellClassNames={(arg) => {
            const dateStr = toDateStr(arg.date);
            const classes: string[] = [];
            if (dateStr === selectedDate) classes.push('fc-day-selected-custom');
            const st = statusMap.get(dateStr);
            if (st) classes.push(`day-status-${st.status}`);
            return classes;
          }}
          dayCellContent={(arg) => {
            const dateStr = toDateStr(arg.date);
            const st = statusMap.get(dateStr);
            return (
              <div className="flex items-center justify-between w-full gap-1">
                <span>{arg.dayNumberText}</span>
                {st && st.status === 'available' && (
                  <span className="hidden sm:inline-block text-[10px] px-1 rounded bg-emerald-100 text-emerald-800 font-medium">
                    {st.availableSlotCount}
                  </span>
                )}
              </div>
            );
          }}
        />
      </div>

      {/* Selected Date Slot Inspector */}
      {selectedDate && (
        <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-2.5">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold text-slate-800">
              Real-time Slots for {selectedDate}
              {filterClinicId
                ? ` — ${clinics.find((c) => c.id === filterClinicId)?.name}`
                : clinics[0]
                  ? ` — ${clinics[0].name}`
                  : ''}
            </h3>
            <button
              onClick={() => setSelectedDate(null)}
              className="text-xs text-slate-500 hover:text-slate-700"
            >
              Clear
            </button>
          </div>

          {loadingSlots ? (
            <p className="text-xs text-slate-500 flex items-center gap-1.5">
              <Loader2 className="w-3.5 h-3.5 animate-spin" /> Checking database slots...
            </p>
          ) : dayAvailability.length === 0 ? (
            <p className="text-xs text-slate-500">Select a clinic above to inspect doctor slots.</p>
          ) : (
            <div className="space-y-2 max-h-44 overflow-y-auto">
              {dayAvailability.map((doc) => (
                <div
                  key={doc.doctorId}
                  className="bg-white p-2.5 rounded-lg border border-slate-200"
                >
                  <div className="flex items-center justify-between mb-1.5">
                    <span className="text-xs font-semibold text-slate-800">
                      {doc.doctorName}{' '}
                      <span className="font-normal text-slate-500">({doc.specialization})</span>
                    </span>
                    <span className="text-[11px] font-medium text-emerald-700">
                      {doc.availableSlots.length} open
                    </span>
                  </div>
                  {doc.availableSlots.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5">
                      {doc.availableSlots.slice(0, 10).map((s) => (
                        <span
                          key={s.startTime}
                          className="px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-700 border border-emerald-200 text-[11px] font-medium"
                        >
                          {s.startTime}
                        </span>
                      ))}
                      {doc.availableSlots.length > 10 && (
                        <span className="text-[11px] text-slate-500 self-center">
                          +{doc.availableSlots.length - 10} more
                        </span>
                      )}
                    </div>
                  ) : (
                    <p className="text-[11px] text-red-600">{doc.unavailableReason}</p>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Event Detail Modal */}
      {activeEventModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-md w-full p-5 shadow-xl space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-semibold text-slate-900">
                {activeEventModal.type === 'appointment'
                  ? 'Confirmed Appointment Details'
                  : 'Clinic Holiday'}
              </h3>
              <button
                onClick={() => setActiveEventModal(null)}
                className="p-1 rounded-lg hover:bg-slate-100 text-slate-500"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {activeEventModal.type === 'appointment' && activeEventModal.appointment && (
              <div className="space-y-2.5 text-sm text-slate-700">
                <div className="flex items-center gap-2">
                  <Stethoscope className="w-4 h-4 text-blue-600" />
                  <span className="font-medium">
                    {activeEventModal.appointment.doctor?.name} —{' '}
                    {activeEventModal.appointment.doctor?.specialization}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <MapPin className="w-4 h-4 text-emerald-600" />
                  <span>
                    {activeEventModal.appointment.clinic?.name} (
                    {activeEventModal.appointment.clinic?.city})
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <Clock className="w-4 h-4 text-slate-500" />
                  <span>
                    {activeEventModal.appointment.appointmentDate} at{' '}
                    {activeEventModal.appointment.startTime} –{' '}
                    {activeEventModal.appointment.endTime}
                  </span>
                </div>
                {activeEventModal.appointment.reason && (
                  <p className="text-xs bg-slate-50 p-2.5 rounded-lg border border-slate-200">
                    Reason: {activeEventModal.appointment.reason}
                  </p>
                )}
              </div>
            )}

            {activeEventModal.type === 'holiday' && activeEventModal.holiday && (
              <div className="space-y-2 text-sm text-slate-700">
                <p className="font-medium">{activeEventModal.holiday.clinic?.name}</p>
                <p>Date: {activeEventModal.holiday.date}</p>
                <p className="text-slate-600">Reason: {activeEventModal.holiday.reason}</p>
              </div>
            )}

            <button
              onClick={() => setActiveEventModal(null)}
              className="w-full py-2 rounded-xl bg-blue-600 text-white text-sm font-medium hover:bg-blue-700"
            >
              Close
            </button>
          </div>
        </div>
      )}
    </div>
  );
};

