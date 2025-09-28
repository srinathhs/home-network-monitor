"""
Main NetworkMonitor orchestrator class for the network monitoring service.
Handles service startup, shutdown, scheduled test execution, and graceful shutdown.
"""

import logging
import signal
import sys
import time
import threading
from typing import Dict, Any, Optional
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, Future
import schedule
import json

from .config_manager import ConfigManager, ConfigValidationError
from .database_writer import DatabaseWriter
from .test_executor import TestExecutor
from .health_checker import HealthChecker


class NetworkMonitor:
    """
    Main orchestrator class for the network monitoring service.
    
    Features:
    - Service startup, shutdown, and health monitoring
    - Scheduled test execution based on configuration intervals
    - Graceful shutdown handling for running tests
    - Configuration reload without service restart
    - Health status reporting and logging
    """
    
    def __init__(self, config_path: str):
        """
        Initialize NetworkMonitor with configuration file path.
        
        Args:
            config_path: Path to YAML configuration file
        """
        self.config_path = config_path
        self.logger = logging.getLogger(__name__)
        
        # Core components
        self.config_manager: Optional[ConfigManager] = None
        self.database_writer: Optional[DatabaseWriter] = None
        self.test_executor: Optional[TestExecutor] = None
        self.health_checker: Optional[HealthChecker] = None
        
        # Service state
        self.is_running = False
        self.is_shutting_down = False
        self.start_time: Optional[datetime] = None
        
        # Threading
        self.scheduler_thread: Optional[threading.Thread] = None
        self.test_executor_pool = ThreadPoolExecutor(max_workers=5, thread_name_prefix="test-")
        self.running_tests: Dict[str, Future] = {}
        self.running_tests_lock = threading.Lock()
        
        # Statistics
        self.test_stats = {
            'ping_tests_completed': 0,
            'speed_tests_completed': 0,
            'webrtc_tests_completed': 0,
            'ping_tests_failed': 0,
            'speed_tests_failed': 0,
            'webrtc_tests_failed': 0,
            'last_ping_test': None,
            'last_speed_test': None,
            'last_webrtc_test': None
        }
        self.stats_lock = threading.Lock()
        
        # Setup signal handlers for graceful shutdown
        self._setup_signal_handlers()
    
    def _setup_signal_handlers(self):
        """Setup signal handlers for graceful shutdown."""
        def signal_handler(signum, frame):
            self.logger.info(f"Received signal {signum}, initiating graceful shutdown...")
            self.stop_monitoring()
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
    
    def start_monitoring(self) -> None:
        """
        Start the monitoring service.
        
        Initializes all components, sets up scheduled tests, and begins monitoring.
        """
        if self.is_running:
            self.logger.warning("Monitoring service is already running")
            return
        
        try:
            self.logger.info("Starting network monitoring service...")
            self.start_time = datetime.now(timezone.utc)
            
            # Initialize configuration manager
            self.logger.info(f"Loading configuration from {self.config_path}")
            self.config_manager = ConfigManager(self.config_path)
            self.config_manager.add_reload_callback(self._on_config_reload)
            self.config_manager.start_file_watching()
            
            # Setup logging based on configuration
            self._setup_logging()
            
            # Initialize database writer
            self.logger.info("Initializing database connection...")
            db_config = self.config_manager.get_database_config()
            self.database_writer = DatabaseWriter({
                'host': db_config.host,
                'port': db_config.port,
                'database': db_config.database,
                'user': db_config.user,
                'password': db_config.password
            })
            
            # Test database connection
            healthy, message = self.database_writer.health_check()
            if not healthy:
                raise RuntimeError(f"Database health check failed: {message}")
            self.logger.info("Database connection established successfully")
            
            # Initialize test executor
            self.logger.info("Initializing test executor...")
            self.test_executor = TestExecutor(
                ping_timeout=30,
                speed_timeout=180,
                webrtc_timeout=90,
                max_retries=2
            )
            
            # Initialize health checker
            self.logger.info("Initializing health checker...")
            self.health_checker = HealthChecker(
                metrics_history_size=1000,
                health_check_interval=60
            )
            self.health_checker.start_monitoring(self.start_time)
            
            # Setup scheduled tests
            self._setup_scheduled_tests()
            
            # Start scheduler thread
            self.is_running = True
            self.scheduler_thread = threading.Thread(
                target=self._scheduler_loop,
                name="scheduler",
                daemon=True
            )
            self.scheduler_thread.start()
            
            self.logger.info("Network monitoring service started successfully")
            
        except Exception as e:
            self.logger.error(f"Failed to start monitoring service: {e}")
            self._cleanup_resources()
            raise
    
    def _setup_logging(self):
        """Setup logging configuration based on config file."""
        try:
            log_config = self.config_manager.get_logging_config()
            
            # Configure root logger
            root_logger = logging.getLogger()
            root_logger.setLevel(getattr(logging, log_config.level))
            
            # Clear existing handlers
            for handler in root_logger.handlers[:]:
                root_logger.removeHandler(handler)
            
            # Create formatter
            if log_config.format == 'json':
                formatter = logging.Formatter(
                    '{"timestamp": "%(asctime)s", "level": "%(levelname)s", '
                    '"logger": "%(name)s", "message": "%(message)s"}'
                )
            else:
                formatter = logging.Formatter(
                    '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
                )
            
            # Add file handler
            file_handler = logging.FileHandler(log_config.file)
            file_handler.setFormatter(formatter)
            root_logger.addHandler(file_handler)
            
            self.logger.info(f"Logging configured: level={log_config.level}, format={log_config.format}, file={log_config.file}")
            
        except Exception as e:
            self.logger.error(f"Failed to setup logging: {e}")
    
    def _setup_scheduled_tests(self):
        """Setup scheduled test execution based on configuration."""
        try:
            monitoring_config = self.config_manager.get_monitoring_config()
            
            # Clear existing scheduled jobs
            schedule.clear()
            
            # Schedule ping tests
            schedule.every(monitoring_config.ping_interval).seconds.do(
                self._schedule_ping_test
            )
            
            # Schedule speed tests
            schedule.every(monitoring_config.speed_interval).seconds.do(
                self._schedule_speed_test
            )
            
            # Schedule WebRTC tests
            schedule.every(monitoring_config.webrtc_interval).seconds.do(
                self._schedule_webrtc_test
            )
            
            # Schedule health reporting (every 5 minutes)
            schedule.every(300).seconds.do(self._schedule_health_report)
            
            self.logger.info(f"Scheduled tests: ping every {monitoring_config.ping_interval}s, "
                           f"speed every {monitoring_config.speed_interval}s, "
                           f"webrtc every {monitoring_config.webrtc_interval}s")
            
        except Exception as e:
            self.logger.error(f"Failed to setup scheduled tests: {e}")
            raise
    
    def _scheduler_loop(self):
        """Main scheduler loop that runs scheduled tests."""
        self.logger.info("Scheduler thread started")
        
        while self.is_running and not self.is_shutting_down:
            try:
                schedule.run_pending()
                time.sleep(1)  # Check every second
            except Exception as e:
                self.logger.error(f"Error in scheduler loop: {e}")
                time.sleep(5)  # Wait before retrying
        
        self.logger.info("Scheduler thread stopped")
    
    def _schedule_ping_test(self):
        """Schedule ping test execution."""
        if self.is_shutting_down:
            return
        
        test_name = "ping_test"
        
        # Check if ping test is already running
        with self.running_tests_lock:
            if test_name in self.running_tests and not self.running_tests[test_name].done():
                self.logger.debug("Ping test already running, skipping...")
                return
        
        # Submit ping test
        future = self.test_executor_pool.submit(self._execute_ping_test)
        
        with self.running_tests_lock:
            self.running_tests[test_name] = future
        
        # Add callback to handle completion
        future.add_done_callback(lambda f: self._on_test_completed(test_name, f))
    
    def _schedule_speed_test(self):
        """Schedule speed test execution."""
        if self.is_shutting_down:
            return
        
        test_name = "speed_test"
        
        # Check if speed test is already running
        with self.running_tests_lock:
            if test_name in self.running_tests and not self.running_tests[test_name].done():
                self.logger.debug("Speed test already running, skipping...")
                return
        
        # Submit speed test
        future = self.test_executor_pool.submit(self._execute_speed_test)
        
        with self.running_tests_lock:
            self.running_tests[test_name] = future
        
        # Add callback to handle completion
        future.add_done_callback(lambda f: self._on_test_completed(test_name, f))
    
    def _schedule_webrtc_test(self):
        """Schedule WebRTC test execution."""
        if self.is_shutting_down:
            return
        
        test_name = "webrtc_test"
        
        # Check if WebRTC test is already running
        with self.running_tests_lock:
            if test_name in self.running_tests and not self.running_tests[test_name].done():
                self.logger.debug("WebRTC test already running, skipping...")
                return
        
        # Submit WebRTC test
        future = self.test_executor_pool.submit(self._execute_webrtc_test)
        
        with self.running_tests_lock:
            self.running_tests[test_name] = future
        
        # Add callback to handle completion
        future.add_done_callback(lambda f: self._on_test_completed(test_name, f))
    
    def _schedule_health_report(self):
        """Schedule health status reporting."""
        if self.is_shutting_down:
            return
        
        try:
            # Collect comprehensive health metrics
            if self.health_checker:
                running_tests_count = 0
                with self.running_tests_lock:
                    running_tests_count = sum(1 for f in self.running_tests.values() if not f.done())
                
                health_metrics = self.health_checker.collect_comprehensive_metrics(
                    database_writer=self.database_writer,
                    active_tests_count=running_tests_count
                )
                
                # System health monitoring removed for simplicity
                self.logger.debug("Health check completed")
            
        except Exception as e:
            self.logger.error(f"Failed to report health status: {e}") 
   
    def _execute_ping_test(self):
        """Execute ping test and write results to database."""
        start_time = time.time()
        success = False
        error_message = None
        
        try:
            monitoring_config = self.config_manager.get_monitoring_config()
            results = self.test_executor.execute_ping_test(monitoring_config.ping_hosts)
            
            # Write results to database
            self.database_writer.write_ping_metrics(results)
            
            # Check if any tests succeeded
            success = any(r.success for r in results)
            if not success:
                error_message = "All ping tests failed"
            
            # Update statistics
            with self.stats_lock:
                self.test_stats['ping_tests_completed'] += 1
                self.test_stats['last_ping_test'] = datetime.now(timezone.utc).isoformat()
                
                # Count failures
                failed_count = sum(1 for r in results if not r.success)
                if failed_count > 0:
                    self.test_stats['ping_tests_failed'] += failed_count
            
            self.logger.debug(f"Ping test completed: {len(results)} targets tested")
            
        except Exception as e:
            success = False
            error_message = str(e)
            with self.stats_lock:
                self.test_stats['ping_tests_failed'] += 1
            self.logger.error(f"Ping test execution failed: {e}")
        
        finally:
            # Record test result in health checker
            if self.health_checker:
                execution_time_ms = (time.time() - start_time) * 1000
                self.health_checker.record_test_result(
                    'ping', success, execution_time_ms, error_message
                )
    
    def _execute_speed_test(self):
        """Execute speed test and write results to database."""
        start_time = time.time()
        success = False
        error_message = None
        
        try:
            result = self.test_executor.execute_speed_test()
            
            # Write result to database
            self.database_writer.write_speed_metrics([result])
            
            # Check if test succeeded
            success = result.error_message is None
            error_message = result.error_message
            
            # Update statistics
            with self.stats_lock:
                self.test_stats['speed_tests_completed'] += 1
                self.test_stats['last_speed_test'] = datetime.now(timezone.utc).isoformat()
                
                if result.error_message:
                    self.test_stats['speed_tests_failed'] += 1
            
            if result.error_message:
                self.logger.warning(f"Speed test completed with error: {result.error_message}")
            else:
                self.logger.debug(f"Speed test completed: {result.download_mbps:.1f} Mbps down, {result.upload_mbps:.1f} Mbps up")
            
        except Exception as e:
            success = False
            error_message = str(e)
            with self.stats_lock:
                self.test_stats['speed_tests_failed'] += 1
            self.logger.error(f"Speed test execution failed: {e}")
        
        finally:
            # Record test result in health checker
            if self.health_checker:
                execution_time_ms = (time.time() - start_time) * 1000
                self.health_checker.record_test_result(
                    'speed', success, execution_time_ms, error_message
                )
    
    def _execute_webrtc_test(self):
        """Execute WebRTC test and write results to database."""
        start_time = time.time()
        success = False
        error_message = None
        
        try:
            monitoring_config = self.config_manager.get_monitoring_config()
            result = self.test_executor.execute_webrtc_test(
                monitoring_config.stun_servers,
                monitoring_config.stream_urls
            )
            
            # Write result to database
            self.database_writer.write_webrtc_metrics([result])
            
            # Check if test succeeded
            success = result.error_message is None
            error_message = result.error_message
            
            # Update statistics
            with self.stats_lock:
                self.test_stats['webrtc_tests_completed'] += 1
                self.test_stats['last_webrtc_test'] = datetime.now(timezone.utc).isoformat()
                
                if result.error_message:
                    self.test_stats['webrtc_tests_failed'] += 1
            
            if result.error_message:
                self.logger.warning(f"WebRTC test completed with error: {result.error_message}")
            else:
                self.logger.debug(f"WebRTC test completed: quality score {result.quality_score:.1f}")
            
        except Exception as e:
            success = False
            error_message = str(e)
            with self.stats_lock:
                self.test_stats['webrtc_tests_failed'] += 1
            self.logger.error(f"WebRTC test execution failed: {e}")
        
        finally:
            # Record test result in health checker
            if self.health_checker:
                execution_time_ms = (time.time() - start_time) * 1000
                self.health_checker.record_test_result(
                    'webrtc', success, execution_time_ms, error_message
                )
    
    def _on_test_completed(self, test_name: str, future: Future):
        """Handle test completion callback."""
        try:
            # Remove from running tests
            with self.running_tests_lock:
                if test_name in self.running_tests:
                    del self.running_tests[test_name]
            
            # Check for exceptions
            if future.exception():
                self.logger.error(f"Test {test_name} failed with exception: {future.exception()}")
            
        except Exception as e:
            self.logger.error(f"Error handling test completion for {test_name}: {e}")
    
    def _on_config_reload(self, old_config: Dict[str, Any], new_config: Dict[str, Any]):
        """Handle configuration reload callback."""
        try:
            self.logger.info("Configuration reloaded, updating scheduled tests...")
            
            # Record configuration reload in health checker
            if self.health_checker:
                self.health_checker.record_configuration_reload()
            
            # Update logging configuration
            self._setup_logging()
            
            # Update scheduled tests
            self._setup_scheduled_tests()
            
            # Recreate database writer if database config changed
            old_db = old_config.get('database', {})
            new_db = new_config.get('database', {})
            
            if old_db != new_db:
                self.logger.info("Database configuration changed, reconnecting...")
                
                # Close old connection
                if self.database_writer:
                    self.database_writer.close()
                
                # Create new connection
                db_config = self.config_manager.get_database_config()
                self.database_writer = DatabaseWriter({
                    'host': db_config.host,
                    'port': db_config.port,
                    'database': db_config.database,
                    'user': db_config.user,
                    'password': db_config.password
                })
                
                # Test new connection
                healthy, message = self.database_writer.health_check()
                if not healthy:
                    self.logger.error(f"New database connection failed: {message}")
                else:
                    self.logger.info("Database reconnection successful")
            
        except Exception as e:
            self.logger.error(f"Error handling configuration reload: {e}")
    
    def stop_monitoring(self) -> None:
        """
        Stop the monitoring service gracefully.
        
        Waits for running tests to complete before shutting down.
        """
        if not self.is_running:
            self.logger.warning("Monitoring service is not running")
            return
        
        self.logger.info("Stopping network monitoring service...")
        self.is_shutting_down = True
        
        try:
            # Stop scheduler
            self.is_running = False
            
            if self.scheduler_thread and self.scheduler_thread.is_alive():
                self.logger.info("Waiting for scheduler thread to stop...")
                self.scheduler_thread.join(timeout=10)
                if self.scheduler_thread.is_alive():
                    self.logger.warning("Scheduler thread did not stop gracefully")
            
            # Wait for running tests to complete
            self._wait_for_running_tests()
            
            # Cleanup resources
            self._cleanup_resources()
            
            self.logger.info("Network monitoring service stopped successfully")
            
        except Exception as e:
            self.logger.error(f"Error during service shutdown: {e}")
            self._cleanup_resources()
    
    def _wait_for_running_tests(self, timeout: int = 30):
        """Wait for all running tests to complete."""
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            with self.running_tests_lock:
                running_count = sum(1 for f in self.running_tests.values() if not f.done())
                
                if running_count == 0:
                    self.logger.info("All tests completed")
                    return
                
                self.logger.info(f"Waiting for {running_count} tests to complete...")
            
            time.sleep(1)
        
        # Force cancel remaining tests
        with self.running_tests_lock:
            for test_name, future in self.running_tests.items():
                if not future.done():
                    self.logger.warning(f"Cancelling test: {test_name}")
                    future.cancel()
    
    def _cleanup_resources(self):
        """Clean up all resources."""
        try:
            # Shutdown test executor pool
            if self.test_executor_pool:
                self.test_executor_pool.shutdown(wait=True)
                self.logger.debug("Test executor pool shut down")
            
            # Close test executor
            if self.test_executor:
                self.test_executor.close()
                self.logger.debug("Test executor closed")
            
            # Close database writer
            if self.database_writer:
                self.database_writer.close()
                self.logger.debug("Database writer closed")
            
            # Stop config file watching
            if self.config_manager:
                self.config_manager.stop_file_watching()
                self.logger.debug("Configuration file watching stopped")
            
        except Exception as e:
            self.logger.error(f"Error during resource cleanup: {e}")
    
    def reload_config(self) -> None:
        """Manually trigger configuration reload."""
        if not self.config_manager:
            raise RuntimeError("Configuration manager not initialized")
        
        self.logger.info("Manually reloading configuration...")
        self.config_manager.reload_config()
    
    def get_health_status(self) -> Dict[str, Any]:
        """
        Get comprehensive health status of the monitoring service.
        
        Returns:
            Dictionary containing health status information
        """
        try:
            # Get health summary from health checker if available
            if self.health_checker:
                health_summary = self.health_checker.get_health_summary()
                
                # Add service-specific information
                health_summary.update({
                    "service_status": "running" if self.is_running else "stopped",
                    "is_shutting_down": self.is_shutting_down,
                    "configuration": {
                        "config_path": self.config_path,
                        "file_watching": self.config_manager.config_path if self.config_manager else None
                    }
                })
                
                return health_summary
            
            # Fallback to basic health status if health checker not available
            uptime_seconds = None
            if self.start_time:
                uptime_seconds = (datetime.now(timezone.utc) - self.start_time).total_seconds()
            
            # Database health check
            db_healthy = False
            db_status = "unknown"
            if self.database_writer:
                db_healthy, db_status = self.database_writer.health_check()
            
            # Get database connection stats
            db_stats = {}
            if self.database_writer:
                db_stats = self.database_writer.get_connection_stats()
            
            # Get test executor stats
            test_executor_stats = {}
            if self.test_executor:
                test_executor_stats = self.test_executor.get_test_stats()
            
            # Count running tests
            running_tests_count = 0
            with self.running_tests_lock:
                running_tests_count = sum(1 for f in self.running_tests.values() if not f.done())
            
            # Copy test statistics
            with self.stats_lock:
                test_stats_copy = self.test_stats.copy()
            
            health_status = {
                "service_status": "running" if self.is_running else "stopped",
                "healthy": self.is_running and db_healthy and not self.is_shutting_down,
                "uptime_seconds": uptime_seconds,
                "start_time": self.start_time.isoformat() if self.start_time else None,
                "is_shutting_down": self.is_shutting_down,
                "database": {
                    "healthy": db_healthy,
                    "status": db_status,
                    "connection_stats": db_stats
                },
                "test_executor": {
                    "stats": test_executor_stats,
                    "running_tests_count": running_tests_count
                },
                "test_statistics": test_stats_copy,
                "configuration": {
                    "config_path": self.config_path,
                    "file_watching": self.config_manager.config_path if self.config_manager else None
                }
            }
            
            return health_status
            
        except Exception as e:
            self.logger.error(f"Error getting health status: {e}")
            return {
                "service_status": "error",
                "healthy": False,
                "error": str(e)
            }
    
    def get_running_tests(self) -> Dict[str, str]:
        """Get information about currently running tests."""
        with self.running_tests_lock:
            return {
                test_name: "running" if not future.done() else "completed"
                for test_name, future in self.running_tests.items()
            }
    
    def force_test_execution(self, test_type: str) -> bool:
        """
        Force immediate execution of a specific test type.
        
        Args:
            test_type: Type of test to execute ('ping', 'speed', 'webrtc')
            
        Returns:
            True if test was scheduled, False if already running
        """
        if self.is_shutting_down:
            return False
        
        test_methods = {
            'ping': self._schedule_ping_test,
            'speed': self._schedule_speed_test,
            'webrtc': self._schedule_webrtc_test
        }
        
        if test_type not in test_methods:
            raise ValueError(f"Invalid test type: {test_type}")
        
        try:
            test_methods[test_type]()
            self.logger.info(f"Forced execution of {test_type} test")
            return True
        except Exception as e:
            self.logger.error(f"Failed to force {test_type} test execution: {e}")
            return False
    
    def get_detailed_health_metrics(self) -> Dict[str, Any]:
        """
        Get detailed health metrics from the health checker.
        
        Returns:
            Dictionary with detailed health metrics and statistics
        """
        if not self.health_checker:
            return {"error": "Health checker not initialized"}
        
        try:
            return {
                "health_summary": self.health_checker.get_health_summary(),
                "test_statistics": self.health_checker.get_test_statistics(),
                "metrics_history": self.health_checker.get_metrics_history(limit=100)
            }
        except Exception as e:
            self.logger.error(f"Failed to get detailed health metrics: {e}")
            return {"error": str(e)}
    
    def export_health_metrics(self, filepath: str, limit: Optional[int] = None) -> bool:
        """
        Export health metrics to JSON file.
        
        Args:
            filepath: Path to output JSON file
            limit: Maximum number of metrics to export
            
        Returns:
            True if export succeeded, False otherwise
        """
        if not self.health_checker:
            self.logger.error("Health checker not initialized")
            return False
        
        try:
            self.health_checker.export_metrics_json(filepath, limit)
            return True
        except Exception as e:
            self.logger.error(f"Failed to export health metrics: {e}")
            return False
    
    def __enter__(self):
        """Context manager entry."""
        self.start_monitoring()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.stop_monitoring()


def main():
    """Main entry point for the network monitoring service."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Network Monitoring Service')
    parser.add_argument(
        '--config',
        default='/app/config/monitoring.yaml',
        help='Path to configuration file'
    )
    parser.add_argument(
        '--log-level',
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
        default='INFO',
        help='Log level override'
    )
    
    args = parser.parse_args()
    
    # Setup basic logging before service starts
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    logger = logging.getLogger(__name__)
    
    try:
        # Create and start monitoring service
        monitor = NetworkMonitor(args.config)
        
        with monitor:
            logger.info("Network monitoring service is running. Press Ctrl+C to stop.")
            
            # Keep the main thread alive
            while monitor.is_running:
                time.sleep(1)
                
    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt, shutting down...")
    except Exception as e:
        logger.error(f"Service failed: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()