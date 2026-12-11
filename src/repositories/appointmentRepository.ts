import { Op, Transaction } from 'sequelize';
import { Appointment, AppointmentStatus, Clinic, Doctor, User } from '../models';

export const appointmentRepository = {
  findByPatient(patientId: string, status?: AppointmentStatus) {
    const where: Record<string, unknown> = { patientId };
    if (status) where.status = status;

    return Appointment.findAll({
      where,
      include: [
        { model: Clinic, as: 'clinic', attributes: ['id', 'name', 'address', 'city', 'phone'] },
        { model: Doctor, as: 'doctor', attributes: ['id', 'name', 'specialization'] },
      ],
      order: [
        ['appointmentDate', 'ASC'],
        ['startTime', 'ASC'],
      ],
    });
  },

  findById(id: string, transaction?: Transaction) {
    return Appointment.findByPk(id, {
      include: [
        { model: Clinic, as: 'clinic', attributes: ['id', 'name', 'address', 'city', 'phone', 'appointmentDuration', 'openingTime', 'closingTime', 'workingDays'] },
        { model: Doctor, as: 'doctor', attributes: ['id', 'name', 'specialization'] },
        { model: User, as: 'patient', attributes: ['id', 'fullName', 'email', 'phone', 'timezone'] },
      ],
      transaction,
    });
  },

  findConfirmedForDoctorOnDate(doctorId: string, appointmentDate: string, transaction?: Transaction) {
    return Appointment.findAll({
      where: {
        doctorId,
        appointmentDate,
        status: 'confirmed',
      },
      order: [['startTime', 'ASC']],
      transaction,
      lock: transaction ? Transaction.LOCK.UPDATE : undefined,
    });
  },

  findConfirmedInRange(params: {
    startDate: string;
    endDate: string;
    patientId?: string;
    clinicId?: string;
    doctorId?: string;
  }) {
    const where: Record<string, unknown> = {
      appointmentDate: { [Op.between]: [params.startDate, params.endDate] },
      status: 'confirmed',
    };
    if (params.patientId) where.patientId = params.patientId;
    if (params.clinicId) where.clinicId = params.clinicId;
    if (params.doctorId) where.doctorId = params.doctorId;

    return Appointment.findAll({
      where,
      include: [
        { model: Clinic, as: 'clinic', attributes: ['id', 'name', 'address', 'city'] },
        { model: Doctor, as: 'doctor', attributes: ['id', 'name', 'specialization'] },
      ],
      order: [
        ['appointmentDate', 'ASC'],
        ['startTime', 'ASC'],
      ],
    });
  },

  create(
    data: {
      patientId: string;
      clinicId: string;
      doctorId: string;
      appointmentDate: string;
      startTime: string;
      endTime: string;
      reason: string;
    },
    transaction?: Transaction
  ) {
    return Appointment.create(
      {
        ...data,
        status: 'confirmed',
      },
      { transaction }
    );
  },
};

