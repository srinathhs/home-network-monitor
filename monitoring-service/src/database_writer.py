"""
Database writer component for the network monitoring service.
Handles TimescaleDB connections, connection pooling, and metric writing with retry logic.
"""

import logging
import time
import threading
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime, timezone
from contextlib import contextmanager
import psycopg2
from psycopg2 import pool, sql, OperationalError, InterfaceError
from psycopg2.extras import RealDictCursor
import json


@dataclass
class PingResult:
    """Data class for ping test results."""
    timestamp: datetime
    target_host: str
    latency_ms: Optional[float]
    packet_loss: float
    success: bool
    error_message: Optional[str] = None


@dataclass
class SpeedResult:
    """Data class for speed test results."""
    timestamp: datetime
    download_mbps: Optional[float]
    upload_mbps: Optional[float]
    ping_ms: Optional[float]
    server_location: Optional[str]
    test_duration_s: Optional[int]
    error_message: Optional[str] = None


@dataclass
class WebRTCResult:
    """Data class for WebRTC test results."""
    timestamp: datetime
    stun_success_rate: float
    stream_success_rate: float
    avg_stun_latency_ms: Optional[float]
    avg_throughput_mbps: Optional[float]
    avg_jitter_ms: Optional[float]
    quality_score: float
    error_message: Optional[str] = None


class CircuitBreakerError(Exception):
    """Exception raised when circuit breaker is open."""
    pass


class CircuitBreaker:
    """
    Circuit breaker pattern implementation for database failure handling.
    
    States:
    - CLOSED: Normal operation, requests pass through
    - OPEN: Failures detected, requests fail immediately
    - HALF_OPEN: Testing if service has recovered
    """
    
    def __init__(self, failure_threshold: int = 5, recovery_timeout: int = 60):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failure_count = 0
        self.last_failure_time = None
        self.state = 'CLOSED'  # CLOSED, OPEN, HALF_OPEN
        self._lock = threading.Lock()
        self.logger = logging.getLogger(__name__)
    
    def call(self, func, *args, **kwargs):
        """Execute function with circuit breaker protection."""
        with self._lock:
            if self.state == 'OPEN':
                if self._should_attempt_reset():
                    self.state = 'HALF_OPEN'
                    self.logger.info("Circuit breaker transitioning to HALF_OPEN")
                else:
                    raise CircuitBreakerError("Circuit breaker is OPEN")
            
            try:
                result = func(*args, **kwargs)
                self._on_success()
                return result
            except Exception as e:
                self._on_failure()
                raise e
    
    def _should_attempt_reset(self) -> bool:
        """Check if enough time has passed to attempt reset."""
        return (self.last_failure_time and 
                time.time() - self.last_failure_time >= self.recovery_timeout)
    
    def _on_success(self):
        """Handle successful operation."""
        if self.state == 'HALF_OPEN':
            self.state = 'CLOSED'
            self.logger.info("Circuit breaker reset to CLOSED")
        self.failure_count = 0
    
    def _on_failure(self):
        """Handle failed operation."""
        self.failure_count += 1
        self.last_failure_time = time.time()
        
        if self.failure_count >= self.failure_threshold:
            self.state = 'OPEN'
            self.logger.warning(f"Circuit breaker opened after {self.failure_count} failures")


class DatabaseWriter:
    """
    Database writer with connection pooling, retry logic, and circuit breaker pattern.
    
    Features:
    - Connection pooling for efficient database access
    - Automatic retry logic with exponential backoff
    - Circuit breaker pattern for failure handling
    - Batch writing for improved performance
    - Thread-safe operations
    """
    
    def __init__(self, db_config: Dict[str, Any], 
                 min_connections: int = 2, 
                 max_connections: int = 10,
                 max_retries: int = 3,
                 retry_delay: float = 1.0):
        """
        Initialize DatabaseWriter with connection pool.
        
        Args:
            db_config: Database configuration dictionary
            min_connections: Minimum connections in pool
            max_connections: Maximum connections in pool
            max_retries: Maximum retry attempts for failed operations
            retry_delay: Base delay between retries (seconds)
        """
        self.db_config = db_config
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.logger = logging.getLogger(__name__)
        self._pool: Optional[psycopg2.pool.ThreadedConnectionPool] = None
        self._pool_lock = threading.Lock()
        self.circuit_breaker = CircuitBreaker()
        
        # Initialize connection pool
        self._create_connection_pool(min_connections, max_connections)
    
    def _create_connection_pool(self, min_connections: int, max_connections: int):
        """Create database connection pool."""
        try:
            connection_string = (
                f"host={self.db_config['host']} "
                f"port={self.db_config['port']} "
                f"dbname={self.db_config['database']} "
                f"user={self.db_config['user']} "
                f"password={self.db_config['password']}"
            )
            
            self._pool = psycopg2.pool.ThreadedConnectionPool(
                min_connections,
                max_connections,
                connection_string,
                cursor_factory=RealDictCursor
            )
            
            self.logger.info(f"Database connection pool created with {min_connections}-{max_connections} connections")
            
            # Test connection
            self._test_connection()
            
        except Exception as e:
            self.logger.error(f"Failed to create database connection pool: {e}")
            raise
    
    def _test_connection(self):
        """Test database connection and verify schema."""
        with self.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT version()")
                version = cursor.fetchone()
                self.logger.info(f"Connected to database: {version['version']}")
                
                # Verify required tables exist
                required_tables = ['ping_metrics', 'speed_metrics', 'webrtc_metrics', 'system_health']
                cursor.execute("""
                    SELECT table_name 
                    FROM information_schema.tables 
                    WHERE table_schema = 'public' 
                    AND table_name = ANY(%s)
                """, (required_tables,))
                
                existing_tables = [row['table_name'] for row in cursor.fetchall()]
                missing_tables = set(required_tables) - set(existing_tables)
                
                if missing_tables:
                    self.logger.warning(f"Missing database tables: {missing_tables}")
                else:
                    self.logger.info("All required database tables found")
    
    @contextmanager
    def get_connection(self):
        """Get database connection from pool with automatic cleanup."""
        if not self._pool:
            raise RuntimeError("Database connection pool not initialized")
        
        conn = None
        try:
            with self._pool_lock:
                conn = self._pool.getconn()
            
            if conn.closed:
                # Connection is closed, get a new one
                with self._pool_lock:
                    self._pool.putconn(conn, close=True)
                    conn = self._pool.getconn()
            
            yield conn
            
        except Exception as e:
            if conn:
                conn.rollback()
            raise e
        finally:
            if conn:
                with self._pool_lock:
                    self._pool.putconn(conn)
    
    def _execute_with_retry(self, operation_name: str, operation_func, *args, **kwargs):
        """Execute database operation with retry logic and circuit breaker."""
        last_exception = None
        
        for attempt in range(self.max_retries + 1):
            try:
                return self.circuit_breaker.call(operation_func, *args, **kwargs)
                
            except CircuitBreakerError:
                self.logger.error(f"{operation_name} failed: Circuit breaker is open")
                raise
                
            except (OperationalError, InterfaceError) as e:
                last_exception = e
                if attempt < self.max_retries:
                    delay = self.retry_delay * (2 ** attempt)  # Exponential backoff
                    self.logger.warning(
                        f"{operation_name} failed (attempt {attempt + 1}/{self.max_retries + 1}): {e}. "
                        f"Retrying in {delay:.1f}s..."
                    )
                    time.sleep(delay)
                else:
                    self.logger.error(f"{operation_name} failed after {self.max_retries + 1} attempts: {e}")
                    
            except Exception as e:
                self.logger.error(f"{operation_name} failed with non-retryable error: {e}")
                raise
        
        # If we get here, all retries failed
        raise last_exception
    
    def write_ping_metrics(self, results: List[PingResult]) -> None:
        """Write ping test results to database."""
        if not results:
            return
        
        def _write_operation():
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    insert_query = """
                        INSERT INTO ping_metrics 
                        (time, target_host, latency_ms, packet_loss, success, error_message)
                        VALUES %s
                    """
                    
                    values = []
                    for result in results:
                        values.append((
                            result.timestamp,
                            result.target_host,
                            result.latency_ms,
                            result.packet_loss,
                            result.success,
                            result.error_message
                        ))
                    
                    psycopg2.extras.execute_values(
                        cursor, insert_query, values, template=None, page_size=100
                    )
                    conn.commit()
                    
                    self.logger.debug(f"Wrote {len(results)} ping metrics to database")
        
        self._execute_with_retry("write_ping_metrics", _write_operation)
    
    def write_speed_metrics(self, results: List[SpeedResult]) -> None:
        """Write speed test results to database."""
        if not results:
            return
        
        def _write_operation():
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    insert_query = """
                        INSERT INTO speed_metrics 
                        (time, download_mbps, upload_mbps, ping_ms, server_location, test_duration_s, error_message)
                        VALUES %s
                    """
                    
                    values = []
                    for result in results:
                        values.append((
                            result.timestamp,
                            result.download_mbps,
                            result.upload_mbps,
                            result.ping_ms,
                            result.server_location,
                            result.test_duration_s,
                            result.error_message
                        ))
                    
                    psycopg2.extras.execute_values(
                        cursor, insert_query, values, template=None, page_size=100
                    )
                    conn.commit()
                    
                    self.logger.debug(f"Wrote {len(results)} speed metrics to database")
        
        self._execute_with_retry("write_speed_metrics", _write_operation)
    
    def write_webrtc_metrics(self, results: List[WebRTCResult]) -> None:
        """Write WebRTC test results to database."""
        if not results:
            return
        
        def _write_operation():
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    insert_query = """
                        INSERT INTO webrtc_metrics 
                        (time, stun_success_rate, stream_success_rate, avg_stun_latency_ms, 
                         avg_throughput_mbps, avg_jitter_ms, quality_score)
                        VALUES %s
                    """
                    
                    values = []
                    for result in results:
                        values.append((
                            result.timestamp,
                            result.stun_success_rate,
                            result.stream_success_rate,
                            result.avg_stun_latency_ms,
                            result.avg_throughput_mbps,
                            result.avg_jitter_ms,
                            result.quality_score
                        ))
                    
                    psycopg2.extras.execute_values(
                        cursor, insert_query, values, template=None, page_size=100
                    )
                    conn.commit()
                    
                    self.logger.debug(f"Wrote {len(results)} WebRTC metrics to database")
        
        self._execute_with_retry("write_webrtc_metrics", _write_operation)
    

    
    def get_recent_metrics(self, table_name: str, hours: int = 24) -> List[Dict[str, Any]]:
        """Get recent metrics from specified table."""
        def _read_operation():
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    query = f"""
                        SELECT * FROM {table_name}
                        WHERE time >= NOW() - INTERVAL '{hours} hours'
                        ORDER BY time DESC
                        LIMIT 1000
                    """
                    
                    cursor.execute(query)
                    return cursor.fetchall()
        
        return self._execute_with_retry(f"get_recent_metrics_{table_name}", _read_operation)
    
    def get_connection_stats(self) -> Dict[str, Any]:
        """Get connection pool statistics."""
        if not self._pool:
            return {"status": "not_initialized"}
        
        with self._pool_lock:
            return {
                "status": "active",
                "min_connections": self._pool.minconn,
                "max_connections": self._pool.maxconn,
                "circuit_breaker_state": self.circuit_breaker.state,
                "circuit_breaker_failures": self.circuit_breaker.failure_count
            }
    
    def health_check(self) -> Tuple[bool, str]:
        """Perform database health check."""
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute("SELECT 1")
                    cursor.fetchone()
            
            return True, "Database connection healthy"
            
        except CircuitBreakerError:
            return False, "Database circuit breaker is open"
        except Exception as e:
            return False, f"Database health check failed: {e}"
    
    def close(self):
        """Close all database connections."""
        if self._pool:
            with self._pool_lock:
                self._pool.closeall()
                self._pool = None
            self.logger.info("Database connection pool closed")
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()