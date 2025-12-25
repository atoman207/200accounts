"""
クラッシュ検知モジュール

アプリ停止（赤い×マーク）を検知し、自動再起動を行います。
"""

import asyncio
from typing import Optional
from playwright.async_api import Page

from src.core.logger import logger
from src.core.exceptions import AppCrashError


class CrashDetector:
    """
    クラッシュ検知クラス
    
    アプリケーションの停止（赤い×マーク等）を検知します。
    
    使用例:
        detector = CrashDetector(page)
        if await detector.detect_crash():
            print("App crashed!")
    """
    
    # クラッシュを示すセレクター
    CRASH_INDICATORS = [
        '[class*="error"]',
        '[class*="crash"]',
        '[class*="fatal"]',
        'text=エラーが発生しました',
        'text=アプリケーションが停止しました',
        'text=予期しないエラー',
        'text=Something went wrong',
        'text=Application Error',
    ]
    
    # 赤い×マークのセレクター（一般的なパターン）
    RED_X_INDICATORS = [
        '[class*="error-icon"]',
        '[class*="close-icon"][style*="red"]',
        'svg[fill="red"]',
        'img[alt*="error"]',
    ]
    
    def __init__(self, page: Page):
        """
        初期化
        
        Args:
            page: ページオブジェクト
        """
        self.page = page
        self._monitoring = False
    
    async def detect_crash(self, timeout: int = 1000) -> bool:
        """
        クラッシュを検知
        
        Args:
            timeout: チェックのタイムアウト（ミリ秒）
        
        Returns:
            bool: クラッシュ検知した場合True
        """
        try:
            # 各インジケーターをチェック
            for selector in self.CRASH_INDICATORS + self.RED_X_INDICATORS:
                try:
                    element = await self.page.query_selector(selector)
                    if element and await element.is_visible():
                        logger.warning(f"Crash indicator detected: {selector}")
                        return True
                except:
                    continue
            
            # ページがクラッシュしているか（blank page等）
            if await self._is_blank_page():
                logger.warning("Blank page detected (possible crash)")
                return True
            
            # コンソールエラーをチェック
            if await self._has_critical_console_errors():
                logger.warning("Critical console errors detected")
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"Error detecting crash: {e}")
            return False
    
    async def _is_blank_page(self) -> bool:
        """
        ブランクページかチェック
        
        Returns:
            bool: ブランクページの場合True
        """
        try:
            # ページタイトルが空またはデフォルト
            title = await self.page.title()
            if not title or title in ['', 'about:blank']:
                return True
            
            # body要素が空
            body_text = await self.page.evaluate("document.body.innerText")
            if not body_text or body_text.strip() == '':
                return True
            
            return False
            
        except Exception as e:
            logger.debug(f"Error checking blank page: {e}")
            return False
    
    async def _has_critical_console_errors(self) -> bool:
        """
        重大なコンソールエラーがあるかチェック
        
        Returns:
            bool: 重大なエラーがある場合True
        """
        # この機能は実装が複雑なため、スタブとして残します
        # 実際の実装では、page.on('console')でコンソールメッセージを監視します
        return False
    
    async def start_monitoring(
        self,
        callback,
        interval: int = 5
    ):
        """
        クラッシュ監視を開始
        
        Args:
            callback: クラッシュ検知時のコールバック関数
            interval: チェック間隔（秒）
        """
        if self._monitoring:
            logger.warning("Monitoring already started")
            return
        
        self._monitoring = True
        logger.info(f"Started crash monitoring (interval={interval}s)")
        
        try:
            while self._monitoring:
                if await self.detect_crash():
                    logger.error("Crash detected!")
                    if asyncio.iscoroutinefunction(callback):
                        await callback()
                    else:
                        callback()
                    break
                
                await asyncio.sleep(interval)
                
        except Exception as e:
            logger.error(f"Error in crash monitoring: {e}")
        finally:
            self._monitoring = False
            logger.info("Stopped crash monitoring")
    
    def stop_monitoring(self):
        """
        クラッシュ監視を停止
        """
        if self._monitoring:
            logger.info("Stopping crash monitoring...")
            self._monitoring = False
    
    async def wait_for_crash(self, timeout: int = 60) -> bool:
        """
        クラッシュが発生するまで待機
        
        Args:
            timeout: タイムアウト（秒）
        
        Returns:
            bool: クラッシュが発生した場合True
        """
        logger.info(f"Waiting for crash (timeout={timeout}s)...")
        
        start_time = asyncio.get_event_loop().time()
        
        while (asyncio.get_event_loop().time() - start_time) < timeout:
            if await self.detect_crash():
                logger.warning("Crash detected while waiting")
                return True
            
            await asyncio.sleep(1)
        
        logger.debug("No crash detected during wait period")
        return False
    
    async def take_crash_screenshot(self, output_path: str) -> bool:
        """
        クラッシュ時のスクリーンショットを撮影
        
        Args:
            output_path: 保存先パス
        
        Returns:
            bool: 成功時True
        """
        try:
            await self.page.screenshot(path=output_path, full_page=True)
            logger.info(f"Crash screenshot saved: {output_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to take crash screenshot: {e}")
            return False


class AppRecovery:
    """
    アプリ復旧クラス
    
    クラッシュ検知後の復旧処理を行います。
    
    使用例:
        recovery = AppRecovery(browser_manager, login_manager)
        success = await recovery.recover_from_crash(account)
    """
    
    def __init__(self, browser_manager, login_manager):
        """
        初期化
        
        Args:
            browser_manager: ブラウザマネージャー
            login_manager: ログインマネージャー
        """
        self.browser_manager = browser_manager
        self.login_manager = login_manager
        self.max_retry = 3
    
    async def recover_from_crash(
        self,
        account_id: str,
        username: str,
        password: str
    ) -> bool:
        """
        クラッシュから復旧
        
        Args:
            account_id: アカウントID
            username: ユーザー名
            password: パスワード
        
        Returns:
            bool: 復旧成功時True
        """
        logger.info(f"Attempting to recover from crash for account: {account_id}")
        
        for attempt in range(1, self.max_retry + 1):
            try:
                logger.info(f"Recovery attempt {attempt}/{self.max_retry}")
                
                # 既存コンテキストを閉じる
                await self.browser_manager.close_context(account_id)
                
                # 短い待機
                await asyncio.sleep(2)
                
                # 新しいページを作成
                page = await self.browser_manager.new_page(account_id)
                
                # 再ログイン
                success, login_url = await self.login_manager.login(
                    page, username, password
                )
                
                if success:
                    logger.info(f"Recovery successful for account: {account_id}")
                    return True
                else:
                    logger.warning(f"Recovery attempt {attempt} failed")
                
            except Exception as e:
                logger.error(f"Error during recovery attempt {attempt}: {e}")
            
            # 次の試行前に待機
            if attempt < self.max_retry:
                await asyncio.sleep(5)
        
        logger.error(f"Recovery failed after {self.max_retry} attempts for account: {account_id}")
        return False

