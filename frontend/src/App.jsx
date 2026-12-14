import React, { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import Header from "./components/Header";
import ChatPanel from "./components/ChatPanel";
import BookingSidebar from "./components/BookingSidebar";
import QuickBookingModal from "./components/QuickBookingModal";

function getOrCreateSessionId() {
  const key = "booking_agent_session_id";
  let existing = window.localStorage.getItem(key);
  if (!existing) {
    existing = `sess-${Math.random().toString(36).slice(2, 10)}`;
    window.localStorage.setItem(key, existing);
  }
  return existing;
}

export default function App() {
  const [sessionId] = useState(getOrCreateSessionId);
  const [businessId, setBusinessId] = useState("clinic");
  const [businesses, setBusinesses] = useState([]);
  const [backendOnline, setBackendOnline] = useState(false);

  const [doctors, setDoctors] = useState([]);
  const [appointments, setAppointments] = useState([]);
  const [products, setProducts] = useState([]);
  const [flowerOrders, setFlowerOrders] = useState([]);

  const [messages, setMessages] = useState([]);
  const [sending, setSending] = useState(false);

  const [quickModalOpen, setQuickModalOpen] = useState(false);
  const [quickItemId, setQuickItemId] = useState(null);

  const refreshBookings = useCallback(async () => {
    try {
      const [apptRes, orderRes] = await Promise.all([
        api.getAppointments(),
        api.getFlowerOrders(),
      ]);
      setAppointments(apptRes.appointments || []);
      setFlowerOrders(orderRes.orders || []);
    } catch {
      // ignore transient errors during initial boot
    }
  }, []);

  const loadInitialData = useCallback(async () => {
    try {
      const [healthRes, bizRes, docRes, prodRes] = await Promise.all([
        api.getHealth(),
        api.getBusinesses(),
        api.getDoctors(),
        api.getProducts(),
      ]);
      setBackendOnline(healthRes.status === "ok");
      setBusinesses(bizRes.businesses || []);
      setDoctors(docRes.doctors || []);
      setProducts(prodRes.products || []);
      await refreshBookings();
    } catch {
      setBackendOnline(false);
    }
  }, [refreshBookings]);

  const loadChatHistory = useCallback(
    async (biz) => {
      try {
        const res = await api.getChatHistory(sessionId, biz);
        setMessages(res.messages || []);
      } catch {
        setMessages([]);
      }
    },
    [sessionId]
  );

  useEffect(() => {
    loadInitialData();
  }, [loadInitialData]);

  useEffect(() => {
    loadChatHistory(businessId);
  }, [businessId, loadChatHistory]);

  const handleSendMessage = async (text) => {
    const trimmed = text.trim();
    if (!trimmed || sending) return;

    const optimisticUser = {
      id: `local-${Date.now()}`,
      role: "user",
      content: trimmed,
      metadata: {},
    };
    setMessages((prev) => [...prev, optimisticUser]);
    setSending(true);

    try {
      const res = await api.sendChatMessage(sessionId, businessId, trimmed);
      setMessages((prev) => [...prev, res.message]);
      await refreshBookings();
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: "assistant",
          content: `Sorry, I couldn't reach the booking server (${err.message}). Make sure the backend is running on port 5000.`,
          metadata: {},
        },
      ]);
    } finally {
      setSending(false);
    }
  };

  const handleResetChat = async () => {
    try {
      await api.resetChat(sessionId, businessId);
    } catch {
      // ignore
    }
    setMessages([]);
  };

  const handleCancelBooking = async (bookingCode) => {
    try {
      if (businessId === "clinic") {
        await api.cancelAppointment(bookingCode);
      } else {
        await api.cancelFlowerOrder(bookingCode);
      }
      await refreshBookings();
    } catch {
      // ignore
    }
  };

  const activeBusiness =
    businesses.find((b) => b.id === businessId) || {
      id: businessId,
      name: businessId === "clinic" ? "CityCare Clinic" : "Petal & Stem Florist",
      subtitle:
        businessId === "clinic"
          ? "Patient Appointment Bookings"
          : "Flower Order Bookings",
      tagline:
        businessId === "clinic"
          ? "Book specialists, check live doctor slots, and manage visits."
          : "Order hand-tied bouquets, schedule deliveries, or reserve store pickup.",
      sample_prompts:
        businessId === "clinic"
          ? [
              "Show all doctors and specialties",
              "Book with Dr. Priya tomorrow at 10am",
              "I need a skin specialist this week",
              "View my appointments",
            ]
          : [
              "Show flower catalog",
              "Order Crimson Romance Bouquet for tomorrow morning",
              "Order Sunlit Meadow Mix for pickup",
              "View my orders",
            ],
    };

  return (
    <div className="app-shell" data-business={businessId}>
      <Header
        businessId={businessId}
        onSwitchBusiness={(nextBiz) => setBusinessId(nextBiz)}
        onOpenQuickBook={() => {
          setQuickItemId(null);
          setQuickModalOpen(true);
        }}
        onResetChat={handleResetChat}
        backendOnline={backendOnline}
      />

      <main className="workspace-grid">
        <ChatPanel
          business={activeBusiness}
          messages={messages}
          sending={sending}
          onSendMessage={handleSendMessage}
          onSwitchBusiness={(nextBiz) => setBusinessId(nextBiz)}
        />

        <BookingSidebar
          businessId={businessId}
          doctors={doctors}
          appointments={appointments}
          products={products}
          flowerOrders={flowerOrders}
          onCancelBooking={handleCancelBooking}
          onAskAgent={(prompt) => handleSendMessage(prompt)}
          onQuickBookWithItem={(id) => {
            setQuickItemId(id);
            setQuickModalOpen(true);
          }}
        />
      </main>

      <QuickBookingModal
        open={quickModalOpen}
        businessId={businessId}
        doctors={doctors}
        products={products}
        initialItemId={quickItemId}
        onClose={() => setQuickModalOpen(false)}
        onSuccess={refreshBookings}
      />
    </div>
  );
}
