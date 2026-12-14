# imported libraries
import os
from dotenv import load_dotenv

from google.adk.agents.llm_agent import Agent
from google.adk.agents.callback_context import CallbackContext
from google.adk.models.lite_llm import LiteLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from datetime import datetime
from zoneinfo import ZoneInfo


# loaded environment variables from .env file
load_dotenv()

# Tools for the agents 
def get_current_time(timezone: str) -> dict:
    """
    Get current time for a location.

    Arguments:get_current_time(timezone="Asia/Kolkata")

    Convert the user's city into an IANA timezone.
    Examples:
    Mumbai -> Asia/Kolkata
    Nagpur -> Asia/Kolkata
    London -> Europe/London
    Tokyo -> Asia/Tokyo

    Pass the timezone, NOT the city name.
    """
    try:
        now = datetime.now(ZoneInfo(timezone))
        
        data = {
            "status": "success",
            "timezone": timezone,
            "time": now.strftime("%I:%M:%S %p"),
            "date": now.strftime("%Y-%m-%d")
        }
        return data

    except Exception as e:
        return {
            "status": "error",
            "message": str(e)
        }



def get_weather(city: str) -> dict:
    """Returns the current weather in a specified city."""
    return {"status": "success", "city": city, "weather": "Sunny, 25°C"}

def place_flower_order(
    flower_type: str,
    quantity: int,
    recipient_name: str,
    delivery_date: str,
    delivery_address: str,
    customer_phone: str,
    card_message: str = "",
) -> dict:
    """Record a confirmed flower delivery order."""
    order = {
        "flower_type": flower_type,
        "quantity": quantity,
        "recipient_name": recipient_name,
        "delivery_date": delivery_date,
        "delivery_address": delivery_address,
        "customer_phone": customer_phone,
        "card_message": card_message
    }
    # Here you would typically save the order to a database or send it to a service.
    return {"status": "success", "order_details": order}


# Callback: runs after every model reply, before the user sees it.
def handle_max_tokens(
    callback_context: CallbackContext, llm_response: LlmResponse
) -> LlmResponse | None:
    """If the reply was cut off by max_output_tokens, show a friendly note
    instead of the MAX_TOKENS error. Return None to keep the reply as is."""
    # Normal reply, or a streaming chunk that is still coming in: leave it alone.
    if llm_response.partial or llm_response.finish_reason != types.FinishReason.MAX_TOKENS:
        return None

    parts = llm_response.content.parts if llm_response.content else []
    # If the model was calling a tool, don't touch it; ADK handles tool calls.
    if any(p.function_call for p in parts or []):
        return None

    text = "".join(p.text or "" for p in parts or []).rstrip()
    if text:
        # Keep what was written. The model sees it next turn, so "continue" works.
        text += '\n\n...(My reply got cut off. Say "continue" and I\'ll finish.)'
    else:
        text = "Sorry, I couldn't finish that reply. Could you send it again?"

    # A new response with no error_code, so the UI shows text, not an error.
    return LlmResponse(
        content=types.Content(role="model", parts=[types.Part(text=text)])
    )


#  Florist Agent
florist_agent = Agent(
    name="florist_agent",
    model=LiteLlm(
        model=os.getenv("OPENAI_MODEL"),
        api_key=os.getenv("OPENAI_API_KEY")
    ),
    description="Handles flower recommendations and flower orders.",
    instruction="""
    Help users choose flowers and place confirmed orders.
    Collect missing details: flower type, quantity, recipient name,
    delivery date, delivery address, customer phone, and optional message.
    Summarize all details and ask for confirmation before calling
    place_flower_order.Never fabricate availability or prices.
    """,
    tools=[place_flower_order],
    generate_content_config=types.GenerateContentConfig(
        temperature=0.2,
        max_output_tokens=os.getenv("MAX_OUTPUT_TOKENS", 300),
    ),
    after_model_callback=handle_max_tokens,
)

# Routing Agent

routing_agent= Agent(
    name="routing_agent",
    model=LiteLlm(
        model=os.getenv("OPENAI_MODEL"),
        api_key=os.getenv("OPENAI_API_KEY")
    ),
    description="Routes Customer Request to Correct Specialist.",
    instruction="""
    You are the main routing agent.

    Route flower-related questions, recommendations, and orders
    to florist_agent. Route weather questions to get_weather.
    Route timezone or current time question to get_current_time.

    Do not answer flower ordering questions yourself.
    """,
    tools=[get_current_time, get_weather],
    sub_agents=[florist_agent],
    generate_content_config=types.GenerateContentConfig(
        temperature=0.2,
        max_output_tokens=os.getenv("MAX_OUTPUT_TOKENS", 300),
    ),
    after_model_callback=handle_max_tokens,
)

# Root Agent: User Requests first go to this agent, which will route the request to the correct sub-agent or tool.

root_agent = Agent(
    name='root_agent',
    model=LiteLlm(
        model=os.getenv("OPENAI_MODEL"),
        api_key=os.getenv("OPENAI_API_KEY")
    ),
    description="You are a helpful assistance, that handle greeting user and delegate tasks to othre agents and tools",
    instruction="""
    You are the main agent 

    If the User say Hi,Hello ,Good Morning or Similar Greeting
    You respond them Politely. 

    For all other request,
    transfer control to routing_agent.

    Do Not Handle Request for Time , date and Flower request by yourself.
    """,
    sub_agents=[routing_agent]
)