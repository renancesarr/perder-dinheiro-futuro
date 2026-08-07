-- Migration: 001_initial_schema.sql
-- Create tables for active_symbols and klines storage

-- Table: active_symbols
-- Stores metadata about eligible trading symbols
CREATE TABLE IF NOT EXISTS active_symbols (
    symbol VARCHAR(20) PRIMARY KEY,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE', -- ACTIVE, FAILED, INACTIVE
    onboard_date TIMESTAMPTZ NOT NULL,
    volume_24h NUMERIC(20, 8) NOT NULL DEFAULT 0,
    first_eligible_timestamp TIMESTAMPTZ, -- First daily candle with volume > 40M
    last_checked TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Index for faster lookups by status and onboard_date
CREATE INDEX IF NOT EXISTS idx_active_symbols_status ON active_symbols(status);
CREATE INDEX IF NOT EXISTS idx_active_symbols_onboard_date ON active_symbols(onboard_date);

-- Function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Trigger for active_symbols
DROP TRIGGER IF EXISTS update_active_symbols_updated_at ON active_symbols;
CREATE TRIGGER update_active_symbols_updated_at
    BEFORE UPDATE ON active_symbols
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Template for klines tables (5m, 1h, 1d, and derived timeframes)
-- Note: We create separate tables for each base timeframe as per requirements

-- Table: klines_5m
CREATE TABLE IF NOT EXISTS klines_5m (
    symbol VARCHAR(20) NOT NULL,
    open_time TIMESTAMPTZ NOT NULL,
    open NUMERIC(20, 8) NOT NULL,
    high NUMERIC(20, 8) NOT NULL,
    low NUMERIC(20, 8) NOT NULL,
    close NUMERIC(20, 8) NOT NULL,
    volume NUMERIC(20, 8) NOT NULL,
    close_time TIMESTAMPTZ NOT NULL,
    quote_volume NUMERIC(20, 8) NOT NULL,
    trades INTEGER NOT NULL,
    taker_buy_volume NUMERIC(20, 8) NOT NULL,
    taker_buy_quote_volume NUMERIC(20, 8) NOT NULL,
    source VARCHAR(50) NOT NULL, -- 'BINANCE_API' or 'AGGREGATED'
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (symbol, open_time)
);

-- Table: klines_1h
CREATE TABLE IF NOT EXISTS klines_1h (
    symbol VARCHAR(20) NOT NULL,
    open_time TIMESTAMPTZ NOT NULL,
    open NUMERIC(20, 8) NOT NULL,
    high NUMERIC(20, 8) NOT NULL,
    low NUMERIC(20, 8) NOT NULL,
    close NUMERIC(20, 8) NOT NULL,
    volume NUMERIC(20, 8) NOT NULL,
    close_time TIMESTAMPTZ NOT NULL,
    quote_volume NUMERIC(20, 8) NOT NULL,
    trades INTEGER NOT NULL,
    taker_buy_volume NUMERIC(20, 8) NOT NULL,
    taker_buy_quote_volume NUMERIC(20, 8) NOT NULL,
    source VARCHAR(50) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (symbol, open_time)
);

-- Table: klines_1d
CREATE TABLE IF NOT EXISTS klines_1d (
    symbol VARCHAR(20) NOT NULL,
    open_time TIMESTAMPTZ NOT NULL,
    open NUMERIC(20, 8) NOT NULL,
    high NUMERIC(20, 8) NOT NULL,
    low NUMERIC(20, 8) NOT NULL,
    close NUMERIC(20, 8) NOT NULL,
    volume NUMERIC(20, 8) NOT NULL,
    close_time TIMESTAMPTZ NOT NULL,
    quote_volume NUMERIC(20, 8) NOT NULL,
    trades INTEGER NOT NULL,
    taker_buy_volume NUMERIC(20, 8) NOT NULL,
    taker_buy_quote_volume NUMERIC(20, 8) NOT NULL,
    source VARCHAR(50) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (symbol, open_time)
);

-- Tables for derived timeframes (will be populated by aggregation engine)
-- klines_15m, klines_45m, klines_4h, klines_12h, klines_2d, klines_6d

CREATE TABLE IF NOT EXISTS klines_15m (
    LIKE klines_5m INCLUDING CONSTRAINTS
);

CREATE TABLE IF NOT EXISTS klines_45m (
    LIKE klines_5m INCLUDING CONSTRAINTS
);

CREATE TABLE IF NOT EXISTS klines_4h (
    LIKE klines_1h INCLUDING CONSTRAINTS
);

CREATE TABLE IF NOT EXISTS klines_12h (
    LIKE klines_1h INCLUDING CONSTRAINTS
);

CREATE TABLE IF NOT EXISTS klines_2d (
    LIKE klines_1d INCLUDING CONSTRAINTS
);

CREATE TABLE IF NOT EXISTS klines_6d (
    LIKE klines_1d INCLUDING CONSTRAINTS
);

-- Indexes for performance on common queries
CREATE INDEX IF NOT EXISTS idx_klines_5m_symbol_time ON klines_5m(symbol, open_time DESC);
CREATE INDEX IF NOT EXISTS idx_klines_1h_symbol_time ON klines_1h(symbol, open_time DESC);
CREATE INDEX IF NOT EXISTS idx_klines_1d_symbol_time ON klines_1d(symbol, open_time DESC);
CREATE INDEX IF NOT EXISTS idx_klines_15m_symbol_time ON klines_15m(symbol, open_time DESC);
CREATE INDEX IF NOT EXISTS idx_klines_45m_symbol_time ON klines_45m(symbol, open_time DESC);
CREATE INDEX IF NOT EXISTS idx_klines_4h_symbol_time ON klines_4h(symbol, open_time DESC);
CREATE INDEX IF NOT EXISTS idx_klines_12h_symbol_time ON klines_12h(symbol, open_time DESC);
CREATE INDEX IF NOT EXISTS idx_klines_2d_symbol_time ON klines_2d(symbol, open_time DESC);
CREATE INDEX IF NOT EXISTS idx_klines_6d_symbol_time ON klines_6d(symbol, open_time DESC);

-- Index on source for filtering API vs Aggregated data
CREATE INDEX IF NOT EXISTS idx_klines_5m_source ON klines_5m(source);
CREATE INDEX IF NOT EXISTS idx_klines_1h_source ON klines_1h(source);
CREATE INDEX IF NOT EXISTS idx_klines_1d_source ON klines_1d(source);
