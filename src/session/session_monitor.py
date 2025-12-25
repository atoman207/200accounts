"""
セッション監視モジュール

セッショントークンとページ状態を監視します。
"""

import asyncio
from typing import Optional, Dict, Any
from datetime import datetime
from playwright.async_api import Page

from config.config import settings
from src.core.logger import logger


class SessionMonitor:
    """
    セッション監視クラス
    
    セッショントークンの変化を監視し、手動操作を検知します。
    
    使用例:
        monitor = SessionMonitor(page, account_id="123")
        changed = await monitor.check_token_change()
    """
    
    def __init__(self, page: Page, account_id: str):
        """
        初期化
        
        Args:
            page: ページオブジェクト
            account_id: アカウントID
        """
        self.page = page
        self.account_id = account_id
        self.current_token: Optional[str] = None
        self.last_check_time: Optional[datetime] = None
        self._monitoring = False
    
    async def get_session_token(self) -> Optional[str]:
        """
        現在のセッショントークンを取得
        
        Returns:
            Optional[str]: セッショントークン
        """
        try:
            # Cookie からセッショントークンを取得
            cookies = await self.page.context.cookies()
            
            # セッショントークンのCookie名（一般的なパターン）
            token_cookie_names = ['session', 'sessionid', 'token', 'auth_token', '_session']
            
            for cookie in cookies:
                if cookie['name'].lower() in token_cookie_names:
                    logger.debug(f"Session token found: {cookie['name']}")
                    return cookie['value']
            
            # LocalStorageからトークンを取得
            token = await self.page.evaluate("""
                () => {
                    return localStorage.getItem('session') || 
                           localStorage.getItem('token') || 
                           localStorage.getItem('auth_token') ||
                           sessionStorage.getItem('session') ||
                           sessionStorage.getItem('token');
                }
            """)
            
            if token:
                logger.debug("Session token found in storage")
                return token
            
            logger.debug("No session token found")
            return None
            
        except Exception as e:
            logger.error(f"Error getting session token: {e}")
            return None
    
    async def initialize_token(self) -> bool:
        """
        初期トークンを設定
        
        Returns:
            bool: 成功時True
        """
        try:
            self.current_token = await self.get_session_token()
            self.last_check_time = datetime.now()
            
            if self.current_token:
                logger.info(f"Session token initialized for account {self.account_id}")
                return True
            else:
                logger.warning(f"No session token found for account {self.account_id}")
                return False
                
        except Exception as e:
            logger.error(f"Error initializing token: {e}")
            return False
    
    async def check_token_change(self) -> bool:
        """
        セッショントークンが変更されたかチェック
        
        Returns:
            bool: 変更された場合True
        """
        try:
            new_token = await self.get_session_token()
            
            # 初回チェックの場合
            if self.current_token is None:
                self.current_token = new_token
                self.last_check_time = datetime.now()
                return False
            
            # トークンが変更されたかチェック
            if new_token != self.current_token:
                logger.warning(
                    f"Session token changed for account {self.account_id}: "
                    f"{self.current_token[:10]}... -> {new_token[:10] if new_token else 'None'}..."
                )
                self.current_token = new_token
                self.last_check_time = datetime.now()
                return True
            
            self.last_check_time = datetime.now()
            return False
            
        except Exception as e:
            logger.error(f"Error checking token change: {e}")
            return False
    
    async def start_monitoring(
        self,
        callback,
        interval: int = None
    ):
        """
        セッション監視を開始
        
        Args:
            callback: トークン変更時のコールバック関数
            interval: チェック間隔（秒）
        """
        if self._monitoring:
            logger.warning("Monitoring already started")
            return
        
        interval = interval or settings.SESSION_CHECK_INTERVAL
        self._monitoring = True
        
        logger.info(f"Started session monitoring for account {self.account_id} (interval={interval}s)")
        
        try:
            # 初期トークンを設定
            await self.initialize_token()
            
            while self._monitoring:
                if await self.check_token_change():
                    logger.warning(f"Token change detected for account {self.account_id}")
                    
                    if asyncio.iscoroutinefunction(callback):
                        await callback(self.account_id)
                    else:
                        callback(self.account_id)
                
                await asyncio.sleep(interval)
                
        except Exception as e:
            logger.error(f"Error in session monitoring: {e}")
        finally:
            self._monitoring = False
            logger.info(f"Stopped session monitoring for account {self.account_id}")
    
    def stop_monitoring(self):
        """
        セッション監視を停止
        """
        if self._monitoring:
            logger.info(f"Stopping session monitoring for account {self.account_id}...")
            self._monitoring = False


class DOMMonitor:
    """
    DOM監視クラス
    
    DOM変更を監視し、自動処理以外の変更を検知します。
    
    使用例:
        monitor = DOMMonitor(page, account_id="123")
        await monitor.start_monitoring()
    """
    
    def __init__(self, page: Page, account_id: str):
        """
        初期化
        
        Args:
            page: ページオブジェクト
            account_id: アカウントID
        """
        self.page = page
        self.account_id = account_id
        self.expected_changes: set = set()
        self._monitoring = False
    
    async def register_expected_change(self, element_id: str):
        """
        予期される変更を登録（自動処理による変更）
        
        Args:
            element_id: 要素ID
        """
        self.expected_changes.add(element_id)
        logger.debug(f"Registered expected DOM change: {element_id}")
    
    async def setup_mutation_observer(self) -> bool:
        """
        MutationObserverをセットアップ
        
        Returns:
            bool: 成功時True
        """
        try:
            await self.page.evaluate("""
                () => {
                    window.__unexpectedChanges = [];
                    
                    const observer = new MutationObserver((mutations) => {
                        mutations.forEach((mutation) => {
                            // 自動処理フラグがない変更を記録
                            if (!mutation.target.dataset.autoChange) {
                                window.__unexpectedChanges.push({
                                    type: mutation.type,
                                    target: mutation.target.id || mutation.target.className,
                                    time: Date.now()
                                });
                            }
                        });
                    });
                    
                    observer.observe(document.body, {
                        attributes: true,
                        childList: true,
                        subtree: true
                    });
                    
                    window.__domObserver = observer;
                }
            """)
            
            logger.debug(f"MutationObserver set up for account {self.account_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error setting up MutationObserver: {e}")
            return False
    
    async def check_unexpected_changes(self) -> bool:
        """
        予期しない変更があるかチェック
        
        Returns:
            bool: 予期しない変更がある場合True
        """
        try:
            changes = await self.page.evaluate("""
                () => {
                    const changes = window.__unexpectedChanges || [];
                    window.__unexpectedChanges = [];
                    return changes;
                }
            """)
            
            if changes and len(changes) > 0:
                logger.warning(
                    f"Unexpected DOM changes detected for account {self.account_id}: "
                    f"{len(changes)} changes"
                )
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"Error checking unexpected changes: {e}")
            return False


class NetworkMonitor:
    """
    ネットワーク監視クラス
    
    ネットワークリクエストを監視し、自動処理以外のリクエストを検知します。
    
    使用例:
        monitor = NetworkMonitor(page, account_id="123")
        await monitor.start_monitoring()
    """
    
    def __init__(self, page: Page, account_id: str):
        """
        初期化
        
        Args:
            page: ページオブジェクト
            account_id: アカウントID
        """
        self.page = page
        self.account_id = account_id
        self.expected_requests: set = set()
        self.unexpected_requests: list = []
        self._monitoring = False
    
    async def register_expected_request(self, url_pattern: str):
        """
        予期されるリクエストを登録（自動処理によるリクエスト）
        
        Args:
            url_pattern: URLパターン
        """
        self.expected_requests.add(url_pattern)
        logger.debug(f"Registered expected request: {url_pattern}")
    
    def _is_expected_request(self, url: str) -> bool:
        """
        予期されるリクエストかチェック
        
        Args:
            url: リクエストURL
        
        Returns:
            bool: 予期されるリクエストの場合True
        """
        for pattern in self.expected_requests:
            if pattern in url:
                return True
        return False
    
    async def start_monitoring(self):
        """
        ネットワーク監視を開始
        """
        if self._monitoring:
            logger.warning("Network monitoring already started")
            return
        
        self._monitoring = True
        logger.info(f"Started network monitoring for account {self.account_id}")
        
        def on_request(request):
            """リクエストハンドラー"""
            url = request.url
            
            # 静的リソースは無視
            if any(ext in url for ext in ['.css', '.js', '.png', '.jpg', '.gif', '.woff']):
                return
            
            # 予期しないリクエストを記録
            if not self._is_expected_request(url):
                self.unexpected_requests.append({
                    'url': url,
                    'method': request.method,
                    'time': datetime.now().isoformat()
                })
                logger.debug(f"Unexpected request detected: {request.method} {url}")
        
        # リクエストイベントをリスニング
        self.page.on('request', on_request)
    
    def stop_monitoring(self):
        """
        ネットワーク監視を停止
        """
        if self._monitoring:
            logger.info(f"Stopping network monitoring for account {self.account_id}...")
            self._monitoring = False
            # イベントリスナーは自動的に削除される
    
    async def check_unexpected_requests(self) -> bool:
        """
        予期しないリクエストがあるかチェック
        
        Returns:
            bool: 予期しないリクエストがある場合True
        """
        if len(self.unexpected_requests) > 0:
            logger.warning(
                f"Unexpected requests detected for account {self.account_id}: "
                f"{len(self.unexpected_requests)} requests"
            )
            # リストをクリア
            self.unexpected_requests = []
            return True
        
        return False

