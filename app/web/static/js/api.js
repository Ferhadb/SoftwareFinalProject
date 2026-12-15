/**
 * SpendSmart API client. Talks to the real backend only; errors surface the
 * API's `detail` message so the UI can show it.
 */
const SpendSmartApi = (() => {
  const TOKEN_KEY = "spendsmart_token";

  function getToken() {
    return localStorage.getItem(TOKEN_KEY);
  }

  function setToken(token) {
    localStorage.setItem(TOKEN_KEY, token);
  }

  function clearToken() {
    localStorage.removeItem(TOKEN_KEY);
  }

  async function request(path, options = {}) {
    const headers = options.headers || {};
    const token = getToken();

    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }

    if (options.body && !(options.body instanceof URLSearchParams)) {
      headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(options.body);
    }

    let response;
    try {
      response = await fetch(path, { ...options, headers });
    } catch (_) {
      throw new Error("Cannot reach the server. Try again in a moment.");
    }

    if (response.status === 401 && token && path !== "/auth/login") {
      clearToken();
      if (window.location.pathname !== "/login") window.location.href = "/login";
      throw new Error("Session expired. Please log in again.");
    }

    if (!response.ok) throw new Error(await errorMessage(response));
    if (response.status === 204) return null;
    return response.json();
  }

  async function errorMessage(response) {
    try {
      const { detail } = await response.json();
      if (Array.isArray(detail)) return detail.map((d) => d.msg).join(", ");
      if (detail) return detail;
    } catch (_) {}
    return `Error ${response.status}`;
  }

  return {
    getToken,
    setToken,
    clearToken,
    request,

    // Auth
    register: (email, password) => request("/auth/register", { method: "POST", body: { email, password } }),
    login: (email, password) =>
      request("/auth/login", {
        method: "POST",
        body: new URLSearchParams({ username: email, password }),
      }),
    getMe: () => request("/auth/me"),

    // Expenses
    getExpenses: (month, category) => {
      const params = new URLSearchParams();
      if (month) params.append("month", month);
      if (category) params.append("category", category);
      const query = params.toString() ? `?${params.toString()}` : "";
      return request(`/expenses${query}`);
    },
    addExpenseFromText: (text) => request("/expenses", { method: "POST", body: { text } }),
    updateExpense: (id, updates) => request(`/expenses/${id}`, { method: "PATCH", body: updates }),
    deleteExpense: (id) => request(`/expenses/${id}`, { method: "DELETE" }),

    // Budgets
    getBudgets: () => request("/budgets"),
    getBudgetStatus: (month) => request(`/budgets/status${month ? `?month=${month}` : ""}`),
    setBudget: (category, monthly_limit) => request(`/budgets/${category}`, { method: "PUT", body: { monthly_limit } }),
    deleteBudget: (category) => request(`/budgets/${category}`, { method: "DELETE" }),

    // Alerts
    getAlerts: () => request("/alerts"),

    // Analytics
    getSummary: (month) => request(`/analytics/summary${month ? `?month=${month}` : ""}`),
    getByCategory: (month) => request(`/analytics/by-category${month ? `?month=${month}` : ""}`),
    getTrend: (months = 6) => request(`/analytics/trend?months=${months}`),
    getTopMerchants: (month, limit = 5) => request(`/analytics/top-merchants?month=${month}&limit=${limit}`),
  };
})();
