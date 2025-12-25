"""
コアパッケージ

ロガーや例外クラスなど、コア機能を提供します。
"""

from src.core.logger import logger, setup_logger
from src.core.exceptions import (
    AutomationError,
    SessionConflictError,
    LoginError,
    AppCrashError,
    ManualOperationDetectedError,
    NetworkError,
    TimeoutError,
    DatabaseError,
    ConfigurationError,
)
from src.core.log_formatter import (
    JSONFormatter,
    StructuredFormatter,
    LogContext,
    add_context_to_log,
    format_execution_time,
    format_file_size,
)
from src.core.log_analyzer import LogAnalyzer, analyze_latest_log

__all__ = [
    # Logger
    'logger',
    'setup_logger',
    
    # Exceptions
    'AutomationError',
    'SessionConflictError',
    'LoginError',
    'AppCrashError',
    'ManualOperationDetectedError',
    'NetworkError',
    'TimeoutError',
    'DatabaseError',
    'ConfigurationError',
    
    # Log Formatter
    'JSONFormatter',
    'StructuredFormatter',
    'LogContext',
    'add_context_to_log',
    'format_execution_time',
    'format_file_size',
    
    # Log Analyzer
    'LogAnalyzer',
    'analyze_latest_log',
]
