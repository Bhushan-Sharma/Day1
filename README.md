# MedVoice AI — Clinic Appointment Booking Agent

A full-stack, voice-enabled AI clinic appointment booking platform built with **React + TypeScript + Vite + Tailwind CSS + FullCalendar** on the frontend and **Node.js + Express + TypeScript + PostgreSQL + Sequelize + OpenAI Responses API** on the backend.

## Key Capabilities

- **Conversational AI Agent (OpenAI Responses API + Tool Calling)**:
  - Dynamically understands user intent, collects missing booking details one question at a time, checks live clinic/doctor availability, asks for explicit confirmation, and executes bookings/cancellations/reschedules against PostgreSQL.
  - 8 registered backend tools: `search_clinics`, `get_clinic_details`, `search_doctors`, `check_availability`, `book_appointment`, `get_user_appointments`, `cancel_appointment`, and `reschedule_appointment`.
  - Strict guardrails: `patientId` is always derived from the authenticated JWT user (never trusted from LLM arguments); double bookings are prevented via database transactions + partial unique indexes.
- **Voice & Text Interaction**:
  - Browser Web Speech API (`SpeechRecognition` & `SpeechSynthesis`) with live voice state indicators (`Idle`, `Listening`, `Processing`, `Speaking`, `Error`), graceful text-only fallback, and AI-voice disclosure.
  - Voice layer (`frontend/src/voice/voiceService.ts`) is decoupled from AI orchestration for future upgrade to the OpenAI Realtime API.
- **Interactive Appointment Calendar**:
  - FullCalendar (Month, Week, Day views) synchronized with PostgreSQL:
    - **Green**: Available slots
    - **Red**: Fully booked or unavailable
    - **Blue**: Confirmed appointments
    - **Grey**: Clinic holidays
  - Selecting a date inspects live doctor slots and passes `selectedDate` context to the AI assistant.
- **Modular Multi-Domain Platform**:
  - AI orchestration (`src/agents/core`), LLM provider integration (`src/integrations/ai`), and domain tools/prompts (`src/agents/domains`) are cleanly separated so additional business domains can be registered alongside `clinic`.
  - Redis-ready cache abstraction (`src/config/redis.ts`) supports `REDIS_URL` via `ioredis` with an in-memory fallback.

---

## Project Structure

```text
├── backend/
│   ├── .env.example
│   ├── package.json
│   └── src/
│       ├── agents/          # AgentOrchestrator, ToolRegistry, Clinic domain tools & prompt builder
│       ├── config/          # Env validation (Zod), Sequelize Postgres, Redis-ready cache store
│       ├── controllers/     # Express request handlers
│       ├── integrations/ai/ # Modular LLMProvider + OpenAIResponsesProvider
│       ├── middleware/      # JWT auth, Zod validation, rate limiting, error handler
│       ├── models/          # 9 Sequelize models + associations + unique constraints
│       ├── repositories/    # Data access layer
│       ├── routes/          # REST API routes
│       ├── seeds/           # Sample clinics, doctors, schedules, holidays, demo user
│       ├── services/        # Business logic (auth, clinics, doctors, availability, appointments, calendar)
│       └── utils/           # Timezone-aware date/time utilities & typed errors
└── frontend/
    ├── .env.example
    ├── package.json
    └── src/
        ├── api/             # Axios client + typed API service functions
        ├── components/      # ChatPanel, CalendarPanel, UpcomingAppointmentsCard, Layout
        ├── context/         # AuthContext, ConversationContext
        ├── pages/           # Dashboard, AI Assistant, Appointments, Calendar, Clinics, Profile, Agent Settings
        └── voice/           # Decoupled Web Speech API voice service
```

---

## Prerequisites

- **Node.js** v20+ (tested on v22)
- **PostgreSQL** 14+
- **OpenAI API Key** (with access to the configured model, e.g. `gpt-4o-mini`)
- **Redis** (optional — leave `REDIS_URL` blank to use the built-in in-memory store)

---

## Database Setup

1. Create a PostgreSQL database (for example, `clinic_agent`):

```bash
psql -U postgres -c "CREATE DATABASE clinic_agent;"
```

2. Tables and indexes are synchronized automatically when the backend starts (`syncDatabase()`). On first startup with an empty `clinics` table, `seedIfEmpty()` automatically seeds sample data:
   - **Clinics**: `ABC Dental Clinic` (Chandigarh), `CarePlus Multispecialty Clinic` (Mohali), `City Health & Wellness Center` (Chandigarh)
   - **Doctors**: 6 doctors across Dentist, Orthodontist, Cardiologist, Dermatologist, and General Physician
   - **Schedules & Holidays**: Weekly doctor schedules + upcoming clinic holidays
   - **Demo Patient Account**:
     - Email: `demo@clinicai.com`
     - Password: `DemoPass123!`

You can also run the seed script manually:

```bash
cd backend
npm run seed
```

---

## Environment Setup

### Backend (`backend/.env`)

Copy `backend/.env.example` to `backend/.env` and fill in your values:

```bash
cp backend/.env.example backend/.env
```

Variables:
- `PORT=5000`
- `NODE_ENV=development`
- `DATABASE_URL=postgres://postgres:postgres@localhost:5432/clinic_agent`
- `JWT_SECRET=your_random_secret_at_least_32_characters`
- `OPENAI_API_KEY=sk-...`
- `OPENAI_MODEL=gpt-4o-mini`
- `FRONTEND_URL=http://localhost:5173`
- `REDIS_URL=` *(optional)*

### Frontend (`frontend/.env`)

Copy `frontend/.env.example` to `frontend/.env`:

```bash
cp frontend/.env.example frontend/.env
```

Variables:
- `VITE_API_URL=http://localhost:5000/api`

---

## Installation & Running

### 1. Backend

```bash
cd backend
npm install
npm run dev
```

Backend starts at `http://localhost:5000`.

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend starts at `http://localhost:5173`.

---

## Running Tests & Type Checks

```bash
# Backend unit & agent orchestration tests
cd backend
npm test
npx tsc --noEmit

# Frontend type-check & production build
cd frontend
npm run build
```

---

## REST API Endpoints

- **Auth**: `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`, `PUT /api/auth/me`
- **Agent**: `POST /api/agent/chat`, `GET /api/agent/conversations`, `GET /api/agent/conversations/:id`, `DELETE /api/agent/conversations/:id`, `GET /api/agent/config`, `PUT /api/agent/config`
- **Clinics**: `GET /api/clinics`, `GET /api/clinics/:id`, `POST /api/clinics`, `PUT /api/clinics/:id`, `POST /api/clinics/:id/holidays`
- **Doctors**: `GET /api/doctors`, `GET /api/doctors/:id`, `POST /api/doctors`, `PUT /api/doctors/:id/schedule`
- **Availability**: `GET /api/availability?clinicId=&doctorId=&date=`
- **Appointments**: `POST /api/appointments`, `GET /api/appointments`, `GET /api/appointments/:id`, `PATCH /api/appointments/:id/cancel`, `PATCH /api/appointments/:id/reschedule`
- **Calendar**: `GET /api/calendar/events?start=&end=`, `GET /api/calendar/availability?clinicId=&doctorId=&date=`

