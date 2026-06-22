const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "";

function buildUrl(path, query) {
  const url = new URL(`${API_BASE_URL}${path}`, window.location.origin);
  if (query) {
    Object.entries(query).forEach(([key, value]) => {
      if (value === undefined || value === null || value === "") {
        return;
      }
      url.searchParams.set(key, value);
    });
  }
  return url.toString();
}

async function request(path, options = {}) {
  const response = await fetch(path.startsWith("http") ? path : buildUrl(path, options.query), {
    method: options.method || "GET",
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    body: options.body ? JSON.stringify(options.body) : undefined,
  });

  const payload = await response.json().catch(() => null);
  if (!response.ok || !payload?.success) {
    throw new Error(payload?.message || payload?.detail || `Request failed: ${response.status}`);
  }
  return payload.data;
}

export function getHealth() {
  return request("/health");
}

export function getStocks({ market, keyword, limit = 500, offset = 0 } = {}) {
  return request("/stocks", { query: { market, keyword, limit, offset } });
}

export function getStockUniverse({ market, keyword, limit = 500, offset = 0 } = {}) {
  return request("/stocks/universe", { query: { market, keyword, limit, offset } });
}

export function getStockDaily(symbol, { limit = 240, start_date, end_date } = {}) {
  return request(`/stocks/${symbol}/daily`, {
    query: { limit, start_date, end_date },
  });
}

export function getSignalsToday({ strategy_name, limit = 200 } = {}) {
  return request("/signals/today", { query: { strategy_name, limit } });
}

export function getSignalsByDate(tradeDate, { strategy_name, limit = 200 } = {}) {
  return request(`/signals/${tradeDate}`, { query: { strategy_name, limit } });
}

export function getBacktest(strategyName, { start_date, end_date } = {}) {
  return request(`/backtest/${strategyName}`, {
    query: { start_date, end_date },
  });
}

export function postUpdateDaily(payload) {
  return request("/jobs/update-daily", {
    method: "POST",
    body: payload,
  });
}

export function postInitClickhouse() {
  return request("/jobs/init-clickhouse", {
    method: "POST",
  });
}

export function postLoadHistory(payload) {
  return request("/jobs/load-history", {
    method: "POST",
    body: payload,
  });
}

export function createInitClickhouseTask() {
  return request("/jobs/tasks/init-clickhouse", {
    method: "POST",
  });
}

export function createLoadHistoryTask(payload) {
  return request("/jobs/tasks/load-history", {
    method: "POST",
    body: payload,
  });
}

export function createLoadDefaultPoolTask(payload) {
  return request("/jobs/tasks/load-default-pool", {
    method: "POST",
    body: payload,
  });
}

export function createRefreshStockUniverseTask() {
  return request("/jobs/tasks/refresh-stock-universe", {
    method: "POST",
  });
}

export function getTasks({ limit = 20 } = {}) {
  return request("/jobs/tasks", {
    query: { limit },
  });
}

export function getTask(taskId) {
  return request(`/jobs/tasks/${taskId}`);
}

export function queryFactors(params = {}) {
  return request("/query/factors", { query: params });
}

export function querySignals(params = {}) {
  return request("/query/signals", { query: params });
}

export function queryDaily(params = {}) {
  return request("/query/daily", { query: params });
}

export function runSqlQuery(payload) {
  return request("/query/sql", {
    method: "POST",
    body: payload,
  });
}
