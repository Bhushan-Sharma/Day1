import { Op } from 'sequelize';
import {
  Clinic,
  ClinicCreationAttributes,
  ClinicHoliday,
  Doctor,
  DoctorSchedule,
} from '../models';

export const clinicRepository = {
  async findAllActive(filters?: { location?: string; specialization?: string }) {
    const where: Record<string, unknown> = { isActive: true };
    if (filters?.location) {
      const loc = filters.location.trim();
      Object.assign(where, {
        [Op.or]: [
          { city: { [Op.iLike]: `%${loc}%` } },
          { address: { [Op.iLike]: `%${loc}%` } },
          { name: { [Op.iLike]: `%${loc}%` } },
        ],
      });
    }

    const doctorInclude: Record<string, unknown> = {
      model: Doctor,
      as: 'doctors',
      where: { isActive: true },
      required: false,
    };

    if (filters?.specialization) {
      doctorInclude.where = {
        isActive: true,
        specialization: { [Op.iLike]: `%${filters.specialization.trim()}%` },
      };
      doctorInclude.required = true;
    }

    return Clinic.findAll({
      where,
      include: [
        doctorInclude,
        {
          model: ClinicHoliday,
          as: 'holidays',
          required: false,
        },
      ],
      order: [['name', 'ASC']],
    });
  },

  findByIdWithDetails(id: string) {
    return Clinic.findByPk(id, {
      include: [
        {
          model: Doctor,
          as: 'doctors',
          where: { isActive: true },
          required: false,
          include: [
            {
              model: DoctorSchedule,
              as: 'schedules',
              required: false,
            },
          ],
        },
        {
          model: ClinicHoliday,
          as: 'holidays',
          required: false,
          order: [['date', 'ASC']],
        },
      ],
    });
  },

  create(data: ClinicCreationAttributes) {
    return Clinic.create(data);
  },

  async update(id: string, updates: Partial<ClinicCreationAttributes>) {
    const clinic = await Clinic.findByPk(id);
    if (!clinic) return null;
    await clinic.update(updates);
    return clinic;
  },

  findHoliday(clinicId: string, date: string) {
    return ClinicHoliday.findOne({ where: { clinicId, date } });
  },

  findHolidaysInRange(start: string, end: string, clinicId?: string) {
    const where: Record<string, unknown> = {
      date: { [Op.between]: [start, end] },
    };
    if (clinicId) where.clinicId = clinicId;
    return ClinicHoliday.findAll({
      where,
      include: [{ model: Clinic, as: 'clinic', attributes: ['id', 'name', 'city'] }],
      order: [['date', 'ASC']],
    });
  },

  createHoliday(clinicId: string, date: string, reason: string) {
    return ClinicHoliday.create({ clinicId, date, reason });
  },
};

