"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.seedIfEmpty = seedIfEmpty;
const bcryptjs_1 = __importDefault(require("bcryptjs"));
const models_1 = require("../models");
const database_1 = require("../config/database");
const dateTime_1 = require("../utils/dateTime");
function addDays(dateStr, days) {
    const [y, m, d] = dateStr.split('-').map(Number);
    const dt = new Date(Date.UTC(y, m - 1, d + days));
    const yy = dt.getUTCFullYear();
    const mm = String(dt.getUTCMonth() + 1).padStart(2, '0');
    const dd = String(dt.getUTCDate()).padStart(2, '0');
    return `${yy}-${mm}-${dd}`;
}
async function seedIfEmpty() {
    const clinicCount = await models_1.Clinic.count();
    if (clinicCount > 0) {
        return;
    }
    console.log('[Seed] Seeding clinics, doctors, schedules, holidays, and demo user...');
    // 1. Sample Clinics
    const abcDental = await models_1.Clinic.create({
        name: 'ABC Dental Clinic',
        description: 'Modern family dental & orthodontic center in Sector 35, Chandigarh offering gentle preventive and cosmetic care.',
        address: 'SCO 245, Sector 35-C',
        city: 'Chandigarh',
        phone: '+91-172-4012200',
        workingDays: ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'],
        openingTime: '09:00',
        closingTime: '18:00',
        appointmentDuration: 30,
        bookingPolicies: 'Please arrive 10 minutes before your appointment. Cancellations or reschedules should be made at least 2 hours prior.',
        isActive: true,
    });
    const carePlus = await models_1.Clinic.create({
        name: 'CarePlus Multispecialty Clinic',
        description: 'Comprehensive outpatient medical clinic in Mohali with Dermatology, Cardiology, and General Medicine specialists.',
        address: 'Plot 18, Phase 7, Industrial Area',
        city: 'Mohali',
        phone: '+91-172-5098800',
        workingDays: ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'],
        openingTime: '08:30',
        closingTime: '19:00',
        appointmentDuration: 30,
        bookingPolicies: 'Bring prior prescription records if applicable. Arrive 15 minutes early for first-time registration.',
        isActive: true,
    });
    const cityHealth = await models_1.Clinic.create({
        name: 'City Health & Wellness Center',
        description: 'Central Chandigarh clinic offering General Medicine, Dentistry, and Dermatology consultations.',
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
    const drSharma = await models_1.Doctor.create({
        clinicId: abcDental.id,
        name: 'Dr. Ananya Sharma',
        specialization: 'Dentist',
        description: 'BDS, MDS — 10+ years of experience in restorative dentistry and root canal care.',
    });
    const drKapoor = await models_1.Doctor.create({
        clinicId: abcDental.id,
        name: 'Dr. Rohan Kapoor',
        specialization: 'Orthodontist',
        description: 'Specialist in clear aligners, braces, and bite alignment.',
    });
    const drMehta = await models_1.Doctor.create({
        clinicId: carePlus.id,
        name: 'Dr. Vikram Mehta',
        specialization: 'Cardiologist',
        description: 'MD, DM Cardiology — Preventive cardiology and hypertension management.',
    });
    const drVerma = await models_1.Doctor.create({
        clinicId: carePlus.id,
        name: 'Dr. Priya Verma',
        specialization: 'Dermatologist',
        description: 'MD Dermatology — Clinical skin care, allergies, and dermatological procedures.',
    });
    const drGill = await models_1.Doctor.create({
        clinicId: cityHealth.id,
        name: 'Dr. Harpreet Gill',
        specialization: 'General Physician',
        description: 'MBBS, MD — Primary care, annual checkups, and preventive medicine.',
    });
    const drBhatia = await models_1.Doctor.create({
        clinicId: cityHealth.id,
        name: 'Dr. Neha Bhatia',
        specialization: 'Dentist',
        description: 'BDS — General and pediatric dental care.',
    });
    // 3. Doctor Schedules (0=Sun, 1=Mon ... 6=Sat)
    const monToSat = [1, 2, 3, 4, 5, 6];
    const monToFri = [1, 2, 3, 4, 5];
    for (const day of monToSat) {
        await models_1.DoctorSchedule.create({
            doctorId: drSharma.id,
            dayOfWeek: day,
            startTime: '09:30',
            endTime: '17:30',
            isAvailable: true,
        });
        await models_1.DoctorSchedule.create({
            doctorId: drKapoor.id,
            dayOfWeek: day,
            startTime: '10:00',
            endTime: '16:30',
            isAvailable: day !== 6, // Off on Saturday
        });
        await models_1.DoctorSchedule.create({
            doctorId: drMehta.id,
            dayOfWeek: day,
            startTime: '09:00',
            endTime: '17:00',
            isAvailable: true,
        });
        await models_1.DoctorSchedule.create({
            doctorId: drVerma.id,
            dayOfWeek: day,
            startTime: '10:00',
            endTime: '18:00',
            isAvailable: true,
        });
    }
    for (const day of monToFri) {
        await models_1.DoctorSchedule.create({
            doctorId: drGill.id,
            dayOfWeek: day,
            startTime: '09:00',
            endTime: '16:30',
            isAvailable: true,
        });
        await models_1.DoctorSchedule.create({
            doctorId: drBhatia.id,
            dayOfWeek: day,
            startTime: '10:00',
            endTime: '17:00',
            isAvailable: true,
        });
    }
    // 4. Clinic Holidays
    const today = (0, dateTime_1.getCurrentDateInTimezone)('Asia/Kolkata');
    await models_1.ClinicHoliday.bulkCreate([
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
    let demoUser = await models_1.User.findOne({ where: { email: demoEmail } });
    if (!demoUser) {
        const passwordHash = await bcryptjs_1.default.hash('DemoPass123!', 10);
        demoUser = await models_1.User.create({
            fullName: 'Aarav Singh',
            email: demoEmail,
            phone: '+91-98765-43210',
            passwordHash,
            preferredLocation: 'Chandigarh',
            timezone: 'Asia/Kolkata',
        });
        await models_1.Appointment.create({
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
            await (0, database_1.connectDatabase)();
            await (0, models_1.syncDatabase)();
            await seedIfEmpty();
            process.exit(0);
        }
        catch (error) {
            console.error('[Seed] Failed:', error);
            process.exit(1);
        }
    })();
}
//# sourceMappingURL=seed.js.map