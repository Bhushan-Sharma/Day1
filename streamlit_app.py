"""Streamlit chat UI for the booking agent.   Run:  streamlit run streamlit_app.py"""
from __future__ import annotations

import pandas as pd
import streamlit as st

import config
from agent import BookingAgent
from database import db

st.set_page_config(page_title="Booking Agent", page_icon="💬", layout="centered")

ENVIRONMENTS = {"Clinic": "clinic", "Florist": "florist", "Not specified (agent decides)": "unknown"}
USERS = {
    "clinic": {"Guest (not logged in)": None, "Alice Johnson (P001)": "P001", "Bob Smith (P002)": "P002"},
    "florist": {"Guest (not logged in)": None, "Carol White (C001)": "C001", "Dave Brown (C002)": "C002"},
    "unknown": {"Guest (not logged in)": None},
}
EXAMPLES = {
    "clinic": ["I want to book a dental cleaning appointment.", "I need an eye exam tomorrow afternoon", "I want to make a booking."],
    "florist": ["I want to order 20 red roses.", "What flowers do you have?", "I'd like a mixed bouquet for tomorrow"],
    "unknown": ["I want to make a booking.", "I want to order 20 red roses.", "I want to book a dental cleaning appointment."],
}


@st.cache_resource(show_spinner="Starting agent…")
def get_agent() -> BookingAgent:
    config.setup_logging()
    return BookingAgent()


def reset_conversation(agent: BookingAgent) -> None:
    st.session_state.thread_id = agent.new_thread_id()
    st.session_state.history = []


def render_booking_card(b: dict) -> None:
    if "appointment_id" in b:
        st.success(
            f"**Appointment confirmed** · `{b['appointment_id']}`  \n"
            f"{b['service_name']} with {b['doctor_name']}  \n{b['date']} at {b['time']} · {b['patient_name']}"
        )
    else:
        st.success(
            f"**Order confirmed** · `{b['order_id']}`  \n"
            f"{b['product_name']} × {b['quantity']} · total ${b['total']:.2f}  \n"
            f"Deliver to {b['delivery_address']} on {b['delivery_date']} · {b['customer_name']}"
        )


agent = get_agent()

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.header("Runtime context")
    env_label = st.selectbox("Application environment", list(ENVIRONMENTS), help="Passed explicitly to the agent — it is not guessed.")
    environment = ENVIRONMENTS[env_label]
    user_label = st.selectbox("Logged-in user", list(USERS[environment]), help="Known users are never asked for their details again.")
    user_id = USERS[environment][user_label]

    ctx_key = (environment, user_id)
    if st.session_state.get("ctx_key") != ctx_key:       # changing the app/user starts a clean conversation
        st.session_state.ctx_key = ctx_key
        reset_conversation(agent)
    if st.button("New conversation", use_container_width=True):
        reset_conversation(agent)
        st.rerun()

    st.caption(f"NLU: **{type(agent.detector).__name__}**" + (
        " — set ANTHROPIC_API_KEY to use Claude" if type(agent.detector).__name__ == "RuleBasedIntentDetector" else ""))
    st.divider()
    st.subheader("Try")
    for example in EXAMPLES[environment]:
        if st.button(example, key=f"ex-{example}", use_container_width=True):
            st.session_state.queued = example
    with st.expander("Live database"):
        with db.connection() as conn:
            tables = {"appointments": "appointments", "orders": "orders"}
            for title, table in tables.items():
                df = pd.DataFrame([dict(r) for r in conn.execute(f"SELECT * FROM {table} ORDER BY created_at DESC LIMIT 10")])
                st.caption(title)
                st.dataframe(df, hide_index=True) if not df.empty else st.write("_empty_")

# --------------------------------------------------------------------- chat
st.title("💬 Booking Agent")
st.caption("Book clinic appointments and order flowers by chatting. Nothing is booked until you say yes.")

for msg in st.session_state.history:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("booking"):
            render_booking_card(msg["booking"])

prompt = st.chat_input("Type your message…") or st.session_state.pop("queued", None)
if prompt:
    st.session_state.history.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.chat_message("assistant"):
        with st.spinner("Thinking…"):
            reply = agent.chat(prompt, thread_id=st.session_state.thread_id, environment=environment, user_id=user_id)
        st.markdown(reply.text)
        if reply.booking:
            render_booking_card(reply.booking)
    st.session_state.history.append({"role": "assistant", "content": reply.text, "booking": reply.booking})
