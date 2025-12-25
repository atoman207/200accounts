"""
ログフォーマッター

JSON形式や構造化ログのフォーマット機能を提供します。
"""

import json
import logging
from datetime import datetime
from typing import Dict, Any, Optional


class JSONFormatter(logging.Formatter):
    """
    JSON形式のログフォーマッター
    
    ログをJSON形式で出力し、ログ集約・分析を容易にします。
    
    使用例:
        handler = logging.FileHandler('logs/json_log.json')
        handler.setFormatter(JSONFormatter())
    """
    
    def format(self, record: logging.LogRecord) -> str:
        """
        ログレコードをJSON形式にフォーマット
        
        Args:
            record: ログレコード
        
        Returns:
            str: JSON文字列
        """
        log_data = {
            'timestamp': datetime.utcnow().isoformat(),
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
            'module': record.module,
            'function': record.funcName,
            'line': record.lineno,
        }
        
        # 例外情報を追加
        if record.exc_info:
            log_data['exception'] = self.formatException(record.exc_info)
        
        # カスタム属性を追加
        if hasattr(record, 'account_id'):
            log_data['account_id'] = record.account_id
        
        if hasattr(record, 'request_id'):
            log_data['request_id'] = record.request_id
        
        if hasattr(record, 'execution_time'):
            log_data['execution_time'] = record.execution_time
        
        if hasattr(record, 'extra_data'):
            log_data['extra'] = record.extra_data
        
        return json.dumps(log_data, ensure_ascii=False)


class StructuredFormatter(logging.Formatter):
    """
    構造化ログフォーマッター
    
    人間が読みやすく、かつ機械的に解析しやすい形式でログを出力します。
    
    使用例:
        handler = logging.FileHandler('logs/structured.log')
        handler.setFormatter(StructuredFormatter())
    """
    
    def __init__(self, include_context: bool = True):
        """
        初期化
        
        Args:
            include_context: コンテキスト情報を含めるか
        """
        super().__init__()
        self.include_context = include_context
    
    def format(self, record: logging.LogRecord) -> str:
        """
        ログレコードを構造化形式にフォーマット
        
        Args:
            record: ログレコード
        
        Returns:
            str: 構造化ログ文字列
        """
        # 基本情報
        parts = [
            f"[{self.formatTime(record, '%Y-%m-%d %H:%M:%S')}]",
            f"[{record.levelname}]",
            f"[{record.name}]",
            f"{record.getMessage()}"
        ]
        
        # コンテキスト情報を追加
        if self.include_context:
            context_parts = []
            
            if hasattr(record, 'account_id'):
                context_parts.append(f"account={record.account_id}")
            
            if hasattr(record, 'request_id'):
                context_parts.append(f"request={record.request_id}")
            
            if hasattr(record, 'execution_time'):
                context_parts.append(f"time={record.execution_time:.3f}s")
            
            if context_parts:
                parts.append(f"[{', '.join(context_parts)}]")
        
        # 位置情報
        parts.append(f"({record.funcName}:{record.lineno})")
        
        # 例外情報
        if record.exc_info:
            parts.append(f"\n{self.formatException(record.exc_info)}")
        
        return " ".join(parts)


def add_context_to_log(
    logger: logging.Logger,
    level: int,
    message: str,
    account_id: str = None,
    request_id: str = None,
    execution_time: float = None,
    extra_data: Dict[str, Any] = None
) -> None:
    """
    コンテキスト情報付きでログを出力
    
    Args:
        logger: ロガー
        level: ログレベル
        message: メッセージ
        account_id: アカウントID
        request_id: リクエストID
        execution_time: 実行時間
        extra_data: 追加データ
    
    使用例:
        add_context_to_log(
            logger, logging.INFO, "Login successful",
            account_id="123", request_id="req-456", execution_time=1.23
        )
    """
    extra = {}
    
    if account_id:
        extra['account_id'] = account_id
    
    if request_id:
        extra['request_id'] = request_id
    
    if execution_time is not None:
        extra['execution_time'] = execution_time
    
    if extra_data:
        extra['extra_data'] = extra_data
    
    logger.log(level, message, extra=extra)


class LogContext:
    """
    ログコンテキストマネージャー
    
    コンテキスト情報を持ったロガーを提供します。
    
    使用例:
        with LogContext(logger, account_id="123", request_id="req-456") as ctx_logger:
            ctx_logger.info("Processing account")
    """
    
    def __init__(
        self,
        logger: logging.Logger,
        account_id: str = None,
        request_id: str = None,
        **kwargs
    ):
        """
        初期化
        
        Args:
            logger: ベースロガー
            account_id: アカウントID
            request_id: リクエストID
            **kwargs: 追加のコンテキスト情報
        """
        self.logger = logger
        self.context = {}
        
        if account_id:
            self.context['account_id'] = account_id
        
        if request_id:
            self.context['request_id'] = request_id
        
        self.context.update(kwargs)
    
    def __enter__(self):
        """コンテキストマネージャー開始"""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """コンテキストマネージャー終了"""
        pass
    
    def _log(self, level: int, message: str, **kwargs):
        """
        コンテキスト付きログ出力
        
        Args:
            level: ログレベル
            message: メッセージ
            **kwargs: 追加のextra情報
        """
        extra = self.context.copy()
        extra.update(kwargs)
        self.logger.log(level, message, extra=extra)
    
    def debug(self, message: str, **kwargs):
        """DEBUGレベルログ"""
        self._log(logging.DEBUG, message, **kwargs)
    
    def info(self, message: str, **kwargs):
        """INFOレベルログ"""
        self._log(logging.INFO, message, **kwargs)
    
    def warning(self, message: str, **kwargs):
        """WARNINGレベルログ"""
        self._log(logging.WARNING, message, **kwargs)
    
    def error(self, message: str, **kwargs):
        """ERRORレベルログ"""
        self._log(logging.ERROR, message, **kwargs)
    
    def critical(self, message: str, **kwargs):
        """CRITICALレベルログ"""
        self._log(logging.CRITICAL, message, **kwargs)


def format_execution_time(seconds: float) -> str:
    """
    実行時間を人間が読みやすい形式にフォーマット
    
    Args:
        seconds: 秒数
    
    Returns:
        str: フォーマットされた文字列
    
    使用例:
        >>> format_execution_time(1.234)
        '1.23s'
        >>> format_execution_time(0.001)
        '1.00ms'
    """
    if seconds < 0.001:
        return f"{seconds * 1000000:.2f}µs"
    elif seconds < 1:
        return f"{seconds * 1000:.2f}ms"
    elif seconds < 60:
        return f"{seconds:.2f}s"
    else:
        minutes = int(seconds / 60)
        remaining_seconds = seconds % 60
        return f"{minutes}m {remaining_seconds:.2f}s"


def format_file_size(bytes_size: int) -> str:
    """
    ファイルサイズを人間が読みやすい形式にフォーマット
    
    Args:
        bytes_size: バイト数
    
    Returns:
        str: フォーマットされた文字列
    
    使用例:
        >>> format_file_size(1024)
        '1.00 KB'
        >>> format_file_size(1048576)
        '1.00 MB'
    """
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if bytes_size < 1024.0:
            return f"{bytes_size:.2f} {unit}"
        bytes_size /= 1024.0
    return f"{bytes_size:.2f} PB"

