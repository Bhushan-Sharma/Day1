import React, { useCallback, useEffect, useState } from 'react';
import { Building2, Clock, MapPin, Phone, Plus, Stethoscope, CalendarOff, Check } from 'lucide-react';
import { clinicApi, doctorApi } from '../api/services';
import { getApiErrorMessage } from '../api/client';
import { useConversation } from '../context/ConversationContext';
import type { Clinic } from '../types';

const ALL_WEEKDAYS = [
  'Monday',
  'Tuesday',
  'Wednesday',
  'Thursday',
  'Friday',
  'Saturday',
  'Sunday',
];

export const ClinicsPage: React.FC = () => {
  const { triggerCalendarRefresh } = useConversation();
  const [clinics, setClinics] = useState<Clinic[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Add Clinic form
  const [showAddClinic, setShowAddClinic] = useState(false);
  const [clinicName, setClinicName] = useState('');
  const [city, setCity] = useState('');
  const [address, setAddress] = useState('');
  const [phone, setPhone] = useState('');
  const [description, setDescription] = useState('');
  const [openingTime, setOpeningTime] = useState('09:00');
  const [closingTime, setClosingTime] = useState('18:00');
  const [duration, setDuration] = useState(30);
  const [workingDays, setWorkingDays] = useState<string[]>([
    'Monday',
    'Tuesday',
    'Wednesday',
    'Thursday',
    'Friday',
    'Saturday',
  ]);

  // Add Doctor modal/panel
  const [doctorClinicId, setDoctorClinicId] = useState('');
  const [doctorName, setDoctorName] = useState('');
  const [specialization, setSpecialization] = useState('');
  const [doctorDesc, setDoctorDesc] = useState('');

  // Add Holiday panel
  const [holidayClinicId, setHolidayClinicId] = useState('');
  const [holidayDate, setHolidayDate] = useState('');
  const [holidayReason, setHolidayReason] = useState('');

  const loadClinics = useCallback(async () => {
    setLoading(true);
    try {
      const list = await clinicApi.list();
      setClinics(list);
      if (list.length > 0 && !doctorClinicId) {
        setDoctorClinicId(list[0].id);
        setHolidayClinicId(list[0].id);
      }
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [doctorClinicId]);

  useEffect(() => {
    loadClinics();
  }, [loadClinics]);

  const toggleDay = (day: string) => {
    setWorkingDays((prev) =>
      prev.includes(day) ? prev.filter((d) => d !== day) : [...prev, day]
    );
  };

  const handleCreateClinic = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);
    try {
      await clinicApi.create({
        name: clinicName,
        city,
        address,
        phone,
        description,
        openingTime,
        closingTime,
        appointmentDuration: duration,
        workingDays,
      });
      setClinicName('');
      setCity('');
      setAddress('');
      setPhone('');
      setDescription('');
      setShowAddClinic(false);
      setSuccessMsg('Clinic created and synced with AI context.');
      await loadClinics();
      triggerCalendarRefresh();
    } catch (err) {
      setError(getApiErrorMessage(err));
    }
  };

  const handleCreateDoctor = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);
    try {
      const doc = await doctorApi.create({
        clinicId: doctorClinicId,
        name: doctorName,
        specialization,
        description: doctorDesc,
      });
      // Configure Mon-Sat default schedule matching clinic
      await doctorApi.setSchedule(
        doc.id,
        [1, 2, 3, 4, 5, 6].map((day) => ({
          dayOfWeek: day,
          startTime: '09:30',
          endTime: '17:30',
          isAvailable: true,
        }))
      );
      setDoctorName('');
      setSpecialization('');
      setDoctorDesc('');
      setSuccessMsg(`Added ${doc.name} (${doc.specialization}) with Mon-Sat schedule.`);
      await loadClinics();
      triggerCalendarRefresh();
    } catch (err) {
      setError(getApiErrorMessage(err));
    }
  };

  const handleAddHoliday = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);
    try {
      await clinicApi.addHoliday(holidayClinicId, {
        date: holidayDate,
        reason: holidayReason,
      });
      setHolidayDate('');
      setHolidayReason('');
      setSuccessMsg('Clinic holiday added and calendar updated.');
      await loadClinics();
      triggerCalendarRefresh();
    } catch (err) {
      setError(getApiErrorMessage(err));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-bold text-slate-900">Clinic Management</h1>
          <p className="text-sm text-slate-500">
            Configure clinics, doctors, working hours, and holidays used by the AI booking agent
          </p>
        </div>

        <button
          onClick={() => setShowAddClinic((v) => !v)}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-semibold hover:bg-blue-700"
        >
          <Plus className="w-4 h-4" />
          <span>{showAddClinic ? 'Close Clinic Form' : 'Add Clinic'}</span>
        </button>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">
          {error}
        </div>
      )}
      {successMsg && (
        <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 flex items-center gap-2">
          <Check className="w-4 h-4" />
          <span>{successMsg}</span>
        </div>
      )}

      {/* Create Clinic Form */}
      {showAddClinic && (
        <form
          onSubmit={handleCreateClinic}
          className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-4"
        >
          <h2 className="text-sm font-semibold text-slate-900">Register New Clinic</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <input
              required
              placeholder="Clinic Name (e.g. SmileCare Clinic)"
              value={clinicName}
              onChange={(e) => setClinicName(e.target.value)}
              className="px-3.5 py-2 rounded-xl border border-slate-200 text-sm"
            />
            <input
              required
              placeholder="City (e.g. Chandigarh)"
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="px-3.5 py-2 rounded-xl border border-slate-200 text-sm"
            />
            <input
              required
              placeholder="Address (e.g. SCO 45, Sector 22)"
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              className="px-3.5 py-2 rounded-xl border border-slate-200 text-sm"
            />
            <input
              required
              placeholder="Phone (e.g. +91-172-4001234)"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              className="px-3.5 py-2 rounded-xl border border-slate-200 text-sm"
            />
          </div>
          <textarea
            placeholder="Clinic description..."
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            rows={2}
            className="w-full px-3.5 py-2 rounded-xl border border-slate-200 text-sm"
          />
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Opening Time</label>
              <input
                type="time"
                required
                value={openingTime}
                onChange={(e) => setOpeningTime(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Closing Time</label>
              <input
                type="time"
                required
                value={closingTime}
                onChange={(e) => setClosingTime(e.target.value)}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">
                Slot Duration (mins)
              </label>
              <input
                type="number"
                min={10}
                max={120}
                step={5}
                value={duration}
                onChange={(e) => setDuration(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1.5">Working Days</label>
            <div className="flex flex-wrap gap-2">
              {ALL_WEEKDAYS.map((day) => (
                <button
                  type="button"
                  key={day}
                  onClick={() => toggleDay(day)}
                  className={`px-3 py-1 rounded-lg text-xs font-medium border ${
                    workingDays.includes(day)
                      ? 'bg-blue-600 text-white border-blue-600'
                      : 'bg-slate-50 text-slate-600 border-slate-200'
                  }`}
                >
                  {day}
                </button>
              ))}
            </div>
          </div>

          <button
            type="submit"
            className="px-5 py-2 rounded-xl bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700"
          >
            Save Clinic
          </button>
        </form>
      )}

      {/* Existing Clinics Grid */}
      {loading ? (
        <p className="text-sm text-slate-500">Loading clinics...</p>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {clinics.map((clinic) => (
            <div
              key={clinic.id}
              className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs space-y-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="font-semibold text-slate-900 flex items-center gap-2">
                    <Building2 className="w-4 h-4 text-blue-600" />
                    <span>{clinic.name}</span>
                  </h3>
                  <p className="text-xs text-slate-500 mt-0.5">{clinic.description}</p>
                </div>
                <span className="px-2.5 py-0.5 rounded-full text-xs font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
                  {clinic.city}
                </span>
              </div>

              <div className="text-xs text-slate-600 space-y-1">
                <p className="flex items-center gap-1.5">
                  <MapPin className="w-3.5 h-3.5 text-slate-400" />
                  <span>{clinic.address}</span>
                </p>
                <p className="flex items-center gap-1.5">
                  <Phone className="w-3.5 h-3.5 text-slate-400" />
                  <span>{clinic.phone}</span>
                </p>
                <p className="flex items-center gap-1.5">
                  <Clock className="w-3.5 h-3.5 text-slate-400" />
                  <span>
                    {clinic.openingTime} – {clinic.closingTime} ({clinic.appointmentDuration} min
                    slots) · {clinic.workingDays.join(', ')}
                  </span>
                </p>
              </div>

              <div className="pt-2 border-t border-slate-100">
                <p className="text-xs font-semibold text-slate-800 mb-1.5 flex items-center gap-1.5">
                  <Stethoscope className="w-3.5 h-3.5 text-blue-600" />
                  <span>Doctors ({clinic.doctors?.length || 0})</span>
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {(clinic.doctors ?? []).map((doc) => (
                    <span
                      key={doc.id}
                      className="px-2.5 py-1 rounded-lg bg-blue-50 text-blue-800 border border-blue-100 text-xs"
                    >
                      {doc.name} · <span className="font-medium">{doc.specialization}</span>
                    </span>
                  ))}
                </div>
              </div>

              {(clinic.holidays?.length ?? 0) > 0 && (
                <div className="pt-2 border-t border-slate-100">
                  <p className="text-xs font-semibold text-slate-700 mb-1 flex items-center gap-1.5">
                    <CalendarOff className="w-3.5 h-3.5 text-slate-500" />
                    <span>Upcoming Holidays</span>
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {clinic.holidays!.map((h) => (
                      <span
                        key={h.id}
                        className="px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 text-[11px]"
                      >
                        {h.date}: {h.reason}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Add Doctor & Add Holiday Forms */}
      {clinics.length > 0 && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <form
            onSubmit={handleCreateDoctor}
            className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3"
          >
            <h3 className="text-sm font-semibold text-slate-900">Add Doctor to Clinic</h3>
            <select
              value={doctorClinicId}
              onChange={(e) => setDoctorClinicId(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white"
            >
              {clinics.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} ({c.city})
                </option>
              ))}
            </select>
            <div className="grid grid-cols-2 gap-2.5">
              <input
                required
                placeholder="Doctor Name (e.g. Dr. Patel)"
                value={doctorName}
                onChange={(e) => setDoctorName(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
              <input
                required
                placeholder="Specialization (e.g. Dentist)"
                value={specialization}
                onChange={(e) => setSpecialization(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
            <input
              placeholder="Short bio / qualifications"
              value={doctorDesc}
              onChange={(e) => setDoctorDesc(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
            />
            <button
              type="submit"
              className="px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-semibold hover:bg-blue-700"
            >
              Add Doctor
            </button>
          </form>

          <form
            onSubmit={handleAddHoliday}
            className="bg-white rounded-2xl border border-slate-200 p-5 space-y-3"
          >
            <h3 className="text-sm font-semibold text-slate-900">Schedule Clinic Holiday</h3>
            <select
              value={holidayClinicId}
              onChange={(e) => setHolidayClinicId(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white"
            >
              {clinics.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} ({c.city})
                </option>
              ))}
            </select>
            <div className="grid grid-cols-2 gap-2.5">
              <input
                type="date"
                required
                value={holidayDate}
                onChange={(e) => setHolidayDate(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
              <input
                required
                placeholder="Holiday Reason"
                value={holidayReason}
                onChange={(e) => setHolidayReason(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-200 text-sm"
              />
            </div>
            <button
              type="submit"
              className="px-4 py-2 rounded-xl bg-slate-800 text-white text-xs font-semibold hover:bg-slate-900"
            >
              Add Holiday
            </button>
          </form>
        </div>
      )}
    </div>
  );
};

