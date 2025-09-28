-- Create the network monitoring database and user
-- This script runs as the postgres superuser during container initialization

-- Create the monitoring user if it doesn't exist
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'monitor') THEN
        CREATE USER monitor WITH PASSWORD 'monitor_password';
    END IF;
END
$$;

-- Create the database if it doesn't exist
SELECT 'CREATE DATABASE network_monitoring'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'network_monitoring')\gexec

-- Grant privileges to the monitor user
GRANT ALL PRIVILEGES ON DATABASE network_monitoring TO monitor;

-- Connect to the network_monitoring database to set up additional permissions
\c network_monitoring

-- Grant schema permissions
GRANT ALL ON SCHEMA public TO monitor;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO monitor;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO monitor;

-- Set default privileges for future objects
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO monitor;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO monitor;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON FUNCTIONS TO monitor;