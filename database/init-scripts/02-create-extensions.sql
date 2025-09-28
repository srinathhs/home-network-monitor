-- Connect to the network_monitoring database
\c network_monitoring;

-- Create TimescaleDB extension
CREATE EXTENSION IF NOT EXISTS timescaledb;

-- Grant usage on schema to monitor user
GRANT USAGE ON SCHEMA public TO monitor;
GRANT CREATE ON SCHEMA public TO monitor;