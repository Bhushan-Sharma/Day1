"""Flask REST API for CityCare Clinic & Petal & Stem Florist Booking Agent."""

from __future__ import annotations

import os
from datetime import date

from dotenv import load_dotenv
from flask import Flask, jsonify, request

import agent
import database as db

load_dotenv()


def create_app() -> Flask:
    app = Flask(__name__)
    db.init_db()

    @app.after_request
    def add_cors_headers(response):
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PATCH, PUT, DELETE, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
        return response

    @app.route("/api/health", methods=["GET"])
    def health():
        return jsonify({
            "status": "ok",
            "today": date.today().isoformat(),
            "groq_configured": bool(os.environ.get("GROQ_API_KEY", "").strip()),
        })

    @app.route("/api/businesses", methods=["GET"])
    def businesses():
        return jsonify({
            "businesses": [
                {
                    "id": "clinic",
                    "name": "CityCare Clinic",
                    "subtitle": "Patient Appointment Bookings",
                    "tagline": "Book specialists, check live doctor slots, and manage visits.",
                    "sample_prompts": [
                        "Show all doctors and specialties",
                        "Book with Dr. Priya tomorrow at 10am",
                        "I need a skin specialist this week",
                        "View my appointments",
                    ],
                },
                {
                    "id": "florist",
                    "name": "Petal & Stem Florist",
                    "subtitle": "Flower Order Bookings",
                    "tagline": "Order hand-tied bouquets, schedule deliveries, or reserve store pickup.",
                    "sample_prompts": [
                        "Show flower catalog",
                        "Order Crimson Romance Bouquet for tomorrow morning",
                        "Order Sunlit Meadow Mix for pickup",
                        "View my orders",
                    ],
                },
            ]
        })

    # --- CityCare Clinic endpoints ---

    @app.route("/api/clinic/doctors", methods=["GET"])
    def get_doctors():
        return jsonify({"doctors": db.list_doctors()})

    @app.route("/api/clinic/slots", methods=["GET"])
    def get_slots():
        doctor_id = request.args.get("doctor_id", "").strip()
        target_date = request.args.get("date", date.today().isoformat()).strip()
        if not doctor_id:
            return jsonify({"error": "doctor_id is required"}), 400
        return jsonify(db.get_available_slots(doctor_id, target_date))

    @app.route("/api/clinic/appointments", methods=["GET", "POST"])
    def appointments():
        if request.method == "GET":
            status = request.args.get("status")
            query = request.args.get("query")
            return jsonify({"appointments": db.list_appointments(status=status, query=query)})

        data = request.get_json(silent=True) or {}
        required = ("patient_name", "phone", "doctor_id", "appointment_date", "time_slot")
        missing = [k for k in required if not str(data.get(k, "")).strip()]
        if missing:
            return jsonify({"ok": False, "error": f"Missing required fields: {', '.join(missing)}"}), 400

        res = db.create_appointment(
            patient_name=data["patient_name"],
            phone=data["phone"],
            doctor_id=data["doctor_id"],
            appointment_date=data["appointment_date"],
            time_slot=data["time_slot"],
            visit_type=data.get("visit_type", "In-Person"),
            reason=data.get("reason", "General Consultation"),
        )
        return jsonify(res), (201 if res["ok"] else 409)

    @app.route("/api/clinic/appointments/<booking_code>", methods=["PATCH", "DELETE"])
    def appointment_detail(booking_code: str):
        if request.method == "DELETE":
            res = db.cancel_appointment(booking_code)
            return jsonify(res), (200 if res["ok"] else 404)

        data = request.get_json(silent=True) or {}
        if data.get("action") == "cancel" or data.get("status") == "cancelled":
            res = db.cancel_appointment(booking_code)
            return jsonify(res), (200 if res["ok"] else 404)

        new_date = data.get("appointment_date")
        new_slot = data.get("time_slot")
        if not new_date or not new_slot:
            return jsonify({"ok": False, "error": "Provide appointment_date and time_slot to reschedule."}), 400
        res = db.reschedule_appointment(booking_code, new_date, new_slot)
        return jsonify(res), (200 if res["ok"] else 409)

    # --- Petal & Stem Florist endpoints ---

    @app.route("/api/florist/products", methods=["GET"])
    def get_products():
        return jsonify({"products": db.list_flower_products(), "delivery_windows": db.DELIVERY_WINDOWS})

    @app.route("/api/florist/orders", methods=["GET", "POST"])
    def flower_orders():
        if request.method == "GET":
            status = request.args.get("status")
            query = request.args.get("query")
            return jsonify({"orders": db.list_flower_orders(status=status, query=query)})

        data = request.get_json(silent=True) or {}
        required = (
            "customer_name", "phone", "product_id",
            "delivery_date", "delivery_window", "recipient_name", "delivery_address",
        )
        missing = [k for k in required if not str(data.get(k, "")).strip()]
        if missing:
            return jsonify({"ok": False, "error": f"Missing required fields: {', '.join(missing)}"}), 400

        res = db.create_flower_order(
            customer_name=data["customer_name"],
            phone=data["phone"],
            product_id=data["product_id"],
            delivery_date=data["delivery_date"],
            delivery_window=data["delivery_window"],
            recipient_name=data["recipient_name"],
            delivery_address=data["delivery_address"],
            quantity=int(data.get("quantity", 1)),
            card_message=data.get("card_message", ""),
        )
        return jsonify(res), (201 if res["ok"] else 400)

    @app.route("/api/florist/orders/<booking_code>", methods=["PATCH", "DELETE"])
    def flower_order_detail(booking_code: str):
        if request.method == "DELETE":
            res = db.cancel_flower_order(booking_code)
            return jsonify(res), (200 if res["ok"] else 404)

        data = request.get_json(silent=True) or {}
        if data.get("action") == "cancel" or data.get("status") == "cancelled":
            res = db.cancel_flower_order(booking_code)
            return jsonify(res), (200 if res["ok"] else 404)

        new_date = data.get("delivery_date")
        new_win = data.get("delivery_window")
        if not new_date or not new_win:
            return jsonify({"ok": False, "error": "Provide delivery_date and delivery_window to reschedule."}), 400
        res = db.reschedule_flower_order(booking_code, new_date, new_win)
        return jsonify(res), (200 if res["ok"] else 400)

    # --- Conversational AI Agent endpoints ---

    @app.route("/api/chat/history", methods=["GET"])
    def chat_history():
        session_id = request.args.get("session_id", "default").strip() or "default"
        business_id = request.args.get("business_id", "clinic").strip() or "clinic"
        messages = db.get_chat_messages(session_id, business_id)
        state = db.load_session_state(session_id, business_id)
        return jsonify({"messages": messages, "state": state})

    @app.route("/api/chat", methods=["POST"])
    def chat():
        data = request.get_json(silent=True) or {}
        session_id = str(data.get("session_id", "default")).strip() or "default"
        business_id = str(data.get("business_id", "clinic")).strip() or "clinic"
        message = str(data.get("message", "")).strip()
        if not message:
            return jsonify({"error": "Message cannot be empty."}), 400

        result = agent.process_chat_message(session_id, business_id, message)
        return jsonify(result)

    @app.route("/api/chat/reset", methods=["POST"])
    def chat_reset():
        data = request.get_json(silent=True) or {}
        session_id = str(data.get("session_id", "default")).strip() or "default"
        business_id = str(data.get("business_id", "clinic")).strip() or "clinic"
        db.clear_chat_session(session_id, business_id)
        return jsonify({"ok": True})

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=True)
