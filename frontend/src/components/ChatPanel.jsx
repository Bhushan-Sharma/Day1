import React, { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  Bot,
  CalendarCheck,
  ChevronDown,
  ChevronUp,
  Send,
  Sparkles,
  User,
  Wrench,
} from "lucide-react";

function renderFormattedText(text) {
  const lines = String(text || "").split("\n");
  const blocks = [];
  let listItems = [];

  const flushList = (keyPrefix) => {
    if (listItems.length > 0) {
      blocks.push(
        <ul key={`ul-${keyPrefix}`}>
          {listItems.map((item, idx) => (
            <li key={idx}>{formatInline(item)}</li>
          ))}
        </ul>
      );
      listItems = [];
    }
  };

  lines.forEach((rawLine, idx) => {
    const line = rawLine.trim();
    if (line.startsWith("- ")) {
      listItems.push(line.slice(2));
    } else {
      flushList(idx);
      if (line.length > 0) {
        blocks.push(<p key={`p-${idx}`}>{formatInline(line)}</p>);
      }
    }
  });
  flushList("end");
  return blocks;
}

function formatInline(text) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g);
  return parts.map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return <code key={i}>{part.slice(1, -1)}</code>;
    }
    if (part.startsWith("*") && part.endsWith("*")) {
      return <em key={i}>{part.slice(1, -1)}</em>;
    }
    return part;
  });
}

function InlineBookingCard({ card, onActionPrompt }) {
  if (!card || !card.data) return null;
  const d = card.data;
  const isAppointment = card.type === "appointment";

  return (
    <div className="booking-card-inline">
      <div className="booking-card-top">
        <span className="code-badge">{d.booking_code}</span>
        <span className={`status-badge ${d.status}`}>{d.status}</span>
      </div>

      {isAppointment ? (
        <div className="booking-card-grid">
          <div>
            <span>Patient</span>
            <strong>{d.patient_name}</strong>
          </div>
          <div>
            <span>Doctor</span>
            <strong>{d.doctor_name}</strong>
          </div>
          <div>
            <span>Date &amp; Time</span>
            <strong>
              {d.appointment_date} · {d.time_slot}
            </strong>
          </div>
          <div>
            <span>Visit Type</span>
            <strong>{d.visit_type}</strong>
          </div>
        </div>
      ) : (
        <div className="booking-card-grid">
          <div>
            <span>Arrangement</span>
            <strong>
              {d.quantity}× {d.product_name} ({d.total_price})
            </strong>
          </div>
          <div>
            <span>Recipient</span>
            <strong>{d.recipient_name}</strong>
          </div>
          <div>
            <span>Schedule</span>
            <strong>
              {d.delivery_date} · {d.delivery_window}
            </strong>
          </div>
          <div>
            <span>Address</span>
            <strong>{d.delivery_address}</strong>
          </div>
        </div>
      )}

      {d.status === "confirmed" && (
        <div className="booking-card-actions">
          <button
            type="button"
            className="mini-btn"
            onClick={() => onActionPrompt(`Reschedule ${d.booking_code}`)}
          >
            Reschedule
          </button>
          <button
            type="button"
            className="mini-btn danger"
            onClick={() => onActionPrompt(`Cancel ${d.booking_code}`)}
          >
            Cancel
          </button>
        </div>
      )}
    </div>
  );
}

function ToolTrace({ toolCalls }) {
  const [open, setOpen] = useState(false);
  if (!toolCalls || toolCalls.length === 0) return null;

  return (
    <div>
      <button type="button" className="trace-pill" onClick={() => setOpen((v) => !v)}>
        <Wrench size={12} />
        {toolCalls.length} agent action{toolCalls.length > 1 ? "s" : ""}
        {open ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
      </button>
      {open && (
        <pre className="trace-details">
          {JSON.stringify(toolCalls, null, 2)}
        </pre>
      )}
    </div>
  );
}

export default function ChatPanel({
  business,
  messages,
  sending,
  onSendMessage,
  onSwitchBusiness,
}) {
  const [input, setInput] = useState("");
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const handleSubmit = (e) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || sending) return;
    setInput("");
    onSendMessage(trimmed);
  };

  const samplePrompts = business?.sample_prompts || [];

  return (
    <section className="panel" aria-label="AI Booking Chat">
      <div className="chat-header">
        <div className="chat-header-info">
          <div className="agent-avatar">
            <Bot size={18} />
          </div>
          <div>
            <h2>{business?.name || "AI Booking Assistant"}</h2>
            <p>{business?.tagline}</p>
          </div>
        </div>
        <span className="status-pill">
          <Sparkles size={13} />
          Conversational Agent
        </span>
      </div>

      <div className="chat-messages">
        {messages.length === 0 ? (
          <div className="welcome-card">
            <div className="welcome-badge">
              <CalendarCheck size={14} />
              {business?.subtitle}
            </div>
            <h3>How can I help you book today?</h3>
            <p>
              Chat naturally to check availability, book a slot in one sentence or step-by-step,
              reschedule, or cancel. Try one of these prompts:
            </p>
            <div className="prompt-grid">
              {samplePrompts.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  className="prompt-chip"
                  onClick={() => onSendMessage(prompt)}
                >
                  <span>{prompt}</span>
                  <ArrowRight size={15} />
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg, idx) => {
            const isLast = idx === messages.length - 1;
            const meta = msg.metadata || {};
            return (
              <div key={msg.id || idx} className={`msg-row ${msg.role}`}>
                <div className={`msg-avatar ${msg.role}`}>
                  {msg.role === "assistant" ? <Bot size={16} /> : <User size={16} />}
                </div>

                <div className="msg-content-wrap">
                  <div className="msg-bubble">{renderFormattedText(msg.content)}</div>

                  {msg.role === "assistant" && meta.booking_card && (
                    <InlineBookingCard
                      card={meta.booking_card}
                      onActionPrompt={(text) => onSendMessage(text)}
                    />
                  )}

                  {msg.role === "assistant" &&
                    isLast &&
                    Array.isArray(meta.available_slots) &&
                    meta.available_slots.length > 0 && (
                      <div className="slots-picker">
                        <div className="slots-picker-label">
                          Open slots{meta.slot_date ? ` for ${meta.slot_date}` : ""}:
                        </div>
                        {meta.available_slots.map((slot) => (
                          <button
                            key={slot}
                            type="button"
                            className="slot-btn"
                            disabled={sending}
                            onClick={() => onSendMessage(slot)}
                          >
                            {slot}
                          </button>
                        ))}
                      </div>
                    )}

                  {msg.role === "assistant" && isLast && meta.suggested_business && (
                    <div className="quick-replies">
                      <button
                        type="button"
                        className="slot-btn"
                        onClick={() => onSwitchBusiness(meta.suggested_business)}
                      >
                        Switch to{" "}
                        {meta.suggested_business === "florist"
                          ? "Petal & Stem Florist"
                          : "CityCare Clinic"}
                      </button>
                    </div>
                  )}

                  {msg.role === "assistant" &&
                    isLast &&
                    Array.isArray(meta.quick_replies) &&
                    meta.quick_replies.length > 0 && (
                      <div className="quick-replies">
                        {meta.quick_replies.map((qr) => (
                          <button
                            key={qr}
                            type="button"
                            className="quick-reply-btn"
                            disabled={sending}
                            onClick={() => onSendMessage(qr)}
                          >
                            {qr}
                          </button>
                        ))}
                      </div>
                    )}

                  {msg.role === "assistant" && (
                    <ToolTrace toolCalls={meta.tool_calls} />
                  )}
                </div>
              </div>
            );
          })
        )}

        {sending && (
          <div className="msg-row assistant">
            <div className="msg-avatar assistant">
              <Bot size={16} />
            </div>
            <div className="msg-bubble">
              <div className="typing-dots" aria-label="Agent is thinking">
                <span />
                <span />
                <span />
              </div>
            </div>
          </div>
        )}
        <div ref={endRef} />
      </div>

      <form className="chat-input-bar" onSubmit={handleSubmit}>
        <input
          type="text"
          className="chat-input"
          placeholder={
            business?.id === "florist"
              ? "e.g., Order Crimson Romance Bouquet for tomorrow morning..."
              : "e.g., Book with Dr. Priya tomorrow at 10am for John Doe, 555-0199..."
          }
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={sending}
        />
        <button
          type="submit"
          className="btn btn-primary"
          disabled={sending || !input.trim()}
        >
          <Send size={15} />
          Send
        </button>
      </form>
    </section>
  );
}
