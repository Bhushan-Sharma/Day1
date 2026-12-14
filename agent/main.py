
import asyncio
import os

from dotenv import load_dotenv
from openai import AsyncOpenAI

from agents import (
    Agent,
    Runner,
    OpenAIChatCompletionsModel,
    set_tracing_disabled,
)

from agents.mcp import MCPServerStreamableHttp

load_dotenv()

# 1. Configure Groq as the model provider

set_tracing_disabled(True)

groq_client = AsyncOpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.getenv("GROQ_API_KEY")
)

groq_model = OpenAIChatCompletionsModel(
    model="openai/gpt-oss-120b",
    openai_client=groq_client,
)


async def main():

    # 2. Connect to our MCP server

    async with MCPServerStreamableHttp(
        name="Personal Booking Services",
        params={
            "url": "http://127.0.0.1:8001/mcp"
        }
    ) as mcp_server:

        # 3. Create the agent

        agent = Agent(
            name="Personal Booking Assistant",

            model=groq_model,

            instructions="""
            You are a personal booking assistant.

            You support two services.

            HOSPITAL APPOINTMENTS:
            - Search hospitals.
            - Find doctors by specialization.
            - Check doctor availability.
            - Help users book appointments.

            FLOWER ORDERING:
            - Search florist shops.
            - Show available flower bouquets.
            - Check flower availability.
            - Help users place orders.

            RULES:
            - Understand the user's intent.
            - Select the appropriate MCP tools.
            - Ask for missing information.
            - Never invent hospital or florist data.
            - Never claim an appointment or order
              is completed without tool confirmation.
            - Always ask for explicit confirmation
              before booking or placing an order.

            BOOKING EXECUTION RULES:

            HOSPITAL:
            - First search hospitals.
            - Then find doctors.
            - Check availability before booking.
            - Collect patient name and phone number.
            - Show the doctor, date and time to the user.
            - Ask for explicit confirmation.
            - Only after confirmation call book_appointment.
            - Pass user_confirmed=True only after confirmation.

            FLOWER:
            - First search florists.
            - Show the available bouquets.
            - Check stock and calculate the total.
            - Collect customer name, phone, delivery address and date.
            - Show the complete order summary.
            - Ask for explicit confirmation.
            - Only after confirmation call place_flower_order.
            - Pass user_confirmed=True only after confirmation.

            Never assume that the user has confirmed a transaction.
            Never report success unless the MCP tool returns success=True.

            GUARDRAIL RULES:

            HOSPITAL:
            1. Verify the doctor exists.
            2. Check appointment availability.
            3. Collect patient information.
            4. Call prepare_appointment.
            5. Display the exact appointment summary to the user.
            6. Ask for explicit confirmation.
            7. Only after confirmation call confirm_appointment
               with the exact confirmation token returned earlier.
            8. Report success only if the tool returns success=True.
            
            FLOWER:
            1. Verify florist and bouquet.
            2. Check stock and calculate total.
            3. Collect customer and delivery details.
            4. Call prepare_flower_order.
            5. Display the exact order summary and total.
            6. Ask for explicit confirmation.
            7. Only after confirmation call confirm_flower_order
               with the exact confirmation token returned earlier.
            8. Report success only if the tool returns success=True.
            
            GENERAL:
            - Never invent tool results.
            - Never invent prices or availability.
            - Never reuse confirmation tokens.
            - Never confirm an order or appointment without user approval.
            - Never change transaction details after confirmation preparation.
            - If details change, prepare a new transaction.
            - Treat tool errors as failures, not successful bookings.
            """,

            mcp_servers=[mcp_server]
        )

        # 4. Conversation loop

        history = []

        while True:

            query = input("\nUser: ")

            if query.lower() in ["exit", "quit"]:
                break

            history.append({
                "role": "user",
                "content": query
            })

            result = await Runner.run(
                agent,
                history
            )

            print("\nAgent:", result.final_output)

            # Preserve conversation context
            history = result.to_input_list()


if __name__ == "__main__":
    asyncio.run(main())
