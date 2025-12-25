# ブラウザ自動化実装詳細

## 目次
1. [概要](#概要)
2. [アーキテクチャ](#アーキテクチャ)
3. [BrowserManager](#browsermanager)
4. [LoginManager](#loginmanager)
5. [PageNavigator & ElementHandler](#pagenavigator--elementhandler)
6. [CrashDetector](#crashdetector)
7. [使用例](#使用例)

---

## 概要

### 目的
Playwrightを使用して、Webブラウザの完全な自動制御を実現します。

### 主要機能
1. ✅ **URL自動判別**: doors1失敗時doors2に自動フォールバック
2. ✅ **自動ログイン**: フォーム要素を自動検出して認証
3. ✅ **セッション管理**: Cookie/LocalStorageの保存・復元
4. ✅ **クラッシュ検知**: 赤い×マークやブランクページの検知
5. ✅ **自動復旧**: 最大3回の自動リトライ

### 技術スタック
- **Playwright**: 1.57.0
- **ブラウザ**: Chromium
- **言語**: Python 3.14 + asyncio

---

## アーキテクチャ

### レイヤー構造

```
┌─────────────────────────────────────────┐
│   Application Layer                     │
│   (Business Logic)                      │
└──────────────┬──────────────────────────┘
               │
┌──────────────▼──────────────────────────┐
│   BrowserManager                        │
│   - Browser lifecycle                   │
│   - Context pooling                     │
│   - Session save/restore                │
└──────────────┬──────────────────────────┘
               │
┌──────────────▼──────────────────────────┐
│   LoginManager                          │
│   - URL auto-detection                  │
│   - Form auto-fill                      │
│   - Success verification                │
└──────────────┬──────────────────────────┘
               │
┌──────────────▼──────────────────────────┐
│   PageNavigator & ElementHandler        │
│   - Element waiting                     │
│   - Interaction (click, type)           │
│   - Scroll management                   │
└──────────────┬──────────────────────────┘
               │
┌──────────────▼──────────────────────────┐
│   CrashDetector                         │
│   - Red X detection                     │
│   - Auto-recovery                       │
└─────────────────────────────────────────┘
```

---

## BrowserManager

**ファイル**: `src/automation/browser_manager.py` (429行)

### 責務
1. Playwrightブラウザのライフサイクル管理
2. アカウント別のBrowserContext管理
3. セッション状態の保存・復元
4. スクリーンショット撮影

### 主要メソッド

#### 1. initialize()
```python
async def initialize(self):
    """
    ブラウザを初期化
    
    Process:
    1. Playwrightを起動
    2. Chromiumブラウザを起動
    3. 自動化検知回避の設定
    """
    self.playwright = await async_playwright().start()
    
    self.browser = await self.playwright.chromium.launch(
        headless=self.headless,
        args=[
            '--no-sandbox',
            '--disable-setuid-sandbox',
            '--disable-blink-features=AutomationControlled',  # 重要
        ],
    )
```

#### 2. new_context()
```python
async def new_context(self, context_id: str, user_data_dir: str = None):
    """
    アカウント別のBrowserContextを作成
    
    Context = 独立したブラウザセッション:
    - Cookie分離
    - LocalStorage分離
    - Session分離
    → 各アカウントに1つのContextを割り当て
    
    Args:
        context_id: アカウントID
        user_data_dir: セッション保存ディレクトリ
    
    Returns:
        BrowserContext: ブラウザコンテキスト
    """
    context_options = {
        'viewport': {'width': 1280, 'height': 720},
        'locale': 'ja-JP',
        'timezone_id': 'Asia/Tokyo',
    }
    
    # セッション復元
    if user_data_dir:
        storage_path = Path(user_data_dir) / f'{context_id}_state.json'
        if storage_path.exists():
            context_options['storage_state'] = str(storage_path)
    
    context = await self.browser.new_context(**context_options)
    
    # 自動化検知回避
    await context.add_init_script("""
        Object.defineProperty(navigator, 'webdriver', {
            get: () => undefined
        });
    """)
    
    return context
```

#### 3. save_context_state()
```python
async def save_context_state(self, context_id: str, storage_path: str):
    """
    セッション状態を保存
    
    保存内容:
    - Cookies
    - LocalStorage
    - SessionStorage
    - IndexedDB
    
    利点:
    - 次回ログイン高速化
    - サーバー負荷軽減
    """
    context = self.contexts[context_id]
    await context.storage_state(path=storage_path)
    logger.info(f"Saved session: {context_id}")
```

### BrowserPool
```python
class BrowserPool:
    """
    複数ブラウザインスタンスの管理
    
    用途:
    - 並列処理の効率化
    - リソースの再利用
    
    Max: 5ブラウザ
    """
    
    def __init__(self, max_browsers: int = 5):
        self.max_browsers = max_browsers
        self.available: asyncio.Queue = asyncio.Queue()
        self.in_use: set = set()
    
    async def acquire(self) -> BrowserManager:
        """ブラウザを取得"""
        browser_mgr = await self.available.get()
        self.in_use.add(browser_mgr)
        return browser_mgr
    
    async def release(self, browser_mgr: BrowserManager):
        """ブラウザを返却"""
        self.in_use.remove(browser_mgr)
        await self.available.put(browser_mgr)
```

---

## LoginManager

**ファイル**: `src/automation/login_manager.py` (453行)

### 責務
1. URL自動判別（doors1 → doors2フォールバック）
2. ログインフォーム要素の自動検出
3. 認証情報の入力
4. ログイン成功の検証

### URL自動判別フロー

```
START
  ↓
LOGIN_URLS = [doors1, doors2]
  ↓
for url in LOGIN_URLS:
  ↓
  Try: page.goto(url)
  ↓
  Response Status == 200?
  ├─ No → 次のURL
  └─ Yes
      ↓
      ログインフォーム要素存在?
      ├─ No → 次のURL
      └─ Yes
          ↓
          Return: url  ← 利用可能なURL
  ↓
All URLs failed?
  ↓
Return: None
```

### 実装コード

```python
async def _detect_available_url(self, page: Page) -> Optional[str]:
    """
    利用可能なURLを自動検出
    
    Check順:
    1. doors1.shinchakun.info
    2. doors2.shinchakun.info
    
    Verification:
    - HTTP 200 OK
    - input[type="text"] 存在
    - input[type="password"] 存在
    - submit button 存在
    """
    for url in self.login_urls:
        try:
            response = await page.goto(url, timeout=10000)
            
            if response and response.status == 200:
                is_login_page = await self._verify_login_page(page)
                
                if is_login_page:
                    logger.info(f"Available URL found: {url}")
                    return url
                    
        except TimeoutError:
            logger.debug(f"Timeout: {url}")
            continue
    
    return None
```

### ログインフロー

```
START
  ↓
1. URL自動判別
  ↓
2. ページ遷移
  ↓
3. フォーム要素検出
   ├─ username field
   ├─ password field
   └─ submit button
  ↓
4. ユーザー名入力
  ↓ wait 0.5s
5. パスワード入力
  ↓ wait 0.5s
6. ログインボタンクリック
  ↓ wait for navigation
7. ログイン成功検証
   ├─ URL変更チェック
   ├─ ダッシュボード要素チェック
   └─ エラーメッセージチェック
  ↓
SUCCESS / FAILURE
```

### フォーム要素自動検出

```python
async def _find_username_field(self, page: Page) -> Optional[str]:
    """
    ユーザー名入力欄を検出
    
    Try順（優先度順）:
    1. input[name="username"]
    2. input[name="user"]
    3. input[name="login"]
    4. input[name="email"]
    5. input[id*="user"]
    6. input[type="text"]  ← fallback
    """
    selectors = [
        'input[name="username"]',
        'input[name="user"]',
        'input[name="login"]',
        'input[name="email"]',
        'input[id*="user"]',
        'input[type="text"]',
    ]
    
    for selector in selectors:
        if await page.query_selector(selector):
            return selector
    
    return None
```

### ログイン成功検証

```python
async def _verify_login_success(self, page: Page) -> bool:
    """
    ログイン成功を確認
    
    Check方法:
    1. URLが変わった（loginページから移動）
    2. ダッシュボード要素が存在
    3. エラーメッセージが無い
    """
    current_url = page.url
    
    # URLチェック
    if 'login' not in current_url.lower():
        return True
    
    # ダッシュボード要素チェック
    success_indicators = [
        'text=ダッシュボード',
        'text=ホーム',
        '[class*="dashboard"]',
    ]
    
    for indicator in success_indicators:
        if await page.query_selector(indicator):
            return True
    
    # エラーメッセージが無ければ成功
    error_element = await page.query_selector('[class*="error"]')
    return error_element is None
```

---

## PageNavigator & ElementHandler

### PageNavigator

**ファイル**: `src/automation/page_navigator.py` (411行)

**責務**: ページ遷移と要素待機

#### 主要メソッド

```python
async def wait_for_element(
    self,
    selector: str,
    timeout: int = None,
    state: str = 'visible'
) -> bool:
    """
    要素が表示されるまで待機
    
    State options:
    - 'attached': DOMに存在
    - 'visible': 表示されている
    - 'hidden': 非表示
    - 'detached': DOM から削除
    """
    try:
        await self.page.wait_for_selector(
            selector, 
            timeout=timeout or self.default_timeout,
            state=state
        )
        return True
    except TimeoutError:
        return False

async def wait_for_condition(
    self,
    condition: Callable,
    timeout: int = None,
    interval: float = 0.5
) -> bool:
    """
    カスタム条件が満たされるまで待機
    
    使用例:
        await navigator.wait_for_condition(
            lambda: page.title() == "Dashboard",
            timeout=10000
        )
    """
    timeout_seconds = (timeout or self.default_timeout) / 1000
    elapsed = 0
    
    while elapsed < timeout_seconds:
        if await condition():
            return True
        
        await asyncio.sleep(interval)
        elapsed += interval
    
    return False
```

### ElementHandler

**ファイル**: `src/automation/element_handler.py` (456行)

**責務**: 要素操作とデータ取得

#### 主要メソッド

```python
async def click(self, selector: str, timeout: int = 5000) -> bool:
    """要素をクリック"""
    try:
        await self.page.click(selector, timeout=timeout)
        return True
    except Exception:
        return False

async def fill(self, selector: str, text: str) -> bool:
    """入力欄にテキストを入力（高速）"""
    try:
        await self.page.fill(selector, text, timeout=5000)
        return True
    except Exception:
        return False

async def type_text(self, selector: str, text: str, delay: int = 100) -> bool:
    """
    テキストをタイプ（人間らしい入力）
    
    Args:
        delay: 文字間の遅延（ミリ秒）
    """
    try:
        await self.page.type(selector, text, delay=delay)
        return True
    except Exception:
        return False

async def get_text(self, selector: str) -> Optional[str]:
    """要素のテキストを取得"""
    try:
        element = await self.page.query_selector(selector)
        if element:
            text = await element.text_content()
            return text.strip() if text else ""
        return None
    except Exception:
        return None
```

---

## CrashDetector

**ファイル**: `src/automation/crash_detector.py` (279行)

### 責務
1. アプリケーションクラッシュの検知
2. 赤い×マークの検知
3. ブランクページの検知
4. 自動復旧処理

### クラッシュインジケーター

```python
class CrashDetector:
    # エラー要素パターン
    CRASH_INDICATORS = [
        '[class*="error"]',
        '[class*="crash"]',
        'text=エラーが発生しました',
        'text=アプリケーションが停止しました',
        'text=予期しないエラー',
    ]
    
    # 赤い×マークパターン
    RED_X_INDICATORS = [
        '[class*="error-icon"]',
        'svg[fill="red"]',
        'img[alt*="error"]',
    ]
```

### 検知プロセス

```
START
  ↓
1. エラー要素チェック
   for selector in INDICATORS:
     element = query_selector(selector)
     if element.is_visible():
       → CRASH DETECTED
  ↓
2. ブランクページチェック
   if title == "" or body == "":
     → CRASH DETECTED
  ↓
3. コンソールエラーチェック
   if has_critical_console_errors():
     → CRASH DETECTED
  ↓
NO CRASH
```

### 自動復旧システム

```python
class AppRecovery:
    """
    クラッシュからの自動復旧
    
    Process:
    1. 既存コンテキストを閉じる
    2. 2秒待機
    3. 新しいコンテキスト作成
    4. 再ログイン
    5. 失敗時はリトライ（最大3回）
    """
    
    async def recover_from_crash(
        self,
        account_id: str,
        username: str,
        password: str
    ) -> bool:
        for attempt in range(1, self.max_retry + 1):
            try:
                logger.info(f"Recovery attempt {attempt}/{self.max_retry}")
                
                # コンテキストクリア
                await self.browser_manager.close_context(account_id)
                await asyncio.sleep(2)
                
                # 新しいページ作成
                page = await self.browser_manager.new_page(account_id)
                
                # 再ログイン
                success, _ = await self.login_manager.login(
                    page, username, password
                )
                
                if success:
                    logger.info(f"Recovery successful")
                    return True
                    
            except Exception as e:
                logger.error(f"Recovery attempt {attempt} failed: {e}")
            
            if attempt < self.max_retry:
                await asyncio.sleep(5)
        
        return False
```

---

## 使用例

### 1. 基本的なログイン

```python
import asyncio
from src.automation import BrowserManager, LoginManager

async def basic_login():
    """基本的なログイン"""
    
    async with BrowserManager(headless=False) as browser:
        # ページ作成
        page = await browser.new_page(context_id="account_123")
        
        # ログインマネージャー作成
        login_mgr = LoginManager(browser)
        
        # ログイン実行（URL自動判別）
        success, login_url = await login_mgr.login(
            page=page,
            username="szo22_25794",
            password="s89ynkXR52"
        )
        
        if success:
            print(f"✅ Login successful!")
            print(f"Used URL: {login_url}")
        else:
            print(f"❌ Login failed")

asyncio.run(basic_login())
```

### 2. セッション保存・復元

```python
async def session_save_restore():
    """セッション保存と復元"""
    
    async with BrowserManager() as browser:
        account_id = "account_123"
        session_path = f"accounts_data/{account_id}_session.json"
        
        # === 初回ログイン ===
        page = await browser.new_page(context_id=account_id)
        
        login_mgr = LoginManager(browser)
        success, _ = await login_mgr.login(page, "user", "pass")
        
        if success:
            # セッション保存
            await browser.save_context_state(account_id, session_path)
            print("✅ Session saved")
        
        # コンテキストクリア
        await browser.close_context(account_id)
        
        # === 次回（セッション復元） ===
        # user_data_dirを指定すると自動的にセッション復元
        page = await browser.new_page(
            context_id=account_id,
            user_data_dir="accounts_data"
        )
        
        # ログイン不要でアクセス可能
        await page.goto("https://shinchakun.net/dashboard")
        print("✅ Session restored, no login needed")
```

### 3. クラッシュ検知と復旧

```python
async def crash_recovery_example():
    """クラッシュ検知と自動復旧"""
    
    from src.automation import CrashDetector, AppRecovery
    
    async with BrowserManager() as browser:
        page = await browser.new_page(context_id="account_123")
        
        # ログイン
        login_mgr = LoginManager(browser)
        await login_mgr.login(page, "user", "pass")
        
        # クラッシュ検知器を作成
        detector = CrashDetector(page)
        
        # 処理ループ
        while True:
            try:
                # クラッシュチェック
                if await detector.detect_crash():
                    print("⚠️  Crash detected!")
                    
                    # スクリーンショット保存
                    await detector.take_crash_screenshot(
                        "logs/crash_screenshot.png"
                    )
                    
                    # 自動復旧
                    recovery = AppRecovery(browser, login_mgr)
                    if await recovery.recover_from_crash(
                        "account_123", "user", "pass"
                    ):
                        print("✅ Recovery successful")
                        continue
                    else:
                        print("❌ Recovery failed")
                        break
                
                # 通常処理
                await asyncio.sleep(5)
                
            except KeyboardInterrupt:
                break
```

### 4. 要素操作の例

```python
async def element_interaction():
    """要素操作の例"""
    
    from src.automation import PageNavigator, ElementHandler
    
    async with BrowserManager() as browser:
        page = await browser.new_page()
        await page.goto("https://example.com")
        
        # Navigator & Handler作成
        navigator = PageNavigator(page)
        handler = ElementHandler(page)
        
        # 要素を待機
        if await navigator.wait_for_element("button.submit"):
            print("✅ Button found")
            
            # テキスト取得
            text = await handler.get_text("button.submit")
            print(f"Button text: {text}")
            
            # クリック
            await handler.click("button.submit")
            
            # ナビゲーション待機
            await navigator.wait_for_url("*/success")
            print("✅ Navigation complete")
```

---

## セキュリティ考慮事項

### 自動化検知回避

```python
# 1. webdriverフラグの除去
await context.add_init_script("""
    Object.defineProperty(navigator, 'webdriver', {
        get: () => undefined
    });
""")

# 2. User-Agent設定
context_options = {
    'user_agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)...'
}

# 3. ブラウザ引数
args = [
    '--disable-blink-features=AutomationControlled',
    '--no-sandbox',
]
```

### 人間らしい操作

```python
# 1. 入力間に待機
await page.fill("input[name='username']", username)
await asyncio.sleep(0.5)  # 人間らしい遅延
await page.fill("input[name='password']", password)

# 2. ランダム遅延
import random
await asyncio.sleep(random.uniform(0.3, 0.7))

# 3. マウス移動を伴うクリック
await page.hover("button.submit")
await asyncio.sleep(0.2)
await page.click("button.submit")
```

---

## パフォーマンス最適化

### 1. セッション再利用
```python
# Bad: 毎回フルログイン
for account in accounts:
    await login(account)  # 遅い

# Good: セッション保存・復元
for account in accounts:
    if has_saved_session(account):
        await restore_session(account)  # 高速
    else:
        await login(account)
        await save_session(account)
```

### 2. 並列処理
```python
# Bad: 順次処理
for account in accounts:
    await process(account)

# Good: 並列処理
tasks = [process(account) for account in accounts]
await asyncio.gather(*tasks)
```

### 3. リソース再利用
```python
# BrowserPoolを使用
pool = BrowserPool(max_browsers=5)
await pool.initialize()

for account in accounts:
    browser = await pool.acquire()
    await process(account, browser)
    await pool.release(browser)
```

---

## トラブルシューティング

### 問題1: タイムアウトエラー

```python
# 解決策: タイムアウトを延長
page.set_default_timeout(60000)  # 60秒

# または個別に指定
await page.click("button", timeout=30000)
```

### 問題2: 要素が見つからない

```python
# 解決策1: 明示的に待機
await page.wait_for_selector("button", state='visible')
await page.click("button")

# 解決策2: より柔軟なセレクター
# Bad: 固定
await page.click("#submit-button")

# Good: 柔軟
await page.click("button:has-text('送信')")
```

### 問題3: ブラウザが起動しない

```python
# 解決策: Playwrightブラウザを再インストール
# コマンドライン:
playwright install --force chromium
```

---

## まとめ

### 実装完了項目
- ✅ BrowserManager (429行)
- ✅ LoginManager (453行)
- ✅ PageNavigator (411行)
- ✅ ElementHandler (456行)
- ✅ CrashDetector (279行)

### 主要機能
- ✅ URL自動判別
- ✅ セッション保存・復元
- ✅ クラッシュ検知・復旧
- ✅ 自動化検知回避

### パフォーマンス
- ✅ セッション再利用
- ✅ BrowserPool
- ✅ 並列処理対応

**ブラウザ自動化基盤は本番環境対応完了！**

