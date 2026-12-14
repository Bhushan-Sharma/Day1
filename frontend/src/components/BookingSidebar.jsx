import React, { useMemo, useState } from "react";
import { Calendar, Clock, MapPin, Phone, UserCheck } from "lucide-react";

export default function BookingSidebar({
  businessId,
  doctors,
  appointments,
  products,
  flowerOrders,
  onCancelBooking,
  onAskAgent,
  onQuickBookWithItem,
}) {
  const isClinic = businessId === "clinic";
  const [activeTab, setActiveTab] = useState("bookings");
  const [statusFilter, setStatusFilter] = useState("all");
  const [searchQuery, setSearchQuery] = useState("");

  const todayIso = new Date().toISOString().slice(0, 10);

  const items = isClinic ? appointments : flowerOrders;
  const catalog = isClinic ? doctors : products;

  const stats = useMemo(() => {
    const confirmed = items.filter((i) => i.status === "confirmed");
    const todayCount = confirmed.filter((i) =>
      isClinic ? i.appointment_date === todayIso : i.delivery_date === todayIso
    ).length;
    return {
      confirmedCount: confirmed.length,
      todayCount,
      catalogCount: catalog.length,
    };
  }, [items, catalog, isClinic, todayIso]);

  const filteredItems = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return items.filter((item) => {
      if (statusFilter !== "all" && item.status !== statusFilter) return false;
      if (!q) return true;
      return JSON.stringify(item).toLowerCase().includes(q);
    });
  }, [items, statusFilter, searchQuery]);

  const filteredCatalog = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return catalog;
    return catalog.filter((c) => JSON.stringify(c).toLowerCase().includes(q));
  }, [catalog, searchQuery]);

  return (
    <aside className="panel" aria-label="Live Schedule and Directory">
      <div className="kpi-strip">
        <div className="kpi-box">
          <div className="kpi-val">{stats.confirmedCount}</div>
          <div className="kpi-label">Active {isClinic ? "Visits" : "Orders"}</div>
        </div>
        <div className="kpi-box">
          <div className="kpi-val">{stats.todayCount}</div>
          <div className="kpi-label">Scheduled Today</div>
        </div>
        <div className="kpi-box">
          <div className="kpi-val">{stats.catalogCount}</div>
          <div className="kpi-label">{isClinic ? "Specialists" : "Bouquets"}</div>
        </div>
      </div>

      <div className="sidebar-tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "bookings"}
          className={`tab-btn ${activeTab === "bookings" ? "active" : ""}`}
          onClick={() => setActiveTab("bookings")}
        >
          {isClinic ? `Appointments (${items.length})` : `Flower Orders (${items.length})`}
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "catalog"}
          className={`tab-btn ${activeTab === "catalog" ? "active" : ""}`}
          onClick={() => setActiveTab("catalog")}
        >
          {isClinic ? `Doctors (${doctors.length})` : `Catalog (${products.length})`}
        </button>
      </div>

      <div className="sidebar-controls">
        <input
          type="search"
          className="search-input"
          placeholder={
            activeTab === "bookings"
              ? "Search code, name..."
              : isClinic
              ? "Search doctor or specialty..."
              : "Search bouquet or occasion..."
          }
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
        />
        {activeTab === "bookings" && (
          <select
            className="filter-select"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="Filter by status"
          >
            <option value="all">All</option>
            <option value="confirmed">Confirmed</option>
            <option value="cancelled">Cancelled</option>
          </select>
        )}
      </div>

      <div className="sidebar-list">
        {activeTab === "bookings" ? (
          filteredItems.length === 0 ? (
            <div className="list-card">
              <div className="list-card-sub" style={{ marginBottom: 0 }}>
                No matching {isClinic ? "appointments" : "orders"} found.
              </div>
            </div>
          ) : (
            filteredItems.map((item) => (
              <div key={item.booking_code} className="list-card">
                <div className="list-card-header">
                  <span className="code-badge">{item.booking_code}</span>
                  <span className={`status-badge ${item.status}`}>{item.status}</span>
                </div>

                {isClinic ? (
                  <>
                    <div className="list-card-title">{item.patient_name}</div>
                    <div className="list-card-sub">
                      {item.doctor_name} · {item.specialty} ({item.visit_type})
                    </div>
                    <div className="list-card-meta">
                      <span>
                        <Calendar size={13} style={{ verticalAlign: "-2px" }} />{" "}
                        {item.appointment_date}
                      </span>
                      <span>
                        <Clock size={13} style={{ verticalAlign: "-2px" }} />{" "}
                        {item.time_slot}
                      </span>
                      <span>
                        <Phone size={13} style={{ verticalAlign: "-2px" }} />{" "}
                        {item.phone}
                      </span>
                    </div>
                  </>
                ) : (
                  <>
                    <div className="list-card-title">
                      {item.quantity}× {item.product_name} ({item.total_price})
                    </div>
                    <div className="list-card-sub">
                      To: <strong>{item.recipient_name}</strong> · From: {item.customer_name}
                    </div>
                    <div className="list-card-meta">
                      <span>
                        <Calendar size={13} style={{ verticalAlign: "-2px" }} />{" "}
                        {item.delivery_date}
                      </span>
                      <span>
                        <Clock size={13} style={{ verticalAlign: "-2px" }} />{" "}
                        {item.delivery_window}
                      </span>
                      <span>
                        <MapPin size={13} style={{ verticalAlign: "-2px" }} />{" "}
                        {item.delivery_address}
                      </span>
                    </div>
                  </>
                )}

                {item.status === "confirmed" && (
                  <div className="booking-card-actions">
                    <button
                      type="button"
                      className="mini-btn"
                      onClick={() => onAskAgent(`Reschedule ${item.booking_code}`)}
                    >
                      Reschedule
                    </button>
                    <button
                      type="button"
                      className="mini-btn danger"
                      onClick={() => onCancelBooking(item.booking_code)}
                    >
                      Cancel
                    </button>
                  </div>
                )}
              </div>
            ))
          )
        ) : isClinic ? (
          filteredCatalog.map((doc) => (
            <div key={doc.id} className="list-card">
              <div className="list-card-header">
                <div className="list-card-title">{doc.name}</div>
                <span className="code-badge">{doc.fee}</span>
              </div>
              <div className="list-card-sub">
                {doc.specialty} · {doc.room}
              </div>
              <div style={{ fontSize: "0.79rem", color: "var(--text-muted)" }}>
                {doc.bio}
              </div>
              <div className="tag-row">
                {doc.working_days.map((d) => (
                  <span key={d} className="tag">
                    {d}
                  </span>
                ))}
              </div>
              <div className="booking-card-actions">
                <button
                  type="button"
                  className="mini-btn"
                  onClick={() => onAskAgent(`Show open slots for ${doc.name}`)}
                >
                  <UserCheck size={12} style={{ verticalAlign: "-2px" }} /> Check Slots
                </button>
                <button
                  type="button"
                  className="mini-btn"
                  onClick={() => onQuickBookWithItem(doc.id)}
                >
                  Quick Book
                </button>
              </div>
            </div>
          ))
        ) : (
          filteredCatalog.map((prod) => (
            <div key={prod.id} className="list-card">
              <div className="list-card-header">
                <div className="list-card-title">{prod.name}</div>
                <span className="code-badge">{prod.price}</span>
              </div>
              <div className="list-card-sub">{prod.category}</div>
              <div style={{ fontSize: "0.79rem", color: "var(--text-muted)" }}>
                {prod.description}
              </div>
              <div className="tag-row">
                {prod.occasions.map((occ) => (
                  <span key={occ} className="tag">
                    {occ}
                  </span>
                ))}
              </div>
              <div className="booking-card-actions">
                <button
                  type="button"
                  className="mini-btn"
                  onClick={() => onAskAgent(`Order ${prod.name}`)}
                >
                  Book via AI
                </button>
                <button
                  type="button"
                  className="mini-btn"
                  onClick={() => onQuickBookWithItem(prod.id)}
                >
                  Quick Order
                </button>
              </div>
            </div>
          ))
        )}
      </div>
    </aside>
  );
}
