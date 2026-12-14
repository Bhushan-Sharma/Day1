# Personal Booking Assistant

A command-line booking assistant built with the OpenAI Agents SDK and a local MCP server. The assistant can help users find hospitals and doctors, prepare and confirm appointments, browse florist catalogs, and prepare and confirm flower orders.

The MCP server uses mock, in-memory data. It is intended as a demonstration and does not connect to real hospitals, florists, or booking systems.

## Requirements

- Python 3.10 or newer
- A Groq API key with access to the `openai/gpt-oss-120b` model

## Setup

Create and activate a virtual environment, then install the dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows PowerShell, activate the environment with `.venv\Scripts\Activate.ps1`.

Create a `.env` file in the project root and add your key:

```env
GROQ_API_KEY=your_groq_api_key
```

The agent loads this file through `python-dotenv`. Keep the key private and do not commit `.env`.

## Run

Start the MCP server in one terminal:

```bash
python -m mcp_server.server
```

It serves Streamable HTTP MCP at `http://127.0.0.1:8001/mcp`.

In a second terminal, activate the same virtual environment and start the assistant:

```bash
python -m agent.main
```

Enter requests at the `User:` prompt. Type `exit` or `quit` to stop the assistant. Keep the MCP server running while using the agent.

## What it can do

### Hospital appointments

- Search hospitals by city and specialization.
- Find doctors at a hospital and check their available appointment slots.
- Collect the patient's name and phone number.
- Prepare an appointment and present its details for explicit confirmation.
- Confirm the appointment only after the user approves the prepared details.
- Look up a confirmed appointment by its ID.

### Flower orders

- Search florists by city and view a florist's bouquet catalog.
- Check stock and calculate an order total.
- Collect customer and delivery details.
- Prepare an order and present its details and total for explicit confirmation.
- Place the order only after the user approves the prepared details.
- Look up a confirmed order by its ID.

Prepared transactions receive a one-time confirmation token that expires after five minutes. The server rechecks appointment availability or bouquet stock when confirming. The agent's instructions require explicit user approval before it confirms a transaction.

## Demo data and limitations

Hospitals, doctors, florists, bouquets, prices, availability, appointments, and orders are defined in `mcp_server/server.py`. The records are held in process memory, so appointments and orders are lost when the server stops. Confirmed flower orders reduce the in-memory bouquet stock until the server restarts.

The server validates required text, phone number format, dates, and order quantities. Dates use `YYYY-MM-DD`; phone numbers must contain 10–15 digits, optionally preceded by `+`. The demo does not perform payments, send notifications, or persist data.

## Project layout

```text
agent/
  main.py          CLI agent and MCP client
mcp_server/
  server.py        MCP tools, mock data, and transaction validation
requirements.txt   Python dependencies
```
