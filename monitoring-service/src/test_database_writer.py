"""
Unit tests for the DatabaseWriter class.
"""

import unittest
from unittest.mock import Mock, patch, MagicMock, call
from datetime import datetime, timezone
import threading
import time
import psycopg2
from psycopg2 import OperationalError, InterfaceError

from database_writer import (
    DatabaseWriter,
    PingResult,
    SpeedResult,
    WebRTCResult,
    CircuitBreaker,
    CircuitBreakerError
)


class TestCircuitBreaker(unittest.TestCase):
    """Test cases for CircuitBreaker functionality."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.circuit_breaker = CircuitBreaker(failure_threshold=3, recovery_timeout=1)
    
    def test_circuit_breaker_closed_state(self):
        """Test circuit breaker in closed state allows calls."""
        mock_func = Mock(return_value="success")
        
        result = self.circuit_breaker.call(mock_func, "arg1", kwarg1="value1")
        
        self.assertEqual(result, "success")
        self.assertEqual(self.circuit_breaker.state, "CLOSED")
        mock_func.assert_called_once_with("arg1", kwarg1="value1")
    
    def test_circuit_breaker_opens_after_failures(self):
        """Test circuit breaker opens after threshold failures."""
        mock_func = Mock(side_effect=Exception("test error"))
        
        # Trigger failures to open circuit breaker
        for i in range(3):
            with self.assertRaises(Exception):
                self.circuit_breaker.call(mock_func)
        
        self.assertEqual(self.circuit_breaker.state, "OPEN")
        
        # Next call should fail immediately with CircuitBreakerError
        with self.assertRaises(CircuitBreakerError):
            self.circuit_breaker.call(mock_func)
    
    def test_circuit_breaker_half_open_recovery(self):
        """Test circuit breaker recovery through half-open state."""
        mock_func = Mock(side_effect=Exception("test error"))
        
        # Open the circuit breaker
        for i in range(3):
            with self.assertRaises(Exception):
                self.circuit_breaker.call(mock_func)
        
        self.assertEqual(self.circuit_breaker.state, "OPEN")
        
        # Wait for recovery timeout
        time.sleep(1.1)
        
        # Mock successful call to close circuit breaker
        mock_func.side_effect = None
        mock_func.return_value = "success"
        
        result = self.circuit_breaker.call(mock_func)
        
        self.assertEqual(result, "success")
        self.assertEqual(self.circuit_breaker.state, "CLOSED")


class TestDatabaseWriter(unittest.TestCase):
    """Test cases for DatabaseWriter functionality."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.db_config = {
            'host': 'localhost',
            'port': 5432,
            'database': 'test_db',
            'user': 'test_user',
            'password': 'test_pass'
        }
        
        # Mock the connection pool
        self.mock_pool = Mock()
        self.mock_conn = Mock()
        self.mock_cursor = Mock()
        
        # Properly mock the cursor context manager
        mock_cursor_context = Mock()
        mock_cursor_context.__enter__ = Mock(return_value=self.mock_cursor)
        mock_cursor_context.__exit__ = Mock(return_value=None)
        self.mock_conn.cursor.return_value = mock_cursor_context
        self.mock_conn.closed = 0  # Connection is open
        self.mock_pool.getconn.return_value = self.mock_conn
        
        # Sample test data
        self.sample_ping_results = [
            PingResult(
                timestamp=datetime.now(timezone.utc),
                target_host="8.8.8.8",
                latency_ms=25.5,
                packet_loss=0.0,
                success=True
            ),
            PingResult(
                timestamp=datetime.now(timezone.utc),
                target_host="1.1.1.1",
                latency_ms=None,
                packet_loss=100.0,
                success=False,
                error_message="Host unreachable"
            )
        ]
        
        self.sample_speed_results = [
            SpeedResult(
                timestamp=datetime.now(timezone.utc),
                download_mbps=100.5,
                upload_mbps=50.2,
                ping_ms=15.3,
                server_location="New York",
                test_duration_s=30
            )
        ]
        
        self.sample_webrtc_results = [
            WebRTCResult(
                timestamp=datetime.now(timezone.utc),
                stun_success_rate=95.0,
                stream_success_rate=90.0,
                avg_stun_latency_ms=20.5,
                avg_throughput_mbps=75.0,
                avg_jitter_ms=5.2,
                quality_score=85.0
            )
        ]
    
    @patch('database_writer.psycopg2.pool.ThreadedConnectionPool')
    def test_database_writer_initialization(self, mock_pool_class):
        """Test DatabaseWriter initialization."""
        mock_pool_class.return_value = self.mock_pool
        
        # Mock the test connection
        self.mock_cursor.fetchone.return_value = {'version': 'PostgreSQL 15.0'}
        self.mock_cursor.fetchall.return_value = [
            {'table_name': 'ping_metrics'},
            {'table_name': 'speed_metrics'},
            {'table_name': 'webrtc_metrics'},
            {'table_name': 'system_health'}
        ]
        
        db_writer = DatabaseWriter(self.db_config)
        
        self.assertIsNotNone(db_writer._pool)
        mock_pool_class.assert_called_once()
    
    @patch('database_writer.psycopg2.pool.ThreadedConnectionPool')
    def test_write_ping_metrics(self, mock_pool_class):
        """Test writing ping metrics to database."""
        mock_pool_class.return_value = self.mock_pool
        
        # Mock the test connection
        self.mock_cursor.fetchone.return_value = {'version': 'PostgreSQL 15.0'}
        self.mock_cursor.fetchall.return_value = [
            {'table_name': 'ping_metrics'},
            {'table_name': 'speed_metrics'},
            {'table_name': 'webrtc_metrics'},
            {'table_name': 'system_health'}
        ]
        
        db_writer = DatabaseWriter(self.db_config)
        
        # Mock execute_values
        with patch('database_writer.psycopg2.extras.execute_values') as mock_execute_values:
            db_writer.write_ping_metrics(self.sample_ping_results)
            
            mock_execute_values.assert_called_once()
            self.mock_conn.commit.assert_called()
    
    @patch('database_writer.psycopg2.pool.ThreadedConnectionPool')
    def test_write_speed_metrics(self, mock_pool_class):
        """Test writing speed metrics to database."""
        mock_pool_class.return_value = self.mock_pool
        
        # Mock the test connection
        self.mock_cursor.fetchone.return_value = {'version': 'PostgreSQL 15.0'}
        self.mock_cursor.fetchall.return_value = [
            {'table_name': 'ping_metrics'},
            {'table_name': 'speed_metrics'},
            {'table_name': 'webrtc_metrics'},
            {'table_name': 'system_health'}
        ]
        
        db_writer = DatabaseWriter(self.db_config)
        
        # Mock execute_values
        with patch('database_writer.psycopg2.extras.execute_values') as mock_execute_values:
            db_writer.write_speed_metrics(self.sample_speed_results)
            
            mock_execute_values.assert_called_once()
            self.mock_conn.commit.assert_called()
    
    @patch('database_writer.psycopg2.pool.ThreadedConnectionPool')
    def test_write_webrtc_metrics(self, mock_pool_class):
        """Test writing WebRTC metrics to database."""
        mock_pool_class.return_value = self.mock_pool
        
        # Mock the test connection
        self.mock_cursor.fetchone.return_value = {'version': 'PostgreSQL 15.0'}
        self.mock_cursor.fetchall.return_value = [
            {'table_name': 'ping_metrics'},
            {'table_name': 'speed_metrics'},
            {'table_name': 'webrtc_metrics'},
            {'table_name': 'system_health'}
        ]
        
        db_writer = DatabaseWriter(self.db_config)
        
        # Mock execute_values
        with patch('database_writer.psycopg2.extras.execute_values') as mock_execute_values:
            db_writer.write_webrtc_metrics(self.sample_webrtc_results)
            
            mock_execute_values.assert_called_once()
            self.mock_conn.commit.assert_called()
    
    @patch('database_writer.psycopg2.pool.ThreadedConnectionPool')
    def test_write_system_health(self, mock_pool_class):
        """Test writing system health metrics to database."""
        mock_pool_class.return_value = self.mock_pool
        
        # Mock the test connection
        self.mock_cursor.fetchone.return_value = {'version': 'PostgreSQL 15.0'}
        self.mock_cursor.fetchall.return_value = [
            {'table_name': 'ping_metrics'},
            {'table_name': 'speed_metrics'},
            {'table_name': 'webrtc_metrics'},
            {'table_name': 'system_health'}
        ]
        
        db_writer = DatabaseWriter(self.db_config)
        
        health_metrics = {
            'healthy': True,
            'uptime_seconds': 3600,
            'memory_usage_mb': 256
        }
        
        db_writer.write_system_health(datetime.now(timezone.utc), health_metrics)
        
        self.mock_cursor.execute.assert_called()
        self.mock_conn.commit.assert_called()
    
    @patch('database_writer.psycopg2.pool.ThreadedConnectionPool')
    def test_retry_logic_on_operational_error(self, mock_pool_class):
        """Test retry logic when OperationalError occurs."""
        mock_pool_class.return_value = self.mock_pool
        
        # Mock the test connection
        self.mock_cursor.fetchone.return_value = {'version': 'PostgreSQL 15.0'}
        self.mock_cursor.fetchall.return_value = [
            {'table_name': 'ping_metrics'},
            {'table_name': 'speed_metrics'},
            {'table_name': 'webrtc_metrics'},
            {'table_name': 'system_health'}
        ]
        
        db_writer = DatabaseWriter(self.db_config, max_retries=2, retry_delay=0.1)
        
        # Mock execute_values to fail twice then succeed
        with patch('database_writer.psycopg2.extras.execute_values') as mock_execute_values:
            mock_execute_values.side_effect = [
                OperationalError("Connection lost"),
                OperationalError("Connection lost"),
                None  # Success on third attempt
            ]
            
            db_writer.write_ping_metrics(self.sample_ping_results)
            
            # Should have been called 3 times (2 failures + 1 success)
            self.assertEqual(mock_execute_values.call_count, 3)
    
    @patch('database_writer.psycopg2.pool.ThreadedConnectionPool')
    def test_circuit_breaker_integration(self, mock_pool_class):
        """Test circuit breaker integration with database operations."""
        mock_pool_class.return_value = self.mock_pool
        
        # Mock the test connection
        self.mock_cursor.fetchone.return_value = {'version': 'PostgreSQL 15.0'}
        self.mock_cursor.fetchall.return_value = [
            {'table_name': 'ping_metrics'},
            {'table_name': 'speed_metrics'},
            {'table_name': 'webrtc_metrics'},
            {'table_name': 'system_health'}
        ]
        
        db_writer = DatabaseWriter(self.db_config, max_retries=0)  # No retries for this test
        
        # Mock execute_values to always fail
        with patch('database_writer.psycopg2.extras.execute_values') as mock_execute_values:
            mock_execute_values.side_effect = OperationalError("Connection failed")
            
            # Trigger enough failures to open circuit breaker
            for i in range(5):
                with self.assertRaises(OperationalError):
                    db_writer.write_ping_metrics(self.sample_ping_results)
            
            # Circuit breaker should now be open
            self.assertEqual(db_writer.circuit_breaker.state, "OPEN")
            
            # Next call should fail with CircuitBreakerError
            with self.assertRaises(CircuitBreakerError):
                db_writer.write_ping_metrics(self.sample_ping_results)
    
    @patch('database_writer.psycopg2.pool.ThreadedConnectionPool')
    def test_health_check(self, mock_pool_class):
        """Test database health check functionality."""
        mock_pool_class.return_value = self.mock_pool
        
        # Mock the test connection
        self.mock_cursor.fetchone.return_value = {'version': 'PostgreSQL 15.0'}
        self.mock_cursor.fetchall.return_value = [
            {'table_name': 'ping_metrics'},
            {'table_name': 'speed_metrics'},
            {'table_name': 'webrtc_metrics'},
            {'table_name': 'system_health'}
        ]
        
        db_writer = DatabaseWriter(self.db_config)
        
        # Test successful health check
        healthy, message = db_writer.health_check()
        self.assertTrue(healthy)
        self.assertIn("healthy", message)
        
        # Test failed health check
        self.mock_cursor.execute.side_effect = OperationalError("Connection failed")
        healthy, message = db_writer.health_check()
        self.assertFalse(healthy)
        self.assertIn("failed", message)
    
    @patch('database_writer.psycopg2.pool.ThreadedConnectionPool')
    def test_get_connection_stats(self, mock_pool_class):
        """Test connection pool statistics."""
        mock_pool_class.return_value = self.mock_pool
        self.mock_pool.minconn = 2
        self.mock_pool.maxconn = 10
        
        # Mock the test connection
        self.mock_cursor.fetchone.return_value = {'version': 'PostgreSQL 15.0'}
        self.mock_cursor.fetchall.return_value = [
            {'table_name': 'ping_metrics'},
            {'table_name': 'speed_metrics'},
            {'table_name': 'webrtc_metrics'},
            {'table_name': 'system_health'}
        ]
        
        db_writer = DatabaseWriter(self.db_config)
        
        stats = db_writer.get_connection_stats()
        
        self.assertEqual(stats['status'], 'active')
        self.assertEqual(stats['min_connections'], 2)
        self.assertEqual(stats['max_connections'], 10)
        self.assertIn('circuit_breaker_state', stats)
    
    @patch('database_writer.psycopg2.pool.ThreadedConnectionPool')
    def test_context_manager(self, mock_pool_class):
        """Test DatabaseWriter as context manager."""
        mock_pool_class.return_value = self.mock_pool
        
        # Mock the test connection
        self.mock_cursor.fetchone.return_value = {'version': 'PostgreSQL 15.0'}
        self.mock_cursor.fetchall.return_value = [
            {'table_name': 'ping_metrics'},
            {'table_name': 'speed_metrics'},
            {'table_name': 'webrtc_metrics'},
            {'table_name': 'system_health'}
        ]
        
        with DatabaseWriter(self.db_config) as db_writer:
            self.assertIsNotNone(db_writer._pool)
        
        # Pool should be closed after context exit
        self.mock_pool.closeall.assert_called_once()
    
    @patch('database_writer.psycopg2.pool.ThreadedConnectionPool')
    def test_empty_results_handling(self, mock_pool_class):
        """Test handling of empty result lists."""
        mock_pool_class.return_value = self.mock_pool
        
        # Mock the test connection
        self.mock_cursor.fetchone.return_value = {'version': 'PostgreSQL 15.0'}
        self.mock_cursor.fetchall.return_value = [
            {'table_name': 'ping_metrics'},
            {'table_name': 'speed_metrics'},
            {'table_name': 'webrtc_metrics'},
            {'table_name': 'system_health'}
        ]
        
        db_writer = DatabaseWriter(self.db_config)
        
        # Test with empty lists - should not execute any database operations
        with patch('database_writer.psycopg2.extras.execute_values') as mock_execute_values:
            db_writer.write_ping_metrics([])
            db_writer.write_speed_metrics([])
            db_writer.write_webrtc_metrics([])
            
            mock_execute_values.assert_not_called()
    
    @patch('database_writer.psycopg2.pool.ThreadedConnectionPool')
    def test_thread_safety(self, mock_pool_class):
        """Test thread-safe database operations."""
        mock_pool_class.return_value = self.mock_pool
        
        # Mock the test connection
        self.mock_cursor.fetchone.return_value = {'version': 'PostgreSQL 15.0'}
        self.mock_cursor.fetchall.return_value = [
            {'table_name': 'ping_metrics'},
            {'table_name': 'speed_metrics'},
            {'table_name': 'webrtc_metrics'},
            {'table_name': 'system_health'}
        ]
        
        db_writer = DatabaseWriter(self.db_config)
        
        results = []
        errors = []
        
        def write_metrics():
            try:
                with patch('database_writer.psycopg2.extras.execute_values'):
                    for _ in range(5):
                        db_writer.write_ping_metrics(self.sample_ping_results)
                        results.append("success")
            except Exception as e:
                errors.append(e)
        
        # Start multiple threads
        threads = []
        for _ in range(3):
            thread = threading.Thread(target=write_metrics)
            threads.append(thread)
            thread.start()
        
        # Wait for all threads to complete
        for thread in threads:
            thread.join()
        
        # Verify no errors occurred
        self.assertEqual(len(errors), 0)
        self.assertEqual(len(results), 15)  # 3 threads * 5 operations each


if __name__ == '__main__':
    unittest.main()