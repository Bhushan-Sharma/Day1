import { sequelize } from '../config/database';
import { User } from './User';
import { Clinic } from './Clinic';
import { Doctor } from './Doctor';
import { DoctorSchedule } from './DoctorSchedule';
import { ClinicHoliday } from './ClinicHoliday';
import { Appointment } from './Appointment';
import { Conversation } from './Conversation';
import { ConversationMessage } from './ConversationMessage';
import { AgentConfiguration } from './AgentConfiguration';

// Clinic <-> Doctor
Clinic.hasMany(Doctor, { foreignKey: 'clinicId', as: 'doctors' });
Doctor.belongsTo(Clinic, { foreignKey: 'clinicId', as: 'clinic' });

// Doctor <-> DoctorSchedule
Doctor.hasMany(DoctorSchedule, { foreignKey: 'doctorId', as: 'schedules' });
DoctorSchedule.belongsTo(Doctor, { foreignKey: 'doctorId', as: 'doctor' });

// Clinic <-> ClinicHoliday
Clinic.hasMany(ClinicHoliday, { foreignKey: 'clinicId', as: 'holidays' });
ClinicHoliday.belongsTo(Clinic, { foreignKey: 'clinicId', as: 'clinic' });

// User (Patient) <-> Appointment
User.hasMany(Appointment, { foreignKey: 'patientId', as: 'appointments' });
Appointment.belongsTo(User, { foreignKey: 'patientId', as: 'patient' });

// Clinic <-> Appointment
Clinic.hasMany(Appointment, { foreignKey: 'clinicId', as: 'appointments' });
Appointment.belongsTo(Clinic, { foreignKey: 'clinicId', as: 'clinic' });

// Doctor <-> Appointment
Doctor.hasMany(Appointment, { foreignKey: 'doctorId', as: 'appointments' });
Appointment.belongsTo(Doctor, { foreignKey: 'doctorId', as: 'doctor' });

// User <-> Conversation
User.hasMany(Conversation, { foreignKey: 'userId', as: 'conversations' });
Conversation.belongsTo(User, { foreignKey: 'userId', as: 'user' });

// Conversation <-> ConversationMessage
Conversation.hasMany(ConversationMessage, { foreignKey: 'conversationId', as: 'messages' });
ConversationMessage.belongsTo(Conversation, { foreignKey: 'conversationId', as: 'conversation' });

// User <-> AgentConfiguration
User.hasMany(AgentConfiguration, { foreignKey: 'userId', as: 'agentConfigs' });
AgentConfiguration.belongsTo(User, { foreignKey: 'userId', as: 'user' });

export async function syncDatabase(options?: { alter?: boolean }): Promise<void> {
  await sequelize.sync({ alter: options?.alter ?? false });
}

export {
  sequelize,
  User,
  Clinic,
  Doctor,
  DoctorSchedule,
  ClinicHoliday,
  Appointment,
  Conversation,
  ConversationMessage,
  AgentConfiguration,
};

export type { UserCreationAttributes } from './User';
export type { ClinicCreationAttributes } from './Clinic';
export type { DoctorCreationAttributes } from './Doctor';
export type { AppointmentStatus } from './Appointment';
export type { MessageRole } from './ConversationMessage';
