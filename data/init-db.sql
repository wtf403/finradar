-- ===========================================
-- 🧠 Financial Radar Database Initialization
-- PostgreSQL 17 + TimescaleDB schema
-- ===========================================

-- Enable TimescaleDB extension
CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;

-- =========================================================
-- Transactions table (hypertable for time-series data)
-- =========================================================
DROP TABLE IF EXISTS transactions CASCADE;

CREATE TABLE IF NOT EXISTS transactions (
    transaction_id TEXT NOT NULL,
    correlation_id TEXT NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    from_account TEXT NOT NULL,
    from_name TEXT,
    to_account TEXT NOT NULL,
    to_name TEXT,
    amount DECIMAL(15, 2) NOT NULL,
    currency TEXT NOT NULL DEFAULT 'RUB',
    status TEXT NOT NULL DEFAULT 'OK',
    rule_ids TEXT[],
    processing_time INTEGER,
    ip_address INET,
    country TEXT,
    city TEXT,
    channel TEXT,
    description TEXT,
    risk_score DECIMAL(5, 4),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (transaction_id, timestamp)
);

-- Convert to hypertable
SELECT create_hypertable('transactions', 'timestamp',
    chunk_time_interval => INTERVAL '1 day',
    if_not_exists => TRUE
);

-- Indexes for faster queries
CREATE INDEX IF NOT EXISTS idx_transactions_correlation_id ON transactions(correlation_id);
CREATE INDEX IF NOT EXISTS idx_transactions_status ON transactions(status);
CREATE INDEX IF NOT EXISTS idx_transactions_from_account ON transactions(from_account);
CREATE INDEX IF NOT EXISTS idx_transactions_to_account ON transactions(to_account);
CREATE INDEX IF NOT EXISTS idx_transactions_timestamp_status ON transactions(timestamp DESC, status);

-- =========================================================
-- Rules table
-- =========================================================
CREATE TABLE IF NOT EXISTS rules (
    rule_id TEXT PRIMARY KEY,
    rule_type TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT,
    enabled BOOLEAN NOT NULL DEFAULT true,
    priority INTEGER NOT NULL DEFAULT 100,
    params JSONB NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_rules_enabled ON rules(enabled);
CREATE INDEX IF NOT EXISTS idx_rules_priority ON rules(priority) WHERE enabled = true;
CREATE INDEX IF NOT EXISTS idx_rules_type ON rules(rule_type);

-- =========================================================
-- Audit logs table
-- =========================================================
CREATE TABLE IF NOT EXISTS audit_logs (
    audit_id SERIAL PRIMARY KEY,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    user_id TEXT,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    changes JSONB,
    ip_address INET,
    user_agent TEXT
);

CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_logs(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_audit_entity ON audit_logs(entity_type, entity_id);

-- =========================================================
-- Users table
-- =========================================================
CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'viewer',
    enabled BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_login TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);

-- =========================================================
-- Notifications table
-- =========================================================
CREATE TABLE IF NOT EXISTS notifications (
    notification_id SERIAL PRIMARY KEY,
    transaction_id TEXT REFERENCES transactions(transaction_id),
    channel TEXT NOT NULL,
    destination TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'NEW',
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    next_attempt_at TIMESTAMPTZ,
    last_error TEXT,
    sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_notifications_status ON notifications(status);
CREATE INDEX IF NOT EXISTS idx_notifications_next_attempt
    ON notifications(next_attempt_at) WHERE status = 'RETRYING';

-- =========================================================
-- Pattern counters table (time-window statistics)
-- =========================================================
CREATE TABLE IF NOT EXISTS pattern_counters (
    account TEXT NOT NULL,
    window_key TEXT NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    count INTEGER NOT NULL DEFAULT 1,
    sum_amount DECIMAL(15, 2) NOT NULL DEFAULT 0,
    PRIMARY KEY (account, window_key, timestamp)
);

SELECT create_hypertable('pattern_counters', 'timestamp',
    chunk_time_interval => INTERVAL '1 hour',
    if_not_exists => TRUE
);

CREATE INDEX IF NOT EXISTS idx_pattern_counters_account ON pattern_counters(account, timestamp DESC);

-- =========================================================
-- Retention Policies
-- =========================================================
SELECT add_retention_policy('transactions', INTERVAL '90 days', if_not_exists => TRUE);
SELECT add_retention_policy('pattern_counters', INTERVAL '7 days', if_not_exists => TRUE);

-- =========================================================
-- Continuous Aggregate: hourly stats
-- =========================================================
CREATE MATERIALIZED VIEW IF NOT EXISTS transactions_hourly
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 hour', timestamp) AS hour,
    status,
    COUNT(*) AS transaction_count,
    SUM(amount) AS total_amount,
    AVG(amount) AS avg_amount,
    AVG(processing_time) AS avg_processing_time
FROM transactions
GROUP BY hour, status
WITH NO DATA;

SELECT add_continuous_aggregate_policy('transactions_hourly',
    start_offset => INTERVAL '3 hours',
    end_offset => INTERVAL '1 hour',
    schedule_interval => INTERVAL '1 hour',
    if_not_exists => TRUE);

-- =========================================================
-- Example Rules
-- =========================================================
INSERT INTO rules (rule_id, rule_type, name, description, enabled, priority, params) VALUES
('R-001', 'THRESHOLD', 'Large Transaction Amount', 'Triggers when amount > 100000', true, 100,
 '{"field": "amount", "operator": ">", "value": 100000}'::jsonb),
('R-002', 'PATTERN', 'Many Small Transfers', 'More than 5 transfers <= 500 RUB in 10 minutes', true, 200,
 '{"by": "sender_account", "window_minutes": 10, "max_amount": 500, "min_count": 5}'::jsonb),
('R-003', 'THRESHOLD', 'Night Activity', 'Transactions from 01:00 to 05:00', true, 150,
 '{"field": "hour", "operator": "between", "value": [1, 5]}'::jsonb),
('R-004', 'COMPOSITE', 'Suspicious Combo', 'Large amount at night from new client', true, 50,
 '{"expression": "(amount > 50000) AND (hour >= 1 AND hour <= 5)"}'::jsonb),
('R-005', 'ML', 'ML Fraud Detection', 'Uses gradient boosting model', true, 10,
 '{"threshold": 0.7, "model_version": "v1.0", "features": ["amount", "hour", "is_night", "cnt_10m"]}'::jsonb)
ON CONFLICT (rule_id) DO NOTHING;

-- =========================================================
-- Admin user (password: admin123)
-- bcrypt hash generated for security
-- =========================================================
INSERT INTO users (user_id, username, email, password_hash, role) VALUES
('U-001', 'admin', 'admin@itonecup.app',
 '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LewY0JQOh9z3qXQhq', 'admin')
ON CONFLICT (user_id) DO NOTHING;

-- =========================================================
-- Comments (UTF-8 safe)
-- =========================================================
COMMENT ON TABLE transactions IS 'Main transactions table (time-series data)';
COMMENT ON TABLE rules IS 'Fraud detection rules';
COMMENT ON TABLE audit_logs IS 'Audit log for rule changes';
COMMENT ON TABLE notifications IS 'Notification queue with retry logic';
COMMENT ON TABLE pattern_counters IS 'Counters for pattern-based rules';
