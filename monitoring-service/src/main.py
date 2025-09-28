#!/usr/bin/env python3
"""
Main entry point for the Network Monitoring Service.
"""

import os
import sys
import signal
import logging
import time
from pathlib import Path

from .network_monitor import NetworkMonitor


def setup_logging():
    """Configure logging for the monitoring service."""
    log_level = os.getenv('LOG_LEVEL', 'INFO').upper()
    log_format = os.getenv('LOG_FORMAT', 'json')
    
    if log_format.lower() == 'json':
        import json
        import datetime
        
        class JSONFormatter(logging.Formatter):
            def format(self, record):
                log_entry = {
                    'timestamp': datetime.datetime.utcnow().isoformat(),
                    'level': record.levelname,
                    'logger': record.name,
                    'message': record.getMessage(),
                    'module': record.module,
                    'function': record.funcName,
                    'line': record.lineno
                }
                if record.exc_info:
                    log_entry['exception'] = self.formatException(record.exc_info)
                return json.dumps(log_entry)
        
        formatter = JSONFormatter()
    else:
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
    
    # Configure root logger
    log_dir = os.getenv('LOG_DIR', './logs')
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, 'network-monitor.log')
    
    logging.basicConfig(
        level=getattr(logging, log_level),
        format='%(message)s' if log_format.lower() == 'json' else None,
        handlers=[
            logging.FileHandler(log_file)
        ]
    )
    
    # Set formatter for all handlers
    for handler in logging.getLogger().handlers:
        handler.setFormatter(formatter)


def main():
    """Main function to start the network monitoring service."""
    setup_logging()
    logger = logging.getLogger(__name__)
    
    logger.info("Starting Network Monitoring Service")
    
    # Configuration file path
    config_path = os.getenv('CONFIG_PATH', '/app/config/monitoring.yaml')
    
    if not os.path.exists(config_path):
        logger.error(f"Configuration file not found: {config_path}")
        sys.exit(1)
    
    # Initialize the network monitor
    try:
        monitor = NetworkMonitor(config_path)
    except Exception as e:
        logger.error(f"Failed to initialize NetworkMonitor: {e}")
        sys.exit(1)
    
    # Set up signal handlers for graceful shutdown
    def signal_handler(signum, frame):
        logger.info(f"Received signal {signum}, shutting down gracefully...")
        monitor.stop_monitoring()
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Start monitoring
    try:
        logger.info("Network monitoring service started successfully")
        monitor.start_monitoring()
        
        # Keep the main thread alive
        logger.info("Monitoring service is running. Press Ctrl+C to stop.")
        while monitor.is_running:
            time.sleep(1)
            
    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt, shutting down...")
    except Exception as e:
        logger.error(f"Unexpected error in monitoring service: {e}")
        sys.exit(1)
    finally:
        monitor.stop_monitoring()
        logger.info("Network monitoring service stopped")


if __name__ == "__main__":
    main()