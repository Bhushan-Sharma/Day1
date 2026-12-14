const API_BASE = "/api";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || `Request failed (${res.status})`);
    err.data = data;
    err.status = res.status;
    throw err;
  }
  return data;
}

export const api = {
  getHealth: () => request("/health"),
  getBusinesses: () => request("/businesses"),

  // Clinic
  getDoctors: () => request("/clinic/doctors"),
  getDoctorSlots: (doctorId, date) =>
    request(`/clinic/slots?doctor_id=${encodeURIComponent(doctorId)}&date=${encodeURIComponent(date)}`),
  getAppointments: (status = "all", query = "") => {
    const params = new URLSearchParams();
    if (status && status !== "all") params.set("status", status);
    if (query) params.set("query", query);
    const qs = params.toString();
    return request(`/clinic/appointments${qs ? `?${qs}` : ""}`);
  },
  createAppointment: (payload) =>
    request("/clinic/appointments", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  cancelAppointment: (bookingCode) =>
    request(`/clinic/appointments/${encodeURIComponent(bookingCode)}`, {
      method: "DELETE",
    }),

  // Florist
  getProducts: () => request("/florist/products"),
  getFlowerOrders: (status = "all", query = "") => {
    const params = new URLSearchParams();
    if (status && status !== "all") params.set("status", status);
    if (query) params.set("query", query);
    const qs = params.toString();
    return request(`/florist/orders${qs ? `?${qs}` : ""}`);
  },
  createFlowerOrder: (payload) =>
    request("/florist/orders", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  cancelFlowerOrder: (bookingCode) =>
    request(`/florist/orders/${encodeURIComponent(bookingCode)}`, {
      method: "DELETE",
    }),

  // Chat
  getChatHistory: (sessionId, businessId) =>
    request(
      `/chat/history?session_id=${encodeURIComponent(sessionId)}&business_id=${encodeURIComponent(businessId)}`
    ),
  sendChatMessage: (sessionId, businessId, message) =>
    request("/chat", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId, business_id: businessId, message }),
    }),
  resetChat: (sessionId, businessId) =>
    request("/chat/reset", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId, business_id: businessId }),
    }),
};
