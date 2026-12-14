import React, { useEffect, useState } from "react";
import { X } from "lucide-react";
import { api } from "../api";

const DELIVERY_WINDOWS = [
  "Morning (9AM-12PM)",
  "Afternoon (12PM-4PM)",
  "Evening (4PM-7PM)",
  "Store Pickup",
];

export default function QuickBookingModal({
  open,
  businessId,
  doctors,
  products,
  initialItemId,
  onClose,
  onSuccess,
}) {
  const isClinic = businessId === "clinic";
  const todayIso = new Date().toISOString().slice(0, 10);

  // Clinic form state
  const [doctorId, setDoctorId] = useState(initialItemId || doctors[0]?.id || "dr-priya");
  const [appointmentDate, setAppointmentDate] = useState(todayIso);
  const [availableSlots, setAvailableSlots] = useState([]);
  const [slotNotice, setSlotNotice] = useState("");
  const [timeSlot, setTimeSlot] = useState("");
  const [patientName, setPatientName] = useState("");
  const [phone, setPhone] = useState("");
  const [visitType, setVisitType] = useState("In-Person");
  const [reason, setReason] = useState("General Consultation");

  // Florist form state
  const [productId, setProductId] = useState(initialItemId || products[0]?.id || "crimson-romance");
  const [quantity, setQuantity] = useState(1);
  const [deliveryDate, setDeliveryDate] = useState(todayIso);
  const [deliveryWindow, setDeliveryWindow] = useState(DELIVERY_WINDOWS[0]);
  const [recipientName, setRecipientName] = useState("");
  const [deliveryAddress, setDeliveryAddress] = useState("");
  const [customerName, setCustomerName] = useState("");
  const [cardMessage, setCardMessage] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    setError("");
    if (isClinic && initialItemId && doctors.some((d) => d.id === initialItemId)) {
      setDoctorId(initialItemId);
    } else if (!isClinic && initialItemId && products.some((p) => p.id === initialItemId)) {
      setProductId(initialItemId);
    }
  }, [open, initialItemId, isClinic, doctors, products]);

  useEffect(() => {
    if (!open || !isClinic || !doctorId || !appointmentDate) return;
    let active = true;
    api
      .getDoctorSlots(doctorId, appointmentDate)
      .then((res) => {
        if (!active) return;
        const slots = res.available_slots || [];
        setAvailableSlots(slots);
        setSlotNotice(res.is_working_day === false ? res.message : "");
        setTimeSlot(slots[0] || "");
      })
      .catch(() => {
        if (active) setAvailableSlots([]);
      });
    return () => {
      active = false;
    };
  }, [open, isClinic, doctorId, appointmentDate]);

  if (!open) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      if (isClinic) {
        await api.createAppointment({
          doctor_id: doctorId,
          appointment_date: appointmentDate,
          time_slot: timeSlot,
          patient_name: patientName,
          phone,
          visit_type: visitType,
          reason,
        });
      } else {
        await api.createFlowerOrder({
          product_id: productId,
          quantity: Number(quantity) || 1,
          delivery_date: deliveryDate,
          delivery_window: deliveryWindow,
          recipient_name: recipientName,
          delivery_address: deliveryAddress,
          customer_name: customerName,
          phone,
          card_message: cardMessage,
        });
      }
      onSuccess();
      onClose();
    } catch (err) {
      setError(err.message || "Could not complete booking.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true">
      <div className="modal-card">
        <div className="modal-header">
          <h3>
            {isClinic
              ? "Quick Clinic Appointment"
              : "Quick Petal & Stem Flower Order"}
          </h3>
          <button type="button" className="btn btn-ghost" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>

        <form onSubmit={handleSubmit}>
          <div className="modal-body">
            {error && <div className="error-banner">{error}</div>}

            {isClinic ? (
              <>
                <div className="field">
                  <label>Doctor &amp; Specialty</label>
                  <select value={doctorId} onChange={(e) => setDoctorId(e.target.value)}>
                    {doctors.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name} — {d.specialty} ({d.fee})
                      </option>
                    ))}
                  </select>
                </div>

                <div className="form-grid-2">
                  <div className="field">
                    <label>Date</label>
                    <input
                      type="date"
                      value={appointmentDate}
                      min={todayIso}
                      onChange={(e) => setAppointmentDate(e.target.value)}
                      required
                    />
                  </div>
                  <div className="field">
                    <label>Available Time Slot</label>
                    <select
                      value={timeSlot}
                      onChange={(e) => setTimeSlot(e.target.value)}
                      disabled={availableSlots.length === 0}
                      required
                    >
                      {availableSlots.length === 0 ? (
                        <option value="">No open slots</option>
                      ) : (
                        availableSlots.map((s) => (
                          <option key={s} value={s}>
                            {s}
                          </option>
                        ))
                      )}
                    </select>
                  </div>
                </div>

                {slotNotice && (
                  <div className="error-banner" style={{ background: "#fef3c7", color: "#92400e" }}>
                    {slotNotice}
                  </div>
                )}

                <div className="form-grid-2">
                  <div className="field">
                    <label>Patient Name</label>
                    <input
                      type="text"
                      placeholder="e.g., Riya Patel"
                      value={patientName}
                      onChange={(e) => setPatientName(e.target.value)}
                      required
                    />
                  </div>
                  <div className="field">
                    <label>Phone Number</label>
                    <input
                      type="text"
                      placeholder="e.g., 555-0199"
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      required
                    />
                  </div>
                </div>

                <div className="form-grid-2">
                  <div className="field">
                    <label>Visit Type</label>
                    <select value={visitType} onChange={(e) => setVisitType(e.target.value)}>
                      <option value="In-Person">In-Person</option>
                      <option value="Telehealth">Telehealth</option>
                    </select>
                  </div>
                  <div className="field">
                    <label>Reason / Symptoms</label>
                    <input
                      type="text"
                      value={reason}
                      onChange={(e) => setReason(e.target.value)}
                    />
                  </div>
                </div>
              </>
            ) : (
              <>
                <div className="form-grid-2">
                  <div className="field">
                    <label>Arrangement</label>
                    <select value={productId} onChange={(e) => setProductId(e.target.value)}>
                      {products.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name} ({p.price})
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="field">
                    <label>Quantity</label>
                    <input
                      type="number"
                      min={1}
                      max={20}
                      value={quantity}
                      onChange={(e) => setQuantity(e.target.value)}
                    />
                  </div>
                </div>

                <div className="form-grid-2">
                  <div className="field">
                    <label>Delivery / Pickup Date</label>
                    <input
                      type="date"
                      value={deliveryDate}
                      min={todayIso}
                      onChange={(e) => setDeliveryDate(e.target.value)}
                      required
                    />
                  </div>
                  <div className="field">
                    <label>Delivery Window</label>
                    <select
                      value={deliveryWindow}
                      onChange={(e) => setDeliveryWindow(e.target.value)}
                    >
                      {DELIVERY_WINDOWS.map((w) => (
                        <option key={w} value={w}>
                          {w}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="form-grid-2">
                  <div className="field">
                    <label>Recipient Name</label>
                    <input
                      type="text"
                      placeholder="e.g., Sarah Lin"
                      value={recipientName}
                      onChange={(e) => setRecipientName(e.target.value)}
                      required
                    />
                  </div>
                  <div className="field">
                    <label>Sender / Customer Name</label>
                    <input
                      type="text"
                      placeholder="e.g., Mike Ross"
                      value={customerName}
                      onChange={(e) => setCustomerName(e.target.value)}
                      required
                    />
                  </div>
                </div>

                <div className="form-grid-2">
                  <div className="field">
                    <label>Delivery Address (or Store Pickup)</label>
                    <input
                      type="text"
                      placeholder="123 Oak St or Store Pickup"
                      value={deliveryAddress}
                      onChange={(e) => setDeliveryAddress(e.target.value)}
                      required
                    />
                  </div>
                  <div className="field">
                    <label>Contact Phone</label>
                    <input
                      type="text"
                      placeholder="555-0199"
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      required
                    />
                  </div>
                </div>

                <div className="field">
                  <label>Gift Card Message (Optional)</label>
                  <input
                    type="text"
                    placeholder="Happy Birthday!"
                    value={cardMessage}
                    onChange={(e) => setCardMessage(e.target.value)}
                  />
                </div>
              </>
            )}
          </div>

          <div className="modal-footer">
            <button type="button" className="btn btn-secondary" onClick={onClose}>
              Cancel
            </button>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={submitting || (isClinic && availableSlots.length === 0)}
            >
              {submitting
                ? "Booking..."
                : isClinic
                ? "Confirm Appointment"
                : "Place Flower Order"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
