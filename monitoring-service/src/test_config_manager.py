"""
Unit tests for the ConfigManager class.
"""

import os
import tempfile
import unittest
from unittest.mock import patch, MagicMock
import yaml
import time
import threading

from config_manager import (
    ConfigManager, 
    ConfigValidationError,
    MonitoringConfig,
    DatabaseConfig,
    LoggingConfig
)


class TestConfigManager(unittest.TestCase):
    """Test cases for ConfigManager functionality."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.test_config = {
            'monitoring': {
                'intervals': {
                    'ping': '5s',
                    'speed': '15m',
                    'webrtc': '2m'
                },
                'targets': {
                    'ping_hosts': ['8.8.8.8', '1.1.1.1'],
                    'stun_servers': ['stun:stun.l.google.com:19302'],
                    'stream_urls': ['https://example.com/stream.mp4']
                }
            },
            'database': {
                'host': 'localhost',
                'port': 5432,
                'database': 'test_db',
                'user': 'test_user',
                'password': 'test_pass'
            },
            'logging': {
                'level': 'INFO',
                'format': 'json',
                'file': '/tmp/test.log'
            },

        }
        
        # Create temporary config file
        self.temp_file = tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False)
        yaml.dump(self.test_config, self.temp_file)
        self.temp_file.close()
        self.config_path = self.temp_file.name
    
    def tearDown(self):
        """Clean up test fixtures."""
        if os.path.exists(self.config_path):
            os.unlink(self.config_path)
    
    def test_load_valid_config(self):
        """Test loading a valid configuration file."""
        config_manager = ConfigManager(self.config_path)
        
        # Verify configuration is loaded
        self.assertIsNotNone(config_manager._config_data)
        self.assertEqual(config_manager._config_data['database']['host'], 'localhost')
    
    def test_load_nonexistent_config(self):
        """Test loading a non-existent configuration file."""
        with self.assertRaises(ConfigValidationError):
            ConfigManager('/nonexistent/config.yaml')
    
    def test_environment_variable_substitution(self):
        """Test environment variable substitution in config."""
        config_with_env = self.test_config.copy()
        config_with_env['database']['password'] = '${TEST_DB_PASSWORD}'
        
        # Create temp file with env var
        temp_file = tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False)
        yaml.dump(config_with_env, temp_file)
        temp_file.close()
        
        try:
            with patch.dict(os.environ, {'TEST_DB_PASSWORD': 'secret123'}):
                config_manager = ConfigManager(temp_file.name)
                db_config = config_manager.get_database_config()
                self.assertEqual(db_config.password, 'secret123')
        finally:
            os.unlink(temp_file.name)
    
    def test_missing_required_section(self):
        """Test validation with missing required section."""
        invalid_config = self.test_config.copy()
        del invalid_config['monitoring']
        
        temp_file = tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False)
        yaml.dump(invalid_config, temp_file)
        temp_file.close()
        
        try:
            with self.assertRaises(ConfigValidationError) as context:
                ConfigManager(temp_file.name)
            self.assertIn('Missing required section: monitoring', str(context.exception))
        finally:
            os.unlink(temp_file.name)
    
    def test_invalid_time_interval(self):
        """Test validation with invalid time interval format."""
        invalid_config = self.test_config.copy()
        invalid_config['monitoring']['intervals']['ping'] = 'invalid'
        
        temp_file = tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False)
        yaml.dump(invalid_config, temp_file)
        temp_file.close()
        
        try:
            with self.assertRaises(ConfigValidationError) as context:
                ConfigManager(temp_file.name)
            self.assertIn('Invalid time interval format', str(context.exception))
        finally:
            os.unlink(temp_file.name)
    
    def test_invalid_database_port(self):
        """Test validation with invalid database port."""
        invalid_config = self.test_config.copy()
        invalid_config['database']['port'] = 'not_a_number'
        
        temp_file = tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False)
        yaml.dump(invalid_config, temp_file)
        temp_file.close()
        
        try:
            with self.assertRaises(ConfigValidationError) as context:
                ConfigManager(temp_file.name)
            self.assertIn('Database port must be an integer', str(context.exception))
        finally:
            os.unlink(temp_file.name)
    
    def test_get_monitoring_config(self):
        """Test getting monitoring configuration as structured object."""
        config_manager = ConfigManager(self.config_path)
        monitoring_config = config_manager.get_monitoring_config()
        
        self.assertIsInstance(monitoring_config, MonitoringConfig)
        self.assertEqual(monitoring_config.ping_interval, 5)  # 5 seconds
        self.assertEqual(monitoring_config.speed_interval, 900)  # 15 minutes
        self.assertEqual(monitoring_config.webrtc_interval, 120)  # 2 minutes
        self.assertEqual(monitoring_config.ping_hosts, ['8.8.8.8', '1.1.1.1'])
    
    def test_get_database_config(self):
        """Test getting database configuration as structured object."""
        config_manager = ConfigManager(self.config_path)
        db_config = config_manager.get_database_config()
        
        self.assertIsInstance(db_config, DatabaseConfig)
        self.assertEqual(db_config.host, 'localhost')
        self.assertEqual(db_config.port, 5432)
        self.assertEqual(db_config.database, 'test_db')
        self.assertEqual(db_config.user, 'test_user')
        self.assertEqual(db_config.password, 'test_pass')
    
    def test_get_logging_config(self):
        """Test getting logging configuration as structured object."""
        config_manager = ConfigManager(self.config_path)
        log_config = config_manager.get_logging_config()
        
        self.assertIsInstance(log_config, LoggingConfig)
        self.assertEqual(log_config.level, 'INFO')
        self.assertEqual(log_config.format, 'json')
        self.assertEqual(log_config.file, '/tmp/test.log')
    
    def test_time_interval_parsing(self):
        """Test time interval parsing functionality."""
        config_manager = ConfigManager(self.config_path)
        
        # Test seconds
        self.assertEqual(config_manager._parse_time_interval('30s'), 30)
        
        # Test minutes
        self.assertEqual(config_manager._parse_time_interval('5m'), 300)
        
        # Test hours
        self.assertEqual(config_manager._parse_time_interval('2h'), 7200)
        
        # Test invalid format
        with self.assertRaises(ConfigValidationError):
            config_manager._parse_time_interval('invalid')
    
    def test_threshold_parsing(self):
        """Test threshold parsing functionality."""
        config_manager = ConfigManager(self.config_path)
        
        # Test millisecond parsing
        self.assertEqual(config_manager._parse_threshold_ms('200ms'), 200)
        
        # Test percentage parsing
        self.assertEqual(config_manager._parse_threshold_percent('75%'), 75)
        
        # Test invalid formats
        with self.assertRaises(ConfigValidationError):
            config_manager._parse_threshold_ms('200')
        
        with self.assertRaises(ConfigValidationError):
            config_manager._parse_threshold_percent('75')
    
    def test_reload_callback(self):
        """Test configuration reload callback functionality."""
        config_manager = ConfigManager(self.config_path)
        
        callback_called = threading.Event()
        old_config_received = None
        new_config_received = None
        
        def test_callback(old_config, new_config):
            nonlocal old_config_received, new_config_received
            old_config_received = old_config
            new_config_received = new_config
            callback_called.set()
        
        config_manager.add_reload_callback(test_callback)
        
        # Modify config file
        modified_config = self.test_config.copy()
        modified_config['database']['host'] = 'modified_host'
        
        with open(self.config_path, 'w') as f:
            yaml.dump(modified_config, f)
        
        # Trigger reload
        config_manager.reload_config()
        
        # Verify callback was called
        self.assertTrue(callback_called.wait(timeout=1))
        self.assertIsNotNone(old_config_received)
        self.assertIsNotNone(new_config_received)
        self.assertEqual(new_config_received['database']['host'], 'modified_host')
    
    def test_context_manager(self):
        """Test ConfigManager as context manager."""
        with ConfigManager(self.config_path) as config_manager:
            self.assertIsNotNone(config_manager._config_data)
            # File watching should be started
            self.assertIsNotNone(config_manager._observer)
        
        # File watching should be stopped after context exit
        self.assertIsNone(config_manager._observer)
    
    def test_thread_safety(self):
        """Test thread-safe configuration access."""
        config_manager = ConfigManager(self.config_path)
        
        results = []
        errors = []
        
        def access_config():
            try:
                for _ in range(10):
                    monitoring_config = config_manager.get_monitoring_config()
                    results.append(monitoring_config.ping_interval)
                    time.sleep(0.01)
            except Exception as e:
                errors.append(e)
        
        # Start multiple threads accessing configuration
        threads = []
        for _ in range(5):
            thread = threading.Thread(target=access_config)
            threads.append(thread)
            thread.start()
        
        # Wait for all threads to complete
        for thread in threads:
            thread.join()
        
        # Verify no errors occurred and results are consistent
        self.assertEqual(len(errors), 0)
        self.assertEqual(len(results), 50)  # 5 threads * 10 accesses each
        self.assertTrue(all(result == 5 for result in results))


if __name__ == '__main__':
    unittest.main()