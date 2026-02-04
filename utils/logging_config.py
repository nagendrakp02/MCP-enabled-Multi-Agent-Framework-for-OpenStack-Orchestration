"""
Logging Configuration

This module provides centralized logging configuration for the orchestration system.
Sets up structured logging with multiple output formats and levels.
"""

import logging
import logging.handlers
import sys
import os
from pathlib import Path
from typing import Dict, Any, Optional

# Create logs directory if it doesn't exist
logs_dir = Path("logs")
logs_dir.mkdir(exist_ok=True)


class ColoredFormatter(logging.Formatter):
    """Custom formatter with colored output for console."""
    
    # Color codes
    COLORS = {
        'DEBUG': '\033[36m',    # Cyan
        'INFO': '\033[32m',     # Green
        'WARNING': '\033[33m',  # Yellow
        'ERROR': '\033[31m',    # Red
        'CRITICAL': '\033[35m', # Magenta
        'RESET': '\033[0m'      # Reset
    }
    
    def format(self, record):
        # Add color to level name
        if record.levelname in self.COLORS:
            record.colored_levelname = (
                self.COLORS[record.levelname] + 
                record.levelname + 
                self.COLORS['RESET']
            )
        else:
            record.colored_levelname = record.levelname
        
        # Format the message
        return super().format(record)


def setup_logging(config: Dict[str, Any]) -> None:
    """
    Set up logging configuration.
    
    Args:
        config: Logging configuration dictionary
    """
    # Get logging configuration
    log_level = config.get('level', 'INFO').upper()
    log_format = config.get('format', '%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    log_file = config.get('file', 'logs/orchestration.log')
    max_file_size = config.get('max_file_size', 10485760)  # 10MB
    backup_count = config.get('backup_count', 5)
    
    # Create logger
    logger = logging.getLogger()
    logger.setLevel(getattr(logging, log_level))
    
    # Clear existing handlers
    logger.handlers.clear()
    
    # Create formatters
    detailed_formatter = logging.Formatter(log_format)
    colored_formatter = ColoredFormatter(
        '%(asctime)s - %(name)s - %(colored_levelname)s - %(message)s'
    )
    
    # Console handler with colored output
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG)
    console_handler.setFormatter(colored_formatter)
    logger.addHandler(console_handler)
    
    # File handler with rotation
    try:
        file_handler = logging.handlers.RotatingFileHandler(
            log_file,
            maxBytes=max_file_size,
            backupCount=backup_count,
            encoding='utf-8'
        )
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(detailed_formatter)
        logger.addHandler(file_handler)
    except Exception as e:
        logger.warning(f"Failed to create file handler: {e}")
    
    # Suppress verbose logs from external libraries
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('requests').setLevel(logging.WARNING)
    logging.getLogger('openstack').setLevel(logging.WARNING)
    
    logger.info(f"Logging configured: level={log_level}, file={log_file}")


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger with the specified name.
    
    Args:
        name: Logger name
        
    Returns:
        Configured logger
    """
    return logging.getLogger(name)


class PerformanceLogger:
    """Context manager for logging performance metrics."""
    
    def __init__(self, operation_name: str, logger: Optional[logging.Logger] = None):
        """
        Initialize performance logger.
        
        Args:
            operation_name: Name of the operation being timed
            logger: Logger to use (defaults to module logger)
        """
        self.operation_name = operation_name
        self.logger = logger or get_logger(__name__)
        self.start_time = None
    
    def __enter__(self):
        """Start timing."""
        self.start_time = self.logger.findCaller()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Log completion time."""
        if self.start_time:
            end_time = self.logger.findCaller()
            duration = end_time - self.start_time
            
            if exc_type is None:
                self.logger.info(f"{self.operation_name} completed in {duration:.2f}s")
            else:
                self.logger.error(f"{self.operation_name} failed after {duration:.2f}s: {exc_val}")


class StructuredLogger:
    """Logger for structured data logging."""
    
    def __init__(self, name: str):
        """
        Initialize structured logger.
        
        Args:
            name: Logger name
        """
        self.logger = get_logger(name)
    
    def log_metric(self, metric_name: str, value: Any, tags: Dict[str, str] = None) -> None:
        """
        Log a metric with structured data.
        
        Args:
            metric_name: Name of the metric
            value: Metric value
            tags: Additional tags/metadata
        """
        log_data = {
            "type": "metric",
            "metric_name": metric_name,
            "value": value,
            "timestamp": self.logger.findCaller()[0] if hasattr(self.logger, 'findCaller') else None
        }
        
        if tags:
            log_data["tags"] = tags
        
        self.logger.info(f"METRIC: {metric_name} = {value}", extra={"structured_data": log_data})
    
    def log_event(self, event_name: str, event_data: Dict[str, Any]) -> None:
        """
        Log an event with structured data.
        
        Args:
            event_name: Name of the event
            event_data: Event data
        """
        log_data = {
            "type": "event",
            "event_name": event_name,
            "event_data": event_data,
            "timestamp": self.logger.findCaller()[0] if hasattr(self.logger, 'findCaller') else None
        }
        
        self.logger.info(f"EVENT: {event_name}", extra={"structured_data": log_data})
    
    def log_error(self, error_message: str, error_details: Dict[str, Any] = None) -> None:
        """
        Log an error with structured data.
        
        Args:
            error_message: Error message
            error_details: Additional error details
        """
        log_data = {
            "type": "error",
            "error_message": error_message,
            "timestamp": self.logger.findCaller()[0] if hasattr(self.logger, 'findCaller') else None
        }
        
        if error_details:
            log_data["error_details"] = error_details
        
        self.logger.error(f"ERROR: {error_message}", extra={"structured_data": log_data})


class AuditLogger:
    """Logger for audit trail logging."""
    
    def __init__(self, name: str):
        """
        Initialize audit logger.
        
        Args:
            name: Logger name
        """
        self.logger = get_logger(f"{name}.audit")
    
    def log_action(self, action: str, user: str, resource: str, result: str, 
                   details: Dict[str, Any] = None) -> None:
        """
        Log an audit action.
        
        Args:
            action: Action performed
            user: User who performed the action
            resource: Resource affected
            result: Result of the action
            details: Additional details
        """
        audit_data = {
            "action": action,
            "user": user,
            "resource": resource,
            "result": result,
            "timestamp": self.logger.findCaller()[0] if hasattr(self.logger, 'findCaller') else None
        }
        
        if details:
            audit_data.update(details)
        
        self.logger.info(f"AUDIT: {action} by {user} on {resource} - {result}", 
                        extra={"audit_data": audit_data})


# Global logger instances
performance_logger = PerformanceLogger
structured_logger = StructuredLogger("orchestration")
audit_logger = AuditLogger("orchestration")