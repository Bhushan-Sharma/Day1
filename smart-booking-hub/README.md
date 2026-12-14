# Smart Booking Hub: an AI booking agent for any business, with an owner dashboard

Set it up for a clinic, salon, restaurant, tutor, florist, bakery, food delivery or anything else: open `/setup`, pick where you'll use it, describe the business in plain words, and the agent configures itself. It takes bookings or orders on WhatsApp, any website, or any other channel. The clinic and Flourished come ready-made. They run on Google Gemini's free tier by default, and switch to OpenAI or Claude with one setting.

```bash
pip install -r requirements.txt
cp .env.example .env        # paste your GEMINI_API_KEY
export $(grep -v '^#' .env | xargs)
uvicorn booking_agents.server:app --port 8000
# open http://localhost:8000/setup  (add a business),  /demo  (chat)  or  /admin  (dashboard)
```

- Tests: `pytest -q` (offline) and `python -m booking_agents.guardrail_check` (live)
- Production: `docker compose up -d --build` (PostgreSQL + 4 workers)

**Read [GUIDE.md](GUIDE.md)** for everything else: requirements, the demo UI, testing, guardrails, WhatsApp setup, adding the chat to websites, switching models, scaling and deployment.

## Owner dashboard (`/admin`)

Open `http://localhost:8000/admin` to manage every booking and order in one place:

- One tab per business, with cards for total records, today, upcoming, revenue and cancellation rate
- Search by booking id, phone, customer name or notes, and filter by date and status
- Change a record's status from the table:
  - appointments: confirmed → completed / no show / cancelled
  - orders: confirmed → out for delivery → delivered / cancelled
- Re-confirming a cancelled appointment whose slot has been taken by someone else is refused, so nothing gets double-booked

The page asks for `ADMIN_TOKEN`. With `DEMO_MODE=1` and no `ADMIN_TOKEN` set, it opens without a token, the same as `/setup`. The JSON API it uses is `GET /admin/api/overview`, `GET /admin/api/{business}/records?q=&date=&status=` and `PATCH /admin/api/{business}/records/{id}`. Tests are in `tests/test_admin.py`.

## Credits

The booking engine, channels, guardrails and setup wizard come from Dheeraj Singh's `booking-agents` project (branch `dheerajsingh`).
The owner dashboard (`booking_agents/admin.py`, `static/admin.html`, `/admin` routes, `tests/test_admin.py`) was added by Ankit Kumar.
