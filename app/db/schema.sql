CREATE TABLE IF NOT EXISTS stock_info
(
    symbol String,
    name String,
    industry String,
    market String,
    updated_at DateTime
)
ENGINE = MergeTree
ORDER BY symbol;

CREATE TABLE IF NOT EXISTS stock_daily
(
    trade_date Date,
    symbol String,
    open Float64,
    high Float64,
    low Float64,
    close Float64,
    volume UInt64,
    amount Float64,
    created_at DateTime
)
ENGINE = MergeTree
ORDER BY (symbol, trade_date);

CREATE TABLE IF NOT EXISTS stock_factor_daily
(
    trade_date Date,
    symbol String,
    close Float64,
    volume UInt64,
    ma5 Float64,
    ma20 Float64,
    ma60 Float64,
    avg_volume_20 Float64,
    high_60d Float64,
    return_1d Float64,
    volatility_20 Float64,
    updated_at DateTime
)
ENGINE = MergeTree
ORDER BY (symbol, trade_date);

CREATE TABLE IF NOT EXISTS stock_signal_daily
(
    trade_date Date,
    symbol String,
    strategy_name String,
    signal UInt8,
    reason String,
    score Float64,
    created_at DateTime
)
ENGINE = MergeTree
ORDER BY (trade_date, strategy_name, score);

CREATE TABLE IF NOT EXISTS job_task_history
(
    task_id String,
    task_type String,
    status String,
    parameters_json String,
    progress_current UInt32,
    progress_total UInt32,
    progress_percent Float64,
    progress_message String,
    result_json String,
    error_message String,
    created_at DateTime,
    started_at Nullable(DateTime),
    finished_at Nullable(DateTime),
    duration_seconds Float64,
    updated_at DateTime
)
ENGINE = ReplacingMergeTree(updated_at)
ORDER BY task_id;
