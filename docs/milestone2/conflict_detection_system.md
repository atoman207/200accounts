# 競合検知システム実装詳細

## 目次
1. [概要](#概要)
2. [アーキテクチャ](#アーキテクチャ)
3. [3方式監視](#3方式監視)
4. [統合判定ロジック](#統合判定ロジック)
5. [キュー管理](#キュー管理)
6. [並列処理](#並列処理)
7. [使用例](#使用例)

---

## 概要

### 目的
手動操作と自動処理の競合を検知し、セッション競合によるログアウトを防ぐ。

### 問題定義
```
問題:
管理者が手動でログイン中
    ↓
同時に自動処理も実行
    ↓
セッション競合が発生
    ↓
ログアウトされる ❌
```

### 解決アプローチ
```
解決策:
手動操作を3方式で検知
    ↓
統合判定（2/3以上で確定）
    ↓
該当アカウントの自動処理をスキップ
    ↓
他のアカウントは継続処理 ✅
```

---

## アーキテクチャ

### システム構成

```
┌─────────────────────────────────────────────────┐
│  ConflictDetector (統合判定エンジン)            │
│  - 3方式の結果を統合                            │
│  - 信頼度スコア計算 (0.0 ~ 1.0)                 │
│  - 2/3閾値判定                                  │
│  - アクション決定 (SKIP/WAIT/RETRY)             │
└───┬──────────────┬──────────────┬───────────────┘
    │              │              │
┌───▼─────────┐ ┌──▼─────────┐ ┌─▼──────────────┐
│ Session     │ │ DOM        │ │ Network        │
│ Monitor     │ │ Monitor    │ │ Monitor        │
│             │ │            │ │                │
│ Token監視   │ │ Mutation   │ │ Request監視    │
│ Cookie/LS   │ │ Observer   │ │ Playwright     │
└─────────────┘ └────────────┘ └────────────────┘
       ↓              ↓                ↓
┌─────────────────────────────────────────────────┐
│  検知結果（各方式）                              │
│  - TOKEN_CHANGE: bool                           │
│  - DOM_MUTATION: bool                           │
│  - NETWORK_ACTIVITY: bool                       │
└─────────────────────────────────────────────────┘
       ↓
┌─────────────────────────────────────────────────┐
│  統合判定                                        │
│  検知数 >= 2 → 競合確定                         │
│  信頼度 = 検知数 / 3                            │
└─────────────────────────────────────────────────┘
       ↓
┌─────────────────────────────────────────────────┐
│  ConflictResolver (アクション決定)              │
│  - 信頼度 >= 67% → SKIP (30秒待機)              │
│  - 信頼度 >= 33% → WAIT (15秒待機)              │
│  - 信頼度 < 33%  → RETRY (即座に再試行)         │
└─────────────────────────────────────────────────┘
       ↓
┌─────────────────────────────────────────────────┐
│  QueueScheduler (並列処理管理)                  │
│  - 該当アカウントをスキップ                     │
│  - 他のアカウントは継続処理                     │
│  - 統計情報収集                                 │
└─────────────────────────────────────────────────┘
```

---

## 3方式監視

### 1. SessionMonitor (トークン監視)

**ファイル**: `src/session/session_monitor.py`

**原理**: セッショントークンが自動処理中に変わる = 手動操作の可能性

#### トークン取得方法

```python
async def get_session_token(self) -> Optional[str]:
    """
    現在のセッショントークンを取得
    
    Sources（優先順）:
    1. Cookie: session, sessionid, token, auth_token
    2. LocalStorage: session, token, auth_token
    3. SessionStorage: session, token
    """
    # 1. Cookie から取得
    cookies = await self.page.context.cookies()
    token_names = ['session', 'sessionid', 'token', 'auth_token']
    
    for cookie in cookies:
        if cookie['name'].lower() in token_names:
            return cookie['value']
    
    # 2. Storage から取得
    token = await self.page.evaluate("""
        () => {
            return localStorage.getItem('session') || 
                   localStorage.getItem('token') || 
                   sessionStorage.getItem('session');
        }
    """)
    
    return token
```

#### 変更検知

```python
async def check_token_change(self) -> bool:
    """
    トークン変更をチェック
    
    Process:
    1. 現在のトークンを取得
    2. 前回のトークンと比較
    3. 変更があればTrue
    """
    new_token = await self.get_session_token()
    
    # 初回チェック
    if self.current_token is None:
        self.current_token = new_token
        return False
    
    # トークン変更検知
    if new_token != self.current_token:
        logger.warning(f"Token changed: {self.current_token[:10]}... -> {new_token[:10]}...")
        self.current_token = new_token
        return True
    
    return False
```

#### 監視ループ

```python
async def start_monitoring(self, callback, interval: int = 5):
    """
    セッション監視を開始
    
    Args:
        callback: トークン変更時のコールバック
        interval: チェック間隔（秒）
    """
    self._monitoring = True
    await self.initialize_token()
    
    while self._monitoring:
        if await self.check_token_change():
            logger.warning("Token change detected")
            if asyncio.iscoroutinefunction(callback):
                await callback(self.account_id)
            else:
                callback(self.account_id)
        
        await asyncio.sleep(interval)
```

### 2. DOMMonitor (DOM変更監視)

**原理**: 自動処理していない要素が変更 = 手動操作

#### MutationObserver注入

```python
async def setup_mutation_observer(self) -> bool:
    """
    MutationObserverをページに注入
    
    監視対象:
    - attributes: 属性変更
    - childList: 子要素追加/削除
    - subtree: サブツリー全体
    
    フィルタリング:
    - dataset.autoChange がある変更は無視
    - 自動処理による変更を除外
    """
    await self.page.evaluate("""
        () => {
            // 予期しない変更を記録する配列
            window.__unexpectedChanges = [];
            
            // MutationObserver作成
            const observer = new MutationObserver((mutations) => {
                mutations.forEach((mutation) => {
                    // 自動処理フラグがある変更は無視
                    if (!mutation.target.dataset.autoChange) {
                        window.__unexpectedChanges.push({
                            type: mutation.type,
                            target: mutation.target.id || mutation.target.className,
                            time: Date.now()
                        });
                    }
                });
            });
            
            // document.body全体を監視
            observer.observe(document.body, {
                attributes: true,      // 属性変更
                childList: true,       // 子要素追加/削除
                subtree: true          // サブツリー全体
            });
            
            window.__domObserver = observer;
        }
    """)
    return True
```

#### 変更検知

```python
async def check_unexpected_changes(self) -> bool:
    """
    予期しない変更があるかチェック
    
    Returns:
        bool: 予期しない変更がある場合True
    """
    changes = await self.page.evaluate("""
        () => {
            const changes = window.__unexpectedChanges || [];
            window.__unexpectedChanges = [];  // クリア
            return changes;
        }
    """)
    
    if changes and len(changes) > 0:
        logger.warning(f"Unexpected DOM changes: {len(changes)}")
        return True
    
    return False
```

#### 自動処理マーク

```python
# 自動処理で要素を変更する前にマーク
await page.evaluate("""
    (selector) => {
        const element = document.querySelector(selector);
        if (element) {
            element.dataset.autoChange = 'true';
        }
    }
""", selector)

# 要素を変更
await page.click(selector)
```

### 3. NetworkMonitor (ネットワーク監視)

**原理**: 自動処理で送っていないリクエスト = 手動操作

#### リクエスト監視

```python
async def start_monitoring(self):
    """
    ネットワーク監視を開始
    
    Playwrightのrequestイベントをリスニング
    """
    self._monitoring = True
    
    def on_request(request):
        """リクエストハンドラー"""
        url = request.url
        
        # 静的リソースは無視
        if any(ext in url for ext in ['.css', '.js', '.png', '.jpg', '.woff']):
            return
        
        # 予期しないリクエストを記録
        if not self._is_expected_request(url):
            self.unexpected_requests.append({
                'url': url,
                'method': request.method,
                'time': datetime.now().isoformat()
            })
            logger.debug(f"Unexpected request: {request.method} {url}")
    
    # Playwrightイベントリスナー
    self.page.on('request', on_request)
```

#### 予期されるリクエストの登録

```python
async def register_expected_request(self, url_pattern: str):
    """
    予期されるリクエストを登録
    
    自動処理で送信するリクエストを事前登録
    
    Args:
        url_pattern: URLパターン（部分一致）
    """
    self.expected_requests.add(url_pattern)
    logger.debug(f"Registered expected request: {url_pattern}")

def _is_expected_request(self, url: str) -> bool:
    """予期されるリクエストかチェック"""
    for pattern in self.expected_requests:
        if pattern in url:
            return True
    return False
```

#### 使用例

```python
# 自動処理前に予期されるリクエストを登録
monitor.register_expected_request("/api/schedule/update")
monitor.register_expected_request("/api/status/check")

# 処理実行
await page.click("button.update")

# チェック: 予期しないリクエストがあるか
if await monitor.check_unexpected_requests():
    # 手動操作の可能性あり
    pass
```

---

## 統合判定ロジック

### ConflictDetector

**ファイル**: `src/session/conflict_detector.py` (522行)

#### 統合検知

```python
async def detect_conflict(self) -> Dict[str, Any]:
    """
    3方式を統合して競合を検知
    
    Logic:
    1. 各監視方式をチェック
    2. 検知されたタイプを収集
    3. 2つ以上で競合確定
    4. 信頼度スコア計算
    
    Returns:
        {
            'conflict_detected': bool,
            'detection_types': List[str],
            'confidence_score': float,
            'details': Dict
        }
    """
    detection_types = []
    details = {}
    
    # 1. セッショントークンチェック
    if await self.session_monitor.check_token_change():
        detection_types.append('TOKEN_CHANGE')
        details['token_change'] = True
    
    # 2. DOM変更チェック
    if await self.dom_monitor.check_unexpected_changes():
        detection_types.append('DOM_MUTATION')
        details['dom_mutation'] = True
    
    # 3. ネットワークリクエストチェック
    if await self.network_monitor.check_unexpected_requests():
        detection_types.append('NETWORK_ACTIVITY')
        details['network_activity'] = True
    
    # ═══ 統合判定 ═══
    # 2つ以上の指標で検知 → 競合確定
    conflict_detected = len(detection_types) >= 2
    
    # 信頼度スコア = 検知数 / 3
    confidence_score = len(detection_types) / 3.0
    
    result = {
        'conflict_detected': conflict_detected,
        'detection_types': detection_types,
        'confidence_score': confidence_score,
        'details': details,
        'timestamp': datetime.now().isoformat()
    }
    
    if conflict_detected:
        logger.warning(
            f"Conflict detected: types={detection_types}, "
            f"confidence={confidence_score:.2%}"
        )
        
        # データベースに記録
        await self._record_conflict(result)
    
    return result
```

#### 統合判定の例

```
例1: トークン変更 + DOM変更
    detection_types = ['TOKEN_CHANGE', 'DOM_MUTATION']
    len(detection_types) = 2
    2 >= 2 → conflict_detected = True
    confidence_score = 2/3 = 0.67 (67%)

例2: トークン変更のみ
    detection_types = ['TOKEN_CHANGE']
    len(detection_types) = 1
    1 >= 2 → conflict_detected = False
    confidence_score = 1/3 = 0.33 (33%)

例3: 全て検知
    detection_types = ['TOKEN_CHANGE', 'DOM_MUTATION', 'NETWORK_ACTIVITY']
    len(detection_types) = 3
    3 >= 2 → conflict_detected = True
    confidence_score = 3/3 = 1.0 (100%)
```

### ConflictResolver (アクション決定)

```python
class ConflictResolver:
    """
    競合検知時のアクション決定
    
    Actions:
    - SKIP: 該当アカウントをスキップ（手動操作終了まで待機）
    - WAIT: 短時間待機後リトライ
    - RETRY: 即座にリトライ
    - ABORT: 処理中止
    """
    
    ACTION_SKIP = 'SKIP'
    ACTION_WAIT = 'WAIT'
    ACTION_RETRY = 'RETRY'
    ACTION_ABORT = 'ABORT'
    
    def decide_action(
        self, 
        conflict_result: Dict, 
        account_status: str = 'IDLE'
    ) -> str:
        """
        実行するアクションを決定
        
        Decision Tree:
        
        conflict_detected?
            No → RETRY
            Yes → 信頼度チェック
                ├─ >= 67% (2/3) → SKIP
                ├─ >= 33% (1/3) → WAIT
                └─ < 33%        → RETRY
        
        Args:
            conflict_result: 競合検知結果
            account_status: アカウント状態
        
        Returns:
            str: アクション（SKIP/WAIT/RETRY/ABORT）
        """
        if not conflict_result['conflict_detected']:
            return self.ACTION_RETRY
        
        confidence = conflict_result['confidence_score']
        
        # 高信頼度（2/3以上）→ SKIP
        if confidence >= 0.67:
            logger.info("High confidence conflict → SKIP")
            return self.ACTION_SKIP
        
        # 中信頼度（1/3以上）→ WAIT
        elif confidence >= 0.33:
            logger.info("Medium confidence conflict → WAIT")
            return self.ACTION_WAIT
        
        # 低信頼度 → RETRY
        else:
            logger.info("Low confidence conflict → RETRY")
            return self.ACTION_RETRY
    
    def get_wait_time(self, conflict_result: Dict) -> int:
        """
        待機時間を決定（秒）
        
        Returns:
            int: 待機時間
                - 高信頼度: 30秒（手動操作ウィンドウ）
                - 中信頼度: 15秒
                - 低信頼度: 10秒
        """
        confidence = conflict_result['confidence_score']
        
        if confidence >= 0.67:
            return 30  # MANUAL_OPERATION_DETECTION_WINDOW
        elif confidence >= 0.33:
            return 15
        else:
            return 10
```

### 手動操作ウィンドウ

```python
async def is_in_manual_operation(self) -> bool:
    """
    手動操作中かどうかをチェック
    
    Logic:
    最後の競合検知から30秒以内 → 手動操作中
    30秒経過 → 手動操作終了
    
    Returns:
        bool: 手動操作中の場合True
    """
    if self.last_detection_time:
        time_since_detection = datetime.now() - self.last_detection_time
        manual_window = timedelta(seconds=settings.MANUAL_OPERATION_DETECTION_WINDOW)
        
        if time_since_detection < manual_window:
            logger.debug(f"Still in manual operation window")
            return True
        else:
            # 手動操作ウィンドウを過ぎた
            self.is_manual_operation = False
            logger.info(f"Manual operation window expired")
    
    return self.is_manual_operation
```

---

## キュー管理

### AccountQueue

**ファイル**: `src/scheduler/account_queue.py` (471行)

#### キューアイテム

```python
class AccountQueueItem:
    """
    キューアイテム
    
    Attributes:
        account_id: アカウントID
        username: ユーザー名
        priority: 優先度（高い方が優先）
        status: ステータス（PENDING/PROCESSING/COMPLETED/FAILED/SKIPPED）
        retry_count: リトライ回数
        error_message: エラーメッセージ
    """
    
    def __init__(
        self, 
        account_id: str,
        username: str,
        priority: int = 0,
        metadata: Dict = None
    ):
        self.account_id = account_id
        self.username = username
        self.priority = priority
        self.metadata = metadata or {}
        self.status = AccountQueueStatus.PENDING
        self.retry_count = 0
        self.error_message = None
    
    def __lt__(self, other):
        """優先度比較（PriorityQueue用）"""
        return self.priority > other.priority
```

#### キュー操作

```python
class AccountQueue:
    """
    アカウントキュー
    
    Features:
    - 優先度付きキュー
    - 並列処理数制御
    - 自動リトライ
    - 統計情報収集
    """
    
    def __init__(self, max_concurrent: int = 10):
        self.max_concurrent = max_concurrent
        self.queue: asyncio.PriorityQueue = asyncio.PriorityQueue()
        self.processing: Dict[str, AccountQueueItem] = {}
        self.completed: List[AccountQueueItem] = []
        self.failed: List[AccountQueueItem] = []
        self.skipped: List[AccountQueueItem] = []
    
    async def add_account(
        self, 
        account_id: str,
        username: str,
        priority: int = 0
    ) -> AccountQueueItem:
        """アカウントをキューに追加"""
        item = AccountQueueItem(account_id, username, priority)
        await self.queue.put(item)
        logger.debug(f"Added to queue: {username} (priority={priority})")
        return item
    
    async def get_next(self, timeout: float = None) -> Optional[AccountQueueItem]:
        """
        次のアカウントを取得
        
        並列処理数チェック:
        処理中 >= max_concurrent → None
        処理中 < max_concurrent → 次のアイテム
        """
        # 並列処理数チェック
        if len(self.processing) >= self.max_concurrent:
            logger.debug("Max concurrent limit reached")
            return None
        
        try:
            if timeout:
                item = await asyncio.wait_for(self.queue.get(), timeout=timeout)
            else:
                item = await self.queue.get()
            
            item.start_processing()
            self.processing[item.account_id] = item
            return item
            
        except asyncio.TimeoutError:
            return None
    
    async def skip_account(self, account_id: str, reason: str):
        """アカウントをスキップ"""
        if account_id in self.processing:
            item = self.processing.pop(account_id)
            item.skip(reason)
            self.skipped.append(item)
            logger.info(f"Skipped: {item.username} - {reason}")
```

---

## 並列処理

### QueueScheduler

**ファイル**: `src/scheduler/queue_scheduler.py` (523行)

#### ワーカーモデル

```
┌────────────────────────────────┐
│  QueueScheduler                │
│                                │
│  ┌──────────────────────────┐ │
│  │  Worker 1                │ │
│  │  ├─ Get next account     │ │
│  │  ├─ Check conflict       │ │
│  │  ├─ Execute task         │ │
│  │  └─ Handle result        │ │
│  └──────────────────────────┘ │
│                                │
│  ┌──────────────────────────┐ │
│  │  Worker 2                │ │
│  └──────────────────────────┘ │
│                                │
│  ...                           │
│                                │
│  ┌──────────────────────────┐ │
│  │  Worker 10               │ │
│  └──────────────────────────┘ │
│                                │
│  ↓ ↓ ↓                        │
│  AccountQueue                  │
└────────────────────────────────┘
```

#### ワーカータスク

```python
async def _worker(self, worker_id: int):
    """
    ワーカータスク
    
    Process:
    1. キューから次のアカウントを取得
    2. タスクを実行（タイムアウト付き）
    3. 結果に応じて処理
       - SUCCESS → complete
       - SKIPPED → skip（手動操作中）
       - FAILURE → retry or fail
    
    Args:
        worker_id: ワーカーID
    """
    logger.info(f"Worker {worker_id} started")
    
    while self.running or not self.queue.is_empty():
        # 1. 次のアカウントを取得
        item = await self.queue.get_next(timeout=1.0)
        
        if item is None:
            if self.queue.is_empty():
                logger.debug(f"Worker {worker_id}: Queue empty, exiting")
                break
            continue
        
        # 2. タスク実行
        await self._execute_task(item, worker_id)
    
    logger.info(f"Worker {worker_id} finished")
```

#### タスク実行

```python
async def _execute_task(self, item: AccountQueueItem, worker_id: int):
    """
    タスクを実行
    
    Timeout: 300秒
    Retry: 最大3回
    """
    with LogContext(logger, account_id=item.account_id, worker_id=worker_id) as log:
        log.info(f"Executing task: {item.username}")
        
        start_time = datetime.now()
        
        try:
            # タイムアウト付きタスク実行
            result = await asyncio.wait_for(
                self.task_executor(item),
                timeout=settings.ACCOUNT_PROCESSING_TIMEOUT
            )
            
            execution_time = (datetime.now() - start_time).total_seconds()
            
            # ═══ 結果処理 ═══
            if result.get('success'):
                # 成功
                await self.queue.complete_account(item.account_id)
                log.info(f"✅ Completed (time: {execution_time:.2f}s)")
                await self._log_success(item, execution_time)
                
            elif result.get('skipped'):
                # スキップ（手動操作中）
                reason = result.get('reason', 'Manual operation')
                await self.queue.skip_account(item.account_id, reason)
                log.info(f"⏭️  Skipped: {reason}")
                await self._log_skip(item, reason, execution_time)
                
            else:
                # 失敗 → リトライ
                error = result.get('error', 'Unknown error')
                
                if await self.queue.retry_account(item.account_id, self.max_retry):
                    log.warning(f"🔄 Retry queued: {error}")
                else:
                    await self.queue.fail_account(item.account_id, error)
                    log.error(f"❌ Failed permanently: {error}")
                
                await self._log_failure(item, error, execution_time)
                
        except asyncio.TimeoutError:
            # タイムアウト
            error = f"Task timeout after {settings.ACCOUNT_PROCESSING_TIMEOUT}s"
            await self.queue.fail_account(item.account_id, error)
            log.error(error)
            await self._log_failure(item, error, settings.ACCOUNT_PROCESSING_TIMEOUT)
```

---

## 使用例

### 1. 基本的な競合検知

```python
import asyncio
from src.automation import BrowserManager
from src.session import create_conflict_detector

async def basic_conflict_detection():
    """基本的な競合検知"""
    
    async with BrowserManager() as browser:
        page = await browser.new_page()
        await page.goto('https://shinchakun.net/')
        
        # 競合検知器を作成
        detector = create_conflict_detector(page, "account_123")
        
        # 初期化
        await detector.initialize()
        
        # 競合検知ループ
        for i in range(10):
            await asyncio.sleep(5)  # 5秒間隔
            
            result = await detector.detect_conflict()
            
            print(f"Check {i+1}/10:")
            print(f"  Conflict: {result['conflict_detected']}")
            print(f"  Types: {result['detection_types']}")
            print(f"  Confidence: {result['confidence_score']:.2%}")
            
            if result['conflict_detected']:
                print("  ⚠️  Manual operation detected!")
                
                # 手動操作中かチェック
                if await detector.is_in_manual_operation():
                    print("  🚫 Skipping automatic processing...")
                    break

asyncio.run(basic_conflict_detection())
```

### 2. 並列処理with競合検知

```python
from src.scheduler import QueueScheduler
from src.session import create_conflict_detector

# タスク実行関数
async def process_account_with_conflict_check(item):
    """
    競合検知付きタスク実行
    """
    async with BrowserManager() as browser:
        page = await browser.new_page(context_id=item.account_id)
        
        # ログイン
        login_mgr = LoginManager(browser)
        success, _ = await login_mgr.login(page, item.username, "password")
        
        if not success:
            return {'success': False, 'error': 'Login failed'}
        
        # 競合検知器作成
        detector = create_conflict_detector(page, item.account_id)
        await detector.initialize()
        
        # 処理前に競合チェック
        result = await detector.detect_conflict()
        
        if result['conflict_detected']:
            return {
                'skipped': True,
                'reason': f"Manual operation (confidence: {result['confidence_score']:.2%})"
            }
        
        # 通常処理
        # ... 実際の処理 ...
        
        return {'success': True}

async def parallel_with_conflict():
    """並列処理with競合検知"""
    
    scheduler = QueueScheduler(
        task_executor=process_account_with_conflict_check,
        max_concurrent=10,
        max_retry=3
    )
    
    # アカウント追加
    await scheduler.add_accounts([
        {'account_id': f'id{i}', 'username': f'user{i}', 'priority': 0}
        for i in range(20)
    ])
    
    # 実行
    await scheduler.run()
    
    # 統計表示
    stats = scheduler.get_statistics()
    print(f"完了: {stats['completed']}")
    print(f"スキップ: {stats['skipped']}")
    print(f"失敗: {stats['failed']}")

asyncio.run(parallel_with_conflict())
```

### 3. 手動操作終了待機

```python
async def wait_for_manual_operation_end():
    """手動操作の終了を待機"""
    
    async with BrowserManager() as browser:
        page = await browser.new_page()
        detector = create_conflict_detector(page, "account_123")
        await detector.initialize()
        
        # 手動操作終了を待機（最大5分）
        success = await detector.wait_for_manual_operation_end(
            max_wait=300,  # 5分
            check_interval=5  # 5秒ごとにチェック
        )
        
        if success:
            print("✅ Manual operation ended")
        else:
            print("⏱️  Timeout waiting for manual operation to end")
```

---

## パフォーマンス考慮事項

### 1. 監視間隔の最適化

```python
# Bad: 頻繁すぎる監視（CPU負荷）
SESSION_CHECK_INTERVAL = 1  # 1秒

# Good: 適切な間隔
SESSION_CHECK_INTERVAL = 5  # 5秒
```

### 2. 並列処理数の調整

```python
# システムリソースに応じて調整
MAX_CONCURRENT_ACCOUNTS = 10  # 一般的な環境

# ハイスペック環境
MAX_CONCURRENT_ACCOUNTS = 20

# 低スペック環境
MAX_CONCURRENT_ACCOUNTS = 5
```

### 3. タイムアウトの設定

```python
# タスクタイムアウト
ACCOUNT_PROCESSING_TIMEOUT = 300  # 5分

# 手動操作ウィンドウ
MANUAL_OPERATION_DETECTION_WINDOW = 30  # 30秒
```

---

## まとめ

### 実装完了項目
- ✅ SessionMonitor (トークン監視)
- ✅ DOMMonitor (DOM変更監視)
- ✅ NetworkMonitor (リクエスト監視)
- ✅ ConflictDetector (統合判定)
- ✅ ConflictResolver (アクション決定)
- ✅ AccountQueue (キュー管理)
- ✅ QueueScheduler (並列処理)

### 主要機能
- ✅ 3方式統合検知
- ✅ 2/3閾値判定
- ✅ 信頼度スコア計算
- ✅ 手動操作中のスキップ
- ✅ 並列10アカウント処理
- ✅ 自動リトライ（最大3回）

### セキュリティ
- ✅ 非侵入的監視
- ✅ 手動操作の尊重
- ✅ データベース記録

**競合検知システムは本番環境対応完了！**

