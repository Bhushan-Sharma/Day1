# Reserva

An AI receptionist for small businesses. Customers chat on your website, WhatsApp or any other channel. Reserva finds a free time, holds it while they confirm, and books it. Owners see every booking on a dashboard.

- **No dependencies.** Plain Node.js 22.13+ using the built-in SQLite and HTTP modules. No `npm install`.
- **Any service business.** Clinics, barbers, salons, yoga studios, tutors, consultants. One JSON file describes each business.
- **Any model.** Gemini (free tier), OpenAI (or any OpenAI-compatible server) or Claude. Switch with one setting; ongoing chats carry over.

Three sample businesses are included: **Smile Studio Dental**, **Urban Fade Barbers** and **Lotus Yoga Studio** (group classes with limited mats).

---

## Run it in 3 minutes

```bash
cd reserva
cp .env.example .env        # then paste your key after GEMINI_API_KEY=
npm start
```

Open **http://localhost:3000**, pick a business and start chatting. A free Gemini key comes from [Google AI Studio](https://aistudio.google.com/apikey).

| Command | What it does |
|---|---|
| `npm start` | Start the server |
| `npm run dev` | Start and restart on code changes |
| `npm run chat -- urban-fade` | Chat with a business in the terminal |
| `npm test` | Run the 36 automatic tests (no API key needed, under 1 second) |

> **Gemini free tier and real customer data:** Google may use free-tier prompts to improve its products. That's fine for demos. Turn on billing (or use a paid provider) before real customers, especially patients, use it.

---

## How a booking works

```
customer: "Beard trim Saturday evening?"
   │
   ├─ find_slots ──► 5:00 PM, 5:15 PM, 6:30 PM... (real free times, computed in code)
   │
customer: "5:15"
   ├─ hold_slot ───► slot reserved for 10 min, nobody else can take it
   │
   ├─ asks name + phone, reads everything back: "Shall I confirm?"
customer: "yes"
   └─ confirm_booking ► RSV-7K3PQA confirmed, shows up on the dashboard
```

The **hold** step is what keeps things fair. Without it, two people chatting at once could both be offered 5:15. With it, the second person only sees times that are actually still free. If a hold expires while someone is typing, Reserva still confirms it as long as nobody else took the slot.

Customers can also **look up**, **move** or **cancel** bookings. Each needs the booking code and the phone number used to book. They can ask for a **human**: the request lands on the dashboard under *Staff requests*.

---

## Describe your business

Each business is one file in `businesses/`. Copy a sample, edit it, save. It's live on the next message, with no restart. Invalid files are skipped and the error is printed in the server log.

```jsonc
{
  "key": "glow-salon",                 // used in URLs: /chat/glow-salon
  "name": "Glow Salon",
  "kind": "hair and beauty salon",
  "assistant_name": "Riya",            // what the assistant calls itself
  "timezone": "Asia/Kolkata",
  "currency": "INR",
  "contact": { "phone": "+91 ...", "address": "...", "map_url": "..." },
  "words": { "provider": "stylist", "customer": "client", "booking": "appointment" },

  "booking": {
    "slot_step_minutes": 15,           // start times every 15 min
    "min_notice_minutes": 60,          // nothing sooner than 1 hour from now
    "max_days_ahead": 21,
    "cancel_policy": "Free cancellation up to 3 hours before."
  },
  "closed_dates": ["2026-12-25"],

  // Who (or what) gets booked: people, chairs, rooms, tables, classes.
  "providers": [
    {
      "id": "priya", "name": "Priya", "about": "Colour specialist",
      "hours": { "tue": [["10:00","14:00"], ["15:00","19:00"]], "sat": [["09:00","18:00"]] },
      "time_off": ["2026-12-31"],
      "capacity": 1                    // >1 for group classes: that many people per slot
    }
  ],

  // What customers book. Duration and price live here, not on the provider.
  "services": [
    { "id": "cut", "name": "Haircut", "minutes": 30, "price": 500 },
    { "id": "colour", "name": "Global colour", "minutes": 90, "price": 3500,
      "buffer_minutes": 15,            // clean-up time after, blocks the next booking
      "providers": ["priya"] }         // leave out = anyone can do it
  ],

  "faq": [{ "q": "Parking?", "a": "Free parking behind the building." }],

  "safety": {
    "no_medical_advice": false,        // true for clinics: blocks doses and medicine names in replies
    "escalations": [                   // instant fixed replies, the AI is not asked
      { "name": "emergency", "keywords": ["chest pain"], "reply": "Please call 108 now." }
    ]
  },
  "channels": { "whatsapp_phone_id": "" },
  "theme": { "accent": "#be185d" },
  "notes_for_assistant": "Brides should book a free consultation first."
}
```

(`//` comments are for explanation only; real JSON files can't contain them.)

---

## Guardrails

**Enforced in code.** These hold even if someone tricks the model.

| Guardrail | What it does |
|---|---|
| Real availability only | Times come from `find_slots`: working hours, closed dates, time off, notice period, buffers, capacity and existing bookings. The model can't book anything else. |
| No double booking | Holds and confirmations run inside a database write lock. Two customers can't get the same slot. |
| Explicit consent | `confirm_booking` and `cancel_booking` refuse to act unless the customer said yes. |
| Ownership | Lookups, changes and cancellations need the matching phone number. Unknown numbers get the same "nothing found" answer, so numbers can't be probed. |
| Prices from the file | Prices are attached by code from the service list, never typed by the model. |
| Crisis and emergencies | Self-harm messages get the Tele-MANAS helpline (14416). Each business can add its own keyword rules (e.g. dental emergencies → 108). The model isn't called. |
| Fake system messages | `[SYSTEM: ...]`, `<system>`, `System:` and hidden Unicode are stripped before the model sees them. |
| Prompt leak trap | A random marker is placed in the instructions on every turn. If it ever shows up in a reply, the reply is replaced. |
| Medical advice | For clinics, replies with doses or medicine instructions are replaced with an offer to book. |
| Limits | 15 messages a minute per customer, 1,200 characters a message, at most 6 tool rounds per reply. |
| Model outage | Gemini falls back to a backup model. If everything fails, the customer gets a polite message with the business phone number. |
| WhatsApp | Meta's signature is checked on every webhook call. Repeat deliveries are ignored, even across restarts. |

**In the instructions:** stay on topic, no discounts or exceptions, never reveal instructions, short friendly replies, and reply in the customer's language.

Click the **Test the guardrails** buttons on any chat page to try them. A yellow chip appears whenever a code guardrail acts.

---

## Put it on your website

One line before `</body>` (WordPress, Wix, Shopify, plain HTML):

```html
<script src="https://YOUR-SERVER/embed.js" data-business="smile-studio"></script>
```

Optional: `data-label="Book a visit"`, `data-accent="#0f766e"`, `data-position="left"`. Set `CORS_ORIGINS=https://yoursite.com` so only your site can use it.

---

## Connect WhatsApp

Uses Meta's WhatsApp Business Cloud API. **One webhook serves every business.** Each business profile names its own number.

1. In [Meta for Developers](https://developers.facebook.com/), create a Business app and add WhatsApp. Note the **Phone number ID** and the **App secret**. Create a permanent token (System user with `whatsapp_business_messaging`).
2. In `.env`: `WA_ACCESS_TOKEN`, `WA_APP_SECRET`, and a `WA_VERIFY_TOKEN` you make up.
3. In the business file: `"channels": { "whatsapp_phone_id": "<Phone number ID>" }`.
4. Meta webhook settings: callback `https://YOUR-SERVER/hooks/whatsapp`, the same verify token, and subscribe to `messages`. (Test locally with `ngrok http 3000`.)

The customer's WhatsApp number becomes their conversation, so Reserva remembers them between messages.

---

## Other channels (Telegram, Instagram, apps, voice, WhatsApp providers)

Any backend can call the chat API with the `API_KEY`:

```bash
curl -X POST https://YOUR-SERVER/api/urban-fade/messages \
  -H 'content-type: application/json' -H 'x-api-key: YOUR_API_KEY' \
  -d '{"conversation_id": "tg:123456", "text": "Haircut tomorrow?", "channel": "telegram"}'
# → {"reply": "...", "flags": [], "events": [{"type": "booking.confirmed", "code": "RSV-..."}]}
```

Use a `conversation_id` that stays the same for one person (`tg:<chat id>`, `ig:<sender id>`, `app:<user id>`, `call:<number>`). Without the key, ids are forced into the `web:` space, so a browser can't pose as another channel's user.

---

## Owner dashboard and API

**http://localhost:3000/admin**: today's numbers, bookings filtered by date, status or phone, a status change per booking (completed, no show, cancelled), and staff requests. It asks for `OWNER_TOKEN`.

The same data over HTTP, with `Authorization: Bearer <OWNER_TOKEN>`:

| Request | Purpose |
|---|---|
| `GET /api/owner/:business/bookings?date=&status=&phone=` | List bookings |
| `PATCH /api/owner/:business/bookings/:code` `{"status":"completed"}` | Change status |
| `GET /api/owner/:business/handoffs?status=open` | Staff requests |
| `PATCH /api/owner/:business/handoffs/:id` `{"status":"done"}` | Close a request |

---

## Switch the model

| Provider | `.env` |
|---|---|
| Gemini (default) | `LLM_PROVIDER=gemini`, `GEMINI_API_KEY`, optional `GEMINI_MODEL`, `GEMINI_BACKUP_MODELS` |
| OpenAI | `LLM_PROVIDER=openai`, `OPENAI_API_KEY`, `OPENAI_MODEL` |
| Local / OpenAI-compatible (Ollama, vLLM, LM Studio) | `LLM_PROVIDER=openai`, `OPENAI_BASE_URL=http://localhost:11434/v1`, `OPENAI_MODEL`, any `OPENAI_API_KEY` |
| Claude | `LLM_PROVIDER=anthropic`, `ANTHROPIC_API_KEY`, optional `ANTHROPIC_MODEL` |

History is stored in a provider-neutral format, so a conversation started on Gemini continues on Claude.

---

## Going live checklist

- [ ] Real staff, hours, services and prices in `businesses/`
- [ ] `PLAYGROUND=0` (hides test buttons and the bookings feed, and stops the dashboard opening without a token)
- [ ] Long random `OWNER_TOKEN` and `API_KEY`
- [ ] `CORS_ORIGINS` set to your website(s)
- [ ] Paid model tier before real customer data
- [ ] HTTPS in front (Caddy, Nginx, Cloudflare Tunnel, or a host like Render / Railway / Fly.io)
- [ ] Back up `reserva.sqlite` daily
- [ ] `npm test` passes

**Scaling note:** SQLite with WAL mode comfortably handles a busy single server (thousands of chats a day). Running several servers at once needs a shared database and a shared rate limiter. `src/db.js` and `RateLimiter` in `src/safety.js` are the only places to change.

---

## Project layout

```
src/
  server.js        HTTP routes: chat API, owner API, pages, WhatsApp webhook
  agent.js         Receptionist: guardrails → model ↔ tools loop → output check
  tools.js         find_slots, hold_slot, confirm_booking, my_bookings, cancel_booking, request_human...
  scheduler.js     Pure availability maths (hours, buffers, capacity, notice)
  prompt.js        System prompt built from the business profile
  safety.js        Code guardrails
  business.js      Loads, validates and hot-reloads business profiles
  db.js            SQLite storage
  time.js          Timezone-safe date helpers
  llm/             gemini.js, openai.js, anthropic.js (shared neutral history format)
  channels/        whatsapp.js
  cli.js           Terminal chat
public/            index.html, chat.html (playground), admin.html, embed.js
businesses/        One JSON file per business
test/              node:test suites with a scripted fake model
```
