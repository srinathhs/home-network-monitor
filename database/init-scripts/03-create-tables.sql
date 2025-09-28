-- Connect to the network_monitoring database
\c network_monitoring;

-- Create ping metrics table
CREATE TABLE ping_metrics (
    time TIMESTAMPTZ NOT NULL,
    target_host TEXT NOT NULL,
    latency_ms DOUBLE PRECISION,
    packet_loss DOUBLE PRECISION DEFAULT 0,
    success BOOLEAN NOT NULL,
    error_message TEXT
);

-- Create speed metrics table
CREATE TABLE speed_metrics (
    time TIMESTAMPTZ NOT NULL,
    download_mbps DOUBLE PRECISION,
    upload_mbps DOUBLE PRECISION,
    ping_ms DOUBLE PRECISION,
    server_location TEXT,
    test_duration_s INTEGER
);

-- Create WebRTC metrics table
CREATE TABLE webrtc_metrics (
    time TIMESTAMPTZ NOT NULL,
    stun_success_rate DOUBLE PRECISION,
    stream_success_rate DOUBLE PRECISION,
    avg_stun_latency_ms DOUBLE PRECISION,
    avg_throughput_mbps DOUBLE PRECISION,
    avg_jitter_ms DOUBLE PRECISION,
    quality_score DOUBLE PRECISION
);

-- Create system health table
CREATE TABLE system_health (
    time TIMESTAMPTZ NOT NULL,
    service_name TEXT NOT NULL,
    status TEXT NOT NULL,
    cpu_usage DOUBLE PRECISION,
    memory_usage DOUBLE PRECISION,
    uptime_seconds INTEGER
);

-- Convert tables to hypertables
SELECT create_hypertable('ping_metrics', 'time', chunk_time_interval => INTERVAL '1 day');
SELECT create_hypertable('speed_metrics', 'time', chunk_time_interval => INTERVAL '7 days');
SELECT create_hypertable('webrtc_metrics', 'time', chunk_time_interval => INTERVAL '1 day');
SELECT create_hypertable('system_health', 'time', chunk_time_interval => INTERVAL '1 day');

-- Create indexes for better query performance
CREATE INDEX idx_ping_metrics_target_time ON ping_metrics (target_host, time DESC);
CREATE INDEX idx_speed_metrics_time ON speed_metrics (time DESC);
CREATE INDEX idx_webrtc_metrics_time ON webrtc_metrics (time DESC);
CREATE INDEX idx_system_health_service_time ON system_health (service_name, time DESC);

-- Grant permissions to monitor user
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO monitor;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO monitor;