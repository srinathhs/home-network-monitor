-- Connect to the network_monitoring database
\c network_monitoring;

-- Create automated cleanup jobs for monitoring and maintenance

-- Function to log retention policy execution
CREATE OR REPLACE FUNCTION log_retention_execution(
    p_table_name TEXT,
    p_chunks_dropped INTEGER DEFAULT 0,
    p_bytes_freed BIGINT DEFAULT 0,
    p_execution_duration INTERVAL DEFAULT NULL,
    p_status TEXT DEFAULT 'success',
    p_error_message TEXT DEFAULT NULL
) RETURNS VOID AS $$
BEGIN
    INSERT INTO retention_execution_log (
        table_name, 
        chunks_dropped, 
        bytes_freed, 
        execution_duration, 
        status, 
        error_message
    ) VALUES (
        p_table_name, 
        p_chunks_dropped, 
        p_bytes_freed, 
        p_execution_duration, 
        p_status, 
        p_error_message
    );
END;
$$ LANGUAGE plpgsql;

-- Function to perform manual cleanup with logging
CREATE OR REPLACE FUNCTION manual_cleanup_old_data(table_name_param TEXT, older_than INTERVAL)
RETURNS TEXT AS $$
DECLARE
    chunks_dropped INTEGER := 0;
    bytes_before BIGINT;
    bytes_after BIGINT;
    bytes_freed BIGINT;
    start_time TIMESTAMPTZ;
    execution_duration INTERVAL;
    result_message TEXT;
BEGIN
    start_time := NOW();
    
    -- Get table size before cleanup
    SELECT pg_total_relation_size('public.' || table_name_param) INTO bytes_before;
    
    -- Perform the cleanup
    BEGIN
        SELECT COUNT(*) INTO chunks_dropped
        FROM drop_chunks(table_name_param, older_than => NOW() - older_than);
        
        -- Get table size after cleanup
        SELECT pg_total_relation_size('public.' || table_name_param) INTO bytes_after;
        bytes_freed := bytes_before - bytes_after;
        
        execution_duration := NOW() - start_time;
        
        -- Log successful execution
        PERFORM log_retention_execution(
            table_name_param, 
            chunks_dropped, 
            bytes_freed, 
            execution_duration, 
            'success'
        );
        
        result_message := format('Successfully dropped %s chunks from %s, freed %s bytes in %s', 
                                chunks_dropped, table_name_param, bytes_freed, execution_duration);
        
    EXCEPTION WHEN OTHERS THEN
        execution_duration := NOW() - start_time;
        
        -- Log failed execution
        PERFORM log_retention_execution(
            table_name_param, 
            0, 
            0, 
            execution_duration, 
            'failure', 
            SQLERRM
        );
        
        result_message := format('Failed to cleanup %s: %s', table_name_param, SQLERRM);
    END;
    
    RETURN result_message;
END;
$$ LANGUAGE plpgsql;

-- Function to check and alert on storage usage
CREATE OR REPLACE FUNCTION check_storage_usage()
RETURNS TABLE (
    table_name TEXT,
    size_gb NUMERIC,
    warning_level TEXT,
    recommendation TEXT
) AS $$
BEGIN
    RETURN QUERY
    SELECT 
        t.tablename::TEXT,
        ROUND((pg_total_relation_size(t.schemaname||'.'||t.tablename) / 1024.0^3)::NUMERIC, 2) as size_gb,
        CASE 
            WHEN pg_total_relation_size(t.schemaname||'.'||t.tablename) > 10 * 1024^3 THEN 'CRITICAL'
            WHEN pg_total_relation_size(t.schemaname||'.'||t.tablename) > 5 * 1024^3 THEN 'WARNING'
            WHEN pg_total_relation_size(t.schemaname||'.'||t.tablename) > 1 * 1024^3 THEN 'INFO'
            ELSE 'OK'
        END::TEXT as warning_level,
        CASE 
            WHEN pg_total_relation_size(t.schemaname||'.'||t.tablename) > 10 * 1024^3 THEN 'Consider reducing retention period or increasing cleanup frequency'
            WHEN pg_total_relation_size(t.schemaname||'.'||t.tablename) > 5 * 1024^3 THEN 'Monitor closely, may need attention soon'
            WHEN pg_total_relation_size(t.schemaname||'.'||t.tablename) > 1 * 1024^3 THEN 'Normal size, continue monitoring'
            ELSE 'Table size is optimal'
        END::TEXT as recommendation
    FROM pg_tables t
    WHERE t.schemaname = 'public' 
    AND t.tablename IN ('ping_metrics', 'speed_metrics', 'webrtc_metrics', 'system_health',
                        'ping_metrics_hourly', 'ping_metrics_daily', 'speed_metrics_daily',
                        'webrtc_metrics_hourly', 'system_health_hourly')
    ORDER BY pg_total_relation_size(t.schemaname||'.'||t.tablename) DESC;
END;
$$ LANGUAGE plpgsql;

-- Function to get retention policy health status
CREATE OR REPLACE FUNCTION get_retention_health_status()
RETURNS TABLE (
    policy_type TEXT,
    table_name TEXT,
    status TEXT,
    last_execution TIMESTAMPTZ,
    next_execution TIMESTAMPTZ,
    issues TEXT
) AS $$
BEGIN
    RETURN QUERY
    -- Check drop chunk policies
    SELECT 
        'retention'::TEXT as policy_type,
        dp.hypertable_name::TEXT,
        CASE 
            WHEN j.last_run IS NULL THEN 'NEVER_RUN'
            WHEN j.last_run < NOW() - dp.schedule_interval * 2 THEN 'OVERDUE'
            WHEN j.total_failures > j.total_successes AND j.total_runs > 5 THEN 'FAILING'
            ELSE 'HEALTHY'
        END::TEXT as status,
        j.last_run,
        j.next_start,
        CASE 
            WHEN j.last_run IS NULL THEN 'Policy has never executed'
            WHEN j.last_run < NOW() - dp.schedule_interval * 2 THEN 'Policy execution is overdue'
            WHEN j.total_failures > j.total_successes AND j.total_runs > 5 THEN 'Policy is failing more than succeeding'
            ELSE NULL
        END::TEXT as issues
    FROM timescaledb_information.drop_chunks_policies dp
    LEFT JOIN timescaledb_information.jobs j ON dp.job_id = j.job_id
    WHERE dp.hypertable_schema = 'public'
    
    UNION ALL
    
    -- Check continuous aggregate policies
    SELECT 
        'continuous_aggregate'::TEXT as policy_type,
        cap.hypertable_name::TEXT,
        CASE 
            WHEN j.last_run IS NULL THEN 'NEVER_RUN'
            WHEN j.last_run < NOW() - cap.schedule_interval * 2 THEN 'OVERDUE'
            WHEN j.total_failures > j.total_successes AND j.total_runs > 5 THEN 'FAILING'
            ELSE 'HEALTHY'
        END::TEXT as status,
        j.last_run,
        j.next_start,
        CASE 
            WHEN j.last_run IS NULL THEN 'Continuous aggregate policy has never executed'
            WHEN j.last_run < NOW() - cap.schedule_interval * 2 THEN 'Continuous aggregate policy execution is overdue'
            WHEN j.total_failures > j.total_successes AND j.total_runs > 5 THEN 'Continuous aggregate policy is failing more than succeeding'
            ELSE NULL
        END::TEXT as issues
    FROM timescaledb_information.continuous_aggregate_policies cap
    LEFT JOIN timescaledb_information.jobs j ON cap.job_id = j.job_id
    WHERE cap.hypertable_schema = 'public'
    ORDER BY status DESC, last_execution DESC;
END;
$$ LANGUAGE plpgsql;

-- Grant permissions to monitor user
GRANT EXECUTE ON FUNCTION log_retention_execution(TEXT, INTEGER, BIGINT, INTERVAL, TEXT, TEXT) TO monitor;
GRANT EXECUTE ON FUNCTION manual_cleanup_old_data(TEXT, INTERVAL) TO monitor;
GRANT EXECUTE ON FUNCTION check_storage_usage() TO monitor;
GRANT EXECUTE ON FUNCTION get_retention_health_status() TO monitor;