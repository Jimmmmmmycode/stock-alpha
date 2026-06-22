# Stock Alpha

Stock Alpha 是一个面向个人散户的 A 股分析系统 MVP，基于 `FastAPI + ClickHouse Cloud + AkShare + pandas`，提供行情采集、因子计算、策略信号生成、API 查询和简单回测能力。

系统只做数据分析、选股和回测辅助，不实现自动交易。

## 功能概览

- 拉取 A 股历史日线行情
- 写入 ClickHouse Cloud
- 计算常用技术指标
- 生成每日策略信号
- 通过 FastAPI 提供查询接口
- 支持脚本化导入和定时更新
- 支持前端任务中心异步导入、进度跟踪和执行历史留存
- 支持刷新最新 A 股股票清单、本地搜索多选后提交导入任务

## 项目结构

```text
stock-alpha/
  app/
    main.py
    config.py
    api/
      common.py
      jobs.py
      query.py
      stocks.py
      signals.py
      backtest.py
    backtest/
      engine.py
    data/
      akshare_client.py
      loader.py
    db/
      clickhouse.py
      schema.sql
    factors/
      calculator.py
    jobs/
      admin.py
      daily_update.py
      task_center.py
    strategies/
      breakout.py
      trend.py
  scripts/
    init_clickhouse.py
    load_history.py
  frontend/
    package.json
    vite.config.js
    src/
      App.jsx
      api.js
      main.jsx
      styles.css
  tests/
  Dockerfile
  docker-compose.yml
  requirements.txt
  README.md
  .env.example
```

## 1. 创建 ClickHouse Cloud

以下步骤以 `2026-06-21` 可访问的 ClickHouse 官方文档为准：

1. 打开 ClickHouse Cloud 控制台：<https://console.clickhouse.cloud/>
2. 创建一个新的 service。
3. 进入 service 后，点击 `Connect`。
4. 选择 `HTTPS` 连接方式。
5. 记录 `host / port / username / password / database`。

参考官方文档：

- ClickHouse Cloud Get Started: <https://clickhouse.com/docs/cloud/get-started>
- ClickHouse Connect Python: <https://clickhouse.com/docs/integrations/python>

说明：

- ClickHouse Cloud 通常使用 `8443` 端口。
- ClickHouse Cloud 需要 TLS，因此 `.env` 中建议 `CLICKHOUSE_SECURE=true`。

## 2. 配置 `.env`

复制示例文件：

```bash
cp .env.example .env
```

填写配置：

```env
CLICKHOUSE_HOST=your-service.clickhouse.cloud
CLICKHOUSE_PORT=8443
CLICKHOUSE_USER=default
CLICKHOUSE_PASSWORD=your-password
CLICKHOUSE_DATABASE=default
CLICKHOUSE_SECURE=true

API_HOST=0.0.0.0
API_PORT=8000
CORS_ALLOW_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
AKSHARE_ADJUST=qfq
AKSHARE_DISABLE_PROXY=false
AKSHARE_MAX_RETRIES=3
AKSHARE_RETRY_DELAY_SECONDS=1.5
AKSHARE_TIMEOUT_SECONDS=15
HISTORY_START_DATE=2018-01-01
DEFAULT_STOCK_SYMBOLS=000001,000333,600519
JOB_MAX_WORKERS=2
```

建议：

- `DEFAULT_STOCK_SYMBOLS` 放你的自选池，日常更新更轻量。
- 首次全市场导入会比较慢，建议先从少量股票开始。

## 3. 安装依赖

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 4. 初始化 ClickHouse 表

执行：

```bash
python scripts/init_clickhouse.py
```

该脚本会读取 [app/db/schema.sql](app/db/schema.sql) 并创建以下表：

- `stock_info`
- `stock_daily`
- `stock_factor_daily`
- `stock_signal_daily`
- `job_task_history`

## 5. 导入历史数据

### 导入默认股票池

```bash
python scripts/load_history.py
```

### 导入指定股票

```bash
python scripts/load_history.py --symbols 000001,000333,600519 --start-date 2020-01-01
```

### 全量重载

```bash
python scripts/load_history.py --symbols 000001,000333 --full-reload --start-date 2018-01-01
```

说明：

- 系统会从 AkShare 拉取 A 股历史日线数据。
- 历史行情默认使用 `qfq` 前复权。
- 增量更新时，会从库里已存在的最新交易日继续拉取。
- 遇到 AkShare / Eastmoney 短时网络波动时，系统会自动重试。
- 如果你本机配置了代理，且 Eastmoney 访问经常报 `ProxyError`，可在 `.env` 中设置 `AKSHARE_DISABLE_PROXY=true`，让采集时临时绕过系统代理。
- 日线历史默认优先走 Eastmoney；如果 Eastmoney 断连，会自动回退到 Sina 历史接口。
- `stock_info.industry` 在 MVP 中默认留空，因为当前默认股票列表接口不直接返回行业字段；后续可以切换到更细粒度的基础资料接口补齐。

## 6. 启动 FastAPI

### 本地启动

```bash
source .venv/bin/activate
python -m uvicorn app.main:app --reload
```

### Docker 启动

```bash
docker compose up --build
```

启动后访问：

- API 文档：<http://localhost:8000/docs>
- 健康检查：<http://localhost:8000/health>

说明：

- 建议使用项目 `.venv` 内的 `python -m uvicorn`，不要混用系统全局 `uvicorn`。
- 如果 `frontend/dist` 已经 build，FastAPI 根路径 `/` 会直接返回前端页面。

## 7. 启动前端

前端基于 `Vite + React`，代码位于 [frontend](frontend)。

### 开发模式

```bash
cd frontend
npm install
npm run dev
```

默认访问：

- Vite 开发地址：<http://localhost:5173>

说明：

- `vite.config.js` 已内置代理，开发时会把 `/health`、`/stocks`、`/signals`、`/backtest`、`/jobs` 转发到 `http://127.0.0.1:8000`。
- 如果你想显式指定后端地址，可以设置 `VITE_API_BASE_URL`。

### 生产构建

```bash
cd frontend
npm install
npm run build
```

构建完成后，产物会输出到 `frontend/dist`。此时启动 FastAPI，访问 `http://localhost:8000/` 即可直接打开前端仪表盘。

前端当前支持：

- 股票池浏览和市场筛选
- 个股日线走势与量能可视化
- 每日信号查看与按策略过滤
- 策略回测摘要
- ClickHouse 表初始化
- 历史导入与全量重载
- 任务中心异步导入、默认股票池一键导入、进度跟踪和最近执行历史
- 股票清单缓存刷新、按代码/名称/行业搜索、多选后提交导入任务
- 手动触发日更任务
- ClickHouse 高级因子筛选
- 只读 SQL Workbench

## 8. API 用法

### 健康检查

```bash
curl http://localhost:8000/health
```

### 查看股票列表

```bash
curl "http://localhost:8000/stocks?limit=20"
```

### 搜索最新股票清单

```bash
curl "http://localhost:8000/stocks/universe?keyword=茅台&market=SH&limit=20&offset=0"
```

### 查看单只股票日线

```bash
curl "http://localhost:8000/stocks/000001/daily?limit=30"
```

### 查看最新可用交易日信号

```bash
curl http://localhost:8000/signals/today
```

### 查看指定日期信号

```bash
curl http://localhost:8000/signals/2026-06-20
```

### 查看策略回测

```bash
curl http://localhost:8000/backtest/breakout
curl http://localhost:8000/backtest/trend
```

### 手动触发日更

```bash
curl -X POST http://localhost:8000/jobs/update-daily \
  -H "Content-Type: application/json" \
  -d '{"symbols":["000001","000333"],"refresh_stock_info":true}'
```

### 初始化 ClickHouse 表

```bash
curl -X POST http://localhost:8000/jobs/init-clickhouse
```

对应命令：

```bash
python scripts/init_clickhouse.py
```

### 刷新最新股票清单缓存

```bash
curl -X POST http://localhost:8000/jobs/tasks/refresh-stock-universe
```

说明：

- 该任务会优先通过 AkShare 的交易所股票列表接口刷新 `stock_info`。
- 如果官方清单源暂时失败，系统会回退到全市场 A 股行情清单，尽量保证前端股票搜索可用。

### 导入历史数据

```bash
curl -X POST http://localhost:8000/jobs/load-history \
  -H "Content-Type: application/json" \
  -d '{
    "symbols": ["000001", "000333", "600519"],
    "start_date": "2020-01-01",
    "full_reload": false,
    "refresh_stock_info": false
  }'
```

对应命令：

```bash
python scripts/load_history.py --symbols 000001,000333,600519 --start-date 2020-01-01
```

### 全量重载历史数据

```bash
curl -X POST http://localhost:8000/jobs/load-history \
  -H "Content-Type: application/json" \
  -d '{
    "symbols": ["000001", "000333", "600519"],
    "start_date": "2018-01-01",
    "full_reload": true,
    "refresh_stock_info": false
  }'
```

对应命令：

```bash
python scripts/load_history.py --symbols 000001,000333,600519 --full-reload --start-date 2018-01-01
```

### 异步任务中心接口

初始化任务：

```bash
curl -X POST http://localhost:8000/jobs/tasks/init-clickhouse
```

提交历史导入任务：

```bash
curl -X POST http://localhost:8000/jobs/tasks/load-history \
  -H "Content-Type: application/json" \
  -d '{
    "symbols": ["000001", "000333", "600519"],
    "start_date": "2020-01-01",
    "full_reload": false,
    "refresh_stock_info": false
  }'
```

提交默认股票池导入任务：

```bash
curl -X POST http://localhost:8000/jobs/tasks/load-default-pool \
  -H "Content-Type: application/json" \
  -d '{
    "start_date": "2020-01-01",
    "full_reload": false,
    "refresh_stock_info": false
  }'
```

查询最近任务：

```bash
curl "http://localhost:8000/jobs/tasks?limit=10"
```

查询单个任务详情：

```bash
curl "http://localhost:8000/jobs/tasks/<task_id>"
```

说明：

- `/jobs/tasks/*` 会把长导入任务放到后台线程池执行，不阻塞前端页面请求。
- 进度、耗时和执行结果会写入 `job_task_history`，供前端任务中心直接读取。
- `JOB_MAX_WORKERS` 用于控制后台并发任务数，个人环境建议从 `2` 开始。
- 前端“数据库初始化与历史导入”区域现在支持先刷新股票清单，再按代码、名称或行业搜索并多选股票，最后提交异步导入任务。

### 精确查询日线

```bash
curl "http://localhost:8000/query/daily?market=SZ&start_date=2026-01-01&min_close=20&min_volume=1000000&order_by=trade_date&order_dir=desc&limit=50"
```

### 精确查询因子

```bash
curl "http://localhost:8000/query/factors?trade_date=2026-06-20&market=SH&ma20_above_ma60=true&close_above_ma20=true&min_return_1d=0.01&max_volatility_20=0.03&limit=50"
```

### 精确查询信号

```bash
curl "http://localhost:8000/query/signals?start_date=2026-06-01&end_date=2026-06-20&strategy_name=breakout&min_score=10&limit=100"
```

### 只读 SQL 查询

```bash
curl -X POST http://localhost:8000/query/sql \
  -H "Content-Type: application/json" \
  -d '{
    "sql": "SELECT trade_date, symbol, close, return_1d FROM stock_factor_daily WHERE trade_date >= today() - 30 ORDER BY trade_date DESC, symbol LIMIT 50",
    "limit": 100
  }'
```

说明：

- `/query/sql` 仅允许 `SELECT` 或 `WITH` 查询。
- 系统会拒绝 `ALTER`、`DELETE`、`DROP`、`INSERT` 等写操作。
- 高级筛选接口默认返回统一 JSON 结构，适合前端可视化或 AI 后续接入。

## 9. 策略说明

### 放量突破策略

条件：

- `close >= high_60d`
- `volume >= avg_volume_20 * 2`
- `close > ma20`

说明：

- `high_60d` 使用“前 60 个交易日最高价”，不包含当天，避免当前 K 线把自己算进突破门槛。
- `avg_volume_20` 使用“前 20 个交易日平均成交量”，不包含当天。

### 趋势策略

条件：

- `ma20 > ma60`
- `close > ma20`
- `return_1d > 0`

## 10. 定时更新

项目内置 APScheduler，可通过 `.env` 开启：

```env
ENABLE_SCHEDULER=true
SCHEDULER_HOUR=18
SCHEDULER_MINUTE=0
SCHEDULER_TIMEZONE=Asia/Shanghai
```

默认在工作日定时触发每日更新。也可以不用内置调度器，直接通过系统 `cron` 调 `python scripts/load_history.py`。

## 11. 如何接入 GPT 生成选股日报

当前系统已经具备 AI 日报的基础输入数据：

- `/signals/today` 返回当天选股信号
- `/stocks/{symbol}/daily` 返回最近行情
- `/backtest/{strategy_name}` 返回策略历史表现

后续可以新增一个日报任务：

1. 拉取当天信号列表。
2. 提取每只股票的价格、均线、量能、策略原因和历史表现。
3. 组织成结构化 Prompt。
4. 调用 GPT 生成“今日选股日报”。

建议输出结构：

- 今日市场概览
- 策略入选列表
- 每只股票的入选原因
- 风险提示
- 历史回测摘要

## 12. 注意事项

- AkShare 数据源依赖第三方公开接口，偶发失败时建议重试。
- 本项目是分析系统，不构成投资建议。
- 回测为简单事件回测，不包含滑点、手续费、停牌和真实成交约束。
