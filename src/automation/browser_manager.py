"""
ブラウザ管理モジュール

Playwrightを使ったブラウザインスタンス管理を提供します。
"""

import asyncio
from typing import Optional, Dict, Any
from playwright.async_api import async_playwright, Browser, BrowserContext, Page, Playwright
from pathlib import Path

from config.config import settings
from src.core.logger import logger
from src.core.exceptions import AutomationError


class BrowserManager:
    """
    ブラウザ管理クラス
    
    ブラウザインスタンスの起動、管理、終了を行います。
    
    使用例:
        async with BrowserManager() as browser_mgr:
            page = await browser_mgr.new_page()
            await page.goto('https://example.com')
    """
    
    def __init__(self, headless: bool = None):
        """
        初期化
        
        Args:
            headless: ヘッドレスモード（Noneの場合は設定ファイルから取得）
        """
        self.headless = headless if headless is not None else settings.BROWSER_HEADLESS
        self.playwright: Optional[Playwright] = None
        self.browser: Optional[Browser] = None
        self.contexts: Dict[str, BrowserContext] = {}
        self._is_initialized = False
    
    async def __aenter__(self):
        """非同期コンテキストマネージャー開始"""
        await self.initialize()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """非同期コンテキストマネージャー終了"""
        await self.close()
    
    async def initialize(self):
        """
        ブラウザを初期化
        """
        if self._is_initialized:
            logger.warning("Browser already initialized")
            return
        
        try:
            logger.info("Initializing browser...")
            
            # Playwrightの起動
            self.playwright = await async_playwright().start()
            
            # ブラウザの起動
            self.browser = await self.playwright.chromium.launch(
                headless=self.headless,
                args=[
                    '--no-sandbox',
                    '--disable-setuid-sandbox',
                    '--disable-dev-shm-usage',
                    '--disable-blink-features=AutomationControlled',
                ],
            )
            
            self._is_initialized = True
            logger.info(f"Browser initialized (headless={self.headless})")
            
        except Exception as e:
            logger.error(f"Failed to initialize browser: {e}")
            raise AutomationError(f"Browser initialization failed: {e}")
    
    async def new_context(
        self,
        context_id: str,
        user_data_dir: str = None,
        viewport: Dict[str, int] = None,
        locale: str = 'ja-JP',
        timezone_id: str = 'Asia/Tokyo'
    ) -> BrowserContext:
        """
        新しいブラウザコンテキストを作成
        
        Args:
            context_id: コンテキストID（アカウントIDなど）
            user_data_dir: ユーザーデータディレクトリ
            viewport: ビューポートサイズ
            locale: ロケール
            timezone_id: タイムゾーン
        
        Returns:
            BrowserContext: ブラウザコンテキスト
        """
        if not self._is_initialized:
            await self.initialize()
        
        if context_id in self.contexts:
            logger.debug(f"Reusing existing context: {context_id}")
            return self.contexts[context_id]
        
        try:
            # デフォルトビューポート
            if viewport is None:
                viewport = {'width': 1280, 'height': 720}
            
            # コンテキスト作成オプション
            context_options = {
                'viewport': viewport,
                'locale': locale,
                'timezone_id': timezone_id,
                'ignore_https_errors': True,
            }
            
            # ユーザーデータディレクトリ（セッション保存用）
            if user_data_dir:
                storage_path = Path(user_data_dir) / f'{context_id}_state.json'
                context_options['storage_state'] = str(storage_path) if storage_path.exists() else None
            
            context = await self.browser.new_context(**context_options)
            
            # User-Agent設定（自動化検知回避）
            await context.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', {
                    get: () => undefined
                });
            """)
            
            self.contexts[context_id] = context
            logger.info(f"Created new browser context: {context_id}")
            
            return context
            
        except Exception as e:
            logger.error(f"Failed to create browser context: {e}")
            raise AutomationError(f"Context creation failed: {e}")
    
    async def new_page(
        self,
        context_id: str = 'default',
        user_data_dir: str = None
    ) -> Page:
        """
        新しいページを作成
        
        Args:
            context_id: コンテキストID
            user_data_dir: ユーザーデータディレクトリ
        
        Returns:
            Page: ページオブジェクト
        """
        try:
            context = await self.new_context(context_id, user_data_dir)
            page = await context.new_page()
            
            # デフォルトタイムアウト設定
            page.set_default_timeout(settings.BROWSER_TIMEOUT)
            
            logger.debug(f"Created new page in context: {context_id}")
            return page
            
        except Exception as e:
            logger.error(f"Failed to create new page: {e}")
            raise AutomationError(f"Page creation failed: {e}")
    
    async def save_context_state(self, context_id: str, storage_path: str):
        """
        コンテキストの状態を保存（セッション保存）
        
        Args:
            context_id: コンテキストID
            storage_path: 保存先パス
        """
        if context_id not in self.contexts:
            logger.warning(f"Context not found: {context_id}")
            return
        
        try:
            context = self.contexts[context_id]
            
            # ディレクトリ作成
            Path(storage_path).parent.mkdir(parents=True, exist_ok=True)
            
            # 状態保存
            await context.storage_state(path=storage_path)
            
            logger.info(f"Saved context state: {context_id} -> {storage_path}")
            
        except Exception as e:
            logger.error(f"Failed to save context state: {e}")
            raise AutomationError(f"State save failed: {e}")
    
    async def load_context_state(self, context_id: str, storage_path: str):
        """
        コンテキストの状態を復元（セッション復元）
        
        Args:
            context_id: コンテキストID
            storage_path: 保存先パス
        
        Returns:
            bool: 復元成功時True
        """
        if not Path(storage_path).exists():
            logger.debug(f"Storage state not found: {storage_path}")
            return False
        
        try:
            # 既存コンテキストを閉じる
            if context_id in self.contexts:
                await self.contexts[context_id].close()
                del self.contexts[context_id]
            
            # 新しいコンテキストを状態付きで作成
            context = await self.browser.new_context(storage_state=storage_path)
            self.contexts[context_id] = context
            
            logger.info(f"Loaded context state: {context_id} <- {storage_path}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to load context state: {e}")
            return False
    
    async def close_context(self, context_id: str):
        """
        コンテキストを閉じる
        
        Args:
            context_id: コンテキストID
        """
        if context_id not in self.contexts:
            logger.debug(f"Context not found: {context_id}")
            return
        
        try:
            await self.contexts[context_id].close()
            del self.contexts[context_id]
            logger.debug(f"Closed context: {context_id}")
            
        except Exception as e:
            logger.error(f"Error closing context: {e}")
    
    async def close(self):
        """
        ブラウザを終了
        """
        if not self._is_initialized:
            return
        
        try:
            logger.info("Closing browser...")
            
            # 全コンテキストを閉じる
            for context_id in list(self.contexts.keys()):
                await self.close_context(context_id)
            
            # ブラウザを閉じる
            if self.browser:
                await self.browser.close()
            
            # Playwrightを終了
            if self.playwright:
                await self.playwright.stop()
            
            self._is_initialized = False
            logger.info("Browser closed successfully")
            
        except Exception as e:
            logger.error(f"Error closing browser: {e}")
    
    async def take_screenshot(
        self,
        page: Page,
        path: str,
        full_page: bool = False
    ) -> str:
        """
        スクリーンショットを撮影
        
        Args:
            page: ページオブジェクト
            path: 保存先パス
            full_page: フルページスクリーンショット
        
        Returns:
            str: 保存されたファイルパス
        """
        try:
            # ディレクトリ作成
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            
            # スクリーンショット撮影
            await page.screenshot(path=path, full_page=full_page)
            
            logger.debug(f"Screenshot saved: {path}")
            return path
            
        except Exception as e:
            logger.error(f"Failed to take screenshot: {e}")
            raise AutomationError(f"Screenshot failed: {e}")
    
    def is_initialized(self) -> bool:
        """
        初期化済みかチェック
        
        Returns:
            bool: 初期化済みの場合True
        """
        return self._is_initialized


class BrowserPool:
    """
    ブラウザプール
    
    複数のブラウザインスタンスを管理し、効率的に再利用します。
    
    使用例:
        pool = BrowserPool(max_browsers=5)
        async with pool.acquire() as browser_mgr:
            page = await browser_mgr.new_page()
    """
    
    def __init__(self, max_browsers: int = 5):
        """
        初期化
        
        Args:
            max_browsers: 最大ブラウザ数
        """
        self.max_browsers = max_browsers
        self.available: asyncio.Queue = asyncio.Queue()
        self.in_use: set = set()
        self._initialized = False
    
    async def initialize(self):
        """プールを初期化"""
        if self._initialized:
            return
        
        logger.info(f"Initializing browser pool (max={self.max_browsers})...")
        
        for _ in range(self.max_browsers):
            browser_mgr = BrowserManager()
            await browser_mgr.initialize()
            await self.available.put(browser_mgr)
        
        self._initialized = True
        logger.info("Browser pool initialized")
    
    async def acquire(self) -> BrowserManager:
        """
        ブラウザを取得
        
        Returns:
            BrowserManager: ブラウザマネージャー
        """
        if not self._initialized:
            await self.initialize()
        
        browser_mgr = await self.available.get()
        self.in_use.add(browser_mgr)
        logger.debug(f"Acquired browser from pool (available={self.available.qsize()})")
        return browser_mgr
    
    async def release(self, browser_mgr: BrowserManager):
        """
        ブラウザを返却
        
        Args:
            browser_mgr: ブラウザマネージャー
        """
        if browser_mgr in self.in_use:
            self.in_use.remove(browser_mgr)
            await self.available.put(browser_mgr)
            logger.debug(f"Released browser to pool (available={self.available.qsize()})")
    
    async def close_all(self):
        """全ブラウザを閉じる"""
        logger.info("Closing all browsers in pool...")
        
        # 利用中のブラウザを待つ
        while len(self.in_use) > 0:
            await asyncio.sleep(0.1)
        
        # 全ブラウザを閉じる
        while not self.available.empty():
            browser_mgr = await self.available.get()
            await browser_mgr.close()
        
        self._initialized = False
        logger.info("All browsers closed")

