# 📅 AI Appointment Scheduling Agent

> A chat assistant that books appointments straight into Google Calendar. The customer answers a few simple
> questions, mostly by tapping buttons, and the AI books the slot.

![Node.js](https://img.shields.io/badge/Node.js-18%2B-339933?logo=node.js&logoColor=white)
![Gemini](https://img.shields.io/badge/AI-Google%20Gemini-4285F4?logo=google&logoColor=white)
![Google Calendar](https://img.shields.io/badge/Storage-Google%20Calendar-34A853?logo=googlecalendar&logoColor=white)
![Express](https://img.shields.io/badge/Server-Express-000000?logo=express&logoColor=white)

---

## 📖 Table of Contents

- [About](#-about)
- [Features](#-features)
- [Tech Stack](#-tech-stack)
- [How It Works](#-how-it-works)
- [Project Structure](#-project-structure)
- [Prerequisites](#-prerequisites)
- [Installation & Setup](#-installation--setup)
- [Usage](#-usage)
- [Configuration](#-configuration)
- [Troubleshooting](#-troubleshooting)
- [Limitations](#-limitations)
- [Author](#-author)

---

## 🧾 About

This project is an **AI agent** for appointment scheduling. Instead of a long form, the customer chats with an
assistant that asks one question at a time and offers **buttons** for choices such as purpose, date and time.

The agent uses **Google Gemini** to understand the conversation and calls **Google Calendar** to:
- find free time slots,
- book the appointment,
- list or cancel existing appointments.

There is **no database**: Google Calendar stores every booking.

---

## ✨ Features

| Feature | Details |
|---|---|
| 🗓️ **Book appointments** | Asks name → contact → purpose → date → time → confirm |
| ⏰ **Real availability** | Only offers time slots that are free in the calendar, within business hours |
| 👀 **View appointments** | Lists a customer's upcoming bookings by name |
| ❌ **Cancel appointments** | Pick the booking, confirm, and it's removed from the calendar |
| 🔘 **Button-first chat** | The text box appears only when the customer has to type something |
| ⚠️ **Friendly errors** | Shown in red, in plain words, with a **Try again** button. Technical details stay in the server log |
| 🔁 **Model fallback** | If one Gemini model is busy, the next one is used automatically |

**What a booking looks like in Google Calendar:**

```
Title:        Consultation - Rahul Sharma
Time:         Tue 15 Dec, 9:00 – 9:30 AM
Description:  Booked by: Rahul Sharma
              Contact: rahul@example.com
              Purpose: Consultation
```

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| Runtime | Node.js (ES modules) |
| Web server | Express |
| AI | Google Gemini via `@google/genai` (function calling) |
| Calendar | Google Calendar API via `googleapis` |
| Auth | Google OAuth 2.0 (Desktop app, one-time sign-in) |
| Dates & time zones | Luxon |
| Frontend | Plain HTML, CSS and JavaScript (no framework) |

---

## ⚙️ How It Works

```
┌──────────────────────────┐
│  Browser chat page       │  public/index.html
│  (buttons + text box)    │
└────────────┬─────────────┘
             │ POST /api/chat
┌────────────▼─────────────┐
│  server.js               │  Express server, chat history per session,
│                          │  friendly error messages
└────────────┬─────────────┘
┌────────────▼─────────────┐
│  agent.js                │  Gemini + question flow (system prompt)
│                          │  + function-calling loop + model fallback
└────────────┬─────────────┘
             │ tool calls
┌────────────▼─────────────┐
│  calendar.js             │  check_availability · book_appointment
│                          │  list_appointments  · cancel_appointment
└────────────┬─────────────┘
             ▼
      Google Calendar
```

1. The customer taps a button or types an answer.
2. `server.js` passes the message and chat history to `agent.js`.
3. Gemini decides the next question, or calls a calendar tool (e.g. "what's free tomorrow?").
4. `calendar.js` runs the tool against Google Calendar and returns the result to Gemini.
5. Gemini replies. Choices come back as buttons, which the chat page displays.

---

## 📁 Project Structure

```
.
├── public/
│   └── index.html        # Chat page: bubbles, buttons, red errors, Try again
├── agent.js              # Gemini setup, system prompt (question flow), tools, model fallback
├── calendar.js           # Google Calendar: free slots, book, list, cancel, business hours
├── login.js              # One-time Google sign-in → saves token.json
├── server.js             # Express server + /api/chat endpoint
├── .env.example          # Settings template (copy to .env)
├── .gitignore            # Keeps secrets and node_modules out of git
├── package.json
└── README.md
```

> 🔒 **Never commit** `.env`, `token.json`, `oauth-client.json` or `service-account.json`.
> They hold your private keys and are already in `.gitignore`.

---

## ✅ Prerequisites

- [Node.js](https://nodejs.org/) **18 or newer**
- A **Google account** (the Gmail whose calendar will receive bookings)
- A **Gemini API key** (free): https://aistudio.google.com/apikey
- Access to **Google Cloud Console**: https://console.cloud.google.com

---

## 🚀 Installation & Setup

### 1. Clone and install

```bash
git clone https://github.com/sdeitech/Day1.git
cd Day1
git checkout deep-chand-mishra
npm install
cp .env.example .env
```

### 2. Add your Gemini key

Open `.env` and set:

```
GEMINI_API_KEY=your-key-here
```

### 3. Set up Google Calendar access (one time)

In [Google Cloud Console](https://console.cloud.google.com), using one project:

1. **Enable the API**: search for **Google Calendar API** and click **Enable**.
2. **Consent screen**: go to **Google Auth Platform → Get started**:
   - App name, e.g. `Appointment Agent`, plus your support email
   - Audience: **External**
   - Agree to the terms, then click **Create**
3. **Test user**: go to **Google Auth Platform → Audience → Test users → Add users** and add your Gmail.
4. **OAuth client**: go to **Google Auth Platform → Clients → Create client**:
   - Application type: **Desktop app**
   - Click **Create**, then **Download JSON**
   - Save the file in the project folder as **`oauth-client.json`**

> ⚠️ You need the `client_secret_….json` file from **Clients**, not a service-account key (`gen-lang-client-….json`).

### 4. Sign in once

```bash
npm run login
```

A link opens in your browser. Choose your Gmail. On *"Google hasn't verified this app"*, click **Continue**
(normal for your own app), then allow calendar access. When it says **Signed in**, `token.json` is saved.

### 5. Start the app

```bash
npm start
```

Open **http://localhost:3000** 🎉

---

## 💬 Usage

Example conversation:

```
Bot:  Hi! 👋 What would you like to do?
      [Book an appointment] [View my appointments] [Cancel an appointment]
You:  Book an appointment
Bot:  What's your name?
You:  Rahul Sharma
Bot:  What's your phone number or email?
You:  rahul@example.com
Bot:  What is the appointment for?
      [Consultation] [Follow-up] [Demo] [Other]
You:  Consultation
Bot:  Which date works for you?
      [Today] [Tomorrow] [Day after tomorrow] [Other date]
You:  Tomorrow
Bot:  Which time works for you?
      [9:00 AM] [9:30 AM] [10:00 AM] … [Another date]
You:  10:00 AM
Bot:  Consultation for Rahul Sharma on 15 Dec at 10:00 AM. Confirm?
      [Yes, book it] [Change something]
You:  Yes, book it
Bot:  Booked! ✅ Consultation on 15 Dec at 10:00 AM. See you then!
```

The event then appears in Google Calendar.

---

## 🔧 Configuration

All settings live in `.env`:

| Variable | Default | Description |
|---|---|---|
| `GEMINI_API_KEY` | none | Gemini API key **(required)** |
| `GEMINI_MODEL` | `gemini-3.5-flash` | Main AI model. Backup models are tried if it's busy |
| `GOOGLE_OAUTH_CLIENT_FILE` | `./oauth-client.json` | Path to the Desktop-app OAuth client file |
| `GOOGLE_CALENDAR_ID` | `primary` | `primary` = main calendar of the signed-in account |
| `TIMEZONE` | `Asia/Kolkata` | Time zone for slots and bookings |
| `OPEN_HOUR` / `CLOSE_HOUR` | `9` / `18` | Business hours (9 AM – 6 PM) |
| `PORT` | `3000` | Web server port |

**Customising:**
- **Questions and button choices**: edit `systemPrompt()` in `agent.js`.
- **Slot length** (30 min): `SLOT_MIN` in `calendar.js`.
- Restart the server after changes (`Ctrl + C`, then `npm start`).

---

## 🩺 Troubleshooting

| Problem | Solution |
|---|---|
| Red *"couldn't reach the calendar"* | Run `npm run login` again, and make sure `oauth-client.json` is in the folder |
| `Access blocked` / `403 access_denied` during login | Add your Gmail under **Audience → Test users** |
| Red *"We're a little busy"* or slow replies | Gemini is overloaded or your free-tier limit is reached. Wait a minute and try again |
| Bookings show at the wrong hour in Google Calendar | Google Calendar ⚙️ **Settings → General → Time zone**: set your local time zone |
| Chat forgets earlier messages | History is in memory and resets when the server restarts |
| `Failed to parse URL from /api/chat` | Open the app via http://localhost:3000, not by double-clicking the HTML file |

Detailed technical errors are printed in the terminal running `npm start`.

---

## ⚠️ Limitations

This is a **testing / learning project**:

- Chat history is kept in memory only, so it isn't saved between restarts.
- There's no customer login: anyone with the page can view or cancel bookings by name.
- Free Gemini keys have rate limits, so heavy use can slow replies.
- All bookings go to one Google account (the one used in `npm run login`).

---

## 👤 Author

**Deep Chand Mishra**
