-- Connect to the network_monitoring database
\c network_monitoring;

-- Create continuous aggregates for ping metrics (hourly)
CREATE MATERIALIZED VIEW ping_metrics_hourly
WITH (timescaledb.continuous) AS
SELECT 
    time_bucket('1 hour', time) AS bucket,
    target_host,
    AVG(latency_ms) AS avg_latency_ms,
    MIN(latency_ms) AS min_latency_ms,
    MAX(latency_ms) AS max_latency_ms,
    PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY latency_ms) AS p95_latency_ms,
    PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY latency_ms) AS p99_latency_ms,
    AVG(packet_loss) AS avg_packet_loss,
    COUNT(*) AS total_tests,
    COUNT(*) FILTER (WHERE success = true) AS successful_tests,
    (COUNT(*) FILTER (WHERE success = true)::FLOAT / COUNT(*)) * 100 AS success_rate
FROM ping_metrics
GROUP BY bucket, target_host;

-- Create continuous aggregates for ping metrics (daily)
CREATE MATERIALIZED VIEW ping_metrics_daily
WITH (timescaledb.continuous) AS
SELECT 
    time_bucket('1 day', time) AS bucket,
    target_host,
    AVG(latency_ms) AS avg_latency_ms,
    MIN(latency_ms) AS min_latency_ms,
    MAX(latency_ms) AS max_latency_ms,
    PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY latency_ms) AS p95_latency_ms,
    PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY latency_ms) AS p99_latency_ms,
    AVG(packet_loss) AS avg_packet_loss,
    COUNT(*) AS total_tests,
    COUNT(*) FILTER (WHERE success = true) AS successful_tests,
    (COUNT(*) FILTER (WHERE success = true)::FLOAT / COUNT(*)) * 100 AS success_rate
FROM ping_metrics
GROUP BY bucket, target_host;

-- Create continuous aggregates for speed metrics (daily)
CREATE MATERIALIZED VIEW speed_metrics_daily
WITH (timescaledb.continuous) AS
SELECT 
    time_bucket('1 day', time) AS bucket,
    server_location,
    AVG(download_mbps) AS avg_download_mbps,
    MIN(download_mbps) AS min_download_mbps,
    MAX(download_mbps) AS max_download_mbps,
    PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY download_mbps) AS p95_download_mbps,
    AVG(upload_mbps) AS avg_upload_mbps,
    MIN(upload_mbps) AS min_upload_mbps,
    MAX(upload_mbps) AS max_upload_mbps,
    PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY upload_mbps) AS p95_upload_mbps,
    AVG(ping_ms) AS avg_ping_ms,
    COUNT(*) AS total_tests
FROM speed_metrics
GROUP BY bucket, server_location;

-- Create continuous aggregates for WebRTC metrics (hourly)
CREATE MATERIALIZED VIEW webrtc_metrics_hourly
WITH (timescaledb.continuous) AS
SELECT 
    time_bucket('1 hour', time) AS bucket,
    AVG(stun_success_rate) AS avg_stun_success_rate,
    MIN(stun_success_rate) AS min_stun_success_rate,
    AVG(stream_success_rate) AS avg_stream_success_rate,
    MIN(stream_success_rate) AS min_stream_success_rate,
    AVG(avg_stun_latency_ms) AS avg_stun_latency_ms,
    MAX(avg_stun_latency_ms) AS max_stun_latency_ms,
    AVG(avg_throughput_mbps) AS avg_throughput_mbps,
    MIN(avg_throughput_mbps) AS min_throughput_mbps,
    AVG(avg_jitter_ms) AS avg_jitter_ms,
    MAX(avg_jitter_ms) AS max_jitter_ms,
    AVG(quality_score) AS avg_quality_score,
    MIN(quality_score) AS min_quality_score,
    COUNT(*) AS total_tests
FROM webrtc_metrics
GROUP BY bucket;

-- Create continuous aggregates for system health (hourly)
CREATE MATERIALIZED VIEW system_health_hourly
WITH (timescaledb.continuous) AS
SELECT 
    time_bucket('1 hour', time) AS bucket,
    service_name,
    AVG(cpu_usage) AS avg_cpu_usage,
    MAX(cpu_usage) AS max_cpu_usage,
    AVG(memory_usage) AS avg_memory_usage,
    MAX(memory_usage) AS max_memory_usage,
    MAX(uptime_seconds) AS max_uptime_seconds,
    COUNT(*) AS total_reports
FROM system_health
GROUP BY bucket, service_name;