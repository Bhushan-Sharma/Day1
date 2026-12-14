import React from "react";
import { Flower2, Plus, RotateCcw, Stethoscope } from "lucide-react";

export default function Header({
  businessId,
  onSwitchBusiness,
  onOpenQuickBook,
  onResetChat,
  backendOnline,
}) {
  const isClinic = businessId === "clinic";

  return (
    <header className="top-header">
      <div className="brand-group">
        <div className="brand-icon" aria-hidden="true">
          {isClinic ? <Stethoscope size={22} /> : <Flower2 size={22} />}
        </div>
        <div>
          <h1 className="brand-title">
            {isClinic ? "CityCare Clinic" : "Petal & Stem Florist"}
          </h1>
          <p className="brand-subtitle">
            {isClinic
              ? "AI Patient Appointment Booking Agent"
              : "AI Flower Order & Delivery Booking Agent"}
          </p>
        </div>
      </div>

      <div className="business-switcher" role="tablist" aria-label="Business Mode">
        <button
          type="button"
          role="tab"
          aria-selected={isClinic}
          className={`switch-btn ${isClinic ? "active" : ""}`}
          onClick={() => onSwitchBusiness("clinic")}
        >
          <Stethoscope size={15} />
          CityCare Clinic
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={!isClinic}
          className={`switch-btn ${!isClinic ? "active" : ""}`}
          onClick={() => onSwitchBusiness("florist")}
        >
          <Flower2 size={15} />
          Petal &amp; Stem Florist
        </button>
      </div>

      <div className="header-actions">
        <span className="status-pill" title="Backend API status">
          <span className={`status-dot ${backendOnline ? "online" : ""}`} />
          {backendOnline ? "Agent Live" : "Connecting..."}
        </span>
        <button
          type="button"
          className="btn btn-secondary"
          onClick={onResetChat}
          title="Clear conversation history"
        >
          <RotateCcw size={15} />
          New Chat
        </button>
        <button type="button" className="btn btn-primary" onClick={onOpenQuickBook}>
          <Plus size={16} />
          {isClinic ? "Quick Book" : "Quick Order"}
        </button>
      </div>
    </header>
  );
}
