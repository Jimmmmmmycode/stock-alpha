import { startTransition, useDeferredValue, useEffect, useRef, useState } from "react";
import {
  createLoadDefaultPoolTask,
  createLoadHistoryTask,
  createRefreshStockUniverseTask,
  getBacktest,
  getHealth,
  getSignalsByDate,
  getSignalsToday,
  getStockDaily,
  getStockUniverse,
  getStocks,
  getTask,
  getTasks,
  queryFactors,
  runSqlQuery,
} from "./api";

const STRATEGIES = ["breakout", "trend"];
const TASK_TYPE_LABELS = {
  init_clickhouse: "初始化 ClickHouse",
  load_history: "历史数据导入",
  load_default_pool: "默认股票池导入",
  refresh_stock_universe: "刷新股票清单",
};

function formatNumber(value, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "--";
  }
  return Number(value).toLocaleString("zh-CN", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function formatPercent(value, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "--";
  }
  return `${(Number(value) * 100).toFixed(digits)}%`;
}

function formatSignedPercent(value, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "--";
  }
  const numberValue = Number(value) * 100;
  const prefix = numberValue > 0 ? "+" : "";
  return `${prefix}${numberValue.toFixed(digits)}%`;
}

function formatDate(value) {
  if (!value) {
    return "--";
  }
  return String(value).slice(0, 10);
}

function formatDateTime(value) {
  if (!value) {
    return "--";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return String(value).replace("T", " ").slice(0, 19);
  }
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(date);
}

function formatDurationSeconds(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "--";
  }
  const seconds = Number(value);
  if (seconds < 60) {
    return `${seconds < 10 ? seconds.toFixed(1) : Math.round(seconds)}s`;
  }
  const minutes = Math.floor(seconds / 60);
  const remainSeconds = Math.round(seconds % 60);
  return `${minutes}m ${remainSeconds}s`;
}

function formatTaskType(taskType) {
  return TASK_TYPE_LABELS[taskType] || taskType || "--";
}

function parseSymbolList(value) {
  return Array.from(
    new Set(
      String(value || "")
        .split(",")
        .map((item) => item.trim())
        .filter(Boolean),
    ),
  );
}

function getToneFromNumber(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "slate";
  }
  if (Number(value) > 0) {
    return "teal";
  }
  if (Number(value) < 0) {
    return "rose";
  }
  return "slate";
}

function getTaskTone(status) {
  if (status === "success") {
    return "success";
  }
  if (status === "failed") {
    return "failed";
  }
  if (status === "running") {
    return "running";
  }
  return "queued";
}

function calcMovingAverage(rows, period) {
  return rows.map((_, index) => {
    if (index + 1 < period) {
      return null;
    }
    const windowRows = rows.slice(index + 1 - period, index + 1);
    const sum = windowRows.reduce((acc, item) => acc + Number(item.close || 0), 0);
    return sum / period;
  });
}

function buildChartSeries(rows) {
  if (!rows.length) {
    return [];
  }
  const ma20 = calcMovingAverage(rows, 20);
  const ma60 = calcMovingAverage(rows, 60);
  return rows.map((row, index) => ({
    ...row,
    close: Number(row.close),
    high: Number(row.high),
    low: Number(row.low),
    volume: Number(row.volume),
    ma20: ma20[index],
    ma60: ma60[index],
  }));
}

function buildPath(values, width, height, min, max) {
  const validValues = values.filter((item) => item !== null && item !== undefined);
  if (!validValues.length || max === min) {
    return "";
  }
  return values
    .map((value, index) => {
      if (value === null || value === undefined) {
        return null;
      }
      const x = (index / Math.max(values.length - 1, 1)) * width;
      const y = height - ((value - min) / (max - min)) * height;
      return `${index === 0 || values[index - 1] === null ? "M" : "L"}${x.toFixed(2)},${y.toFixed(2)}`;
    })
    .filter(Boolean)
    .join(" ");
}

function StockChart({ rows }) {
  if (!rows.length) {
    return <div className="empty-state">先选择一只股票，再查看走势和量能。</div>;
  }

  const priceWidth = 840;
  const priceHeight = 280;
  const volumeHeight = 96;
  const lows = rows.map((item) => item.low);
  const highs = rows.map((item) => item.high);
  const priceMin = Math.min(...lows);
  const priceMax = Math.max(...highs);
  const volumeMax = Math.max(...rows.map((item) => item.volume), 1);
  const closePath = buildPath(rows.map((item) => item.close), priceWidth, priceHeight, priceMin, priceMax);
  const ma20Path = buildPath(rows.map((item) => item.ma20), priceWidth, priceHeight, priceMin, priceMax);
  const ma60Path = buildPath(rows.map((item) => item.ma60), priceWidth, priceHeight, priceMin, priceMax);

  return (
    <div className="chart-shell">
      <svg viewBox={`0 0 ${priceWidth} ${priceHeight + volumeHeight + 40}`} className="stock-chart" role="img">
        <defs>
          <linearGradient id="closeGradient" x1="0%" x2="0%" y1="0%" y2="100%">
            <stop offset="0%" stopColor="rgba(11, 159, 140, 0.40)" />
            <stop offset="100%" stopColor="rgba(11, 159, 140, 0.02)" />
          </linearGradient>
        </defs>
        {[0.2, 0.4, 0.6, 0.8].map((ratio) => (
          <line
            key={ratio}
            x1="0"
            y1={priceHeight * ratio}
            x2={priceWidth}
            y2={priceHeight * ratio}
            className="chart-grid"
          />
        ))}
        <path d={`${closePath} L${priceWidth},${priceHeight} L0,${priceHeight} Z`} fill="url(#closeGradient)" />
        <path d={closePath} className="chart-close-line" />
        <path d={ma20Path} className="chart-ma20-line" />
        <path d={ma60Path} className="chart-ma60-line" />
        {rows.map((item, index) => {
          const x = (index / Math.max(rows.length - 1, 1)) * priceWidth;
          const barWidth = Math.max(priceWidth / Math.max(rows.length, 1) - 1.5, 1.5);
          const barHeight = (item.volume / volumeMax) * volumeHeight;
          return (
            <rect
              key={`${item.trade_date}-${index}`}
              x={x}
              y={priceHeight + 20 + volumeHeight - barHeight}
              width={barWidth}
              height={barHeight}
              className={item.close >= rows[Math.max(index - 1, 0)].close ? "chart-volume-up" : "chart-volume-down"}
            />
          );
        })}
      </svg>
      <div className="chart-legend">
        <span><i className="legend-chip legend-close" /> 收盘价</span>
        <span><i className="legend-chip legend-ma20" /> MA20</span>
        <span><i className="legend-chip legend-ma60" /> MA60</span>
        <span><i className="legend-chip legend-volume" /> 成交量</span>
      </div>
    </div>
  );
}

function SectionCard({ eyebrow, title, actions, children, className = "" }) {
  return (
    <section className={`section-card ${className}`.trim()}>
      <div className="section-head">
        <div>
          <p className="eyebrow">{eyebrow}</p>
          <h2>{title}</h2>
        </div>
        {actions ? <div className="section-actions">{actions}</div> : null}
      </div>
      {children}
    </section>
  );
}

function MetricCard({ label, value, helper, tone = "teal" }) {
  return (
    <div className={`metric-card tone-${tone}`}>
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{helper}</small>
    </div>
  );
}

function RibbonStat({ label, value, detail, tone = "slate" }) {
  return (
    <div className={`ribbon-stat tone-${tone}`}>
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{detail}</small>
    </div>
  );
}

function SignalPill({ strategy }) {
  return <span className={`signal-pill ${strategy}`}>{strategy}</span>;
}

function TaskStatusPill({ status }) {
  return <span className={`status-pill ${getTaskTone(status)}`}>{status || "--"}</span>;
}

export default function App() {
  const taskStatusRef = useRef(new Map());
  const [health, setHealth] = useState(null);
  const [stocks, setStocks] = useState([]);
  const [selectedSymbol, setSelectedSymbol] = useState("");
  const [stockRows, setStockRows] = useState([]);
  const [signals, setSignals] = useState([]);
  const [signalsTradeDate, setSignalsTradeDate] = useState("");
  const [stockSearch, setStockSearch] = useState("");
  const [marketFilter, setMarketFilter] = useState("");
  const [strategyFilter, setStrategyFilter] = useState("");
  const [signalDateInput, setSignalDateInput] = useState("");
  const [backtests, setBacktests] = useState({});
  const [selectedBacktest, setSelectedBacktest] = useState("breakout");
  const [updatePayload, setUpdatePayload] = useState({
    symbols: "",
    start_date: "",
    end_date: "",
    full_reload: false,
    refresh_stock_info: false,
  });
  const [stockUniverseQuery, setStockUniverseQuery] = useState({
    keyword: "",
    market: "",
    page: 1,
    pageSize: 24,
  });
  const [stockUniverseResult, setStockUniverseResult] = useState({
    count: 0,
    total: 0,
    limit: 24,
    offset: 0,
    updated_at: "",
    items: [],
  });
  const [selectedImportStocks, setSelectedImportStocks] = useState([]);
  const [taskHistory, setTaskHistory] = useState([]);
  const [selectedTaskId, setSelectedTaskId] = useState("");
  const [selectedTaskDetail, setSelectedTaskDetail] = useState(null);
  const [factorQuery, setFactorQuery] = useState({
    trade_date: "",
    market: "",
    min_return_1d: "",
    max_volatility_20: "",
    min_volume_ratio: "",
    close_above_ma20: true,
    ma20_above_ma60: true,
    breakout_ready: false,
    limit: 50,
  });
  const [factorQueryResult, setFactorQueryResult] = useState({ count: 0, total: 0, items: [] });
  const [sqlQueryText, setSqlQueryText] = useState(
    "SELECT trade_date, symbol, close, volume, return_1d\nFROM stock_factor_daily\nWHERE trade_date >= today() - 30\nORDER BY trade_date DESC, symbol\nLIMIT 50",
  );
  const [sqlResult, setSqlResult] = useState({ columns: [], count: 0, items: [] });
  const [loading, setLoading] = useState({
    dashboard: true,
    daily: false,
    signals: false,
    update: false,
    stockUniverse: false,
    refreshUniverse: false,
    tasks: false,
    factorQuery: false,
    sql: false,
  });
  const [error, setError] = useState("");

  const deferredSearch = useDeferredValue(stockSearch);
  const deferredUniverseKeyword = useDeferredValue(stockUniverseQuery.keyword);
  const filteredStocks = stocks.filter((item) => {
    if (!deferredSearch.trim()) {
      return true;
    }
    const text = `${item.symbol} ${item.name} ${item.market}`.toLowerCase();
    return text.includes(deferredSearch.trim().toLowerCase());
  });

  const chartRows = buildChartSeries(stockRows);
  const latestRow = chartRows[chartRows.length - 1];
  const previousRow = chartRows[chartRows.length - 2];
  const latestReturn = latestRow && previousRow ? latestRow.close / previousRow.close - 1 : null;
  const volume20 =
    chartRows.length >= 20
      ? chartRows.slice(-20).reduce((acc, item) => acc + item.volume, 0) / 20
      : null;
  const high60 =
    chartRows.length >= 60
      ? Math.max(...chartRows.slice(-60).map((item) => item.high))
      : null;
  const selectedImportSymbols = parseSymbolList(updatePayload.symbols);
  const selectedImportSymbolSet = new Set(selectedImportSymbols);
  const selectedImportDisplayStocks = selectedImportSymbols.map((symbol) => {
    const selectedStock =
      selectedImportStocks.find((item) => item.symbol === symbol) ||
      stockUniverseResult.items.find((item) => item.symbol === symbol) ||
      stocks.find((item) => item.symbol === symbol);
    return selectedStock || { symbol, name: "", market: "", industry: "" };
  });

  useEffect(() => {
    void loadDashboard();
  }, [marketFilter]);

  useEffect(() => {
    if (!selectedSymbol) {
      return;
    }
    void loadDaily(selectedSymbol);
  }, [selectedSymbol]);

  useEffect(() => {
    void loadFactorQuery();
  }, []);

  useEffect(() => {
    void loadStockUniverse();
  }, [stockUniverseQuery.market, stockUniverseQuery.page, stockUniverseQuery.pageSize, deferredUniverseKeyword]);

  useEffect(() => {
    void loadTaskHistory();
    const intervalId = window.setInterval(() => {
      void loadTaskHistory({ silent: true });
    }, 4000);
    return () => window.clearInterval(intervalId);
  }, [selectedTaskId]);

  useEffect(() => {
    if (!selectedTaskId) {
      return;
    }
    void loadTaskDetail(selectedTaskId);
    const intervalId = window.setInterval(() => {
      void loadTaskDetail(selectedTaskId);
    }, 2000);
    return () => window.clearInterval(intervalId);
  }, [selectedTaskId]);

  useEffect(() => {
    if (!selectedTaskDetail?.task_id) {
      return;
    }
    const previousStatus = taskStatusRef.current.get(selectedTaskDetail.task_id);
    taskStatusRef.current.set(selectedTaskDetail.task_id, selectedTaskDetail.status);
    if (previousStatus && previousStatus !== selectedTaskDetail.status && selectedTaskDetail.status === "success") {
      void loadDashboard();
      void loadStockUniverse({ silent: true });
      if (selectedSymbol) {
        void loadDaily(selectedSymbol);
      }
    }
  }, [selectedTaskDetail?.task_id, selectedTaskDetail?.status, selectedSymbol]);

  async function loadDashboard() {
    setError("");
    setLoading((current) => ({ ...current, dashboard: true }));
    try {
      const [healthData, stockData, signalData, breakoutData, trendData] = await Promise.all([
        getHealth(),
        getStocks({ market: marketFilter || undefined, limit: 800 }),
        getSignalsToday({ strategy_name: strategyFilter || undefined, limit: 200 }),
        getBacktest("breakout"),
        getBacktest("trend"),
      ]);

      startTransition(() => {
        setHealth(healthData);
        setStocks(stockData.items || []);
        setSignals(signalData.items || []);
        setSignalsTradeDate(signalData.trade_date || "");
        setBacktests({
          breakout: breakoutData,
          trend: trendData,
        });

        if (!selectedSymbol) {
          const preferredSymbol = signalData.items?.[0]?.symbol || stockData.items?.[0]?.symbol || "";
          setSelectedSymbol(preferredSymbol);
        } else if (!stockData.items?.some((item) => item.symbol === selectedSymbol)) {
          setSelectedSymbol(stockData.items?.[0]?.symbol || "");
        }
      });
    } catch (fetchError) {
      setError(fetchError.message);
    } finally {
      setLoading((current) => ({ ...current, dashboard: false }));
    }
  }

  async function loadDaily(symbol) {
    setLoading((current) => ({ ...current, daily: true }));
    try {
      const dailyData = await getStockDaily(symbol, { limit: 240 });
      setStockRows(dailyData.items || []);
    } catch (fetchError) {
      setError(fetchError.message);
    } finally {
      setLoading((current) => ({ ...current, daily: false }));
    }
  }

  async function loadSignals(dateMode = "today") {
    setLoading((current) => ({ ...current, signals: true }));
    setError("");
    try {
      const signalData =
        dateMode === "today" || !signalDateInput
          ? await getSignalsToday({ strategy_name: strategyFilter || undefined, limit: 200 })
          : await getSignalsByDate(signalDateInput, {
              strategy_name: strategyFilter || undefined,
              limit: 200,
            });

      setSignals(signalData.items || []);
      setSignalsTradeDate(signalData.trade_date || "");
      if (signalData.items?.[0]?.symbol) {
        setSelectedSymbol(signalData.items[0].symbol);
      }
    } catch (fetchError) {
      setError(fetchError.message);
    } finally {
      setLoading((current) => ({ ...current, signals: false }));
    }
  }

  async function loadStockUniverse({ silent = false } = {}) {
    if (!silent) {
      setLoading((current) => ({ ...current, stockUniverse: true }));
    }
    try {
      const result = await getStockUniverse({
        market: stockUniverseQuery.market || undefined,
        keyword: deferredUniverseKeyword || undefined,
        limit: stockUniverseQuery.pageSize,
        offset: (stockUniverseQuery.page - 1) * stockUniverseQuery.pageSize,
      });
      const totalPages = Math.max(1, Math.ceil((result.total || 0) / stockUniverseQuery.pageSize));
      if (stockUniverseQuery.page > totalPages) {
        setStockUniverseQuery((current) => ({
          ...current,
          page: totalPages,
        }));
        return;
      }
      setStockUniverseResult(result);
    } catch (fetchError) {
      setError(fetchError.message);
    } finally {
      if (!silent) {
        setLoading((current) => ({ ...current, stockUniverse: false }));
      }
    }
  }

  function syncSelectedStocksToPayload(stocksSelection) {
    const nextSymbols = stocksSelection.map((item) => item.symbol);
    setSelectedImportStocks(stocksSelection);
    setUpdatePayload((current) => ({
      ...current,
      symbols: nextSymbols.join(","),
    }));
  }

  function toggleUniverseStock(stock) {
    const existingMap = new Map(selectedImportDisplayStocks.map((item) => [item.symbol, item]));
    if (existingMap.has(stock.symbol)) {
      existingMap.delete(stock.symbol);
    } else {
      existingMap.set(stock.symbol, stock);
    }
    syncSelectedStocksToPayload(Array.from(existingMap.values()));
  }

  function selectCurrentUniversePage() {
    const mergedMap = new Map(selectedImportDisplayStocks.map((item) => [item.symbol, item]));
    stockUniverseResult.items.forEach((item) => {
      mergedMap.set(item.symbol, item);
    });
    syncSelectedStocksToPayload(Array.from(mergedMap.values()));
  }

  function clearSelectedUniverseStocks() {
    setSelectedImportStocks([]);
    setUpdatePayload((current) => ({
      ...current,
      symbols: "",
    }));
  }

  async function handleRefreshStockUniverse() {
    await createTaskAndTrack(() => createRefreshStockUniverseTask(), "refreshUniverse");
  }

  async function loadTaskHistory({ silent = false } = {}) {
    if (!silent) {
      setLoading((current) => ({ ...current, tasks: true }));
    }
    try {
      const historyData = await getTasks({ limit: 16 });
      const items = historyData.items || [];
      setTaskHistory(items);

      if (!selectedTaskId && items[0]?.task_id) {
        setSelectedTaskId(items[0].task_id);
        setSelectedTaskDetail(items[0]);
      } else if (selectedTaskId) {
        const activeTask = items.find((item) => item.task_id === selectedTaskId);
        if (activeTask) {
          setSelectedTaskDetail((current) => {
            if (
              current &&
              current.task_id === activeTask.task_id &&
              current.status === activeTask.status &&
              current.progress_percent === activeTask.progress_percent &&
              current.progress_message === activeTask.progress_message
            ) {
              return current;
            }
            return activeTask;
          });
        }
      }
    } catch (fetchError) {
      setError(fetchError.message);
    } finally {
      if (!silent) {
        setLoading((current) => ({ ...current, tasks: false }));
      }
    }
  }

  async function loadTaskDetail(taskId) {
    try {
      const taskData = await getTask(taskId);
      setSelectedTaskDetail(taskData);
    } catch (fetchError) {
      setError(fetchError.message);
    }
  }

  async function createTaskAndTrack(createTaskRequest, loadingKey) {
    setLoading((current) => ({ ...current, [loadingKey]: true }));
    setError("");
    try {
      const task = await createTaskRequest();
      taskStatusRef.current.set(task.task_id, task.status);
      setSelectedTaskId(task.task_id);
      setSelectedTaskDetail(task);
      await loadTaskHistory({ silent: true });
    } catch (fetchError) {
      setError(fetchError.message);
    } finally {
      setLoading((current) => ({ ...current, [loadingKey]: false }));
    }
  }

  function buildHistoryPayload() {
    return {
      symbols: updatePayload.symbols
        .split(",")
        .map((item) => item.trim())
        .filter(Boolean),
      start_date: updatePayload.start_date || null,
      end_date: updatePayload.end_date || null,
      full_reload: updatePayload.full_reload,
      refresh_stock_info: updatePayload.refresh_stock_info,
    };
  }

  async function submitUpdateDaily(event) {
    event.preventDefault();
    const payload = buildHistoryPayload();
    if (!payload.symbols.length) {
      setError("请先从股票清单中选择至少一只股票，或使用默认股票池按钮。");
      return;
    }
    await createTaskAndTrack(() => createLoadHistoryTask(payload), "update");
  }

  async function handleLoadDefaultPool() {
    setSelectedImportStocks([]);
    await createTaskAndTrack(
      () =>
        createLoadDefaultPoolTask({
          start_date: updatePayload.start_date || null,
          end_date: updatePayload.end_date || null,
          full_reload: updatePayload.full_reload,
          refresh_stock_info: updatePayload.refresh_stock_info,
        }),
      "update",
    );
  }

  async function loadFactorQuery(event) {
    if (event) {
      event.preventDefault();
    }
    setLoading((current) => ({ ...current, factorQuery: true }));
    setError("");
    try {
      const result = await queryFactors({
        trade_date: factorQuery.trade_date || undefined,
        market: factorQuery.market || undefined,
        min_return_1d: factorQuery.min_return_1d || undefined,
        max_volatility_20: factorQuery.max_volatility_20 || undefined,
        min_volume_ratio: factorQuery.min_volume_ratio || undefined,
        close_above_ma20: factorQuery.close_above_ma20,
        ma20_above_ma60: factorQuery.ma20_above_ma60,
        breakout_ready: factorQuery.breakout_ready,
        limit: factorQuery.limit,
        order_by: "return_1d",
        order_dir: "desc",
      });
      setFactorQueryResult(result);
      if (result.items?.[0]?.symbol) {
        setSelectedSymbol(result.items[0].symbol);
      }
    } catch (fetchError) {
      setError(fetchError.message);
    } finally {
      setLoading((current) => ({ ...current, factorQuery: false }));
    }
  }

  async function submitSqlQuery(event) {
    event.preventDefault();
    setLoading((current) => ({ ...current, sql: true }));
    setError("");
    try {
      const result = await runSqlQuery({
        sql: sqlQueryText,
        limit: 200,
      });
      setSqlResult(result);
    } catch (fetchError) {
      setError(fetchError.message);
    } finally {
      setLoading((current) => ({ ...current, sql: false }));
    }
  }

  const stockMeta = stocks.find((item) => item.symbol === selectedSymbol);
  const activeBacktest = backtests[selectedBacktest];
  const latestDateLabel = formatDate(signalsTradeDate || latestRow?.trade_date);
  const currentDateLabel = new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "long",
    day: "numeric",
    weekday: "short",
  }).format(new Date());
  const selectedSecurityLabel = stockMeta
    ? `${stockMeta.symbol}${stockMeta.name ? ` · ${stockMeta.name}` : ""}`
    : "选择一只股票";
  const selectedSecurityMeta = [stockMeta?.market, stockMeta?.industry].filter(Boolean).join(" / ") || "已入库股票池";
  const selectedReturnTone = getToneFromNumber(latestReturn);
  const healthTone = health?.status === "ok" ? "teal" : "rose";
  const topSignal = signals[0];
  const activeTaskProgress = Math.max(0, Math.min(100, Number(selectedTaskDetail?.progress_percent || 0)));
  const runningTaskCount = taskHistory.filter((item) => item.status === "queued" || item.status === "running").length;
  const completedTaskCount = taskHistory.filter((item) => item.status === "success").length;
  const stockUniversePageCount = Math.max(1, Math.ceil((stockUniverseResult.total || 0) / stockUniverseQuery.pageSize));

  return (
    <div className="app-shell">
      <div className="background-orb orb-left" />
      <div className="background-orb orb-right" />
      <div className="background-grid" />

      <header className="masthead">
        <div className="masthead-copy">
          <p className="eyebrow">Stock Alpha Research Terminal</p>
          <h1>更克制，也更像真正的投研界面。</h1>
          <p className="hero-copy">
            把 A 股日线、信号、因子筛选、回测和 ClickHouse 查询收敛到一套有金融质感的研究终端里。
          </p>
          <div className="hero-meta">
            <span>{currentDateLabel}</span>
            <span>最新信号日 {latestDateLabel}</span>
            <span>{stocks.length} 只已入库股票</span>
          </div>
        </div>
        <div className="masthead-actions">
          <div className="action-cluster">
            <button className="button primary" onClick={() => void loadDashboard()}>
              {loading.dashboard ? "同步中..." : "刷新市场数据"}
            </button>
            <a className="button ghost" href="/docs" target="_blank" rel="noreferrer">
              API 文档
            </a>
          </div>
          <div className="masthead-quote">
            <span>当前聚焦</span>
            <strong>{selectedSecurityLabel}</strong>
            <small>{selectedSecurityMeta}</small>
          </div>
        </div>
      </header>

      {error ? <div className="banner error">{error}</div> : null}

      <section className="ribbon-board">
        <RibbonStat
          label="服务状态"
          value={health?.status || (loading.dashboard ? "加载中" : "--")}
          detail={`数据库 ${health?.database || "--"}`}
          tone={healthTone}
        />
        <RibbonStat
          label="信号监控"
          value={signals.length}
          detail={`交易日 ${latestDateLabel}`}
          tone="amber"
        />
        <RibbonStat
          label="已入库"
          value={stocks.length}
          detail={`市场 ${marketFilter || "全部"}`}
          tone="slate"
        />
        <RibbonStat
          label="调度器"
          value={health?.scheduler_enabled ? "运行中" : "手动模式"}
          detail="日常更新"
          tone="teal"
        />
      </section>

      <main className="primary-grid">
        <SectionCard
          eyebrow="Coverage"
          title="股票覆盖面板"
          className="coverage-panel"
          actions={
            <div className="inline-actions">
              <select value={marketFilter} onChange={(event) => setMarketFilter(event.target.value)}>
                <option value="">全部市场</option>
                <option value="SH">上交所</option>
                <option value="SZ">深交所</option>
                <option value="BJ">北交所</option>
              </select>
            </div>
          }
        >
          <div className="panel-caption">
            <span>这里只显示已经导入 ClickHouse 日线数据的股票。</span>
            <strong>{filteredStocks.length} matches</strong>
          </div>
          <div className="control-stack compact-gap">
            <input
              className="text-input"
              placeholder="搜索代码 / 名称"
              value={stockSearch}
              onChange={(event) => setStockSearch(event.target.value)}
            />
            <div className="stock-list">
              {filteredStocks.slice(0, 120).map((stock) => (
                <button
                  key={stock.symbol}
                  className={`stock-row ${selectedSymbol === stock.symbol ? "active" : ""}`}
                  onClick={() => setSelectedSymbol(stock.symbol)}
                >
                  <div>
                    <strong>{stock.symbol}</strong>
                    <span>{stock.name || "未命名股票"}</span>
                  </div>
                  <em>{stock.market}</em>
                </button>
              ))}
              {!filteredStocks.length ? <div className="empty-state">当前还没有已导入股票，先在下方任务中心选择股票并提交导入。</div> : null}
            </div>
          </div>
        </SectionCard>

        <SectionCard
          eyebrow="Security Focus"
          title="个股研究视图"
          className="focus-panel"
          actions={
            <div className="inline-actions">
              <button className="button ghost compact" onClick={() => selectedSymbol && void loadDaily(selectedSymbol)}>
                {loading.daily ? "加载中..." : "刷新个股"}
              </button>
            </div>
          }
        >
          <div className="security-headline">
            <div>
              <h3>{selectedSecurityLabel}</h3>
              <p>{selectedSecurityMeta}</p>
            </div>
            <div className={`quote-flash ${selectedReturnTone}`}>
              <span>当日变化</span>
              <strong>{formatSignedPercent(latestReturn)}</strong>
            </div>
          </div>
          <div className="chart-kpis refined">
            <MetricCard label="最新收盘" value={formatNumber(latestRow?.close)} helper={formatDate(latestRow?.trade_date)} tone="teal" />
            <MetricCard label="1日涨跌" value={formatSignedPercent(latestReturn)} helper="基于最近两日收盘" tone={selectedReturnTone} />
            <MetricCard label="20日均量" value={formatNumber(volume20, 0)} helper="量能趋势" tone="amber" />
            <MetricCard label="60日高点" value={formatNumber(high60)} helper="近60交易日最高价" tone="slate" />
          </div>
          <StockChart rows={chartRows} />
          <div className="table-shell">
            <table>
              <thead>
                <tr>
                  <th>日期</th>
                  <th>开盘</th>
                  <th>最高</th>
                  <th>最低</th>
                  <th>收盘</th>
                  <th>成交量</th>
                </tr>
              </thead>
              <tbody>
                {chartRows.slice(-8).reverse().map((row) => (
                  <tr key={row.trade_date}>
                    <td>{formatDate(row.trade_date)}</td>
                    <td>{formatNumber(row.open)}</td>
                    <td>{formatNumber(row.high)}</td>
                    <td>{formatNumber(row.low)}</td>
                    <td>{formatNumber(row.close)}</td>
                    <td>{formatNumber(row.volume, 0)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </SectionCard>

        <SectionCard
          eyebrow="Signal Journal"
          title="信号台"
          className="signals-panel refined-panel"
          actions={
            <div className="inline-actions wrap">
              <input
                className="text-input compact"
                type="date"
                value={signalDateInput}
                onChange={(event) => setSignalDateInput(event.target.value)}
              />
              <select value={strategyFilter} onChange={(event) => setStrategyFilter(event.target.value)}>
                <option value="">全部策略</option>
                <option value="breakout">breakout</option>
                <option value="trend">trend</option>
              </select>
              <button className="button ghost compact" onClick={() => void loadSignals("date")}>
                {loading.signals ? "查询中..." : "查询日期"}
              </button>
              <button className="button ghost compact" onClick={() => void loadSignals("today")}>
                今天信号
              </button>
            </div>
          }
        >
          <div className="signals-meta">
            <span>当前交易日: {signalsTradeDate || "--"}</span>
            <span>信号数: {signals.length}</span>
          </div>
          {topSignal ? (
            <div className="lead-signal">
              <div>
                <span>最高优先级</span>
                <strong>{topSignal.symbol}</strong>
              </div>
              <div>
                <SignalPill strategy={topSignal.strategy_name} />
                <small>评分 {formatNumber(topSignal.score, 2)}</small>
              </div>
            </div>
          ) : null}
          <div className="signal-list">
            {signals.map((item) => (
              <button
                key={`${item.trade_date}-${item.symbol}-${item.strategy_name}`}
                className="signal-card"
                onClick={() => setSelectedSymbol(item.symbol)}
              >
                <div className="signal-card-head">
                  <strong>{item.symbol}</strong>
                  <SignalPill strategy={item.strategy_name} />
                </div>
                <p>{item.reason}</p>
                <div className="signal-card-foot">
                  <span>{formatDate(item.trade_date)}</span>
                  <span>评分 {formatNumber(item.score, 2)}</span>
                </div>
              </button>
            ))}
            {!signals.length ? <div className="empty-state">当前日期和策略下没有信号。</div> : null}
          </div>
        </SectionCard>
      </main>

      <section className="secondary-grid">
        <SectionCard eyebrow="Strategy Ledger" title="策略回测快照" className="backtest-panel refined-panel">
          <div className="backtest-switch">
            {STRATEGIES.map((strategy) => (
              <button
                key={strategy}
                className={`switch-chip ${selectedBacktest === strategy ? "active" : ""}`}
                onClick={() => setSelectedBacktest(strategy)}
              >
                {strategy}
              </button>
            ))}
          </div>
          {activeBacktest ? (
            <>
              <div className="chart-kpis">
                <MetricCard label="信号样本" value={activeBacktest.signal_count} helper={selectedBacktest} tone="teal" />
                <MetricCard
                  label="5日胜率"
                  value={formatPercent(activeBacktest.horizons?.["5d"]?.win_rate)}
                  helper={`平均收益 ${formatPercent(activeBacktest.horizons?.["5d"]?.average_return)}`}
                  tone="amber"
                />
                <MetricCard
                  label="10日胜率"
                  value={formatPercent(activeBacktest.horizons?.["10d"]?.win_rate)}
                  helper={`平均收益 ${formatPercent(activeBacktest.horizons?.["10d"]?.average_return)}`}
                  tone="rose"
                />
                <MetricCard
                  label="20日最大亏损"
                  value={formatPercent(activeBacktest.horizons?.["20d"]?.max_loss)}
                  helper={`胜率 ${formatPercent(activeBacktest.horizons?.["20d"]?.win_rate)}`}
                  tone="slate"
                />
              </div>
              <div className="table-shell">
                <table>
                  <thead>
                    <tr>
                      <th>日期</th>
                      <th>代码</th>
                      <th>评分</th>
                      <th>5日</th>
                      <th>10日</th>
                      <th>20日</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(activeBacktest.samples || []).slice(0, 12).map((sample, index) => (
                      <tr key={`${sample.trade_date}-${sample.symbol}-${index}`}>
                        <td>{formatDate(sample.trade_date)}</td>
                        <td>{sample.symbol}</td>
                        <td>{formatNumber(sample.score, 2)}</td>
                        <td>{formatPercent(sample.return_5d)}</td>
                        <td>{formatPercent(sample.return_10d)}</td>
                        <td>{formatPercent(sample.return_20d)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          ) : (
            <div className="empty-state">回测数据加载中。</div>
          )}
        </SectionCard>

        <SectionCard eyebrow="Factor Screener" title="高级因子筛选" className="screener-panel refined-panel">
          <form className="job-form" onSubmit={loadFactorQuery}>
            <div className="form-grid form-grid-3">
              <label>
                交易日
                <input
                  className="text-input"
                  type="date"
                  value={factorQuery.trade_date}
                  onChange={(event) => setFactorQuery((current) => ({ ...current, trade_date: event.target.value }))}
                />
              </label>
              <label>
                市场
                <select
                  value={factorQuery.market}
                  onChange={(event) => setFactorQuery((current) => ({ ...current, market: event.target.value }))}
                >
                  <option value="">全部</option>
                  <option value="SH">SH</option>
                  <option value="SZ">SZ</option>
                  <option value="BJ">BJ</option>
                </select>
              </label>
              <label>
                返回行数
                <input
                  className="text-input"
                  type="number"
                  min="1"
                  max="200"
                  value={factorQuery.limit}
                  onChange={(event) => setFactorQuery((current) => ({ ...current, limit: Number(event.target.value || 50) }))}
                />
              </label>
            </div>
            <div className="form-grid form-grid-3">
              <label>
                最小 1 日收益率
                <input
                  className="text-input"
                  type="number"
                  step="0.001"
                  value={factorQuery.min_return_1d}
                  onChange={(event) => setFactorQuery((current) => ({ ...current, min_return_1d: event.target.value }))}
                />
              </label>
              <label>
                最大 20 日波动率
                <input
                  className="text-input"
                  type="number"
                  step="0.001"
                  value={factorQuery.max_volatility_20}
                  onChange={(event) => setFactorQuery((current) => ({ ...current, max_volatility_20: event.target.value }))}
                />
              </label>
              <label>
                最小量比
                <input
                  className="text-input"
                  type="number"
                  step="0.1"
                  value={factorQuery.min_volume_ratio}
                  onChange={(event) => setFactorQuery((current) => ({ ...current, min_volume_ratio: event.target.value }))}
                />
              </label>
            </div>
            <div className="checkbox-grid">
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={factorQuery.close_above_ma20}
                  onChange={(event) =>
                    setFactorQuery((current) => ({ ...current, close_above_ma20: event.target.checked }))
                  }
                />
                <span>收盘价高于 MA20</span>
              </label>
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={factorQuery.ma20_above_ma60}
                  onChange={(event) =>
                    setFactorQuery((current) => ({ ...current, ma20_above_ma60: event.target.checked }))
                  }
                />
                <span>MA20 高于 MA60</span>
              </label>
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={factorQuery.breakout_ready}
                  onChange={(event) =>
                    setFactorQuery((current) => ({ ...current, breakout_ready: event.target.checked }))
                  }
                />
                <span>满足放量突破条件</span>
              </label>
            </div>
            <button className="button primary" type="submit">
              {loading.factorQuery ? "查询中..." : "运行筛选"}
            </button>
          </form>

          <div className="signals-meta">
            <span>返回: {factorQueryResult.count}</span>
            <span>总匹配: {factorQueryResult.total}</span>
          </div>
          <div className="table-shell">
            <table>
              <thead>
                <tr>
                  <th>日期</th>
                  <th>代码</th>
                  <th>市场</th>
                  <th>收盘</th>
                  <th>收益率</th>
                  <th>波动率</th>
                  <th>量比</th>
                </tr>
              </thead>
              <tbody>
                {(factorQueryResult.items || []).map((item) => (
                  <tr
                    key={`${item.trade_date}-${item.symbol}`}
                    onClick={() => setSelectedSymbol(item.symbol)}
                    className="clickable-row"
                  >
                    <td>{formatDate(item.trade_date)}</td>
                    <td>{item.symbol}</td>
                    <td>{item.market || "--"}</td>
                    <td>{formatNumber(item.close)}</td>
                    <td>{formatSignedPercent(item.return_1d)}</td>
                    <td>{formatPercent(item.volatility_20)}</td>
                    <td>{formatNumber(item.volume_ratio, 2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </SectionCard>
      </section>

      <section className="operations-grid">
        <SectionCard eyebrow="Import Center" title="股票导入任务中心" className="job-panel refined-panel">
          <div className="universe-selector-shell">
            <div className="task-list-head">
              <div>
                <p className="eyebrow">Universe Cache</p>
                <h3>搜索并多选股票</h3>
              </div>
              <div className="inline-actions wrap">
                <span>本地缓存 {stockUniverseResult.total || 0} 只</span>
                <span>更新时间 {formatDateTime(stockUniverseResult.updated_at)}</span>
                <button className="button ghost compact" type="button" onClick={() => void handleLoadDefaultPool()}>
                  一键导入默认股票池
                </button>
                <button className="button ghost compact" type="button" onClick={() => void handleRefreshStockUniverse()}>
                  {loading.refreshUniverse ? "刷新中..." : "刷新最新股票清单"}
                </button>
              </div>
            </div>

            <div className="form-grid form-grid-3">
              <label>
                搜索代码 / 名称 / 行业
                <input
                  className="text-input"
                  placeholder="例如：600519 / 贵州茅台 / 银行"
                  value={stockUniverseQuery.keyword}
                  onChange={(event) =>
                    setStockUniverseQuery((current) => ({
                      ...current,
                      keyword: event.target.value,
                      page: 1,
                    }))
                  }
                />
              </label>
              <label>
                市场
                <select
                  value={stockUniverseQuery.market}
                  onChange={(event) =>
                    setStockUniverseQuery((current) => ({
                      ...current,
                      market: event.target.value,
                      page: 1,
                    }))
                  }
                >
                  <option value="">全部市场</option>
                  <option value="SH">上交所</option>
                  <option value="SZ">深交所</option>
                  <option value="BJ">北交所</option>
                </select>
              </label>
              <label>
                当前已选
                <div className="selector-stat">
                  <strong>{selectedImportSymbols.length}</strong>
                  <span>只股票待导入</span>
                </div>
              </label>
            </div>

            <div className="universe-selector-grid">
              <div className="universe-results">
                <div className="universe-results-head">
                  <span>搜索结果 {stockUniverseResult.count || 0} / {stockUniverseResult.total || 0}</span>
                  <div className="inline-actions wrap">
                    <button className="button ghost compact" type="button" onClick={() => selectCurrentUniversePage()}>
                      将当前页全部加入
                    </button>
                    <button className="button ghost compact" type="button" onClick={() => void loadStockUniverse()}>
                      {loading.stockUniverse ? "查询中..." : "刷新结果"}
                    </button>
                  </div>
                </div>
                <div className="universe-results-body">
                  {(stockUniverseResult.items || []).map((stock) => (
                    <button
                      key={stock.symbol}
                      className={`universe-row ${selectedImportSymbolSet.has(stock.symbol) ? "active" : ""}`}
                      type="button"
                      onClick={() => toggleUniverseStock(stock)}
                    >
                      <div className="universe-row-main">
                        <strong>{stock.symbol}</strong>
                        <span>{stock.name || "未命名股票"}</span>
                      </div>
                      <div className="universe-row-meta">
                        <em>{stock.market || "--"}</em>
                        <small>{stock.industry || "行业待补充"}</small>
                      </div>
                    </button>
                  ))}
                  {!stockUniverseResult.items?.length ? (
                    <div className="empty-state">
                      还没有股票清单结果。先刷新最新股票清单，或调整搜索条件。
                    </div>
                  ) : null}
                </div>
                <div className="pagination-strip">
                  <button
                    className="button ghost compact"
                    type="button"
                    disabled={stockUniverseQuery.page <= 1}
                    onClick={() =>
                      setStockUniverseQuery((current) => ({
                        ...current,
                        page: Math.max(1, current.page - 1),
                      }))
                    }
                  >
                    上一页
                  </button>
                  <span>第 {stockUniverseQuery.page} / {stockUniversePageCount} 页</span>
                  <button
                    className="button ghost compact"
                    type="button"
                    disabled={stockUniverseQuery.page >= stockUniversePageCount}
                    onClick={() =>
                      setStockUniverseQuery((current) => ({
                        ...current,
                        page: Math.min(stockUniversePageCount, current.page + 1),
                      }))
                    }
                  >
                    下一页
                  </button>
                </div>
              </div>

              <div className="universe-selection">
                <div className="universe-results-head">
                  <span>已选股票</span>
                  <button className="button ghost compact" type="button" onClick={() => clearSelectedUniverseStocks()}>
                    清空已选
                  </button>
                </div>
                <div className="selection-chip-list">
                  {selectedImportDisplayStocks.map((stock) => (
                    <button
                      key={stock.symbol}
                      className="selection-chip"
                      type="button"
                      onClick={() => toggleUniverseStock(stock)}
                    >
                      <strong>{stock.symbol}</strong>
                      <span>{stock.name || "已选股票"}</span>
                    </button>
                  ))}
                  {!selectedImportDisplayStocks.length ? (
                    <div className="empty-state">从左侧搜索结果中多选股票，系统会自动填充到导入任务里。</div>
                  ) : null}
                </div>
              </div>
            </div>
          </div>

          <form className="job-form" onSubmit={submitUpdateDaily}>
            <label>
              已选代码
              <input
                className="text-input"
                placeholder="000001,000333,600519"
                value={updatePayload.symbols}
                readOnly
              />
            </label>
            <div className="form-grid">
              <label>
                开始日期
                <input
                  className="text-input"
                  type="date"
                  value={updatePayload.start_date}
                  onChange={(event) => setUpdatePayload((current) => ({ ...current, start_date: event.target.value }))}
                />
              </label>
              <label>
                结束日期
                <input
                  className="text-input"
                  type="date"
                  value={updatePayload.end_date}
                  onChange={(event) => setUpdatePayload((current) => ({ ...current, end_date: event.target.value }))}
                />
              </label>
            </div>
            <label className="checkbox-row">
              <input
                type="checkbox"
                checked={updatePayload.full_reload}
                onChange={(event) => setUpdatePayload((current) => ({ ...current, full_reload: event.target.checked }))}
              />
              <span>全量重载该区间</span>
            </label>
            <label className="checkbox-row">
              <input
                type="checkbox"
                checked={updatePayload.refresh_stock_info}
                onChange={(event) =>
                  setUpdatePayload((current) => ({ ...current, refresh_stock_info: event.target.checked }))
                }
              />
              <span>同时刷新股票基础信息</span>
            </label>
            <button className="button primary" type="submit">
              {loading.update ? "提交中..." : "提交历史导入任务"}
            </button>
          </form>

          <div className="task-center-layout">
            <div className="task-list">
              <div className="task-list-head">
                <div>
                  <p className="eyebrow">Task Center</p>
                  <h3>最近执行历史</h3>
                </div>
                <div className="inline-actions wrap">
                  <span>{runningTaskCount} 个运行中</span>
                  <span>{completedTaskCount} 个已完成</span>
                  <button className="button ghost compact" type="button" onClick={() => void loadTaskHistory()}>
                    {loading.tasks ? "刷新中..." : "刷新历史"}
                  </button>
                </div>
              </div>
              <div className="task-list-body">
                {taskHistory.map((task) => (
                  <button
                    key={task.task_id}
                    className={`task-item ${selectedTaskId === task.task_id ? "active" : ""}`}
                    type="button"
                    onClick={() => setSelectedTaskId(task.task_id)}
                  >
                    <div className="task-item-head">
                      <div>
                        <strong>{formatTaskType(task.task_type)}</strong>
                        <span>{formatDateTime(task.created_at)}</span>
                      </div>
                      <TaskStatusPill status={task.status} />
                    </div>
                    <div className="task-progress" aria-label="task progress">
                      <div className="task-progress-bar">
                        <div
                          style={{
                            width: `${Number(task.progress_percent || 0) > 0 ? Math.max(4, Number(task.progress_percent || 0)) : 0}%`,
                          }}
                        />
                      </div>
                      <span>{formatNumber(task.progress_percent || 0, 0)}%</span>
                    </div>
                    <p>{task.progress_message || "等待任务更新..."}</p>
                    <div className="task-item-foot">
                      <span>{task.parameters?.symbols?.length ? `${task.parameters.symbols.length} 只股票` : "系统任务"}</span>
                      <span>耗时 {formatDurationSeconds(task.duration_seconds)}</span>
                    </div>
                  </button>
                ))}
                {!taskHistory.length ? <div className="empty-state">还没有任务历史，先发起一次初始化或导入。</div> : null}
              </div>
            </div>

            <div className="task-detail">
              <div className="task-list-head">
                <div>
                  <p className="eyebrow">Selected Task</p>
                  <h3>{formatTaskType(selectedTaskDetail?.task_type)}</h3>
                </div>
                {selectedTaskDetail ? <TaskStatusPill status={selectedTaskDetail.status} /> : null}
              </div>
              {selectedTaskDetail ? (
                <>
                  <div className="task-detail-grid">
                    <div className="metric-card tone-slate">
                      <span>进度</span>
                      <strong>{formatNumber(selectedTaskDetail.progress_percent || 0, 0)}%</strong>
                      <small>{selectedTaskDetail.progress_current || 0} / {selectedTaskDetail.progress_total || 0}</small>
                    </div>
                    <div className="metric-card tone-amber">
                      <span>耗时</span>
                      <strong>{formatDurationSeconds(selectedTaskDetail.duration_seconds)}</strong>
                      <small>从启动到当前状态</small>
                    </div>
                    <div className="metric-card tone-teal">
                      <span>创建时间</span>
                      <strong>{formatDate(selectedTaskDetail.created_at)}</strong>
                      <small>{formatDateTime(selectedTaskDetail.created_at)}</small>
                    </div>
                  </div>
                  <div className="task-progress active">
                    <div className="task-progress-bar">
                      <div style={{ width: `${activeTaskProgress > 0 ? Math.max(4, activeTaskProgress) : 0}%` }} />
                    </div>
                    <span>{selectedTaskDetail.progress_message || "等待任务更新..."}</span>
                  </div>
                  <div className="ops-meta-line">
                    <span>开始: {formatDateTime(selectedTaskDetail.started_at)}</span>
                    <span>结束: {formatDateTime(selectedTaskDetail.finished_at)}</span>
                    <span>ID: {selectedTaskDetail.task_id}</span>
                  </div>
                  {selectedTaskDetail.error_message ? (
                    <div className="banner error">任务失败：{selectedTaskDetail.error_message}</div>
                  ) : null}
                  <pre className="result-block">
                    {JSON.stringify(
                      {
                        parameters: selectedTaskDetail.parameters,
                        result: selectedTaskDetail.result,
                        error_message: selectedTaskDetail.error_message,
                      },
                      null,
                      2,
                    )}
                  </pre>
                </>
              ) : (
                <div className="empty-state">选择左侧任务，查看进度、耗时和返回结果。</div>
              )}
            </div>
          </div>
        </SectionCard>

        <SectionCard eyebrow="Workbench" title="ClickHouse 只读查询台" className="sql-panel refined-panel">
          <form className="job-form" onSubmit={submitSqlQuery}>
            <label>
              SQL
              <textarea
                className="sql-textarea"
                value={sqlQueryText}
                onChange={(event) => setSqlQueryText(event.target.value)}
              />
            </label>
            <button className="button primary" type="submit">
              {loading.sql ? "执行中..." : "执行只读 SQL"}
            </button>
          </form>
          <div className="hint-box">
            仅允许 `SELECT` 或 `WITH` 查询；系统会自动在外层追加 `LIMIT`，并阻止 `ALTER / DELETE / DROP` 等写操作。
          </div>
          <div className="signals-meta">
            <span>列数: {sqlResult.columns?.length || 0}</span>
            <span>返回: {sqlResult.count || 0}</span>
          </div>
          {sqlResult.columns?.length ? (
            <div className="table-shell">
              <table>
                <thead>
                  <tr>
                    {sqlResult.columns.map((column) => (
                      <th key={column}>{column}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {(sqlResult.items || []).map((row, index) => (
                    <tr key={index}>
                      {sqlResult.columns.map((column) => (
                        <td key={`${index}-${column}`}>{row[column] === null || row[column] === undefined ? "--" : String(row[column])}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="empty-state">还没有执行 SQL 查询。</div>
          )}
        </SectionCard>
      </section>
    </div>
  );
}
