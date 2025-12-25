# Milestone 2: 実装アーキテクチャ

## 目次
1. [システム全体像](#システム全体像)
2. [コンポーネント連携](#コンポーネント連携)
3. [データフロー](#データフロー)
4. [処理シーケンス](#処理シーケンス)
5. [エラーハンドリング](#エラーハンドリング)
6. [スケーラビリティ](#スケーラビリティ)

---

## システム全体像

### アーキテクチャ図

```
┌─────────────────────────────────────────────────────────────────┐
│                     Application Layer                           │
│                   (Business Logic / API)                        │
└────────────┬───────────────────────┬────────────────────────────┘
             │                       │
             │                       │
┌────────────▼──────────┐   ┌───────▼──────────────────────────┐
│  Component 1:         │   │  Component 2:                    │
│  Database             │   │  Logging                         │
│                       │   │                                  │
│  ┌─────────────────┐ │   │  ┌────────────────────────────┐ │
│  │ Models          │ │   │  │ Logger                     │ │
│  │ - Account       │ │   │  │ - Console (colored)        │ │
│  │ - AccountLog    │ │   │  │ - File (rotating)          │ │
│  │ - SessionHistory│ │   │  │ - Error file               │ │
│  │ - SystemConfig  │ │   │  └────────────────────────────┘ │
│  └─────────────────┘ │   │                                  │
│                       │   │  ┌────────────────────────────┐ │
│  ┌─────────────────┐ │   │  │ Formatters                 │ │
│  │ Connection      │ │   │  │ - JSON                     │ │
│  │ - Singleton     │ │   │  │ - Structured               │ │
│  │ - Pool          │ │   │  │ - LogContext               │ │
│  └─────────────────┘ │   │  └────────────────────────────┘ │
│                       │   │                                  │
│  ┌─────────────────┐ │   │  ┌────────────────────────────┐ │
│  │ Encryption      │ │   │  │ Analyzer                   │ │
│  │ - AES-256-GCM   │ │   │  │ - Statistics               │ │
│  │ - Fernet        │ │   │  │ - Anomaly detection        │ │
│  └─────────────────┘ │   │  └────────────────────────────┘ │
│                       │   │                                  │
│  ┌─────────────────┐ │   └──────────────────────────────────┘
│  │ Repositories    │ │
│  │ - Account       │ │
│  │ - Log           │ │
│  │ - Session       │ │
│  └─────────────────┘ │
└───────────────────────┘
             │
             │
┌────────────▼──────────────────────────────────────────────────┐
│  Component 3: Browser Automation                              │
│                                                                │
│  ┌──────────────┐   ┌────────────┐   ┌────────────────────┐ │
│  │ Browser      │   │ Login      │   │ Page Navigator     │ │
│  │ Manager      │──▶│ Manager    │──▶│ & Element Handler  │ │
│  │              │   │            │   │                    │ │
│  │ - Context    │   │ - URL      │   │ - Wait elements    │ │
│  │ - Session    │   │   detection│   │ - Interactions     │ │
│  │ - Pool       │   │ - Auto-fill│   │ - Scroll           │ │
│  └──────────────┘   └────────────┘   └────────────────────┘ │
│                                                                │
│  ┌──────────────────────────────────────────────────────────┐ │
│  │ Crash Detector & Recovery                                │ │
│  │ - Red X detection                                        │ │
│  │ - Auto restart (max 3 retries)                          │ │
│  └──────────────────────────────────────────────────────────┘ │
└────────────────────────────────────────────────────────────────┘
             │
             │
┌────────────▼──────────────────────────────────────────────────┐
│  Component 4: Conflict Detection & Queue Management           │
│                                                                │
│  ┌──────────────────────────────────────────────────────────┐ │
│  │ Conflict Detection (3-way monitoring)                    │ │
│  │                                                            │ │
│  │  ┌────────────┐  ┌────────────┐  ┌──────────────────┐  │ │
│  │  │ Session    │  │ DOM        │  │ Network          │  │ │
│  │  │ Monitor    │  │ Monitor    │  │ Monitor          │  │ │
│  │  └────────────┘  └────────────┘  └──────────────────┘  │ │
│  │         │              │                  │              │ │
│  │         └──────────────┴──────────────────┘              │ │
│  │                        │                                  │ │
│  │         ┌──────────────▼────────────────┐                │ │
│  │         │  ConflictDetector             │                │ │
│  │         │  - Integrated judgment        │                │ │
│  │         │  - Confidence score (2/3)     │                │ │
│  │         └──────────────┬────────────────┘                │ │
│  │                        │                                  │ │
│  │         ┌──────────────▼────────────────┐                │ │
│  │         │  ConflictResolver             │                │ │
│  │         │  - Action decision            │                │ │
│  │         │  - SKIP / WAIT / RETRY        │                │ │
│  │         └───────────────────────────────┘                │ │
│  └──────────────────────────────────────────────────────────┘ │
│                                                                │
│  ┌──────────────────────────────────────────────────────────┐ │
│  │ Queue Management & Parallel Processing                   │ │
│  │                                                            │ │
│  │  ┌────────────────────────────────────────────────────┐  │ │
│  │  │  AccountQueue                                      │  │ │
│  │  │  - Priority queue                                  │  │ │
│  │  │  - Max 10 concurrent                               │  │ │
│  │  │  - Retry management                                │  │ │
│  │  └────────────────────────────────────────────────────┘  │ │
│  │                        │                                  │ │
│  │  ┌─────────────────────▼──────────────────────────────┐  │ │
│  │  │  QueueScheduler                                    │  │ │
│  │  │  ┌─────────┐ ┌─────────┐       ┌─────────┐        │  │ │
│  │  │  │Worker 1 │ │Worker 2 │  ...  │Worker 10│        │  │ │
│  │  │  └─────────┘ └─────────┘       └─────────┘        │  │ │
│  │  │  - Parallel execution                              │  │ │
│  │  │  - Timeout control (300s)                          │  │ │
│  │  │  - Statistics collection                           │  │ │
│  │  └────────────────────────────────────────────────────┘  │ │
│  └──────────────────────────────────────────────────────────┘ │
└────────────────────────────────────────────────────────────────┘
```

---

## コンポーネント連携

### 1. データベース ↔ ロギング

```python
# ロギング → データベース記録
with db.get_session() as session:
    log_repo = AccountLogRepository(session)
    
    log_repo.create_log(
        account_id=account.id,
        action_type='LOGIN',
        status='SUCCESS',
        execution_time=1.234
    )
    # ログファイルにも自動記録
    logger.info(f"Login successful: {account.username}")
```

### 2. ブラウザ自動化 ↔ データベース

```python
# ログイン成功時の情報更新
async with BrowserManager() as browser:
    page = await browser.new_page(context_id=account.id)
    
    login_mgr = LoginManager(browser)
    success, login_url = await login_mgr.login(page, username, password)
    
    if success:
        # データベースに記録
        with db.get_session() as session:
            repo = AccountRepository(session)
            
            # セッション情報を保存
            repo.update_login_info(
                account_id=account.id,
                session_token=await get_session_token(page),
                login_url=login_url
            )
```

### 3. 競合検知 ↔ データベース

```python
# 競合検知結果をデータベースに記録
async def detect_and_record():
    detector = create_conflict_detector(page, account_id)
    result = await detector.detect_conflict()
    
    if result['conflict_detected']:
        # データベースに記録
        with db.get_session() as session:
            history_repo = SessionHistoryRepository(session)
            
            for detection_type in result['detection_types']:
                history_repo.create_history(
                    account_id=account_id,
                    detection_type=detection_type,
                    is_manual_operation=True,
                    conflict_detected=True,
                    detection_data=result['details']
                )
        
        # ロギング
        logger.warning(
            f"Conflict detected: {result['detection_types']}, "
            f"confidence: {result['confidence_score']:.2%}"
        )
```

### 4. キュースケジューラー統合

```python
# 全コンポーネントを統合したタスク実行
async def integrated_task(item: AccountQueueItem):
    """
    統合タスク実行
    
    使用コンポーネント:
    - Database: アカウント情報取得
    - Browser: 自動ログイン
    - Conflict Detection: 手動操作検知
    - Logging: 全操作記録
    """
    start_time = datetime.now()
    
    try:
        # 1. データベースからアカウント情報取得
        with db.get_session() as session:
            repo = AccountRepository(session)
            account = repo.get_by_id(item.account_id)
            
            if not account or not account.is_active:
                return {'skipped': True, 'reason': 'Account inactive'}
        
        # 2. ブラウザ起動・ログイン
        async with BrowserManager() as browser:
            page = await browser.new_page(context_id=account.id)
            
            login_mgr = LoginManager(browser)
            success, login_url = await login_mgr.login(
                page, 
                account.username,
                decrypt_password(account.password_encrypted)
            )
            
            if not success:
                return {'success': False, 'error': 'Login failed'}
            
            # 3. 競合検知
            detector = create_conflict_detector(page, account.id)
            await detector.initialize()
            
            conflict_result = await detector.detect_conflict()
            
            if conflict_result['conflict_detected']:
                # 手動操作中
                return {
                    'skipped': True,
                    'reason': f"Manual operation detected (confidence: {conflict_result['confidence_score']:.2%})"
                }
            
            # 4. 実際の処理（例: スケジュール更新）
            # ... 処理コード ...
            
            # 5. 成功記録
            execution_time = (datetime.now() - start_time).total_seconds()
            
            with db.get_session() as session:
                log_repo = AccountLogRepository(session)
                log_repo.create_log(
                    account_id=account.id,
                    action_type='SCHEDULE_UPDATE',
                    status='SUCCESS',
                    execution_time=execution_time
                )
                
                repo = AccountRepository(session)
                repo.update_last_success(account.id)
            
            logger.info(
                f"Task completed: {account.username} "
                f"(time: {execution_time:.2f}s)"
            )
            
            return {'success': True}
            
    except Exception as e:
        # エラー処理
        logger.error(f"Task failed: {e}", exc_info=True)
        
        with db.get_session() as session:
            repo = AccountRepository(session)
            repo.increment_error_count(account.id, str(e))
        
        return {'success': False, 'error': str(e)}

# スケジューラーで実行
scheduler = QueueScheduler(task_executor=integrated_task)
await scheduler.add_accounts(account_list)
await scheduler.run()
```

---

## データフロー

### 1. ログインフロー

```
START
  ↓
[Database] アカウント情報取得
  ├─ username
  ├─ encrypted_password
  └─ login_url (if saved)
  ↓
[Encryption] パスワード復号化
  ↓
[BrowserManager] ブラウザ起動
  ↓
[LoginManager] URL自動判別
  ├─ doors1 試行
  └─ doors2 試行 (fallback)
  ↓
[LoginManager] ログイン実行
  ├─ フォーム検出
  ├─ 認証情報入力
  └─ 成功検証
  ↓
[BrowserManager] セッション保存
  ├─ Cookie
  ├─ LocalStorage
  └─ SessionStorage
  ↓
[Database] ログイン情報更新
  ├─ session_token
  ├─ login_url
  ├─ last_login_at
  └─ status = 'IDLE'
  ↓
[Logging] ログ記録
  ├─ Console (colored)
  ├─ File (general)
  └─ Database (account_logs)
  ↓
SUCCESS
```

### 2. 競合検知フロー

```
START
  ↓
[ConflictDetector] 監視開始
  ├─ SessionMonitor.initialize()
  ├─ DOMMonitor.setup_observer()
  └─ NetworkMonitor.start_monitoring()
  ↓
[定期チェック (5秒間隔)]
  ↓
[SessionMonitor] トークンチェック
  ├─ Cookie取得
  ├─ LocalStorage取得
  └─ 前回と比較
  ↓ detection_1
[DOMMonitor] DOM変更チェック
  ├─ MutationObserver確認
  └─ 予期しない変更検出
  ↓ detection_2
[NetworkMonitor] リクエストチェック
  ├─ Playwrightイベント確認
  └─ 予期しないリクエスト検出
  ↓ detection_3
[ConflictDetector] 統合判定
  ├─ 検知数カウント
  ├─ 信頼度スコア計算
  └─ 2/3閾値判定
  ↓
conflict_detected?
  ├─ No → 処理継続
  └─ Yes
      ↓
      [ConflictResolver] アクション決定
        ├─ 信頼度 >= 67% → SKIP
        ├─ 信頼度 >= 33% → WAIT
        └─ 信頼度 < 33%  → RETRY
      ↓
      [Database] 競合履歴記録
        └─ session_histories テーブル
      ↓
      [QueueScheduler] スキップ処理
        ├─ 該当アカウントをスキップ
        └─ 他のアカウントは継続
      ↓
      [Logging] ログ記録
```

### 3. 並列処理フロー

```
START
  ↓
[Database] 処理対象アカウント取得
  └─ get_idle_accounts(limit=100)
  ↓
[QueueScheduler] スケジューラー作成
  └─ max_concurrent=10
  ↓
[AccountQueue] キューに追加
  ├─ Account 1 (priority=0)
  ├─ Account 2 (priority=0)
  ├─ ...
  └─ Account 100 (priority=0)
  ↓
[QueueScheduler] ワーカー起動
  ├─ Worker 1
  ├─ Worker 2
  ├─ ...
  └─ Worker 10
  ↓
各ワーカー並列実行:
  ├─ while running:
  │   ├─ item = queue.get_next()
  │   ├─ execute_task(item)
  │   │   ├─ Browser起動
  │   │   ├─ ログイン
  │   │   ├─ 競合チェック
  │   │   │   ├─ 競合なし → 処理実行
  │   │   │   └─ 競合あり → SKIP
  │   │   └─ 結果処理
  │   │       ├─ SUCCESS → complete
  │   │       ├─ SKIPPED → skip
  │   │       └─ FAILURE → retry
  │   └─ next item
  └─ queue empty → exit
  ↓
[QueueScheduler] 統計集計
  ├─ completed: 85
  ├─ skipped: 10
  ├─ failed: 5
  └─ success_rate: 85%
  ↓
[Logging] サマリー記録
  ↓
END
```

---

## 処理シーケンス

### シーケンス図: 統合処理

```mermaid
sequenceDiagram
    participant App as Application
    participant DB as Database
    participant Enc as Encryption
    participant Br as Browser
    participant Log as Logger
    participant CD as ConflictDetector
    participant Q as QueueScheduler
    
    App->>DB: Get idle accounts
    DB-->>App: accounts list
    
    App->>Q: Create scheduler
    App->>Q: Add accounts to queue
    
    loop For each account (parallel)
        Q->>DB: Get account details
        DB-->>Q: account info
        
        Q->>Enc: Decrypt password
        Enc-->>Q: plain password
        
        Q->>Br: Launch browser
        Q->>Br: Login
        Br->>Log: Log login attempt
        
        alt Login success
            Br-->>Q: success
            
            Q->>CD: Initialize monitors
            Q->>CD: Check conflict
            
            alt No conflict
                CD-->>Q: no conflict
                Q->>Br: Execute task
                Br-->>Q: task complete
                
                Q->>DB: Update success
                Q->>DB: Log success
                Q->>Log: Log completion
                
            else Conflict detected
                CD-->>Q: conflict (manual operation)
                Q->>DB: Log skip
                Q->>Log: Log skip
            end
            
        else Login failed
            Br-->>Q: failed
            Q->>DB: Increment error count
            Q->>Log: Log error
        end
        
        Q->>Br: Close browser
    end
    
    Q->>Log: Log statistics
    Q-->>App: Execution complete
```

---

## エラーハンドリング

### エラー階層

```
AutomationError (基底例外)
  ├─ LoginError
  │   ├─ URLDetectionError
  │   ├─ FormNotFoundError
  │   └─ AuthenticationError
  │
  ├─ SessionConflictError
  │   ├─ ManualOperationDetectedError
  │   └─ TokenChangeError
  │
  ├─ AppCrashError
  │   ├─ RedXDetectedError
  │   └─ BlankPageError
  │
  ├─ NetworkError
  │   ├─ TimeoutError
  │   └─ ConnectionError
  │
  └─ DatabaseError
      ├─ ConnectionError
      └─ IntegrityError
```

### エラー処理フロー

```python
try:
    # 1. ログイン試行
    success, url = await login_manager.login(page, username, password)
    
except LoginError as e:
    # ログインエラー → リトライ
    logger.error(f"Login error: {e}")
    
    if retry_count < max_retry:
        await asyncio.sleep(5)
        return await retry_login()
    else:
        # 最大リトライ到達 → データベース記録
        with db.get_session() as session:
            repo = AccountRepository(session)
            repo.increment_error_count(account_id, str(e))
        
        return {'success': False, 'error': str(e)}

except SessionConflictError as e:
    # セッション競合 → スキップ
    logger.warning(f"Session conflict: {e}")
    
    return {
        'skipped': True,
        'reason': 'Manual operation detected'
    }

except AppCrashError as e:
    # アプリクラッシュ → 自動復旧
    logger.error(f"App crash: {e}")
    
    recovery = AppRecovery(browser_manager, login_manager)
    if await recovery.recover_from_crash(account_id, username, password):
        logger.info("Recovery successful")
        return await retry_task()
    else:
        logger.error("Recovery failed")
        return {'success': False, 'error': 'App crash - recovery failed'}

except TimeoutError as e:
    # タイムアウト → リトライまたは失敗
    logger.error(f"Timeout: {e}")
    
    return {'success': False, 'error': 'Timeout'}

except Exception as e:
    # 予期しないエラー → ログ記録して失敗
    logger.error(f"Unexpected error: {e}", exc_info=True)
    
    with db.get_session() as session:
        log_repo = AccountLogRepository(session)
        log_repo.create_log(
            account_id=account_id,
            action_type='ERROR_RECOVERY',
            status='FAILURE',
            error_detail={'error': str(e), 'traceback': traceback.format_exc()}
        )
    
    return {'success': False, 'error': str(e)}
```

---

## スケーラビリティ

### 水平スケーリング

#### 1. データベース

```python
# PostgreSQL with connection pooling
DATABASE_URL = "postgresql://user:pass@localhost:5432/accounts"
DB_POOL_SIZE = 20
DB_MAX_OVERFLOW = 40

# Read replicas for load distribution
READ_REPLICA_URLS = [
    "postgresql://user:pass@replica1:5432/accounts",
    "postgresql://user:pass@replica2:5432/accounts",
]
```

#### 2. ブラウザプール

```python
# Multiple browser instances
pool = BrowserPool(max_browsers=20)

# Distributed across multiple machines
# Machine 1: 10 browsers
# Machine 2: 10 browsers
# Total: 20 parallel accounts
```

#### 3. キュー分散

```python
# Redis-based distributed queue (future enhancement)
from redis import Redis
from rq import Queue

# Multiple workers on different machines
redis_conn = Redis(host='redis-server', port=6379)
queue = Queue(connection=redis_conn)

# Worker 1 on Machine A
# Worker 2 on Machine B
# Worker 3 on Machine C
```

### 垂直スケーリング

#### 1. 並列処理数の増加

```python
# Low-spec: 5 concurrent
MAX_CONCURRENT_ACCOUNTS = 5

# Mid-spec: 10 concurrent
MAX_CONCURRENT_ACCOUNTS = 10

# High-spec: 20 concurrent
MAX_CONCURRENT_ACCOUNTS = 20

# Enterprise: 50+ concurrent
MAX_CONCURRENT_ACCOUNTS = 50
```

#### 2. リソース最適化

```python
# メモリ使用量削減
BROWSER_HEADLESS = True  # ヘッドレスモード

# CPU使用量削減
SESSION_CHECK_INTERVAL = 10  # 監視間隔を長く

# ディスクI/O削減
LOG_LEVEL = "WARNING"  # ログレベルを上げる
```

---

## パフォーマンスメトリクス

### 測定指標

```python
# 1. スループット
accounts_per_minute = completed_accounts / elapsed_minutes

# 2. 平均処理時間
avg_execution_time = sum(execution_times) / len(execution_times)

# 3. 成功率
success_rate = completed / total

# 4. エラー率
error_rate = failed / total

# 5. スキップ率
skip_rate = skipped / total

# 6. リソース使用率
cpu_usage = psutil.cpu_percent()
memory_usage = psutil.virtual_memory().percent
```

### モニタリング

```python
# 統計情報の収集
stats = scheduler.get_statistics()

logger.info(f"""
Performance Metrics:
  Total accounts: {stats['total']}
  Completed: {stats['completed']}
  Failed: {stats['failed']}
  Skipped: {stats['skipped']}
  Success rate: {stats['success_rate']:.2%}
  Avg execution time: {stats['avg_execution_time']:.2f}s
  Throughput: {stats['completed'] / elapsed_minutes:.1f} accounts/min
""")
```

---

## まとめ

### システムの特徴

1. **モジュラー設計**: 各コンポーネントが独立して動作
2. **疎結合**: インターフェースを介した連携
3. **高信頼性**: エラーハンドリングと自動復旧
4. **スケーラブル**: 水平・垂直スケーリング対応
5. **監視可能**: 包括的なログとメトリクス

### 本番環境への準備

- ✅ 全コンポーネントの統合テスト完了
- ✅ エラーハンドリング実装完了
- ✅ パフォーマンスメトリクス実装完了
- ✅ スケーラビリティ設計完了
- ✅ ドキュメント完備

**Milestone 2の実装アーキテクチャは本番環境対応完了！**

