# agent.py
# BRAIN + HANDS = AGENT
#   LLM   = brain  -> understands what the user wants (book, check, cancel)
#   tools = hands  -> fetch real data and do real actions (see tools.py)
#   agent = brain + tools, running in a chat loop

import os
import sys
from datetime import date

from dotenv import load_dotenv
from openai import AsyncOpenAI
from agents import Agent, Runner, OpenAIChatCompletionsModel, set_tracing_disabled

from tools import (
    list_doctors, check_slots, book_appointment, cancel_appointment,
    list_items, check_stock, place_order, cancel_order,
)

load_dotenv()
set_tracing_disabled(True)  # tracing needs an OpenAI key, which we don't have

if not os.getenv("GROQ_API_KEY"):
    sys.exit("GROQ_API_KEY is missing. Copy .env.example to .env and add your key.")

# ---------------- The BRAIN: Groq LLM via its OpenAI-compatible API ----------------
client = AsyncOpenAI(
    api_key=os.getenv("GROQ_API_KEY"),
    base_url="https://api.groq.com/openai/v1",
)
model = OpenAIChatCompletionsModel(
    model=os.getenv("MODEL_NAME", "openai/gpt-oss-120b"),
    openai_client=client,
)

# Rules shared by both agents
COMMON_RULES = f"""
Today's date is {date.today()} ({date.today():%A}). Convert words like "tomorrow" into YYYY-MM-DD.

Rules:
1. Work out the user's intent: book, check availability, or cancel. "Order" or "book" means a booking.
   If the intent is unclear, ask.
2. If any required detail is missing, ask for it ONE question at a time. Never guess or invent details.
3. Always use tools for real data. Never make up slots, stock, prices, or booking IDs.
   As soon as the user names a doctor/date or an item/quantity, check it with a tool
   BEFORE asking for their name, phone or address.
4. If a tool reports a problem (past date, taken slot, unknown name, not enough stock),
   explain it and suggest alternatives from the tool's data.
5. Before booking, show a short summary and ask exactly: "Confirm? (yes/no)".
   Call the booking tool ONLY after the user says "yes". If "no", ask what to change.
6. After booking, show the booking ID from the tool.
7. Politely refuse anything unrelated to this business.
Keep replies short and friendly.
"""

# ---------------- The AGENTS: brain + their own set of tools ----------------
clinic_agent = Agent(
    name="Clinic Assistant",
    instructions="You are a booking assistant for a medical clinic. You book, check and cancel "
                 "doctor appointments.\nRequired details to book: patient name, phone, doctor, "
                 "date, time slot.\n" + COMMON_RULES,
    model=model,
    tools=[list_doctors, check_slots, book_appointment, cancel_appointment],
)

florist_agent = Agent(
    name="Florist Assistant",
    instructions="You are an order assistant for a flower shop. You take, check and cancel "
                 "flower orders.\nRequired details to order: customer name, phone, item, "
                 "quantity, delivery date, delivery address.\n" + COMMON_RULES,
    model=model,
    tools=[list_items, check_stock, place_order, cancel_order],
)

AGENTS = {"clinic": clinic_agent, "florist": florist_agent}


# ---------------- Chat loop ----------------
def main():
    if len(sys.argv) != 2 or sys.argv[1] not in AGENTS:
        print("Usage: python agent.py clinic | florist")
        sys.exit(1)

    agent = AGENTS[sys.argv[1]]
    print(f"{agent.name} ready. Type 'exit' to quit.\n")

    history = []  # conversation memory
    while True:
        user_input = input("You: ").strip()
        if user_input.lower() == "exit":
            print("Goodbye!")
            break
        if not user_input:
            continue

        history.append({"role": "user", "content": user_input})
        try:
            result = Runner.run_sync(agent, history)
        except Exception as e:
            print(f"Error: {e}\n")
            history.pop()  # drop the message that failed so the user can retry
            continue

        print(f"Agent: {result.final_output}\n")
        history = result.to_input_list()  # keep everything (incl. tool calls) for next turn


if __name__ == "__main__":
    main()
