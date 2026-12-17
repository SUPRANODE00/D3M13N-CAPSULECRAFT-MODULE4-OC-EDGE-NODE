-- Module 4 Capstone — Observer/Controller audit schema (MariaDB 11.8)
-- Attribution: Erik Ivan Rivera, DBA D3M13N 𖤐 CAPSULECRAFT
--
-- Run this against YOUR database (selected in phpMyAdmin or via
-- `USE <your_database>;` first). No database name, host, or user is
-- baked into this file on purpose.
--
-- Each row chains to the previous one: prev_hash is the prior row's
-- row_hash (64 zeroes for the first row), row_hash is SHA-256 over
-- "prev_hash|<canonical JSON payload>" — see oc_core.compute_hash.

CREATE TABLE IF NOT EXISTS oc_telecom_audit (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    node_id VARCHAR(64) NOT NULL,
    carrier_tag VARCHAR(64) NOT NULL,
    active_route VARCHAR(64) NOT NULL,
    jitter_ms DECIMAL(6,2) NOT NULL,
    action_taken VARCHAR(32) NOT NULL,
    prev_hash CHAR(64) NOT NULL,
    row_hash CHAR(64) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_node_time (node_id, created_at),
    INDEX idx_row_hash (row_hash)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
