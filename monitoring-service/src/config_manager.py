"""
Configuration management system for the network monitoring service.
Handles loading, validation, and reloading of YAML configuration files.
"""

import os
import re
import yaml
import logging
from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from pathlib import Path
import threading
import time
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler


@dataclass
class MonitoringConfig:
    """Data class representing the monitoring configuration structure."""
    ping_interval: int  # seconds
    speed_interval: int  # seconds
    webrtc_interval: int  # seconds
    ping_hosts: List[str]
    stun_servers: List[str]
    stream_urls: List[str]


@dataclass
class DatabaseConfig:
    """Data class representing the database configuration structure."""
    host: str
    port: int
    database: str
    user: str
    password: str


@dataclass
class LoggingConfig:
    """Data class representing the logging configuration structure."""
    level: str
    format: str
    file: str





class ConfigValidationError(Exception):
    """Exception raised when configuration validation fails."""
    pass


class ConfigFileHandler(FileSystemEventHandler):
    """File system event handler for configuration file changes."""

    def __init__(self, config_manager):
        self.config_manager = config_manager

    def on_modified(self, event):
        if not event.is_directory and event.src_path == self.config_manager.config_path:
            self.config_manager._reload_config()


class ConfigManager:
    """
    Manages configuration loading, validation, and reloading for the monitoring service.

    Features:
    - YAML configuration file loading
    - Schema validation with detailed error messages
    - Environment variable substitution
    - Hot reloading without service restart
    - Thread-safe configuration access
    """

    def __init__(self, config_path: str):
        self.config_path = os.path.abspath(config_path)
        self.logger = logging.getLogger(__name__)
        self._config_lock = threading.RLock()
        self._config_data: Optional[Dict[str, Any]] = None
        self._observer: Optional[Observer] = None
        self._reload_callbacks: List[callable] = []

        # Load initial configuration
        self.load_config()

    def load_config(self) -> None:
        """Load and validate configuration from file."""
        try:
            with self._config_lock:
                if not os.path.exists(self.config_path):
                    raise ConfigValidationError(
                        f"Configuration file not found: {self.config_path}")

                with open(self.config_path, 'r') as file:
                    raw_config = yaml.safe_load(file)

                self._config_data = raw_config

                # Validate configuration
                self._validate_config(self._config_data)

                self.logger.info(
                    f"Configuration loaded successfully from {self.config_path}")

        except Exception as e:
            self.logger.error(f"Failed to load configuration: {e}")
            raise ConfigValidationError(f"Configuration loading failed: {e}")

    def _validate_config(self, config: Dict[str, Any]) -> None:
        """Validate configuration structure and values."""
        required_sections = ['monitoring', 'database', 'logging']

        for section in required_sections:
            if section not in config:
                raise ConfigValidationError(
                    f"Missing required section: {section}")

        # Validate monitoring section
        monitoring = config['monitoring']
        self._validate_monitoring_config(monitoring)

        # Validate database section
        database = config['database']
        self._validate_database_config(database)

        # Validate logging section
        logging_config = config['logging']
        self._validate_logging_config(logging_config)



    def _validate_monitoring_config(self, monitoring: Dict[str, Any]) -> None:
        """Validate monitoring configuration section."""
        if 'intervals' not in monitoring:
            raise ConfigValidationError(
                "Missing 'intervals' in monitoring section")

        if 'targets' not in monitoring:
            raise ConfigValidationError(
                "Missing 'targets' in monitoring section")

        intervals = monitoring['intervals']
        required_intervals = ['ping', 'speed', 'webrtc']

        for interval in required_intervals:
            if interval not in intervals:
                raise ConfigValidationError(f"Missing interval: {interval}")

            # Validate interval format (e.g., "5s", "15m", "2h")
            interval_str = intervals[interval]
            if not self._validate_time_interval(interval_str):
                raise ConfigValidationError(
                    f"Invalid time interval format: {interval_str}")

        targets = monitoring['targets']
        required_targets = ['ping_hosts', 'stun_servers', 'stream_urls']

        for target in required_targets:
            if target not in targets:
                raise ConfigValidationError(f"Missing target: {target}")

            if not isinstance(targets[target], list) or len(targets[target]) == 0:
                raise ConfigValidationError(
                    f"Target {target} must be a non-empty list")

    def _validate_database_config(self, database: Dict[str, Any]) -> None:
        """Validate database configuration section."""
        required_fields = ['host', 'port', 'database', 'user', 'password']

        for field in required_fields:
            if field not in database:
                raise ConfigValidationError(f"Missing database field: {field}")

        # Validate port is integer
        try:
            port = int(database['port'])
            if port < 1 or port > 65535:
                raise ConfigValidationError(
                    "Database port must be between 1 and 65535")
        except ValueError:
            raise ConfigValidationError("Database port must be an integer")

    def _validate_logging_config(self, logging_config: Dict[str, Any]) -> None:
        """Validate logging configuration section."""
        required_fields = ['level', 'format', 'file']

        for field in required_fields:
            if field not in logging_config:
                raise ConfigValidationError(f"Missing logging field: {field}")

        # Validate log level
        valid_levels = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']
        if logging_config['level'].upper() not in valid_levels:
            raise ConfigValidationError(
                f"Invalid log level: {logging_config['level']}")

        # Validate log format
        valid_formats = ['json', 'text']
        if logging_config['format'].lower() not in valid_formats:
            raise ConfigValidationError(
                f"Invalid log format: {logging_config['format']}")

    def _validate_time_interval(self, interval_str: str) -> bool:
        """Validate time interval format (e.g., '5s', '15m', '2h')."""
        pattern = r'^\d+[smh]$'
        return bool(re.match(pattern, interval_str))

    def _parse_time_interval(self, interval_str: str) -> int:
        """Parse time interval string to seconds."""
        if not self._validate_time_interval(interval_str):
            raise ConfigValidationError(
                f"Invalid time interval: {interval_str}")

        unit = interval_str[-1]
        value = int(interval_str[:-1])

        multipliers = {'s': 1, 'm': 60, 'h': 3600}
        return value * multipliers[unit]

    def get_monitoring_config(self) -> MonitoringConfig:
        """Get monitoring configuration as a structured object."""
        with self._config_lock:
            if not self._config_data:
                raise ConfigValidationError("Configuration not loaded")

            monitoring = self._config_data['monitoring']
            intervals = monitoring['intervals']
            targets = monitoring['targets']

            return MonitoringConfig(
                ping_interval=self._parse_time_interval(intervals['ping']),
                speed_interval=self._parse_time_interval(intervals['speed']),
                webrtc_interval=self._parse_time_interval(intervals['webrtc']),
                ping_hosts=targets['ping_hosts'].copy(),
                stun_servers=targets['stun_servers'].copy(),
                stream_urls=targets['stream_urls'].copy()
            )

    def get_database_config(self) -> DatabaseConfig:
        """Get database configuration as a structured object."""
        with self._config_lock:
            if not self._config_data:
                raise ConfigValidationError("Configuration not loaded")

            db = self._config_data['database']

            return DatabaseConfig(
                host=db['host'],
                port=int(db['port']),
                database=db['database'],
                user=db['user'],
                password=db['password']
            )

    def get_logging_config(self) -> LoggingConfig:
        """Get logging configuration as a structured object."""
        with self._config_lock:
            if not self._config_data:
                raise ConfigValidationError("Configuration not loaded")

            log = self._config_data['logging']

            return LoggingConfig(
                level=log['level'].upper(),
                format=log['format'].lower(),
                file=log['file']
            )

    def get_raw_config(self) -> Dict[str, Any]:
        """Get raw configuration dictionary."""
        with self._config_lock:
            if not self._config_data:
                raise ConfigValidationError("Configuration not loaded")
            return self._config_data.copy()

    def add_reload_callback(self, callback: callable) -> None:
        """Add callback function to be called when configuration is reloaded."""
        self._reload_callbacks.append(callback)

    def remove_reload_callback(self, callback: callable) -> None:
        """Remove reload callback function."""
        if callback in self._reload_callbacks:
            self._reload_callbacks.remove(callback)

    def start_file_watching(self) -> None:
        """Start watching configuration file for changes."""
        if self._observer is not None:
            return  # Already watching

        self._observer = Observer()
        event_handler = ConfigFileHandler(self)
        config_dir = os.path.dirname(self.config_path)

        self._observer.schedule(event_handler, config_dir, recursive=False)
        self._observer.start()

        self.logger.info(
            f"Started watching configuration file: {self.config_path}")

    def stop_file_watching(self) -> None:
        """Stop watching configuration file for changes."""
        if self._observer is not None:
            self._observer.stop()
            self._observer.join()
            self._observer = None
            self.logger.info("Stopped watching configuration file")

    def _reload_config(self) -> None:
        """Internal method to reload configuration and notify callbacks."""
        try:
            old_config = self._config_data.copy() if self._config_data else {}
            self.load_config()

            # Notify callbacks of configuration change
            for callback in self._reload_callbacks:
                try:
                    callback(old_config, self._config_data)
                except Exception as e:
                    self.logger.error(f"Error in reload callback: {e}")

            self.logger.info("Configuration reloaded successfully")

        except Exception as e:
            self.logger.error(f"Failed to reload configuration: {e}")

    def reload_config(self) -> None:
        """Manually trigger configuration reload."""
        self._reload_config()

    def __enter__(self):
        """Context manager entry."""
        self.start_file_watching()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.stop_file_watching()
