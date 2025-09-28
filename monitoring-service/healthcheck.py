#!/usr/bin/env python3
"""
Health check script for the Network Monitoring Service.
This script is used by Docker's HEALTHCHECK instruction.
"""

import sys
import os
import time
import logging
from pathlib import Path

# Add src directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

try:
    from health_checker import HealthChecker
    from config_manager import ConfigManager
except ImportError as e:
    print(f"Failed to import required modules: {e}")
    sys.exit(1)


def main():
    """Perform health check and exit with appropriate code."""
    try:
        # Load configuration
        config_path = os.getenv('CONFIG_PATH', '/app/config/monitoring.yaml')
        
        if not os.path.exists(config_path):
            print(f"Configuration file not found: {config_path}")
            sys.exit(1)
        
        config_manager = ConfigManager(config_path)
        config = config_manager.get_config()
        
        # Initialize health checker
        health_checker = HealthChecker(config)
        
        # Perform health check
        health_status = health_checker.check_system_health()
        
        # Check if system is healthy
        if health_status.get('healthy', False):
            print("Health check passed")
            sys.exit(0)
        else:
            print(f"Health check failed: {health_status.get('message', 'Unknown error')}")
            sys.exit(1)
            
    except Exception as e:
        print(f"Health check error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()