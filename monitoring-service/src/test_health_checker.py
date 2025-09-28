"""
Unit tests for the HealthChecker component.
Tests system performance monitoring, metrics collection, and health status reporting.
"""

import unittest
import time
import tempfile
import json
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock, patch

from health_checker import HealthChecker, HealthMetrics


class TestHealthChecker(unittest.TestCase):
    """Test cases for HealthChecker component."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.health_checker = HealthChecker(
            metrics_history_size=10,
            health_check_interval=1
        )
        self.start_time = datetime.now(timezone.utc)
    
    def test_initialization(self):
        """Test HealthChecker initialization."""
        self.assertEqual(len(self.health_checker.metrics_history), 0)
        self.assertEqual(len(self.health_checker.test_results_history), 3)
        self.assertIn('ping', self.health_checker.test_results_history)
        self.assertIn('speed', self.health_checker.test_results_history)
        self.assertIn('webrtc', self.health_checker.test_results_history)
        self.assertEqual(self.health_checker.configuration_reload_count, 0)
    
    def test_start_monitoring(self):
        """Test starting health monitoring."""
        self.health_checker.start_monitoring(self.start_time)
        self.assertEqual(self.health_checker.service_start_time, self.start_time)
    
    def test_record_test_result(self):
        """Test recording test results."""
        # Record successful test
        self.health_checker.record_test_result('ping', True, 50.0)
        
        # Check that result was recorded
        ping_results = self.health_checker.test_results_history['ping']
        self.assertEqual(len(ping_results), 1)
        
        result = ping_results[0]
        self.assertTrue(result['success'])
        self.assertEqual(result['execution_time_ms'], 50.0)
        self.assertIsNone(result['error_message'])
        
        # Record failed test
        self.health_checker.record_test_result('speed', False, None, "Connection timeout")
        
        speed_results = self.health_checker.test_results_history['speed']
        self.assertEqual(len(speed_results), 1)
        
        result = speed_results[0]
        self.assertFalse(result['success'])
        self.assertIsNone(result['execution_time_ms'])
        self.assertEqual(result['error_message'], "Connection timeout")
    
    def test_record_configuration_reload(self):
        """Test recording configuration reload events."""
        initial_count = self.health_checker.configuration_reload_count
        
        self.health_checker.record_configuration_reload()
        self.assertEqual(self.health_checker.configuration_reload_count, initial_count + 1)
        
        self.health_checker.record_configuration_reload()
        self.assertEqual(self.health_checker.configuration_reload_count, initial_count + 2)
    
    @patch('psutil.cpu_percent')
    @patch('psutil.virtual_memory')
    @patch('psutil.disk_usage')
    @patch('psutil.net_connections')
    def test_collect_system_metrics(self, mock_connections, mock_disk, mock_memory, mock_cpu):
        """Test system metrics collection."""
        # Mock system metrics
        mock_cpu.return_value = 45.5
        
        mock_memory_obj = Mock()
        mock_memory_obj.percent = 67.8
        mock_memory_obj.used = 8 * 1024 * 1024 * 1024  # 8GB
        mock_memory_obj.total = 16 * 1024 * 1024 * 1024  # 16GB
        mock_memory_obj.available = 8 * 1024 * 1024 * 1024  # 8GB
        mock_memory.return_value = mock_memory_obj
        
        mock_disk_obj = Mock()
        mock_disk_obj.percent = 78.2
        mock_disk_obj.total = 1000 * 1024 * 1024 * 1024  # 1TB
        mock_disk_obj.free = 220 * 1024 * 1024 * 1024  # 220GB
        mock_disk.return_value = mock_disk_obj
        
        # Mock network connections
        mock_conn1 = Mock()
        mock_conn1.status = 'ESTABLISHED'
        mock_conn2 = Mock()
        mock_conn2.status = 'LISTEN'
        mock_conn3 = Mock()
        mock_conn3.status = 'ESTABLISHED'
        mock_connections.return_value = [mock_conn1, mock_conn2, mock_conn3]
        
        # Collect metrics
        metrics = self.health_checker.collect_system_metrics()
        
        # Verify metrics
        self.assertEqual(metrics['cpu_usage_percent'], 45.5)
        self.assertEqual(metrics['memory_usage_percent'], 67.8)
        self.assertEqual(metrics['disk_usage_percent'], 78.2)
        self.assertEqual(metrics['network_connections'], 2)  # Only ESTABLISHED connections
        self.assertAlmostEqual(metrics['memory_usage_mb'], 8 * 1024, places=0)
    
    def test_calculate_test_success_rates(self):
        """Test test success rate calculation."""
        # Add some test results
        now = datetime.now(timezone.utc)
        
        # Add ping results (3 success, 1 failure)
        for i in range(3):
            self.health_checker.test_results_history['ping'].append({
                'timestamp': now - timedelta(minutes=i),
                'success': True,
                'execution_time_ms': 50.0,
                'error_message': None
            })
        
        self.health_checker.test_results_history['ping'].append({
            'timestamp': now - timedelta(minutes=3),
            'success': False,
            'execution_time_ms': None,
            'error_message': 'Timeout'
        })
        
        # Add speed results (1 success, 1 failure)
        self.health_checker.test_results_history['speed'].append({
            'timestamp': now - timedelta(minutes=1),
            'success': True,
            'execution_time_ms': 15000.0,
            'error_message': None
        })
        
        self.health_checker.test_results_history['speed'].append({
            'timestamp': now - timedelta(minutes=2),
            'success': False,
            'execution_time_ms': None,
            'error_message': 'Server error'
        })
        
        # Calculate success rates
        success_rates = self.health_checker.calculate_test_success_rates(time_window_hours=1)
        
        # Verify rates
        self.assertEqual(success_rates['ping'], 75.0)  # 3/4 = 75%
        self.assertEqual(success_rates['speed'], 50.0)  # 1/2 = 50%
        self.assertEqual(success_rates['webrtc'], 0.0)  # No tests = 0%
    
    def test_count_failed_tests(self):
        """Test failed test counting."""
        # Add some test results
        now = datetime.now(timezone.utc)
        
        # Add recent failures
        for test_type in ['ping', 'speed', 'webrtc']:
            self.health_checker.test_results_history[test_type].append({
                'timestamp': now - timedelta(minutes=10),
                'success': False,
                'execution_time_ms': None,
                'error_message': 'Test error'
            })
        
        # Add old failure (outside time window)
        self.health_checker.test_results_history['ping'].append({
            'timestamp': now - timedelta(hours=2),
            'success': False,
            'execution_time_ms': None,
            'error_message': 'Old error'
        })
        
        # Count failures in last hour
        failed_count = self.health_checker.count_failed_tests(time_window_hours=1)
        self.assertEqual(failed_count, 3)  # Only recent failures
    
    def test_check_database_health(self):
        """Test database health checking."""
        # Mock healthy database
        mock_db = Mock()
        mock_db.health_check.return_value = (True, "Database healthy")
        
        healthy, response_time = self.health_checker.check_database_health(mock_db)
        
        self.assertTrue(healthy)
        self.assertIsNotNone(response_time)
        self.assertGreater(response_time, 0)
        
        # Mock unhealthy database
        mock_db.health_check.return_value = (False, "Connection failed")
        
        healthy, response_time = self.health_checker.check_database_health(mock_db)
        
        self.assertFalse(healthy)
        self.assertIsNotNone(response_time)
        
        # Test with None database
        healthy, response_time = self.health_checker.check_database_health(None)
        
        self.assertFalse(healthy)
        self.assertIsNone(response_time)
    
    @patch('psutil.cpu_percent')
    @patch('psutil.virtual_memory')
    @patch('psutil.disk_usage')
    @patch('psutil.net_connections')
    def test_collect_comprehensive_metrics(self, mock_connections, mock_disk, mock_memory, mock_cpu):
        """Test comprehensive metrics collection."""
        # Setup mocks
        mock_cpu.return_value = 25.0
        
        mock_memory_obj = Mock()
        mock_memory_obj.percent = 45.0
        mock_memory_obj.used = 4 * 1024 * 1024 * 1024
        mock_memory_obj.total = 8 * 1024 * 1024 * 1024
        mock_memory_obj.available = 4 * 1024 * 1024 * 1024
        mock_memory.return_value = mock_memory_obj
        
        mock_disk_obj = Mock()
        mock_disk_obj.percent = 60.0
        mock_disk_obj.total = 500 * 1024 * 1024 * 1024
        mock_disk_obj.free = 200 * 1024 * 1024 * 1024
        mock_disk.return_value = mock_disk_obj
        
        mock_connections.return_value = []
        
        # Start monitoring
        self.health_checker.start_monitoring(self.start_time)
        
        # Add some test results
        self.health_checker.record_test_result('ping', True, 30.0)
        self.health_checker.record_test_result('speed', True, 12000.0)
        
        # Mock database
        mock_db = Mock()
        mock_db.health_check.return_value = (True, "Healthy")
        
        # Collect metrics
        metrics = self.health_checker.collect_comprehensive_metrics(
            database_writer=mock_db,
            active_tests_count=2
        )
        
        # Verify metrics
        self.assertIsInstance(metrics, HealthMetrics)
        self.assertEqual(metrics.cpu_usage_percent, 25.0)
        self.assertEqual(metrics.memory_usage_percent, 45.0)
        self.assertEqual(metrics.disk_usage_percent, 60.0)
        self.assertTrue(metrics.database_connection_healthy)
        self.assertEqual(metrics.active_tests_count, 2)
        self.assertGreater(metrics.service_uptime_seconds, 0)
        
        # Check that metrics were stored in history
        self.assertEqual(len(self.health_checker.metrics_history), 1)
    
    def test_get_health_summary(self):
        """Test health summary generation."""
        # Test with no metrics
        summary = self.health_checker.get_health_summary()
        self.assertEqual(summary['status'], 'unknown')
        
        # Add metrics and test
        self.health_checker.start_monitoring(self.start_time)
        
        # Mock system metrics for healthy status
        with patch('psutil.cpu_percent', return_value=30.0), \
             patch('psutil.virtual_memory') as mock_memory, \
             patch('psutil.disk_usage') as mock_disk, \
             patch('psutil.net_connections', return_value=[]):
            
            mock_memory_obj = Mock()
            mock_memory_obj.percent = 50.0
            mock_memory_obj.used = 4 * 1024 * 1024 * 1024
            mock_memory_obj.total = 8 * 1024 * 1024 * 1024
            mock_memory_obj.available = 4 * 1024 * 1024 * 1024
            mock_memory.return_value = mock_memory_obj
            
            mock_disk_obj = Mock()
            mock_disk_obj.percent = 70.0
            mock_disk_obj.total = 500 * 1024 * 1024 * 1024
            mock_disk_obj.free = 150 * 1024 * 1024 * 1024
            mock_disk.return_value = mock_disk_obj
            
            # Add successful test results
            self.health_checker.record_test_result('ping', True, 25.0)
            self.health_checker.record_test_result('speed', True, 10000.0)
            self.health_checker.record_test_result('webrtc', True, 5000.0)
            
            # Mock healthy database
            mock_db = Mock()
            mock_db.health_check.return_value = (True, "Healthy")
            
            # Collect metrics
            self.health_checker.collect_comprehensive_metrics(mock_db, 0)
            
            # Get health summary
            summary = self.health_checker.get_health_summary()
            
            self.assertEqual(summary['status'], 'healthy')
            self.assertIn('uptime_human', summary)
            self.assertEqual(len(summary['issues']), 0)
            self.assertEqual(len(summary['warnings']), 0)
    
    def test_export_metrics_json(self):
        """Test metrics export to JSON."""
        # Add some metrics
        self.health_checker.start_monitoring(self.start_time)
        self.health_checker.record_test_result('ping', True, 30.0)
        
        # Create temporary file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            temp_path = f.name
        
        try:
            # Export metrics
            self.health_checker.export_metrics_json(temp_path, limit=5)
            
            # Read and verify exported data
            with open(temp_path, 'r') as f:
                exported_data = json.load(f)
            
            self.assertIn('export_timestamp', exported_data)
            self.assertIn('service_start_time', exported_data)
            self.assertIn('health_thresholds', exported_data)
            self.assertIn('metrics_history', exported_data)
            self.assertIn('test_statistics', exported_data)
            
        finally:
            # Clean up
            import os
            os.unlink(temp_path)
    
    def test_clear_history(self):
        """Test clearing historical data."""
        # Add some data
        self.health_checker.record_test_result('ping', True, 30.0)
        self.health_checker.record_configuration_reload()
        
        # Verify data exists
        self.assertGreater(len(self.health_checker.test_results_history['ping']), 0)
        self.assertGreater(self.health_checker.configuration_reload_count, 0)
        
        # Clear history
        self.health_checker.clear_history()
        
        # Verify data is cleared
        self.assertEqual(len(self.health_checker.test_results_history['ping']), 0)
        self.assertEqual(self.health_checker.configuration_reload_count, 0)
        self.assertEqual(len(self.health_checker.metrics_history), 0)


if __name__ == '__main__':
    unittest.main()