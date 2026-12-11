import { Injectable, signal } from '@angular/core';

export interface Appointment {
  id: string;
  title: string;
  attendeeName: string;
  date: string;
  timeSlot: string;
  notes: string;
}

const key = 'india-agent.appointments.v1';

@Injectable({ providedIn: 'root' })
export class AppointmentStorageService {
  private readonly saved = signal<Appointment[]>(this.read());
  readonly appointments = this.saved.asReadonly();

  constructor() {
    window.addEventListener('storage', (event) => {
      if (event.key === key || event.key === null) this.saved.set(this.read());
    });
  }

  list(date?: string): Appointment[] {
    return this.read().filter((appointment) => !date || appointment.date === date)
      .sort((a, b) => `${a.date}T${a.timeSlot}`.localeCompare(`${b.date}T${b.timeSlot}`));
  }

  book(details: Omit<Appointment, 'id'>) {
    return this.withLock(() => {
      const appointments = this.read();
      const conflict = appointments.find(({ date, timeSlot }) =>
        date === details.date && timeSlot === details.timeSlot);
      if (conflict) return { booked: false, conflict };

      const appointment = { ...details, id: crypto.randomUUID() };
      this.write([...appointments, appointment]);
      return { booked: true, appointment };
    });
  }

  remove(id: string) {
    return this.withLock(() => this.write(this.read().filter((item) => item.id !== id)));
  }

  clear() {
    return this.withLock(() => this.write([]));
  }

  private async withLock<T>(operation: () => T): Promise<T> {
    return navigator.locks ? navigator.locks.request(key, () => operation()) : operation();
  }

  private read(): Appointment[] {
    try {
      const value: unknown = JSON.parse(localStorage.getItem(key) ?? '[]');
      return Array.isArray(value) ? value : [];
    } catch {
      return [];
    }
  }

  private write(appointments: Appointment[]) {
    localStorage.setItem(key, JSON.stringify(appointments));
    this.saved.set(appointments);
  }
}
