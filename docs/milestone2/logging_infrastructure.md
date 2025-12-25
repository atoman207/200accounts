# ログ基盤実装詳細

## 目次
1. [概要](#概要)
2. [ログシステム設計](#ログシステム設計)
3. [フォーマッター](#フォーマッター)
4. [ログ解析](#ログ解析)
5. [使用例](#使用例)

---

## 概要

### 目的
全ての操作を記録し、問題発生時の迅速な原因特定とシステム改善を実現する。

### 要件
1. ✅ **可視性**: カラー出力で見やすく
2. ✅ **永続性**: ファイルに保存（ローテーション）
3. ✅ **解析性**: JSON形式で機械解析可能
4. ✅ **追跡性**: account_id, request_idで追跡
5. ✅ **監視性**: エラー検知と異常パターン検出

---

## ログシステム設計

### アーキテクチャ

```
Application Code
    ↓
logger.info("message", extra={'account_id': '123'})
    ↓
┌─────────────────────────────────────────┐
│  Logger (logging.Logger)                │
│  - Level filtering (DEBUG/INFO/ERROR)   │
│  - Extra data injection                 │
└───┬───────────────┬─────────────────────┘
    │               │
┌───▼──────────┐  ┌─▼──────────────────┐
│ Handler 1    │  │ Handler 2          │
│ Console      │  │ File (General)     │
│              │  │                    │
│ ColoredLog   │  │ RotatingFile       │
│ INFO+        │  │ DEBUG+             │
│              │  │ Max 10MB x 5       │
└──────┬───────┘  └─────────┬──────────┘
       │                    │
┌──────▼───────┐   ┌────────▼─────────┐
│  stdout      │   │  logs/           │
│  (colored)   │   │  automation.log  │
└──────────────┘   └──────────────────┘
                            │
                   ┌────────▼──────────┐
                   │ Handler 3         │
                   │ File (Error)      │
                   │                   │
                   │ RotatingFile      │
                   │ ERROR+            │
                   │ Max 10MB x 5      │
                   └────────┬──────────┘
                            │
                   ┌────────▼──────────┐
                   │  logs/            │
                   │  error.log        │
                   └───────────────────┘
```

### ログレベル

| レベル | 用途 | 出力先 |
|--------|------|--------|
| DEBUG | 詳細なデバッグ情報 | ファイル |
| INFO | 一般的な情報 | コンソール + ファイル |
| WARNING | 警告（処理は継続） | コンソール + ファイル |
| ERROR | エラー（処理失敗） | コンソール + 全ファイル |
| CRITICAL | 致命的エラー | コンソール + 全ファイル |

### ログファイル構成

```
logs/
├── automation_2024-12-25.log      # 全ログ（DEBUG+）
│   ├── 最大10MB
│   ├── 5世代保持
│   └── UTF-8エンコード
│
├── error_2024-12-25.log           # エラーのみ（ERROR+）
│   ├── 最大10MB
│   ├── 5世代保持
│   └── トラブルシューティング用
│
└── json/                          # JSON形式ログ（オプション）
    └── automation_2024-12-25.json
```

---

## ロガー実装

### setup_logger()

**ファイル**: `src/core/logger.py`

```python
def setup_logger(name: str = "automation") -> logging.Logger:
    """
    ロガーをセットアップ
    
    構成:
    1. Console Handler (INFO+, カラー表示)
    2. General File Handler (DEBUG+, ローテーション)
    3. Error File Handler (ERROR+, ローテーション)
    
    Args:
        name: ロガー名
    
    Returns:
        logging.Logger: 設定済みロガー
    """
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)  # 全レベル受付
    logger.handlers.clear()  # 既存ハンドラークリア
    
    # ═══ Handler 1: Console (Colored) ═══
    console_handler = colorlog.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    
    console_formatter = colorlog.ColoredFormatter(
        "%(log_color)s%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        log_colors={
            "DEBUG": "cyan",
            "INFO": "green",
            "WARNING": "yellow",
            "ERROR": "red",
            "CRITICAL": "red,bg_white",
        }
    )
    console_handler.setFormatter(console_formatter)
    logger.addHandler(console_handler)
    
    # ═══ Handler 2: General File ═══
    log_file = settings.LOG_DIR / f"{name}_{date}.log"
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=5,               # 5世代
        encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    
    file_formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - "
        "%(funcName)s:%(lineno)d - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)
    
    # ═══ Handler 3: Error File ═══
    error_log_file = settings.LOG_DIR / f"error_{date}.log"
    error_handler = RotatingFileHandler(
        error_log_file,
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8"
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(file_formatter)
    logger.addHandler(error_handler)
    
    return logger
```

### ログ出力例

```
# Console (colored)
2024-12-25 15:30:45 - automation - INFO - Login successful for user123

# General File
2024-12-25 15:30:45 - automation - INFO - login:45 - Login successful for user123

# Error File (ERROR+のみ)
2024-12-25 15:35:12 - automation - ERROR - login:67 - Login failed: Timeout
```

---

## フォーマッター

### JSONFormatter

**ファイル**: `src/core/log_formatter.py`

**用途**: ログ集約ツール(ELK, Splunk)での解析

```python
class JSONFormatter(logging.Formatter):
    """
    JSON形式のログフォーマッター
    
    出力形式:
    {
      "timestamp": "2024-12-25T15:30:45.123456",
      "level": "INFO",
      "logger": "automation",
      "message": "Login successful",
      "module": "login_manager",
      "function": "login",
      "line": 45,
      "account_id": "123",
      "request_id": "req-456",
      "execution_time": 1.234
    }
    """
    
    def format(self, record: logging.LogRecord) -> str:
        """ログレコードをJSON形式にフォーマット"""
        log_data = {
            'timestamp': datetime.utcnow().isoformat(),
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
            'module': record.module,
            'function': record.funcName,
            'line': record.lineno,
        }
        
        # 例外情報
        if record.exc_info:
            log_data['exception'] = self.formatException(record.exc_info)
        
        # カスタム属性（extra）
        if hasattr(record, 'account_id'):
            log_data['account_id'] = record.account_id
        
        if hasattr(record, 'request_id'):
            log_data['request_id'] = record.request_id
        
        if hasattr(record, 'execution_time'):
            log_data['execution_time'] = record.execution_time
        
        return json.dumps(log_data, ensure_ascii=False)
```

### StructuredFormatter

**用途**: 人間が読みやすく、機械的にも解析しやすい

```python
class StructuredFormatter(logging.Formatter):
    """
    構造化ログフォーマッター
    
    出力形式:
    [2024-12-25 15:30:45] [INFO] [automation] Login successful [account=123, request=req-456, time=1.23s] (login:45)
    """
    
    def __init__(self, include_context: bool = True):
        super().__init__()
        self.include_context = include_context
    
    def format(self, record: logging.LogRecord) -> str:
        """構造化形式にフォーマット"""
        parts = [
            f"[{self.formatTime(record, '%Y-%m-%d %H:%M:%S')}]",
            f"[{record.levelname}]",
            f"[{record.name}]",
            f"{record.getMessage()}"
        ]
        
        # コンテキスト情報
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
        
        return " ".join(parts)
```

### LogContext

**用途**: コンテキスト情報を自動付加

```python
class LogContext:
    """
    ログコンテキストマネージャー
    
    使用例:
        with LogContext(logger, account_id="123", request_id="req-456") as log:
            log.info("Processing account")
            # → 自動的に account_id と request_id が付加される
    """
    
    def __init__(
        self,
        logger: logging.Logger,
        account_id: str = None,
        request_id: str = None,
        **kwargs
    ):
        self.logger = logger
        self.context = {}
        
        if account_id:
            self.context['account_id'] = account_id
        
        if request_id:
            self.context['request_id'] = request_id
        
        self.context.update(kwargs)
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        pass
    
    def info(self, message: str, **kwargs):
        """INFOレベルログ"""
        extra = self.context.copy()
        extra.update(kwargs)
        self.logger.info(message, extra=extra)
    
    def error(self, message: str, **kwargs):
        """ERRORレベルログ"""
        extra = self.context.copy()
        extra.update(kwargs)
        self.logger.error(message, extra=extra)
```

### ヘルパー関数

```python
def format_execution_time(seconds: float) -> str:
    """
    実行時間を人間が読みやすい形式にフォーマット
    
    例:
        0.001234 → "1.23ms"
        1.234 → "1.23s"
        65.5 → "1m 5.50s"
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
    
    例:
        1024 → "1.00 KB"
        1048576 → "1.00 MB"
    """
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if bytes_size < 1024.0:
            return f"{bytes_size:.2f} {unit}"
        bytes_size /= 1024.0
    return f"{bytes_size:.2f} PB"
```

---

## ログ解析

### LogAnalyzer

**ファイル**: `src/core/log_analyzer.py` (398行)

**用途**: ログファイルの自動解析と統計情報生成

```python
class LogAnalyzer:
    """
    ログ解析クラス
    
    機能:
    1. ログファイルのパース
    2. 統計情報の生成
    3. エラーパターンの検出
    4. 異常検知
    
    使用例:
        analyzer = LogAnalyzer('logs/automation_2024-12-25.log')
        stats = analyzer.get_statistics()
        errors = analyzer.get_error_summary()
        anomalies = analyzer.detect_anomalies()
    """
    
    # 正規表現パターン
    LOG_LEVEL_PATTERN = r'\[(DEBUG|INFO|WARNING|ERROR|CRITICAL)\]'
    TIMESTAMP_PATTERN = r'(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})'
    ACCOUNT_ID_PATTERN = r'account[=:]([a-zA-Z0-9-]+)'
```

### 統計情報生成

```python
def get_statistics(self) -> Dict[str, Any]:
    """
    ログ統計を取得
    
    Returns:
        {
            'total_logs': 1000,
            'by_level': {
                'DEBUG': 300,
                'INFO': 600,
                'WARNING': 80,
                'ERROR': 20
            },
            'by_account': {
                'account_123': 150,
                'account_456': 120,
                ...
            },
            'by_hour': {
                7: 50,
                8: 100,
                9: 150,
                ...
            },
            'error_rate': 0.02,  # 2%
            'avg_execution_time': 1.234
        }
    """
    if not self.parsed_logs:
        self.parse_logs()
    
    # レベル別カウント
    level_counts = Counter(log['level'] for log in self.parsed_logs)
    
    # アカウント別カウント（Top 10）
    account_counts = Counter(
        log['account_id'] for log in self.parsed_logs 
        if log['account_id']
    )
    
    # 時間帯別カウント
    hourly_counts = defaultdict(int)
    for log in self.parsed_logs:
        if log['timestamp']:
            hour = log['timestamp'].hour
            hourly_counts[hour] += 1
    
    # 平均実行時間
    execution_times = [
        log['execution_time'] for log in self.parsed_logs 
        if log.get('execution_time')
    ]
    avg_execution_time = sum(execution_times) / len(execution_times) if execution_times else 0
    
    return {
        'total_logs': len(self.parsed_logs),
        'by_level': dict(level_counts),
        'by_account': dict(account_counts.most_common(10)),
        'by_hour': dict(sorted(hourly_counts.items())),
        'error_rate': level_counts.get('ERROR', 0) / len(self.parsed_logs),
        'avg_execution_time': avg_execution_time
    }
```

### 異常検知

```python
def detect_anomalies(self) -> Dict[str, Any]:
    """
    異常パターンを検出
    
    検知内容:
    1. 高エラー率アカウント（50%以上）
    2. 繰り返しエラー（3回以上同じエラー）
    3. タイムアウトエラー
    4. ログイン失敗
    
    Returns:
        {
            'high_error_rate_accounts': [
                {'account_id': '123', 'error_rate': 0.6, ...},
                ...
            ],
            'repeated_errors': [
                {'message': 'Login timeout', 'count': 5},
                ...
            ],
            'timeout_errors': 15,
            'login_failures': 8
        }
    """
    anomalies = {
        'high_error_rate_accounts': [],
        'repeated_errors': [],
        'timeout_errors': 0,
        'login_failures': 0
    }
    
    # 1. アカウント別エラー率
    account_stats = defaultdict(lambda: {'total': 0, 'errors': 0})
    for log in self.parsed_logs:
        if log['account_id']:
            account_stats[log['account_id']]['total'] += 1
            if log['level'] in ['ERROR', 'CRITICAL']:
                account_stats[log['account_id']]['errors'] += 1
    
    # エラー率50%以上のアカウント
    for account_id, stats in account_stats.items():
        if stats['total'] >= 5:  # 最低5ログ
            error_rate = stats['errors'] / stats['total']
            if error_rate >= 0.5:
                anomalies['high_error_rate_accounts'].append({
                    'account_id': account_id,
                    'error_rate': error_rate,
                    'total_logs': stats['total'],
                    'error_count': stats['errors']
                })
    
    # 2. 繰り返しエラーパターン
    error_messages = [
        log['message'] for log in self.parsed_logs
        if log['level'] in ['ERROR', 'CRITICAL']
    ]
    error_counter = Counter(error_messages)
    
    for message, count in error_counter.most_common(5):
        if count >= 3:  # 3回以上繰り返し
            anomalies['repeated_errors'].append({
                'message': message[:200],
                'count': count
            })
    
    # 3. タイムアウトエラー
    anomalies['timeout_errors'] = sum(
        1 for log in self.parsed_logs
        if 'timeout' in log['message'].lower()
    )
    
    # 4. ログイン失敗
    anomalies['login_failures'] = sum(
        1 for log in self.parsed_logs
        if 'login' in log['message'].lower() 
        and log['level'] in ['ERROR', 'CRITICAL']
    )
    
    return anomalies
```

### JSON出力

```python
def export_summary(self, output_path: str):
    """
    解析結果をJSONファイルにエクスポート
    
    Args:
        output_path: 出力ファイルパス
    
    出力内容:
    - 解析日時
    - 統計情報
    - エラーサマリー（最新50件）
    - 異常検知結果
    """
    summary = {
        'analysis_date': datetime.utcnow().isoformat(),
        'log_file': str(self.log_file_path),
        'statistics': self.get_statistics(),
        'errors': self.get_error_summary(50),
        'anomalies': self.detect_anomalies()
    }
    
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output, 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2, default=str)
    
    logger.info(f"Exported log analysis to {output_path}")
```

---

## 使用例

### 1. 基本的なログ出力

```python
from src.core.logger import logger

# 基本的なログ
logger.info("Application started")
logger.debug("Debug information")
logger.warning("Warning message")
logger.error("Error occurred")
logger.critical("Critical error!")

# 例外情報付き
try:
    result = 1 / 0
except Exception as e:
    logger.error("Division error", exc_info=True)
```

### 2. コンテキスト付きログ

```python
from src.core.log_formatter import LogContext

# with文で自動的にコンテキスト付加
with LogContext(logger, account_id="123", request_id="req-456") as log:
    log.info("Starting process")
    # ... 処理 ...
    log.info("Process completed")

# 出力:
# [2024-12-25 15:30:45] [INFO] Starting process [account=123, request=req-456]
# [2024-12-25 15:30:50] [INFO] Process completed [account=123, request=req-456]
```

### 3. 実行時間の記録

```python
import time
from src.core.log_formatter import format_execution_time

start_time = time.time()

# ... 処理 ...

execution_time = time.time() - start_time

logger.info(
    f"Task completed in {format_execution_time(execution_time)}",
    extra={'execution_time': execution_time}
)

# 出力: Task completed in 1.23s [time=1.230s]
```

### 4. ログ解析

```python
from src.core.log_analyzer import LogAnalyzer

# 最新のログファイルを解析
analyzer = LogAnalyzer('logs/automation_2024-12-25.log')

# 統計情報
stats = analyzer.get_statistics()
print(f"Total logs: {stats['total_logs']}")
print(f"Error rate: {stats['error_rate']:.2%}")

# エラーサマリー
errors = analyzer.get_error_summary(limit=10)
for error in errors:
    print(f"{error['timestamp']}: {error['message']}")

# 異常検知
anomalies = analyzer.detect_anomalies()
print(f"High error accounts: {len(anomalies['high_error_rate_accounts'])}")
print(f"Repeated errors: {len(anomalies['repeated_errors'])}")

# JSON出力
analyzer.export_summary('logs/analysis_2024-12-25.json')
```

### 5. JSON形式でのログ出力

```python
from src.core.log_formatter import JSONFormatter
import logging

# JSONハンドラーを追加
json_handler = logging.FileHandler('logs/json/automation.json')
json_handler.setFormatter(JSONFormatter())
logger.addHandler(json_handler)

# ログ出力
logger.info(
    "Login successful",
    extra={
        'account_id': '123',
        'execution_time': 1.234,
        'login_url': 'https://doors1.shinchakun.info'
    }
)

# JSON出力:
# {
#   "timestamp": "2024-12-25T15:30:45.123456",
#   "level": "INFO",
#   "message": "Login successful",
#   "account_id": "123",
#   "execution_time": 1.234,
#   "login_url": "https://doors1.shinchakun.info"
# }
```

---

## ベストプラクティス

### 1. ログレベルの使い分け

```python
# DEBUG: 詳細なデバッグ情報（本番では無効）
logger.debug(f"Variable value: {value}")

# INFO: 一般的な情報（正常な動作）
logger.info("Task started")

# WARNING: 警告（処理は継続）
logger.warning("High memory usage detected")

# ERROR: エラー（処理失敗、リトライ可能）
logger.error("Failed to connect to database")

# CRITICAL: 致命的エラー（システム停止レベル）
logger.critical("System out of memory")
```

### 2. 構造化されたメッセージ

```python
# Bad: 構造化されていない
logger.info(f"User {username} logged in from {ip}")

# Good: 構造化されている
logger.info(
    "User login successful",
    extra={
        'username': username,
        'ip_address': ip,
        'login_method': 'password'
    }
)
```

### 3. センシティブ情報のマスキング

```python
# Bad: パスワードをログ出力
logger.info(f"Login with password: {password}")

# Good: マスク
logger.info(f"Login with password: {'*' * len(password)}")

# Better: パスワードは出力しない
logger.info("Login attempt", extra={'username': username})
```

### 4. 例外の適切な記録

```python
# Bad: 例外情報なし
try:
    process()
except Exception as e:
    logger.error(f"Error: {e}")

# Good: トレースバック付き
try:
    process()
except Exception as e:
    logger.error("Process failed", exc_info=True)
```

---

## パフォーマンス考慮事項

### 1. ログレベルによるフィルタリング

```python
# Bad: 常に文字列を構築（遅い）
logger.debug(f"Complex debug info: {expensive_function()}")

# Good: ログレベルチェック
if logger.isEnabledFor(logging.DEBUG):
    logger.debug(f"Complex debug info: {expensive_function()}")
```

### 2. 非同期ログ出力

```python
from concurrent.futures import ThreadPoolExecutor

# 非同期ログ出力用のエグゼキューター
log_executor = ThreadPoolExecutor(max_workers=2)

def async_log(message, **kwargs):
    """非同期でログを出力"""
    log_executor.submit(logger.info, message, extra=kwargs)
```

### 3. ログファイルのローテーション

```python
# 自動ローテーション設定
handler = RotatingFileHandler(
    'logs/automation.log',
    maxBytes=10 * 1024 * 1024,  # 10MB
    backupCount=5                # 5世代保持
)

# 古いログの自動削除
# automation.log
# automation.log.1
# automation.log.2
# automation.log.3
# automation.log.4
# (5世代目以降は自動削除)
```

---

## まとめ

### 実装完了項目
- ✅ マルチハンドラー設定（Console + 2 Files）
- ✅ カラー出力（colorlog）
- ✅ JSON/構造化フォーマット
- ✅ ログ解析機能
- ✅ 異常検知機能

### 主要機能
- ✅ 可視性（カラー出力）
- ✅ 永続性（ファイル保存）
- ✅ 解析性（JSON形式）
- ✅ 追跡性（account_id, request_id）
- ✅ 監視性（異常検知）

### セキュリティ
- ✅ センシティブ情報のマスキング
- ✅ ログファイルの権限管理
- ✅ ログローテーション

**ログ基盤は本番環境対応完了！**

