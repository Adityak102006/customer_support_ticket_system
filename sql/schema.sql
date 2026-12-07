-- LedgerDesk PostgreSQL schema (7 tables, 5 attributes each).
-- Drops existing tables in reverse dependency order for clean re-runs.

DROP TABLE IF EXISTS resolutions CASCADE;
DROP TABLE IF EXISTS ticket_details CASCADE;
DROP TABLE IF EXISTS tickets CASCADE;
DROP TABLE IF EXISTS categories CASCADE;
DROP TABLE IF EXISTS agents CASCADE;
DROP TABLE IF EXISTS priorities CASCADE;
DROP TABLE IF EXISTS users CASCADE;

CREATE TABLE users (
    user_id SERIAL PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL CHECK (LENGTH(TRIM(full_name)) > 0),
    email VARCHAR(150) NOT NULL UNIQUE CHECK (POSITION('@' IN email) > 1),
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'customer'
        CHECK (role IN ('customer', 'agent', 'admin'))
);

CREATE TABLE priorities (
    priority_id SERIAL PRIMARY KEY,
    name VARCHAR(30) NOT NULL UNIQUE,
    severity_rank SMALLINT NOT NULL UNIQUE CHECK (severity_rank BETWEEN 1 AND 5),
    sla_response_hours INTEGER NOT NULL CHECK (sla_response_hours > 0),
    sla_resolve_hours INTEGER NOT NULL CHECK (sla_resolve_hours > 0),
    CONSTRAINT chk_priorities_sla_order CHECK (sla_resolve_hours >= sla_response_hours)
);

CREATE TABLE agents (
    agent_id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL UNIQUE
        REFERENCES users(user_id) ON DELETE CASCADE,
    department VARCHAR(60) NOT NULL CHECK (LENGTH(TRIM(department)) > 0),
    max_active_tickets INTEGER NOT NULL DEFAULT 10
        CHECK (max_active_tickets BETWEEN 1 AND 100),
    is_available BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE categories (
    category_id SERIAL PRIMARY KEY,
    name VARCHAR(60) NOT NULL UNIQUE,
    description VARCHAR(255) NOT NULL CHECK (LENGTH(TRIM(description)) > 0),
    default_priority_id INTEGER NOT NULL
        REFERENCES priorities(priority_id) ON DELETE RESTRICT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE tickets (
    ticket_id SERIAL PRIMARY KEY,
    customer_id INTEGER NOT NULL
        REFERENCES users(user_id) ON DELETE RESTRICT,
    agent_id INTEGER DEFAULT NULL
        REFERENCES agents(agent_id) ON DELETE SET NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'in_progress', 'resolved', 'closed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE ticket_details (
    ticket_id INTEGER PRIMARY KEY
        REFERENCES tickets(ticket_id) ON DELETE CASCADE,
    category_id INTEGER NOT NULL
        REFERENCES categories(category_id) ON DELETE RESTRICT,
    priority_id INTEGER NOT NULL
        REFERENCES priorities(priority_id) ON DELETE RESTRICT,
    subject VARCHAR(150) NOT NULL CHECK (LENGTH(TRIM(subject)) > 0),
    description TEXT NOT NULL CHECK (LENGTH(TRIM(description)) > 0)
);

CREATE TABLE resolutions (
    resolution_id SERIAL PRIMARY KEY,
    ticket_id INTEGER NOT NULL UNIQUE
        REFERENCES tickets(ticket_id) ON DELETE CASCADE,
    agent_id INTEGER NOT NULL
        REFERENCES agents(agent_id) ON DELETE RESTRICT,
    summary TEXT NOT NULL CHECK (LENGTH(TRIM(summary)) > 0),
    resolved_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Secondary indexes for foreign keys and queue sorting.
CREATE INDEX idx_categories_default_priority ON categories (default_priority_id);
CREATE INDEX idx_tickets_customer_id ON tickets (customer_id);
CREATE INDEX idx_tickets_agent_id ON tickets (agent_id);
CREATE INDEX idx_tickets_status_created ON tickets (status, created_at DESC);
CREATE INDEX idx_ticket_details_category_id ON ticket_details (category_id);
CREATE INDEX idx_ticket_details_priority_id ON ticket_details (priority_id);
CREATE INDEX idx_resolutions_agent_id ON resolutions (agent_id);
