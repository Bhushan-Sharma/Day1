# Day1
AI Training

## Restaurant Booking Agent (demo)

A command-line chat agent that books tables at a made-up restaurant, **Demo Bistro**.
It is built with the [OpenAI Agents SDK](https://github.com/openai/openai-agents-python).
All availability and bookings are mock data kept in memory: nothing contacts a real
restaurant, and bookings are lost when the program exits.

### What it can do

- Check table availability for a date, time and party size, and suggest other free times.
- Book a table after you confirm it in the terminal, then give you a confirmation code.
- List the bookings made during the current run.
- Handle several requests in one message, such as two availability checks and a booking.

### Demo rules

| Rule | Value |
|------|-------|
| Booking times | 17:00, 18:00, 19:00, 20:00, 21:00 |
| Party size | 1 to 6 guests |
| Tables per time slot | 2 |
| Date format | `YYYY-MM-DD`, today or later; same-day times must still be ahead |
| Booking name | Required, up to 80 characters |

### Files

| File | Purpose |
|------|---------|
| `restaurant_agent.py` | The agent, its three tools and the chat loop |
| `requirements.txt` | Python dependency (`openai-agents`) |

The agent has three tools:

- `check_availability(visit_date, visit_time, party_size)`
- `book_reservation(visit_date, visit_time, party_size, customer_name)`: asks `yes` in the terminal before booking
- `list_reservations()`

### Requirements

- Python 3.10 or later (tested with Python 3.13 and `openai-agents` 0.27.0)
- An OpenAI API key

### Setup

```bash
git clone https://github.com/sdeitech/Day1.git
cd Day1
git checkout Abhijitingole

python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

Set your API key:

```bash
# Windows PowerShell
$env:OPENAI_API_KEY = "sk-..."
# macOS / Linux
export OPENAI_API_KEY="sk-..."
```

Never commit your API key to the repository.

### Run

```bash
python restaurant_agent.py
```

Commands in the chat:

- `/reset`: start a new conversation
- `/exit`, `exit` or `quit`: leave the program (Ctrl+C also works)

### Example

```
You: Is there a table for 4 tomorrow at 19:00?
Agent: Yes, 19:00 tomorrow has 2 tables left for 4 guests. Shall I book it, and under what name?
You: Book it for Abhijit
MOCK RESERVATION CONFIRMATION
Abhijit | 2026-12-12 at 19:00 | 4 guests
Create this demo booking? Type yes to confirm: yes
Agent: Booked! Your confirmation code is 3F9A1C.
```

The agent's exact wording will vary from run to run.
