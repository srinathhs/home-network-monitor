"""
Unit tests for the TestExecutor class.
"""

import unittest
from unittest.mock import Mock, patch, MagicMock, call
from datetime import datetime, timezone
import subprocess
import socket
import time
import requests

from test_executor import (
    TestExecutor,
    TestTimeoutError,
    TestExecutionError,
    PingResult,
    SpeedResult,
    WebRTCResult
)


class TestTestExecutor(unittest.TestCase):
    """Test cases for TestExecutor functionality."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.test_executor = TestExecutor(
            ping_timeout=5,
            speed_timeout=30,
            webrtc_timeout=20,
            max_retries=1,
            retry_delay=0.1
        )
        
        self.sample_targets = ['8.8.8.8', '1.1.1.1', 'google.com']
        self.sample_stun_servers = ['stun:stun.l.google.com:19302', 'stun:stun.cloudflare.com:3478']
        self.sample_stream_urls = ['https://example.com/stream.mp4']
    
    def tearDown(self):
        """Clean up test fixtures."""
        self.test_executor.close()
    
    @patch('test_executor.subprocess.run')
    def test_ping_test_success(self, mock_subprocess):
        """Test successful ping test execution."""
        # Mock successful ping output
        mock_subprocess.return_value = Mock(
            returncode=0,
            stdout="""PING 8.8.8.8 (8.8.8.8): 56 data bytes
64 bytes from 8.8.8.8: icmp_seq=0 ttl=118 time=25.123 ms
64 bytes from 8.8.8.8: icmp_seq=1 ttl=118 time=24.456 ms
64 bytes from 8.8.8.8: icmp_seq=2 ttl=118 time=26.789 ms
64 bytes from 8.8.8.8: icmp_seq=3 ttl=118 time=25.012 ms

--- 8.8.8.8 ping statistics ---
4 packets transmitted, 4 received, 0.0% packet loss
round-trip min/avg/max/stddev = 24.456/25.345/26.789/0.987 ms""",
            stderr=""
        )
        
        results = self.test_executor.execute_ping_test(['8.8.8.8'])
        
        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertIsInstance(result, PingResult)
        self.assertEqual(result.target_host, '8.8.8.8')
        self.assertTrue(result.success)
        self.assertAlmostEqual(result.latency_ms, 25.345, places=2)
        self.assertEqual(result.packet_loss, 0.0)
        self.assertIsNone(result.error_message)
    
    @patch('test_executor.subprocess.run')
    def test_ping_test_failure(self, mock_subprocess):
        """Test ping test with packet loss."""
        # Mock ping output with packet loss
        mock_subprocess.return_value = Mock(
            returncode=0,
            stdout="""PING 192.168.1.999 (192.168.1.999): 56 data bytes
Request timeout for icmp_seq 0
Request timeout for icmp_seq 1
Request timeout for icmp_seq 2
Request timeout for icmp_seq 3

--- 192.168.1.999 ping statistics ---
4 packets transmitted, 0 received, 100.0% packet loss""",
            stderr=""
        )
        
        results = self.test_executor.execute_ping_test(['192.168.1.999'])
        
        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertFalse(result.success)
        self.assertIsNone(result.latency_ms)
        self.assertEqual(result.packet_loss, 100.0)
        self.assertEqual(result.error_message, "100% packet loss")
    
    @patch('test_executor.subprocess.run')
    def test_ping_test_dns_failure(self, mock_subprocess):
        """Test ping test with DNS resolution failure."""
        mock_subprocess.return_value = Mock(
            returncode=2,
            stdout="",
            stderr="ping: cannot resolve nonexistent.example.com: Unknown host"
        )
        
        results = self.test_executor.execute_ping_test(['nonexistent.example.com'])
        
        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertFalse(result.success)
        self.assertIsNone(result.latency_ms)
        self.assertEqual(result.packet_loss, 100.0)
        self.assertIn("DNS resolution failed", result.error_message)
    
    @patch('test_executor.subprocess.run')
    def test_ping_test_timeout(self, mock_subprocess):
        """Test ping test timeout handling."""
        mock_subprocess.side_effect = subprocess.TimeoutExpired(['ping'], 5)
        
        results = self.test_executor.execute_ping_test(['8.8.8.8'])
        
        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertFalse(result.success)
        self.assertIn("timed out", result.error_message)
    
    def test_ping_output_parsing(self):
        """Test ping output parsing functionality."""
        # Test macOS/BSD style output
        macos_output = """--- 8.8.8.8 ping statistics ---
4 packets transmitted, 4 received, 0.0% packet loss
round-trip min/avg/max/stddev = 24.456/25.345/26.789/0.987 ms"""
        
        latency, loss = self.test_executor._parse_ping_output(macos_output)
        self.assertIsNotNone(latency)
        self.assertAlmostEqual(latency, 25.345, places=2)
        self.assertEqual(loss, 0.0)
        
        # Test Linux style output
        linux_output = """--- 8.8.8.8 ping statistics ---
4 packets transmitted, 4 received, 0% packet loss, time 3003ms
rtt min/avg/max/mdev = 24.456/25.345/26.789/0.987 ms"""
        
        latency, loss = self.test_executor._parse_ping_output(linux_output)
        self.assertIsNotNone(latency)
        self.assertAlmostEqual(latency, 25.345, places=2)
        self.assertEqual(loss, 0.0)
        
        # Test individual ping times parsing
        individual_times_output = """64 bytes from 8.8.8.8: icmp_seq=0 ttl=118 time=25.123 ms
64 bytes from 8.8.8.8: icmp_seq=1 ttl=118 time=24.456 ms
--- 8.8.8.8 ping statistics ---
2 packets transmitted, 2 received, 0% packet loss"""
        
        latency, loss = self.test_executor._parse_ping_output(individual_times_output)
        self.assertIsNotNone(latency)
        self.assertAlmostEqual(latency, 24.7895, places=2)  # Average of 25.123 and 24.456
        self.assertEqual(loss, 0.0)
    
    @patch('test_executor.speedtest.Speedtest')
    def test_speed_test_success(self, mock_speedtest_class):
        """Test successful speed test execution."""
        # Mock speedtest instance
        mock_st = Mock()
        mock_speedtest_class.return_value = mock_st
        
        # Mock server info
        mock_st.best = {
            'name': 'Test Server',
            'country': 'US'
        }
        
        # Mock test results
        mock_st.download.return_value = 100_000_000  # 100 Mbps in bps
        mock_st.upload.return_value = 50_000_000     # 50 Mbps in bps
        mock_st.results.ping = 15.5
        
        result = self.test_executor.execute_speed_test()
        
        self.assertIsInstance(result, SpeedResult)
        self.assertAlmostEqual(result.download_mbps, 100.0, places=1)
        self.assertAlmostEqual(result.upload_mbps, 50.0, places=1)
        self.assertEqual(result.ping_ms, 15.5)
        self.assertEqual(result.server_location, 'Test Server, US')
        self.assertIsNone(result.error_message)
    
    @patch('test_executor.speedtest.Speedtest')
    def test_speed_test_failure(self, mock_speedtest_class):
        """Test speed test failure handling."""
        mock_speedtest_class.side_effect = Exception("Network error")
        
        result = self.test_executor.execute_speed_test()
        
        self.assertIsInstance(result, SpeedResult)
        self.assertIsNone(result.download_mbps)
        self.assertIsNone(result.upload_mbps)
        self.assertIsNone(result.ping_ms)
        self.assertIsNotNone(result.error_message)
        self.assertIn("Network error", result.error_message)
    
    @patch('test_executor.socket.socket')
    def test_stun_connectivity_success(self, mock_socket_class):
        """Test successful STUN connectivity test."""
        # Mock socket
        mock_socket = Mock()
        mock_socket_class.return_value = mock_socket
        
        results = self.test_executor._test_stun_connectivity(['stun:stun.example.com:3478'])
        
        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertTrue(result['success'])
        self.assertIsNotNone(result['latency_ms'])
        self.assertIsNone(result['error'])
    
    @patch('test_executor.socket.socket')
    def test_stun_connectivity_failure(self, mock_socket_class):
        """Test STUN connectivity failure."""
        # Mock socket to raise exception
        mock_socket = Mock()
        mock_socket.connect.side_effect = socket.timeout("Connection timeout")
        mock_socket_class.return_value = mock_socket
        
        results = self.test_executor._test_stun_connectivity(['stun:stun.example.com:3478'])
        
        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertFalse(result['success'])
        self.assertIsNone(result['latency_ms'])
        self.assertIsNotNone(result['error'])
    
    def test_stun_url_parsing(self):
        """Test STUN URL parsing."""
        # Test invalid URL format
        results = self.test_executor._test_stun_connectivity(['invalid-url'])
        self.assertFalse(results[0]['success'])
        self.assertIn('Invalid STUN URL format', results[0]['error'])
    
    @patch('test_executor.requests.head')
    def test_stream_quality_success(self, mock_requests):
        """Test successful stream quality test."""
        # Mock successful HTTP response
        mock_response = Mock()
        mock_response.status_code = 200
        mock_requests.return_value = mock_response
        
        results = self.test_executor._test_stream_quality(['https://example.com/stream.mp4'])
        
        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertTrue(result['success'])
        self.assertIsNotNone(result['response_time_ms'])
        self.assertEqual(result['status_code'], 200)
        self.assertIsNone(result['error'])
    
    @patch('test_executor.requests.head')
    def test_stream_quality_failure(self, mock_requests):
        """Test stream quality test failure."""
        # Mock HTTP error response
        mock_response = Mock()
        mock_response.status_code = 404
        mock_requests.return_value = mock_response
        
        results = self.test_executor._test_stream_quality(['https://example.com/notfound.mp4'])
        
        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertFalse(result['success'])
        self.assertEqual(result['status_code'], 404)
        self.assertIn('HTTP 404', result['error'])
    
    @patch('test_executor.requests.head')
    def test_stream_quality_network_error(self, mock_requests):
        """Test stream quality test with network error."""
        mock_requests.side_effect = requests.RequestException("Connection failed")
        
        results = self.test_executor._test_stream_quality(['https://example.com/stream.mp4'])
        
        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertFalse(result['success'])
        self.assertIsNone(result['status_code'])
        self.assertIn('Connection failed', result['error'])
    
    def test_quality_score_calculation(self):
        """Test WebRTC quality score calculation."""
        # Test perfect score
        score = self.test_executor._calculate_quality_score(100.0, 100.0, 25.0, 5.0)
        self.assertAlmostEqual(score, 100.0, places=1)
        
        # Test poor score
        score = self.test_executor._calculate_quality_score(0.0, 0.0, 200.0, 50.0)
        self.assertAlmostEqual(score, 0.0, places=1)
        
        # Test mixed score
        score = self.test_executor._calculate_quality_score(80.0, 90.0, 75.0, 15.0)
        self.assertGreater(score, 50.0)
        self.assertLess(score, 90.0)
    
    @patch('test_executor.TestExecutor._test_stun_connectivity')
    @patch('test_executor.TestExecutor._test_stream_quality')
    def test_webrtc_test_integration(self, mock_stream_test, mock_stun_test):
        """Test complete WebRTC test integration."""
        # Mock STUN results
        mock_stun_test.return_value = [
            {'success': True, 'latency_ms': 25.0},
            {'success': True, 'latency_ms': 30.0}
        ]
        
        # Mock stream results
        mock_stream_test.return_value = [
            {'success': True, 'response_time_ms': 100.0}
        ]
        
        result = self.test_executor.execute_webrtc_test(
            self.sample_stun_servers,
            self.sample_stream_urls
        )
        
        self.assertIsInstance(result, WebRTCResult)
        self.assertEqual(result.stun_success_rate, 100.0)
        self.assertEqual(result.stream_success_rate, 100.0)
        self.assertAlmostEqual(result.avg_stun_latency_ms, 27.5, places=1)
        self.assertIsNotNone(result.avg_throughput_mbps)
        self.assertIsNotNone(result.avg_jitter_ms)
        self.assertGreater(result.quality_score, 0.0)
        self.assertIsNone(result.error_message)
    
    def test_concurrent_ping_execution(self):
        """Test concurrent execution of ping tests."""
        with patch('test_executor.subprocess.run') as mock_subprocess:
            # Mock successful ping for all targets
            mock_subprocess.return_value = Mock(
                returncode=0,
                stdout="""--- target ping statistics ---
4 packets transmitted, 4 received, 0.0% packet loss
round-trip min/avg/max/stddev = 24.456/25.345/26.789/0.987 ms""",
                stderr=""
            )
            
            results = self.test_executor.execute_ping_test(self.sample_targets)
            
            # Should have results for all targets
            self.assertEqual(len(results), len(self.sample_targets))
            
            # All should be successful
            for result in results:
                self.assertTrue(result.success)
                self.assertIn(result.target_host, self.sample_targets)
    
    def test_retry_logic(self):
        """Test retry logic for failed tests."""
        with patch('test_executor.subprocess.run') as mock_subprocess:
            # First call fails, second succeeds
            mock_subprocess.side_effect = [
                subprocess.CalledProcessError(1, 'ping'),
                Mock(
                    returncode=0,
                    stdout="""--- 8.8.8.8 ping statistics ---
4 packets transmitted, 4 received, 0.0% packet loss
round-trip min/avg/max/stddev = 24.456/25.345/26.789/0.987 ms""",
                    stderr=""
                )
            ]
            
            results = self.test_executor.execute_ping_test(['8.8.8.8'])
            
            # Should succeed after retry
            self.assertEqual(len(results), 1)
            self.assertTrue(results[0].success)
            
            # Should have been called twice (original + 1 retry)
            self.assertEqual(mock_subprocess.call_count, 2)
    
    def test_context_manager(self):
        """Test TestExecutor as context manager."""
        with TestExecutor() as executor:
            self.assertIsNotNone(executor.executor)
        
        # Executor should be shut down after context exit
        # Note: We can't easily test this without accessing private attributes
        # but the close() method should have been called
    
    def test_get_test_stats(self):
        """Test test statistics retrieval."""
        stats = self.test_executor.get_test_stats()
        
        self.assertIn('ping_timeout', stats)
        self.assertIn('speed_timeout', stats)
        self.assertIn('webrtc_timeout', stats)
        self.assertIn('max_retries', stats)
        self.assertIn('retry_delay', stats)
        self.assertIn('thread_pool_size', stats)
        
        self.assertEqual(stats['ping_timeout'], 5)
        self.assertEqual(stats['max_retries'], 1)


if __name__ == '__main__':
    unittest.main()