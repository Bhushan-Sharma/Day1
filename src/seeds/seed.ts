import bcrypt from 'bcryptjs';
import {
  Clinic,
  ClinicHoliday,
  Doctor,
  DoctorSchedule,
  User,
  Appointment,
  syncDatabase,
} from '../models';
import { connectDatabase } from '../config/database';
import { getCurrentDateInTimezone } from '../utils/dateTime';

function addDays(dateStr: string, days: number): string {
  const [y, m, d] = dateStr.split('-').map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + days));
  const yy = dt.getUTCFullYear();
  const mm = String(dt.getUTCMonth() + 1).padStart(2, '0');
  const dd = String(dt.getUTCDate()).padStart(2, '0');
  return `${yy}-${mm}-${dd}`;
}

export async function seedIfEmpty() {
  const clinicCount = await Clinic.count();
  if (clinicCount > 0) {
    return;
  }

  console.log('[Seed] Seeding clinics, doctors, schedules, holidays, and demo user...');

  // 1. Sample Clinics
  const abcDental = await Clinic.create({
    name: 'ABC Dental Clinic',
    description:
      'Modern family dental & orthodontic center in Sector 35, Chandigarh offering gentle preventive and cosmetic care.',
    address: 'SCO 245, Sector 35-C',
    city: 'Chandigarh',
    phone: '+91-172-4012200',
    workingDays: ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'],
    openingTime: '09:00',
    closingTime: '18:00',
    appointmentDuration: 30,
    bookingPolicies:
      'Please arrive 10 minutes before your appointment. Cancellations or reschedules should be made at least 2 hours prior.',
    isActive: true,
  });

  const carePlus = await Clinic.create({
    name: 'CarePlus Multispecialty Clinic',
    description:
      'Comprehensive outpatient medical clinic in Mohali with Dermatology, Cardiology, and General Medicine specialists.',
    address: 'Plot 18, Phase 7, Industrial Area',
    city: 'Mohali',
    phone: '+91-172-5098800',
    workingDays: ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'],
    openingTime: '08:30',
    closingTime: '19:00',
    appointmentDuration: 30,
    bookingPolicies:
      'Bring prior prescription records if applicable. Arrive 15 minutes early for first-time registration.',
    isActive: true,
  });

  const cityHealth = await Clinic.create({
    name: 'City Health & Wellness Center',
    description:
      'Central Chandigarh clinic offering General Medicine, Dentistry, and Dermatology consultations.',
    address: 'SCO 112, Sector 17-E',
    city: 'Chandigarh',
    phone: '+91-172-2704411',
    workingDays: ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'],
    openingTime: '09:00',
    closingTime: '17:00',
    appointmentDuration: 30,
    bookingPolicies: 'Walk-ins subject to slot availability. Online bookings are prioritized.',
    isActive: true,
  });

  // 2. Doctors
  const drSharma = await Doctor.create({
    clinicId: abcDental.id,
    name: 'Dr. Ananya Sharma',
    specialization: 'Dentist',
    description: 'BDS, MDS — 10+ years of experience in restorative dentistry and root canal care.',
  });

  const drKapoor = await Doctor.create({
    clinicId: abcDental.id,
    name: 'Dr. Rohan Kapoor',
    specialization: 'Orthodontist',
    description: 'Specialist in clear aligners, braces, and bite alignment.',
  });

  const drMehta = await Doctor.create({
    clinicId: carePlus.id,
    name: 'Dr. Vikram Mehta',
    specialization: 'Cardiologist',
    description: 'MD, DM Cardiology — Preventive cardiology and hypertension management.',
  });

  const drVerma = await Doctor.create({
    clinicId: carePlus.id,
    name: 'Dr. Priya Verma',
    specialization: 'Dermatologist',
    description: 'MD Dermatology — Clinical skin care, allergies, and dermatological procedures.',
  });

  const drGill = await Doctor.create({
    clinicId: cityHealth.id,
    name: 'Dr. Harpreet Gill',
    specialization: 'General Physician',
    description: 'MBBS, MD — Primary care, annual checkups, and preventive medicine.',
  });

  const drBhatia = await Doctor.create({
    clinicId: cityHealth.id,
    name: 'Dr. Neha Bhatia',
    specialization: 'Dentist',
    description: 'BDS — General and pediatric dental care.',
  });

  // 3. Doctor Schedules (0=Sun, 1=Mon ... 6=Sat)
  const monToSat = [1, 2, 3, 4, 5, 6];
  const monToFri = [1, 2, 3, 4, 5];

  for (const day of monToSat) {
    await DoctorSchedule.create({
      doctorId: drSharma.id,
      dayOfWeek: day,
      startTime: '09:30',
      endTime: '17:30',
      isAvailable: true,
    });
    await DoctorSchedule.create({
      doctorId: drKapoor.id,
      dayOfWeek: day,
      startTime: '10:00',
      endTime: '16:30',
      isAvailable: day !== 6, // Off on Saturday
    });
    await DoctorSchedule.create({
      doctorId: drMehta.id,
      dayOfWeek: day,
      startTime: '09:00',
      endTime: '17:00',
      isAvailable: true,
    });
    await DoctorSchedule.create({
      doctorId: drVerma.id,
      dayOfWeek: day,
      startTime: '10:00',
      endTime: '18:00',
      isAvailable: true,
    });
  }

  for (const day of monToFri) {
    await DoctorSchedule.create({
      doctorId: drGill.id,
      dayOfWeek: day,
      startTime: '09:00',
      endTime: '16:30',
      isAvailable: true,
    });
    await DoctorSchedule.create({
      doctorId: drBhatia.id,
      dayOfWeek: day,
      startTime: '10:00',
      endTime: '17:00',
      isAvailable: true,
    });
  }

  // 4. Clinic Holidays
  const today = getCurrentDateInTimezone('Asia/Kolkata');
  await ClinicHoliday.bulkCreate([
    {
      clinicId: abcDental.id,
      date: addDays(today, 5),
      reason: 'Clinic Maintenance & Sterilization Day',
    },
    {
      clinicId: carePlus.id,
      date: addDays(today, 9),
      reason: 'Regional Public Holiday',
    },
    {
      clinicId: cityHealth.id,
      date: addDays(today, 12),
      reason: 'Annual Staff Training Day',
    },
  ]);

  // 5. Demo User + Sample Appointment
  const demoEmail = 'demo@clinicai.com';
  let demoUser = await User.findOne({ where: { email: demoEmail } });
  if (!demoUser) {
    const passwordHash = await bcrypt.hash('DemoPass123!', 10);
    demoUser = await User.create({
      fullName: 'Aarav Singh',
      email: demoEmail,
      phone: '+91-98765-43210',
      passwordHash,
      preferredLocation: 'Chandigarh',
      timezone: 'Asia/Kolkata',
    });

    await Appointment.create({
      patientId: demoUser.id,
      clinicId: abcDental.id,
      doctorId: drSharma.id,
      appointmentDate: addDays(today, 2),
      startTime: '10:30',
      endTime: '11:00',
      reason: 'Routine dental checkup and cleaning',
      status: 'confirmed',
    });
  }

  console.log('[Seed] Database seeding complete.');
}

if (require.main === module) {
  (async () => {
    try {
      await connectDatabase();
      await syncDatabase();
      await seedIfEmpty();
      process.exit(0);
    } catch (error) {
      console.error('[Seed] Failed:', error);
      process.exit(1);
    }
  })();
}

