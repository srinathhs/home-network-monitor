-- Connect to the network_monitoring database
\c network_monitoring;

-- Test script to verify continuous aggregate accuracy
-- This script inserts test data and validates that aggregations work correctly

-- Insert test data for ping metrics
INSERT INTO ping_metrics (time, target_host, latency_ms, packet_loss, success, error_message) VALUES
    (NOW() - INTERVAL '2 hours', '8.8.8.8', 15.5, 0, true, NULL),
    (NOW() - INTERVAL '2 hours', '8.8.8.8', 18.2, 0, true, NULL),
    (NOW() - INTERVAL '2 hours', '8.8.8.8', 22.1, 0, true, NULL),
    (NOW() - INTERVAL '2 hours', '1.1.1.1', 12.3, 0, true, NULL),
    (NOW() - INTERVAL '2 hours', '1.1.1.1', 14.7, 0, true, NULL),
    (NOW() - INTERVAL '1 hour', '8.8.8.8', 16.8, 0, true, NULL),
    (NOW() - INTERVAL '1 hour', '8.8.8.8', 19.4, 0, true, NULL),
    (NOW() - INTERVAL '1 hour', '8.8.8.8', 25.2, 5.0, false, 'Timeout'),
    (NOW() - INTERVAL '1 hour', '1.1.1.1', 13.1, 0, true, NULL);

-- Insert test data for speed metrics
INSERT INTO speed_metrics (time, download_mbps, upload_mbps, ping_ms, server_location, test_duration_s) VALUES
    (NOW() - INTERVAL '2 hours', 95.5, 45.2, 18.5, 'New York', 30),
    (NOW() - INTERVAL '2 hours', 98.2, 47.1, 19.2, 'New York', 30),
    (NOW() - INTERVAL '1 hour', 92.1, 43.8, 20.1, 'New York', 30),
    (NOW() - INTERVAL '1 hour', 89.7, 41.5, 22.3, 'New York', 30);

-- Insert test data for WebRTC metrics
INSERT INTO webrtc_metrics (time, stun_success_rate, stream_success_rate, avg_stun_latency_ms, avg_throughput_mbps, avg_jitter_ms, quality_score) VALUES
    (NOW() - INTERVAL '2 hours', 98.5, 95.2, 25.3, 85.2, 2.1, 92.5),
    (NOW() - INTERVAL '2 hours', 97.8, 94.8, 26.1, 83.7, 2.3, 91.8),
    (NOW() - INTERVAL '1 hour', 99.1, 96.5, 24.8, 87.1, 1.9, 93.2),
    (NOW() - INTERVAL '1 hour', 98.2, 95.8, 25.7, 84.9, 2.2, 92.1);

-- Insert test data for system health
INSERT INTO system_health (time, service_name, status, cpu_usage, memory_usage, uptime_seconds) VALUES
    (NOW() - INTERVAL '2 hours', 'monitoring-service', 'healthy', 15.2, 45.8, 7200),
    (NOW() - INTERVAL '2 hours', 'monitoring-service', 'healthy', 16.8, 47.2, 7260),
    (NOW() - INTERVAL '1 hour', 'monitoring-service', 'healthy', 14.5, 44.1, 10800),
    (NOW() - INTERVAL '1 hour', 'monitoring-service', 'healthy', 15.9, 46.3, 10860);

-- Force refresh of continuous aggregates to include test data
CALL refresh_continuous_aggregate('ping_metrics_hourly', NOW() - INTERVAL '3 hours', NOW());
CALL refresh_continuous_aggregate('ping_metrics_daily', NOW() - INTERVAL '1 day', NOW());
CALL refresh_continuous_aggregate('speed_metrics_daily', NOW() - INTERVAL '1 day', NOW());
CALL refresh_continuous_aggregate('webrtc_metrics_hourly', NOW() - INTERVAL '3 hours', NOW());
CALL refresh_continuous_aggregate('system_health_hourly', NOW() - INTERVAL '3 hours', NOW());

-- Validation queries to verify aggregation accuracy
-- These should be run manually to verify the aggregations are working

-- Test 1: Verify ping metrics hourly aggregation
DO $$
DECLARE
    raw_avg NUMERIC;
    agg_avg NUMERIC;
    test_bucket TIMESTAMPTZ;
BEGIN
    -- Get the test bucket (2 hours ago, rounded to hour)
    SELECT time_bucket('1 hour', NOW() - INTERVAL '2 hours') INTO test_bucket;
    
    -- Calculate average from raw data
    SELECT AVG(latency_ms) INTO raw_avg
    FROM ping_metrics 
    WHERE target_host = '8.8.8.8' 
    AND time >= test_bucket 
    AND time < test_bucket + INTERVAL '1 hour'
    AND success = true;
    
    -- Get average from continuous aggregate
    SELECT avg_latency_ms INTO agg_avg
    FROM ping_metrics_hourly 
    WHERE target_host = '8.8.8.8' 
    AND bucket = test_bucket;
    
    -- Verify they match (within small tolerance for floating point)
    IF ABS(raw_avg - agg_avg) < 0.01 THEN
        RAISE NOTICE 'PASS: Ping metrics hourly aggregation test - Raw: %, Aggregate: %', raw_avg, agg_avg;
    ELSE
        RAISE NOTICE 'FAIL: Ping metrics hourly aggregation test - Raw: %, Aggregate: %', raw_avg, agg_avg;
    END IF;
END $$;

-- Test 2: Verify success rate calculation
DO $$
DECLARE
    raw_success_rate NUMERIC;
    agg_success_rate NUMERIC;
    test_bucket TIMESTAMPTZ;
BEGIN
    -- Get the test bucket (1 hour ago, rounded to hour)
    SELECT time_bucket('1 hour', NOW() - INTERVAL '1 hour') INTO test_bucket;
    
    -- Calculate success rate from raw data
    SELECT (COUNT(*) FILTER (WHERE success = true)::FLOAT / COUNT(*)) * 100 INTO raw_success_rate
    FROM ping_metrics 
    WHERE target_host = '8.8.8.8' 
    AND time >= test_bucket 
    AND time < test_bucket + INTERVAL '1 hour';
    
    -- Get success rate from continuous aggregate
    SELECT success_rate INTO agg_success_rate
    FROM ping_metrics_hourly 
    WHERE target_host = '8.8.8.8' 
    AND bucket = test_bucket;
    
    -- Verify they match
    IF ABS(raw_success_rate - agg_success_rate) < 0.01 THEN
        RAISE NOTICE 'PASS: Success rate calculation test - Raw: %%, Aggregate: %%', raw_success_rate, agg_success_rate;
    ELSE
        RAISE NOTICE 'FAIL: Success rate calculation test - Raw: %%, Aggregate: %%', raw_success_rate, agg_success_rate;
    END IF;
END $$;

-- Clean up test data
DELETE FROM ping_metrics WHERE time >= NOW() - INTERVAL '3 hours';
DELETE FROM speed_metrics WHERE time >= NOW() - INTERVAL '3 hours';
DELETE FROM webrtc_metrics WHERE time >= NOW() - INTERVAL '3 hours';
DELETE FROM system_health WHERE time >= NOW() - INTERVAL '3 hours';