# 🏠 Homelab Network Monitor

A lightweight, self-hosted network monitoring solution designed specifically for home labs and small networks. Track your internet connection quality, identify network issues, and monitor performance trends over time.

## 🎯 Perfect For

- **Home Lab Enthusiasts** - Monitor your self-hosted services and network infrastructure
- **Remote Workers** - Track connection stability for video calls and VPN performance  
- **Network Troubleshooting** - Identify patterns in connectivity issues and ISP problems
- **Performance Baseline** - Establish normal network behavior and catch degradation early
- **Internet Quality Monitoring** - Document ISP performance for support cases

## ✨ Features

- **🏓 Ping Monitoring** - Continuous latency and packet loss tracking to multiple targets (Google DNS, Cloudflare, OpenDNS)
- **🚀 Speed Tests** - Automated bandwidth testing to monitor your internet connection quality
- **📞 WebRTC Connectivity** - Test real-time communication paths (great for video call quality)
- **📊 TimescaleDB Storage** - Efficient time-series database optimized for network metrics
- **📈 Grafana Dashboards** - Beautiful, pre-configured visualizations of your network performance
- **🐳 Docker Deployment** - Single-command setup with no complex configuration
- **🔧 Homelab Ready** - Designed for local networks with sensible defaults

## 🚀 Quick Start

Get your network monitoring up and running in under 2 minutes:

```bash
# Clone and start monitoring
git clone <your-repo-url>
cd network-monitor
./scripts/deploy.sh deploy

# That's it! Check the status
./scripts/deploy.sh status
```

## 🌐 Access Your Dashboards

- **📊 Grafana Dashboard**: http://localhost:3001 (no login required - perfect for homelab!)
- **🗄️ Database Access**: localhost:5433 (user: monitor, password: postgres)

Open Grafana and start exploring your network metrics immediately. No complex setup, no authentication hassles.

## ⚙️ Configuration

Customize your monitoring setup by editing `monitoring-service/config/monitoring.yaml`:

```yaml
monitoring:
  intervals:
    ping: 10s        # How often to ping targets
    speed: 30m       # Speed test frequency  
    webrtc: 5m       # WebRTC connectivity checks
  targets:
    ping_hosts:      # Add your router, NAS, or other devices
      - "8.8.8.8"           # Google DNS
      - "1.1.1.1"           # Cloudflare DNS  
      - "192.168.1.1"       # Your router (example)
      - "192.168.1.100"     # Your NAS (example)
```

**Common Homelab Customizations:**
- Add your router's IP to monitor local network health
- Include your NAS, Pi-hole, or other critical services
- Adjust ping intervals based on your needs (faster = more data, more CPU usage)
- Add your ISP's DNS servers to monitor their performance

## 🛠️ Management Commands

```bash
# Essential commands for your homelab
./scripts/deploy.sh deploy          # Start monitoring (first time setup)
./scripts/deploy.sh status          # Check if everything is running
./scripts/deploy.sh logs            # View all service logs
./scripts/deploy.sh logs grafana    # View specific service logs
./scripts/deploy.sh stop            # Stop monitoring
./scripts/deploy.sh restart         # Restart all services
```

## 📊 What You'll Monitor

**Network Health Indicators:**
- **Ping Latency** - Response times to internet and local targets
- **Packet Loss** - Network reliability and connection drops  
- **Bandwidth** - Upload/download speeds over time
- **WebRTC Quality** - Real-time communication performance (video calls, gaming)

**Homelab Use Cases:**
- Detect when your ISP is having issues
- Monitor the impact of network changes or new equipment
- Track performance during peak usage hours
- Identify devices causing network congestion
- Document network quality for ISP support tickets

## 🏗️ Architecture

Simple, reliable, and homelab-friendly:

```
┌─────────────────────────────────────────────────────────────────┐
│                    🏠 Your Homelab Network                     │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌─────────────────┐    ┌──────────────────┐    ┌─────────────┐ │
│  │   🐍 Monitor    │    │   🗄️ TimescaleDB │    │ 📊 Grafana  │ │
│  │    Service      │───▶│   (Port 5433)    │◀───│ (Port 3001) │ │
│  │                 │    │                  │    │             │ │
│  │ • Ping Tests    │    │ • Time-series DB │    │ • Dashboards│ │
│  │ • Speed Tests   │    │ • Network Metrics│    │ • No Login  │ │
│  │ • WebRTC Tests  │    │ • Data Retention │    │ • Real-time │ │
│  └─────────────────┘    └──────────────────┘    └─────────────┘ │
│           │                                                     │
│           ▼                                                     │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │                🌐 Network Targets                          │ │
│  │                                                             │ │
│  │  🏠 Local Network        🌍 Internet Targets               │ │
│  │  • 192.168.1.1 (Router) • 8.8.8.8 (Google DNS)           │ │
│  │  • 192.168.1.100 (NAS)  • 1.1.1.1 (Cloudflare)           │ │
│  │  • 192.168.1.50 (Pi)    • Speed Test Servers              │ │
│  └─────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘

                          🐳 Docker Compose
                     (Everything containerized)
```

**Component Details:**
- **🐍 Monitoring Service** - Lightweight Python service that runs network tests and collects metrics
- **🗄️ TimescaleDB** - PostgreSQL with time-series extensions, perfect for network data  
- **📊 Grafana** - Beautiful dashboards with no-fuss access (no login required)
- **🐳 Docker Compose** - Everything containerized for easy deployment and updates

**Data Flow:**
1. Monitor service runs continuous network tests (ping, speed, WebRTC)
2. Metrics are stored in TimescaleDB with timestamps
3. Grafana queries the database and displays real-time dashboards
4. You access everything through your web browser at localhost:3001

## 🔧 Monitoring Service Deep Dive

The heart of the system is a Python-based monitoring service with a clean, modular architecture:

### 📁 Service Structure
```
monitoring-service/
├── src/
│   ├── main.py              # 🚀 Entry point & logging setup
│   ├── network_monitor.py   # 🎯 Main orchestrator & scheduler
│   ├── test_executor.py     # 🧪 Network test implementations
│   ├── database_writer.py   # 💾 Database operations & pooling
│   ├── config_manager.py    # ⚙️ Configuration & hot-reload
│   └── health_checker.py    # 🏥 Service health monitoring
├── config/
│   └── monitoring.yaml      # 📝 Your monitoring configuration
└── Dockerfile              # 🐳 Container definition
```

### 🎯 Core Components

**NetworkMonitor (Orchestrator)**
- Schedules tests based on your configuration intervals
- Manages graceful shutdown and service lifecycle
- Handles concurrent test execution with thread pools
- Provides health status reporting

**TestExecutor (The Worker)**
- **Ping Tests**: Uses system `ping` command with timeout & retry logic
- **Speed Tests**: Leverages `speedtest-cli` with server caching for efficiency  
- **WebRTC Tests**: Tests STUN connectivity + stream quality analysis
- **Concurrent Execution**: Runs multiple tests simultaneously for faster results

**DatabaseWriter (Data Persistence)**
- Connection pooling for efficient database operations
- Retry logic with exponential backoff for reliability
- Circuit breaker pattern to handle database outages gracefully
- Batch writes for optimal performance

**ConfigManager (Hot Configuration)**
- YAML configuration loading with validation
- Environment variable substitution (e.g., `${DB_PASSWORD}`)
- File watching for configuration changes without restarts
- Thread-safe configuration access

### 🔄 How It Works

1. **Startup**: Service loads config, connects to database, starts scheduler
2. **Scheduling**: Based on your intervals (ping: 10s, speed: 30m, webrtc: 5m)
3. **Test Execution**: 
   - Ping tests run every 10 seconds to all configured targets
   - Speed tests run every 30 minutes (configurable, cached for efficiency)
   - WebRTC tests check STUN servers and stream quality every 5 minutes
4. **Data Storage**: Results immediately written to TimescaleDB with timestamps
5. **Health Monitoring**: Continuous self-monitoring with `/health` endpoint

### 🛡️ Reliability Features

- **Timeout Protection**: All tests have configurable timeouts
- **Retry Logic**: Failed tests are retried with exponential backoff
- **Graceful Shutdown**: Running tests complete before service stops
- **Error Isolation**: One failing test doesn't affect others
- **Resource Limits**: Configurable thread pools prevent resource exhaustion
- **Health Checks**: Docker health checks ensure service availability

## 🔒 Security Note

This setup is designed for **internal homelab use** with convenience in mind:
- Default passwords are fine for local-only deployment
- Grafana authentication is disabled for easy access
- Services are bound to localhost by default
- Perfect for home networks not exposed to the internet

## 🤝 Contributing

Found a bug or want to add a feature? PRs welcome! This project aims to stay simple and focused on homelab network monitoring needs.

## 📝 License

MIT License - Use it, modify it, share it. Perfect for the homelab community!

---

**Happy monitoring!** 🏠📡 Track your network, optimize your homelab, and never wonder "is it my internet?" again.