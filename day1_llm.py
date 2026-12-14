import os
from dotenv import load_dotenv
from google import genai

load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

# A chat session remembers the conversation
chat = client.chats.create(model="gemini-3.5-flash-lite")

print("🤖 Chatbot ready! Type 'exit' to quit.\n")

while True:
    user_input = input("You: ")

    if user_input.lower() in ["exit", "quit"]:
        print("Bye! 👋")
        break

    if not user_input.strip():
        continue  # skip empty input

    reply = chat.send_message(user_input)
    print(f"AI: {reply.text}\n")