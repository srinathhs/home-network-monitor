FROM python:3.11

WORKDIR /app

# Install system dependencies including PostgreSQL client
RUN apt-get update && apt-get install -y \
    iputils-ping \
    curl \
    dnsutils \
    net-tools \
    postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user for security
RUN groupadd -r monitor && useradd -r -g monitor monitor

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY src/ ./src/

# Copy configuration
COPY config/ ./config/

# Create necessary directories and set permissions
RUN mkdir -p /var/log && \
    chown -R monitor:monitor /app /var/log

# Add health check script
COPY --chown=monitor:monitor healthcheck.py ./

# Switch to non-root user
USER monitor

# Expose health check port
EXPOSE 8080

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD python healthcheck.py || exit 1

# Start the monitoring service directly
CMD ["python", "-m", "src.main"]