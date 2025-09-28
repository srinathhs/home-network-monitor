-- Connect to the network_monitoring database
\c network_monitoring;

-- Create views and functions for monitoring storage usage and retention policy execution

-- View to monitor table sizes and chunk information
CREATE OR REPLACE VIEW storage_monitoring AS
SELECT 
    schemaname,
    tablename,
    pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) as size,
    pg_total_relation_size(schemaname||'.'||tablename) as size_bytes
FROM pg_tables 
WHERE schemaname = 'public' 
AND tablename IN ('ping_metrics', 'speed_metrics', 'webrtc_metrics', 'system_health',
                  'ping_metrics_hourly', 'ping_metrics_daily', 'speed_metrics_daily',
                  'webrtc_metrics_hourly', 'system_health_hourly')
ORDER BY size_bytes DESC;

-- View to monitor chunk information for hypertables
CREATE OR REPLACE VIEW chunk_monitoring AS
SELECT 
    hypertable_schema,
    hypertable_name,
    chunk_schema,
    chunk_name,
    pg_size_pretty(total_bytes) as chunk_size,
    total_bytes as chunk_size_bytes,
    range_start,
    range_end
FROM timescaledb_information.chunks
WHERE hypertable_schema = 'public'
ORDER BY hypertable_name, range_start DESC;

-- View to monitor retention policy status
CREATE OR REPLACE VIEW retention_policy_status AS
SELECT 
    hypertable_schema,
    hypertable_name,
    drop_after,
    schedule_interval,
    max_runtime,
    timezone,
    proc_schema,
    proc_name
FROM timescaledb_information.drop_chunks_policies
WHERE hypertable_schema = 'public';

-- View to monitor continuous aggregate policy status
CREATE OR REPLACE VIEW continuous_aggregate_policy_status AS
SELECT 
    hypertable_schema,
    hypertable_name,
    start_offset,
    end_offset,
    schedule_interval,
    max_runtime,
    timezone,
    proc_schema,
    proc_name
FROM timescaledb_information.continuous_aggregate_policies
WHERE hypertable_schema = 'public';

-- Function to get detailed storage statistics
CREATE OR REPLACE FUNCTION get_storage_stats()
RETURNS TABLE (
    table_name TEXT,
    total_size TEXT,
    total_size_bytes BIGINT,
    index_size TEXT,
    index_size_bytes BIGINT,
    toast_size TEXT,
    toast_size_bytes BIGINT,
    row_count BIGINT
) AS $$
BEGIN
    RETURN QUERY
    SELECT 
        t.tablename::TEXT,
        pg_size_pretty(pg_total_relation_size(t.schemaname||'.'||t.tablename))::TEXT,
        pg_total_relation_size(t.schemaname||'.'||t.tablename),
        pg_size_pretty(pg_indexes_size(t.schemaname||'.'||t.tablename))::TEXT,
        pg_indexes_size(t.schemaname||'.'||t.tablename),
        pg_size_pretty(pg_total_relation_size(t.schemaname||'.'||t.tablename) - pg_relation_size(t.schemaname||'.'||t.tablename))::TEXT,
        pg_total_relation_size(t.schemaname||'.'||t.tablename) - pg_relation_size(t.schemaname||'.'||t.tablename),
        COALESCE(s.n_tup_ins + s.n_tup_upd - s.n_tup_del, 0)
    FROM pg_tables t
    LEFT JOIN pg_stat_user_tables s ON s.schemaname = t.schemaname AND s.relname = t.tablename
    WHERE t.schemaname = 'public' 
    AND t.tablename IN ('ping_metrics', 'speed_metrics', 'webrtc_metrics', 'system_health',
                        'ping_metrics_hourly', 'ping_metrics_daily', 'speed_metrics_daily',
                        'webrtc_metrics_hourly', 'system_health_hourly')
    ORDER BY pg_total_relation_size(t.schemaname||'.'||t.tablename) DESC;
END;
$$ LANGUAGE plpgsql;

-- Function to check retention policy execution history
CREATE OR REPLACE FUNCTION get_retention_execution_history(days_back INTEGER DEFAULT 7)
RETURNS TABLE (
    job_id INTEGER,
    hypertable_name TEXT,
    last_run TIMESTAMPTZ,
    next_start TIMESTAMPTZ,
    total_runs BIGINT,
    total_successes BIGINT,
    total_failures BIGINT
) AS $$
BEGIN
    RETURN QUERY
    SELECT 
        j.job_id,
        COALESCE(dp.hypertable_name, cap.hypertable_name)::TEXT,
        j.last_run,
        j.next_start,
        j.total_runs,
        j.total_successes,
        j.total_failures
    FROM timescaledb_information.jobs j
    LEFT JOIN timescaledb_information.drop_chunks_policies dp ON j.job_id = dp.job_id
    LEFT JOIN timescaledb_information.continuous_aggregate_policies cap ON j.job_id = cap.job_id
    WHERE (dp.hypertable_schema = 'public' OR cap.hypertable_schema = 'public')
    AND j.last_run >= NOW() - INTERVAL '1 day' * days_back
    ORDER BY j.last_run DESC;
END;
$$ LANGUAGE plpgsql;

-- Create a table to log retention policy execution for monitoring
CREATE TABLE IF NOT EXISTS retention_execution_log (
    id SERIAL PRIMARY KEY,
    execution_time TIMESTAMPTZ DEFAULT NOW(),
    table_name TEXT NOT NULL,
    chunks_dropped INTEGER DEFAULT 0,
    bytes_freed BIGINT DEFAULT 0,
    execution_duration INTERVAL,
    status TEXT NOT NULL CHECK (status IN ('success', 'failure', 'warning')),
    error_message TEXT
);

-- Grant permissions to monitor user
GRANT SELECT ON storage_monitoring TO monitor;
GRANT SELECT ON chunk_monitoring TO monitor;
GRANT SELECT ON retention_policy_status TO monitor;
GRANT SELECT ON continuous_aggregate_policy_status TO monitor;
GRANT EXECUTE ON FUNCTION get_storage_stats() TO monitor;
GRANT EXECUTE ON FUNCTION get_retention_execution_history(INTEGER) TO monitor;
GRANT ALL PRIVILEGES ON retention_execution_log TO monitor;
GRANT ALL PRIVILEGES ON retention_execution_log_id_seq TO monitor;