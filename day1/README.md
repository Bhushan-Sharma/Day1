# Booking Agent (Clinic + Florist)

A small chat agent that books doctor appointments or flower orders.

- **LLM = brain**: understands what you want (book, check, cancel).
- **Tools = hands**: read real data and take real actions (`tools.py`).
- **Brain + tools = agent**: built with the OpenAI Agents SDK, running on Groq's free API.

## Setup

Run steps 1–3 from the repo root. The `venv` and `.env` there are shared by every day's folder.

1. Create and activate a virtual environment (Python 3.10+):
   ```bash
   python3 -m venv venv
   source venv/bin/activate        # Windows: venv\Scripts\activate
   ```
2. Install the packages:
   ```bash
   pip install -r day1/requirements.txt
   ```
3. Add your key. Get a free key at https://console.groq.com/keys, then:
   ```bash
   cp day1/.env.example .env
   ```
   Open `.env` and paste your key after `GROQ_API_KEY=`. You can change `MODEL_NAME` too.
4. Go into this folder and run in one of the two modes:
   ```bash
   cd day1
   python agent.py clinic
   python agent.py florist
   ```
   Type `exit` to quit.

## Files

| File | What it does |
|---|---|
| `agent.py` | LLM setup, the two agents and their instructions, the chat loop |
| `tools.py` | Fake data (dicts) and all the tools |

Fake data: 3 doctors (Dr. Sharma, Dr. Mehta, Dr. Rao) with slots 10:00, 11:00, 14:00 and 16:00 each day,
and 5 flower items (Red Roses, White Lilies, Sunflowers, Tulips, Orchids). Tulips start out of stock.
Data lives in memory, so it resets each time you restart.

## Sample chat: clinic

The user leaves out details and the agent asks for them one at a time.

```
$ python agent.py clinic
Clinic Assistant ready. Type 'exit' to quit.

You: I want to book an appointment
Agent: Sure! Which doctor would you like to see? We have Dr. Sharma (Cardiology),
       Dr. Mehta (Dermatology) and Dr. Rao (General Medicine).

You: dr sharma
Agent: Which date would you like? (YYYY-MM-DD)

You: 2026-12-01
Agent: 2026-12-01 is in the past. Please choose today or a later date.

You: tomorrow
Agent: Dr. Sharma's free slots on 2026-12-12: 10:00, 11:00, 14:00, 16:00. Which one suits you?

You: 11
Agent: Got it, 11:00. May I have the patient's name?

You: Ravi Kumar
Agent: And a phone number?

You: 9876543210
Agent: Here is your booking:
       Patient: Ravi Kumar, Phone: 9876543210
       Doctor: Dr. Sharma, Date: 2026-12-12, Time: 11:00
       Confirm? (yes/no)

You: yes
Agent: Booked! Your booking ID is CL-1001.

You: exit
Goodbye!
```

## Sample chat: florist

```
$ python agent.py florist
Florist Assistant ready. Type 'exit' to quit.

You: I'd like to order some tulips
Agent: Sorry, Tulips are out of stock. We have Red Roses (Rs 50), White Lilies (Rs 70),
       Sunflowers (Rs 40) and Orchids (Rs 120). Would you like one of these?

You: ok roses then
Agent: How many Red Roses would you like?

You: 12
Agent: 12 Red Roses are available, total Rs 600. What delivery date would you like?

You: 2026-12-14
Agent: What's the delivery address?

You: 12 MG Road, Pune
Agent: May I have your name?

You: Anita
Agent: And your phone number?

You: 9123456780
Agent: Order summary:
       12 Red Roses (Rs 600), delivery 2026-12-14 to 12 MG Road, Pune
       Customer: Anita, 9123456780
       Confirm? (yes/no)

You: yes
Agent: Order placed! Your order ID is FL-2001.

You: what's the weather today?
Agent: Sorry, I can only help with flower orders.
```

Your replies will differ a little each run, because the LLM writes them fresh every time.
