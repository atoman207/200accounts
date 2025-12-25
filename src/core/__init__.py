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
]
