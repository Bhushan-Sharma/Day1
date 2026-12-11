import { Op } from 'sequelize';
import { Clinic, Doctor, DoctorCreationAttributes, DoctorSchedule } from '../models';

export const doctorRepository = {
  findAll(filters?: { clinicId?: string; specialization?: string }) {
    const where: Record<string, unknown> = { isActive: true };
    if (filters?.clinicId) {
      where.clinicId = filters.clinicId;
    }
    if (filters?.specialization) {
      where.specialization = { [Op.iLike]: `%${filters.specialization.trim()}%` };
    }

    return Doctor.findAll({
      where,
      include: [
        { model: Clinic, as: 'clinic', where: { isActive: true }, required: true },
        { model: DoctorSchedule, as: 'schedules', required: false },
      ],
      order: [['name', 'ASC']],
    });
  },

  findById(id: string) {
    return Doctor.findByPk(id, {
      include: [
        { model: Clinic, as: 'clinic' },
        { model: DoctorSchedule, as: 'schedules', order: [['dayOfWeek', 'ASC']] },
      ],
    });
  },

  create(data: DoctorCreationAttributes) {
    return Doctor.create(data);
  },

  async upsertSchedule(
    doctorId: string,
    dayOfWeek: number,
    startTime: string,
    endTime: string,
    isAvailable: boolean
  ) {
    const [schedule] = await DoctorSchedule.upsert({
      doctorId,
      dayOfWeek,
      startTime,
      endTime,
      isAvailable,
    });
    return schedule;
  },
};

