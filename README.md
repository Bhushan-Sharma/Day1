# Day1 — AI Booking Agent (CityCare Clinic & Petal & Stem Florist)

A full-stack conversational AI booking assistant built with **React (Vite)** on the frontend and **Python (Flask + SQLite)** on the backend.

## Supported Businesses
1. **CityCare Clinic** — Patient appointment bookings (specialist directory, live slot availability, conflict prevention, in-person & telehealth visits, reschedule/cancel via chat or quick modal).
2. **Petal & Stem Florist** — Flower order bookings (bouquet catalog, delivery windows & store pickup, recipient/card details, reschedule/cancel via chat or quick modal).

## Project Structure
- `backend/app.py` — Flask REST API (`/api/chat`, `/api/clinic/*`, `/api/florist/*`)
- `backend/database.py` — SQLite schema (`bookings.db`), seed data, and booking/slot helpers
- `backend/agent.py` — Stateful multi-turn conversational AI booking agent (works out-of-the-box with built-in NLU + slot filling, and supports optional `GROQ_API_KEY` env config)
- `backend/tests/test_booking_agent.py` — Automated backend & agent tests
- `frontend/` — React + Vite UI with live chat, interactive time-slot chips, inline booking receipt cards, business switcher, and live schedule sidebar

## Running Locally

### 1. Start the Backend (Port 5000)
```powershell
python backend/app.py
```

### 2. Start the Frontend (Port 5173)
```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 in your browser.

### 3. Run Backend Tests
```powershell
python -m unittest discover -s backend/tests -v
```
