-- Connect to the network_monitoring database
\c network_monitoring;

-- Create retention policies for data lifecycle management
-- Raw data: 30 days, Hourly aggregates: 1 year, Daily aggregates: 5 years

-- Retention policy for raw ping metrics (30 days)
SELECT add_retention_policy('ping_metrics', INTERVAL '30 days');

-- Retention policy for raw speed metrics (30 days)
SELECT add_retention_policy('speed_metrics', INTERVAL '30 days');

-- Retention policy for raw WebRTC metrics (30 days)
SELECT add_retention_policy('webrtc_metrics', INTERVAL '30 days');

-- Retention policy for raw system health metrics (30 days)
SELECT add_retention_policy('system_health', INTERVAL '30 days');

-- Retention policy for hourly aggregates (1 year)
SELECT add_retention_policy('ping_metrics_hourly', INTERVAL '1 year');
SELECT add_retention_policy('webrtc_metrics_hourly', INTERVAL '1 year');
SELECT add_retention_policy('system_health_hourly', INTERVAL '1 year');

-- Retention policy for daily aggregates (5 years)
SELECT add_retention_policy('ping_metrics_daily', INTERVAL '5 years');
SELECT add_retention_policy('speed_metrics_daily', INTERVAL '5 years');