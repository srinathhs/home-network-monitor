-- Connect to the network_monitoring database
\c network_monitoring;

-- Create refresh policies for continuous aggregates
-- Refresh policies determine how often the materialized views are updated

-- Ping metrics hourly aggregates - refresh every 15 minutes
SELECT add_continuous_aggregate_policy('ping_metrics_hourly',
    start_offset => INTERVAL '3 hours',
    end_offset => INTERVAL '15 minutes',
    schedule_interval => INTERVAL '15 minutes');

-- Ping metrics daily aggregates - refresh every hour
SELECT add_continuous_aggregate_policy('ping_metrics_daily',
    start_offset => INTERVAL '3 days',
    end_offset => INTERVAL '1 hour',
    schedule_interval => INTERVAL '1 hour');

-- Speed metrics daily aggregates - refresh every hour
SELECT add_continuous_aggregate_policy('speed_metrics_daily',
    start_offset => INTERVAL '3 days',
    end_offset => INTERVAL '1 hour',
    schedule_interval => INTERVAL '1 hour');

-- WebRTC metrics hourly aggregates - refresh every 15 minutes
SELECT add_continuous_aggregate_policy('webrtc_metrics_hourly',
    start_offset => INTERVAL '3 hours',
    end_offset => INTERVAL '15 minutes',
    schedule_interval => INTERVAL '15 minutes');

-- System health hourly aggregates - refresh every 15 minutes
SELECT add_continuous_aggregate_policy('system_health_hourly',
    start_offset => INTERVAL '3 hours',
    end_offset => INTERVAL '15 minutes',
    schedule_interval => INTERVAL '15 minutes');

-- Grant permissions to monitor user for the continuous aggregates
GRANT SELECT ON ping_metrics_hourly TO monitor;
GRANT SELECT ON ping_metrics_daily TO monitor;
GRANT SELECT ON speed_metrics_daily TO monitor;
GRANT SELECT ON webrtc_metrics_hourly TO monitor;
GRANT SELECT ON system_health_hourly TO monitor;