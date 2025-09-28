"""
HealthChecker component for system performance monitoring.
Collects metrics for service uptime, test success rates, and system health reporting.
"""

import logging
import time
import psutil
import threading
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass, asdict
from collections import deque, defaultdict
import json


@dataclass
class HealthMetrics:
    """Data class for health metrics."""
    timestamp: datetime
    service_uptime_seconds: float
    cpu_usage_percent: float
    memory_usage_percent: float
    memory_usage_mb: float
    disk_usage_percent: float
    network_connections: int
    test_success_rates: Dict[str, float]
    database_connection_healthy: bool
    database_response_time_ms: Optional[float]
    active_tests_count: int
    failed_tests_last_hour: int
    configuration_reload_count: int


class HealthChecker:
    """
    System performance monitoring component.
    
    Features:
    - System resource monitoring (CPU, memory, disk)
    - Network connection tracking
    - Test success rate calculation
    - Database health monitoring
    - Service uptime tracking
    - Health status reporting and logging
    """
    
    def __init__(self, 
                 metrics_history_size: int = 1000,
                 health_check_interval: int = 60):
        """
        Initialize HealthChecker.
        
        Args:
            metrics_history_size: Number of historical metrics to keep
            health_check_interval: Interval between health checks (seconds)
        """
        self.metrics_history_size = metrics_history_size
        self.health_check_interval = health_check_interval
        self.logger = logging.getLogger(__name__)
        
        # Metrics storage
        self.metrics_history: deque = deque(maxlen=metrics_history_size)
        self.test_results_history: Dict[str, deque] = {
            'ping': deque(maxlen=100),
            'speed': deque(maxlen=100),
            'webrtc': deque(maxlen=100)
        }
        
        # Service tracking
        self.service_start_time: Optional[datetime] = None
        self.configuration_reload_count = 0
        self.last_health_check: Optional[datetime] = None
        
        # Thread safety
        self.metrics_lock = threading.RLock()
        
        # Health thresholds
        self.health_thresholds = {
            'cpu_usage_critical': 90.0,
            'cpu_usage_warning': 75.0,
            'memory_usage_critical': 90.0,
            'memory_usage_warning': 80.0,
            'disk_usage_critical': 95.0,
            'disk_usage_warning': 85.0,
            'test_success_rate_critical': 50.0,
            'test_success_rate_warning': 80.0,
            'database_response_time_critical': 5000.0,  # 5 seconds
            'database_response_time_warning': 1000.0    # 1 second
        }
    
    def start_monitoring(self, service_start_time: datetime) -> None:
        """
        Start health monitoring.
        
        Args:
            service_start_time: When the service started
        """
        self.service_start_time = service_start_time
        self.logger.info("Health monitoring started")
    
    def record_test_result(self, test_type: str, success: bool, 
                          execution_time_ms: Optional[float] = None,
                          error_message: Optional[str] = None) -> None:
        """
        Record a test result for success rate calculation.
        
        Args:
            test_type: Type of test ('ping', 'speed', 'webrtc')
            success: Whether the test succeeded
            execution_time_ms: Test execution time in milliseconds
            error_message: Error message if test failed
        """
        if test_type not in self.test_results_history:
            self.logger.warning(f"Unknown test type: {test_type}")
            return
        
        with self.metrics_lock:
            result = {
                'timestamp': datetime.now(timezone.utc),
                'success': success,
                'execution_time_ms': execution_time_ms,
                'error_message': error_message
            }
            
            self.test_results_history[test_type].append(result)
        
        self.logger.debug(f"Recorded {test_type} test result: success={success}")
    
    def record_configuration_reload(self) -> None:
        """Record a configuration reload event."""
        with self.metrics_lock:
            self.configuration_reload_count += 1
        
        self.logger.debug("Recorded configuration reload")
    
    def collect_system_metrics(self) -> Dict[str, Any]:
        """
        Collect current system performance metrics.
        
        Returns:
            Dictionary containing system metrics
        """
        try:
            # CPU usage
            cpu_percent = psutil.cpu_percent(interval=1)
            
            # Memory usage
            memory = psutil.virtual_memory()
            memory_percent = memory.percent
            memory_mb = memory.used / (1024 * 1024)
            
            # Disk usage (root filesystem)
            disk = psutil.disk_usage('/')
            disk_percent = disk.percent
            
            # Network connections
            connections = psutil.net_connections()
            active_connections = len([c for c in connections if c.status == 'ESTABLISHED'])
            
            return {
                'cpu_usage_percent': cpu_percent,
                'memory_usage_percent': memory_percent,
                'memory_usage_mb': memory_mb,
                'disk_usage_percent': disk_percent,
                'network_connections': active_connections,
                'total_memory_mb': memory.total / (1024 * 1024),
                'available_memory_mb': memory.available / (1024 * 1024),
                'disk_total_gb': disk.total / (1024 * 1024 * 1024),
                'disk_free_gb': disk.free / (1024 * 1024 * 1024)
            }
            
        except Exception as e:
            self.logger.error(f"Failed to collect system metrics: {e}")
            return {}
    
    def calculate_test_success_rates(self, time_window_hours: int = 1) -> Dict[str, float]:
        """
        Calculate test success rates for the specified time window.
        
        Args:
            time_window_hours: Time window in hours to calculate rates for
            
        Returns:
            Dictionary with success rates for each test type
        """
        success_rates = {}
        cutoff_time = datetime.now(timezone.utc) - timedelta(hours=time_window_hours)
        
        with self.metrics_lock:
            for test_type, results in self.test_results_history.items():
                # Filter results within time window
                recent_results = [
                    r for r in results 
                    if r['timestamp'] >= cutoff_time
                ]
                
                if not recent_results:
                    success_rates[test_type] = 0.0
                    continue
                
                successful_tests = sum(1 for r in recent_results if r['success'])
                success_rate = (successful_tests / len(recent_results)) * 100.0
                success_rates[test_type] = success_rate
        
        return success_rates
    
    def count_failed_tests(self, time_window_hours: int = 1) -> int:
        """
        Count failed tests in the specified time window.
        
        Args:
            time_window_hours: Time window in hours
            
        Returns:
            Total number of failed tests
        """
        failed_count = 0
        cutoff_time = datetime.now(timezone.utc) - timedelta(hours=time_window_hours)
        
        with self.metrics_lock:
            for results in self.test_results_history.values():
                failed_count += sum(
                    1 for r in results 
                    if r['timestamp'] >= cutoff_time and not r['success']
                )
        
        return failed_count
    
    def check_database_health(self, database_writer) -> tuple[bool, Optional[float]]:
        """
        Check database health and measure response time.
        
        Args:
            database_writer: DatabaseWriter instance
            
        Returns:
            Tuple of (is_healthy, response_time_ms)
        """
        if not database_writer:
            return False, None
        
        try:
            start_time = time.time()
            healthy, message = database_writer.health_check()
            response_time_ms = (time.time() - start_time) * 1000
            
            return healthy, response_time_ms
            
        except Exception as e:
            self.logger.error(f"Database health check failed: {e}")
            return False, None
    
    def collect_comprehensive_metrics(self, 
                                    database_writer=None,
                                    active_tests_count: int = 0) -> HealthMetrics:
        """
        Collect comprehensive health metrics.
        
        Args:
            database_writer: DatabaseWriter instance for health check
            active_tests_count: Number of currently active tests
            
        Returns:
            HealthMetrics object with all collected metrics
        """
        timestamp = datetime.now(timezone.utc)
        
        # Calculate service uptime
        uptime_seconds = 0.0
        if self.service_start_time:
            uptime_seconds = (timestamp - self.service_start_time).total_seconds()
        
        # Collect system metrics
        system_metrics = self.collect_system_metrics()
        
        # Calculate test success rates
        success_rates = self.calculate_test_success_rates()
        
        # Count failed tests in last hour
        failed_tests_last_hour = self.count_failed_tests()
        
        # Check database health
        db_healthy, db_response_time = self.check_database_health(database_writer)
        
        metrics = HealthMetrics(
            timestamp=timestamp,
            service_uptime_seconds=uptime_seconds,
            cpu_usage_percent=system_metrics.get('cpu_usage_percent', 0.0),
            memory_usage_percent=system_metrics.get('memory_usage_percent', 0.0),
            memory_usage_mb=system_metrics.get('memory_usage_mb', 0.0),
            disk_usage_percent=system_metrics.get('disk_usage_percent', 0.0),
            network_connections=system_metrics.get('network_connections', 0),
            test_success_rates=success_rates,
            database_connection_healthy=db_healthy,
            database_response_time_ms=db_response_time,
            active_tests_count=active_tests_count,
            failed_tests_last_hour=failed_tests_last_hour,
            configuration_reload_count=self.configuration_reload_count
        )
        
        # Store in history
        with self.metrics_lock:
            self.metrics_history.append(metrics)
            self.last_health_check = timestamp
        
        return metrics
    
    def get_health_summary(self) -> Dict[str, Any]:
        """
        Get a summary of current health status.
        
        Returns:
            Dictionary with health summary and status indicators
        """
        if not self.metrics_history:
            return {
                'status': 'unknown',
                'message': 'No health metrics available'
            }
        
        with self.metrics_lock:
            latest_metrics = self.metrics_history[-1]
        
        # Determine overall health status
        status = 'healthy'
        issues = []
        warnings = []
        
        # Check CPU usage
        if latest_metrics.cpu_usage_percent >= self.health_thresholds['cpu_usage_critical']:
            status = 'critical'
            issues.append(f"Critical CPU usage: {latest_metrics.cpu_usage_percent:.1f}%")
        elif latest_metrics.cpu_usage_percent >= self.health_thresholds['cpu_usage_warning']:
            if status == 'healthy':
                status = 'warning'
            warnings.append(f"High CPU usage: {latest_metrics.cpu_usage_percent:.1f}%")
        
        # Check memory usage
        if latest_metrics.memory_usage_percent >= self.health_thresholds['memory_usage_critical']:
            status = 'critical'
            issues.append(f"Critical memory usage: {latest_metrics.memory_usage_percent:.1f}%")
        elif latest_metrics.memory_usage_percent >= self.health_thresholds['memory_usage_warning']:
            if status == 'healthy':
                status = 'warning'
            warnings.append(f"High memory usage: {latest_metrics.memory_usage_percent:.1f}%")
        
        # Check disk usage
        if latest_metrics.disk_usage_percent >= self.health_thresholds['disk_usage_critical']:
            status = 'critical'
            issues.append(f"Critical disk usage: {latest_metrics.disk_usage_percent:.1f}%")
        elif latest_metrics.disk_usage_percent >= self.health_thresholds['disk_usage_warning']:
            if status == 'healthy':
                status = 'warning'
            warnings.append(f"High disk usage: {latest_metrics.disk_usage_percent:.1f}%")
        
        # Check database health
        if not latest_metrics.database_connection_healthy:
            status = 'critical'
            issues.append("Database connection unhealthy")
        elif (latest_metrics.database_response_time_ms and 
              latest_metrics.database_response_time_ms >= self.health_thresholds['database_response_time_critical']):
            status = 'critical'
            issues.append(f"Critical database response time: {latest_metrics.database_response_time_ms:.1f}ms")
        elif (latest_metrics.database_response_time_ms and 
              latest_metrics.database_response_time_ms >= self.health_thresholds['database_response_time_warning']):
            if status == 'healthy':
                status = 'warning'
            warnings.append(f"Slow database response time: {latest_metrics.database_response_time_ms:.1f}ms")
        
        # Check test success rates
        for test_type, success_rate in latest_metrics.test_success_rates.items():
            if success_rate < self.health_thresholds['test_success_rate_critical']:
                status = 'critical'
                issues.append(f"Critical {test_type} test success rate: {success_rate:.1f}%")
            elif success_rate < self.health_thresholds['test_success_rate_warning']:
                if status == 'healthy':
                    status = 'warning'
                warnings.append(f"Low {test_type} test success rate: {success_rate:.1f}%")
        
        return {
            'status': status,
            'timestamp': latest_metrics.timestamp.isoformat(),
            'uptime_seconds': latest_metrics.service_uptime_seconds,
            'uptime_human': self._format_uptime(latest_metrics.service_uptime_seconds),
            'issues': issues,
            'warnings': warnings,
            'metrics': asdict(latest_metrics),
            'last_health_check': self.last_health_check.isoformat() if self.last_health_check else None
        }
    
    def _format_uptime(self, uptime_seconds: float) -> str:
        """Format uptime in human-readable format."""
        if uptime_seconds < 60:
            return f"{uptime_seconds:.0f} seconds"
        elif uptime_seconds < 3600:
            minutes = uptime_seconds / 60
            return f"{minutes:.1f} minutes"
        elif uptime_seconds < 86400:
            hours = uptime_seconds / 3600
            return f"{hours:.1f} hours"
        else:
            days = uptime_seconds / 86400
            return f"{days:.1f} days"
    
    def get_metrics_history(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        Get historical metrics data.
        
        Args:
            limit: Maximum number of metrics to return (None for all)
            
        Returns:
            List of metrics dictionaries
        """
        with self.metrics_lock:
            metrics_list = list(self.metrics_history)
        
        if limit:
            metrics_list = metrics_list[-limit:]
        
        return [asdict(m) for m in metrics_list]
    
    def get_test_statistics(self, time_window_hours: int = 24) -> Dict[str, Any]:
        """
        Get detailed test statistics for the specified time window.
        
        Args:
            time_window_hours: Time window in hours
            
        Returns:
            Dictionary with detailed test statistics
        """
        cutoff_time = datetime.now(timezone.utc) - timedelta(hours=time_window_hours)
        statistics = {}
        
        with self.metrics_lock:
            for test_type, results in self.test_results_history.items():
                # Filter results within time window
                recent_results = [
                    r for r in results 
                    if r['timestamp'] >= cutoff_time
                ]
                
                if not recent_results:
                    statistics[test_type] = {
                        'total_tests': 0,
                        'successful_tests': 0,
                        'failed_tests': 0,
                        'success_rate': 0.0,
                        'avg_execution_time_ms': None,
                        'last_test': None,
                        'last_failure': None
                    }
                    continue
                
                successful_tests = [r for r in recent_results if r['success']]
                failed_tests = [r for r in recent_results if not r['success']]
                
                # Calculate average execution time
                execution_times = [
                    r['execution_time_ms'] for r in recent_results 
                    if r['execution_time_ms'] is not None
                ]
                avg_execution_time = sum(execution_times) / len(execution_times) if execution_times else None
                
                # Find last test and last failure
                last_test = max(recent_results, key=lambda x: x['timestamp']) if recent_results else None
                last_failure = max(failed_tests, key=lambda x: x['timestamp']) if failed_tests else None
                
                statistics[test_type] = {
                    'total_tests': len(recent_results),
                    'successful_tests': len(successful_tests),
                    'failed_tests': len(failed_tests),
                    'success_rate': (len(successful_tests) / len(recent_results)) * 100.0,
                    'avg_execution_time_ms': avg_execution_time,
                    'last_test': last_test['timestamp'].isoformat() if last_test else None,
                    'last_failure': last_failure['timestamp'].isoformat() if last_failure else None,
                    'last_failure_message': last_failure['error_message'] if last_failure else None
                }
        
        return statistics
    
    def export_metrics_json(self, filepath: str, limit: Optional[int] = None) -> None:
        """
        Export metrics history to JSON file.
        
        Args:
            filepath: Path to output JSON file
            limit: Maximum number of metrics to export (None for all)
        """
        try:
            metrics_data = {
                'export_timestamp': datetime.now(timezone.utc).isoformat(),
                'service_start_time': self.service_start_time.isoformat() if self.service_start_time else None,
                'configuration_reload_count': self.configuration_reload_count,
                'health_thresholds': self.health_thresholds,
                'metrics_history': self.get_metrics_history(limit),
                'test_statistics': self.get_test_statistics()
            }
            
            with open(filepath, 'w') as f:
                json.dump(metrics_data, f, indent=2, default=str)
            
            self.logger.info(f"Exported {len(metrics_data['metrics_history'])} metrics to {filepath}")
            
        except Exception as e:
            self.logger.error(f"Failed to export metrics to {filepath}: {e}")
            raise
    
    def clear_history(self) -> None:
        """Clear all historical data."""
        with self.metrics_lock:
            self.metrics_history.clear()
            for results in self.test_results_history.values():
                results.clear()
            self.configuration_reload_count = 0
        
        self.logger.info("Cleared all health monitoring history")