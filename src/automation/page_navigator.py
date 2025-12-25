"""
ページナビゲーションモジュール

ページ遷移と要素待機の機能を提供します。
"""

import asyncio
from typing import Optional, List, Callable, Any
from playwright.async_api import Page, TimeoutError as PlaywrightTimeoutError

from config.config import settings
from src.core.logger import logger
from src.core.exceptions import TimeoutError, AutomationError


class PageNavigator:
    """
    ページナビゲーションクラス
    
    ページ遷移、要素待機、状態チェックを行います。
    
    使用例:
        navigator = PageNavigator(page)
        await navigator.goto('https://example.com')
        await navigator.wait_for_element('button.submit')
    """
    
    def __init__(self, page: Page):
        """
        初期化
        
        Args:
            page: ページオブジェクト
        """
        self.page = page
        self.default_timeout = settings.BROWSER_WAIT_TIMEOUT
    
    async def goto(
        self,
        url: str,
        wait_until: str = 'domcontentloaded',
        timeout: int = None
    ) -> bool:
        """
        ページに遷移
        
        Args:
            url: 遷移先URL
            wait_until: 待機条件（'load', 'domcontentloaded', 'networkidle'）
            timeout: タイムアウト（ミリ秒）
        
        Returns:
            bool: 成功時True
        """
        timeout = timeout or self.default_timeout
        
        try:
            logger.debug(f"Navigating to {url}")
            response = await self.page.goto(url, wait_until=wait_until, timeout=timeout)
            
            if response and response.ok:
                logger.debug(f"Successfully navigated to {url}")
                return True
            else:
                status = response.status if response else 'None'
                logger.warning(f"Navigation returned status {status}: {url}")
                return False
                
        except PlaywrightTimeoutError:
            logger.error(f"Navigation timeout: {url}")
            raise TimeoutError(f"Navigation timeout: {url}")
        except Exception as e:
            logger.error(f"Navigation error: {e}")
            raise AutomationError(f"Navigation error: {e}")
    
    async def wait_for_element(
        self,
        selector: str,
        timeout: int = None,
        state: str = 'visible'
    ) -> bool:
        """
        要素が表示されるまで待機
        
        Args:
            selector: CSSセレクター
            timeout: タイムアウト（ミリ秒）
            state: 待機する状態（'attached', 'detached', 'visible', 'hidden'）
        
        Returns:
            bool: 要素が見つかった場合True
        """
        timeout = timeout or self.default_timeout
        
        try:
            logger.debug(f"Waiting for element: {selector}")
            await self.page.wait_for_selector(selector, timeout=timeout, state=state)
            logger.debug(f"Element found: {selector}")
            return True
            
        except PlaywrightTimeoutError:
            logger.debug(f"Element not found (timeout): {selector}")
            return False
        except Exception as e:
            logger.error(f"Error waiting for element: {e}")
            return False
    
    async def wait_for_text(
        self,
        text: str,
        timeout: int = None
    ) -> bool:
        """
        テキストが表示されるまで待機
        
        Args:
            text: 待機するテキスト
            timeout: タイムアウト（ミリ秒）
        
        Returns:
            bool: テキストが見つかった場合True
        """
        timeout = timeout or self.default_timeout
        
        try:
            logger.debug(f"Waiting for text: {text}")
            await self.page.wait_for_selector(f'text={text}', timeout=timeout)
            logger.debug(f"Text found: {text}")
            return True
            
        except PlaywrightTimeoutError:
            logger.debug(f"Text not found (timeout): {text}")
            return False
        except Exception as e:
            logger.error(f"Error waiting for text: {e}")
            return False
    
    async def wait_for_url(
        self,
        url_pattern: str,
        timeout: int = None
    ) -> bool:
        """
        URLパターンにマッチするまで待機
        
        Args:
            url_pattern: URLパターン（正規表現または部分文字列）
            timeout: タイムアウト（ミリ秒）
        
        Returns:
            bool: URLがマッチした場合True
        """
        timeout = timeout or self.default_timeout
        
        try:
            logger.debug(f"Waiting for URL pattern: {url_pattern}")
            await self.page.wait_for_url(url_pattern, timeout=timeout)
            logger.debug(f"URL matched: {url_pattern}")
            return True
            
        except PlaywrightTimeoutError:
            logger.debug(f"URL pattern not matched (timeout): {url_pattern}")
            return False
        except Exception as e:
            logger.error(f"Error waiting for URL: {e}")
            return False
    
    async def wait_for_load_state(
        self,
        state: str = 'load',
        timeout: int = None
    ) -> bool:
        """
        ページのロード状態を待機
        
        Args:
            state: 待機する状態（'load', 'domcontentloaded', 'networkidle'）
            timeout: タイムアウト（ミリ秒）
        
        Returns:
            bool: 指定した状態に達した場合True
        """
        timeout = timeout or self.default_timeout
        
        try:
            logger.debug(f"Waiting for load state: {state}")
            await self.page.wait_for_load_state(state, timeout=timeout)
            logger.debug(f"Load state reached: {state}")
            return True
            
        except PlaywrightTimeoutError:
            logger.debug(f"Load state not reached (timeout): {state}")
            return False
        except Exception as e:
            logger.error(f"Error waiting for load state: {e}")
            return False
    
    async def wait_for_condition(
        self,
        condition: Callable[[], Any],
        timeout: int = None,
        interval: float = 0.5
    ) -> bool:
        """
        カスタム条件が満たされるまで待機
        
        Args:
            condition: 条件判定関数（Trueを返すまで待機）
            timeout: タイムアウト（ミリ秒）
            interval: チェック間隔（秒）
        
        Returns:
            bool: 条件が満たされた場合True
        """
        timeout = timeout or self.default_timeout
        timeout_seconds = timeout / 1000
        elapsed = 0
        
        try:
            logger.debug("Waiting for custom condition")
            
            while elapsed < timeout_seconds:
                if await condition() if asyncio.iscoroutinefunction(condition) else condition():
                    logger.debug("Condition met")
                    return True
                
                await asyncio.sleep(interval)
                elapsed += interval
            
            logger.debug("Condition not met (timeout)")
            return False
            
        except Exception as e:
            logger.error(f"Error waiting for condition: {e}")
            return False
    
    async def reload(self, wait_until: str = 'domcontentloaded') -> bool:
        """
        ページをリロード
        
        Args:
            wait_until: 待機条件
        
        Returns:
            bool: 成功時True
        """
        try:
            logger.debug("Reloading page")
            await self.page.reload(wait_until=wait_until)
            logger.debug("Page reloaded")
            return True
            
        except Exception as e:
            logger.error(f"Error reloading page: {e}")
            return False
    
    async def go_back(self, wait_until: str = 'domcontentloaded') -> bool:
        """
        前のページに戻る
        
        Args:
            wait_until: 待機条件
        
        Returns:
            bool: 成功時True
        """
        try:
            logger.debug("Going back")
            await self.page.go_back(wait_until=wait_until)
            logger.debug("Navigated back")
            return True
            
        except Exception as e:
            logger.error(f"Error going back: {e}")
            return False
    
    async def get_current_url(self) -> str:
        """
        現在のURLを取得
        
        Returns:
            str: 現在のURL
        """
        return self.page.url
    
    async def get_title(self) -> str:
        """
        ページタイトルを取得
        
        Returns:
            str: ページタイトル
        """
        try:
            return await self.page.title()
        except Exception as e:
            logger.error(f"Error getting title: {e}")
            return ""
    
    async def is_visible(self, selector: str) -> bool:
        """
        要素が表示されているかチェック
        
        Args:
            selector: CSSセレクター
        
        Returns:
            bool: 表示されている場合True
        """
        try:
            element = await self.page.query_selector(selector)
            if element:
                return await element.is_visible()
            return False
        except Exception as e:
            logger.debug(f"Error checking visibility: {e}")
            return False
    
    async def is_enabled(self, selector: str) -> bool:
        """
        要素が有効かチェック
        
        Args:
            selector: CSSセレクター
        
        Returns:
            bool: 有効な場合True
        """
        try:
            element = await self.page.query_selector(selector)
            if element:
                return await element.is_enabled()
            return False
        except Exception as e:
            logger.debug(f"Error checking enabled state: {e}")
            return False
    
    async def scroll_to_element(self, selector: str) -> bool:
        """
        要素までスクロール
        
        Args:
            selector: CSSセレクター
        
        Returns:
            bool: 成功時True
        """
        try:
            logger.debug(f"Scrolling to element: {selector}")
            element = await self.page.query_selector(selector)
            
            if element:
                await element.scroll_into_view_if_needed()
                logger.debug(f"Scrolled to element: {selector}")
                return True
            else:
                logger.warning(f"Element not found for scrolling: {selector}")
                return False
                
        except Exception as e:
            logger.error(f"Error scrolling to element: {e}")
            return False
    
    async def scroll_to_bottom(self) -> bool:
        """
        ページの最下部までスクロール
        
        Returns:
            bool: 成功時True
        """
        try:
            logger.debug("Scrolling to bottom")
            await self.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            logger.debug("Scrolled to bottom")
            return True
            
        except Exception as e:
            logger.error(f"Error scrolling to bottom: {e}")
            return False
    
    async def scroll_to_top(self) -> bool:
        """
        ページの最上部までスクロール
        
        Returns:
            bool: 成功時True
        """
        try:
            logger.debug("Scrolling to top")
            await self.page.evaluate("window.scrollTo(0, 0)")
            logger.debug("Scrolled to top")
            return True
            
        except Exception as e:
            logger.error(f"Error scrolling to top: {e}")
            return False

