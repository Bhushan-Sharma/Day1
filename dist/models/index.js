"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.AgentConfiguration = exports.ConversationMessage = exports.Conversation = exports.Appointment = exports.ClinicHoliday = exports.DoctorSchedule = exports.Doctor = exports.Clinic = exports.User = exports.sequelize = void 0;
exports.syncDatabase = syncDatabase;
const database_1 = require("../config/database");
Object.defineProperty(exports, "sequelize", { enumerable: true, get: function () { return database_1.sequelize; } });
const User_1 = require("./User");
Object.defineProperty(exports, "User", { enumerable: true, get: function () { return User_1.User; } });
const Clinic_1 = require("./Clinic");
Object.defineProperty(exports, "Clinic", { enumerable: true, get: function () { return Clinic_1.Clinic; } });
const Doctor_1 = require("./Doctor");
Object.defineProperty(exports, "Doctor", { enumerable: true, get: function () { return Doctor_1.Doctor; } });
const DoctorSchedule_1 = require("./DoctorSchedule");
Object.defineProperty(exports, "DoctorSchedule", { enumerable: true, get: function () { return DoctorSchedule_1.DoctorSchedule; } });
const ClinicHoliday_1 = require("./ClinicHoliday");
Object.defineProperty(exports, "ClinicHoliday", { enumerable: true, get: function () { return ClinicHoliday_1.ClinicHoliday; } });
const Appointment_1 = require("./Appointment");
Object.defineProperty(exports, "Appointment", { enumerable: true, get: function () { return Appointment_1.Appointment; } });
const Conversation_1 = require("./Conversation");
Object.defineProperty(exports, "Conversation", { enumerable: true, get: function () { return Conversation_1.Conversation; } });
const ConversationMessage_1 = require("./ConversationMessage");
Object.defineProperty(exports, "ConversationMessage", { enumerable: true, get: function () { return ConversationMessage_1.ConversationMessage; } });
const AgentConfiguration_1 = require("./AgentConfiguration");
Object.defineProperty(exports, "AgentConfiguration", { enumerable: true, get: function () { return AgentConfiguration_1.AgentConfiguration; } });
// Clinic <-> Doctor
Clinic_1.Clinic.hasMany(Doctor_1.Doctor, { foreignKey: 'clinicId', as: 'doctors' });
Doctor_1.Doctor.belongsTo(Clinic_1.Clinic, { foreignKey: 'clinicId', as: 'clinic' });
// Doctor <-> DoctorSchedule
Doctor_1.Doctor.hasMany(DoctorSchedule_1.DoctorSchedule, { foreignKey: 'doctorId', as: 'schedules' });
DoctorSchedule_1.DoctorSchedule.belongsTo(Doctor_1.Doctor, { foreignKey: 'doctorId', as: 'doctor' });
// Clinic <-> ClinicHoliday
Clinic_1.Clinic.hasMany(ClinicHoliday_1.ClinicHoliday, { foreignKey: 'clinicId', as: 'holidays' });
ClinicHoliday_1.ClinicHoliday.belongsTo(Clinic_1.Clinic, { foreignKey: 'clinicId', as: 'clinic' });
// User (Patient) <-> Appointment
User_1.User.hasMany(Appointment_1.Appointment, { foreignKey: 'patientId', as: 'appointments' });
Appointment_1.Appointment.belongsTo(User_1.User, { foreignKey: 'patientId', as: 'patient' });
// Clinic <-> Appointment
Clinic_1.Clinic.hasMany(Appointment_1.Appointment, { foreignKey: 'clinicId', as: 'appointments' });
Appointment_1.Appointment.belongsTo(Clinic_1.Clinic, { foreignKey: 'clinicId', as: 'clinic' });
// Doctor <-> Appointment
Doctor_1.Doctor.hasMany(Appointment_1.Appointment, { foreignKey: 'doctorId', as: 'appointments' });
Appointment_1.Appointment.belongsTo(Doctor_1.Doctor, { foreignKey: 'doctorId', as: 'doctor' });
// User <-> Conversation
User_1.User.hasMany(Conversation_1.Conversation, { foreignKey: 'userId', as: 'conversations' });
Conversation_1.Conversation.belongsTo(User_1.User, { foreignKey: 'userId', as: 'user' });
// Conversation <-> ConversationMessage
Conversation_1.Conversation.hasMany(ConversationMessage_1.ConversationMessage, { foreignKey: 'conversationId', as: 'messages' });
ConversationMessage_1.ConversationMessage.belongsTo(Conversation_1.Conversation, { foreignKey: 'conversationId', as: 'conversation' });
// User <-> AgentConfiguration
User_1.User.hasMany(AgentConfiguration_1.AgentConfiguration, { foreignKey: 'userId', as: 'agentConfigs' });
AgentConfiguration_1.AgentConfiguration.belongsTo(User_1.User, { foreignKey: 'userId', as: 'user' });
async function syncDatabase(options) {
    await database_1.sequelize.sync({ alter: options?.alter ?? false });
}
//# sourceMappingURL=index.js.map