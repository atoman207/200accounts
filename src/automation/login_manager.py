"""
ログイン管理モジュール

自動ログイン処理とURL自動判別機能を提供します。
"""

import asyncio
from typing import Optional, Dict, Any
from datetime import datetime
from playwright.async_api import Page, TimeoutError as PlaywrightTimeoutError

from config.config import settings
from src.core.logger import logger
from src.core.exceptions import LoginError, TimeoutError, NetworkError
from src.automation.browser_manager import BrowserManager


class LoginManager:
    """
    ログイン管理クラス
    
    URL自動判別とログイン処理を行います。
    
    使用例:
        login_mgr = LoginManager(browser_manager)
        success, login_url = await login_mgr.login(
            page, username="test", password="pass123"
        )
    """
    
    def __init__(self, browser_manager: BrowserManager):
        """
        初期化
        
        Args:
            browser_manager: ブラウザマネージャー
        """
        self.browser_manager = browser_manager
        self.login_urls = settings.LOGIN_URLS.copy()
    
    async def login(
        self,
        page: Page,
        username: str,
        password: str,
        force_url: str = None
    ) -> tuple[bool, Optional[str]]:
        """
        ログイン実行
        
        Args:
            page: ページオブジェクト
            username: ユーザー名
            password: パスワード
            force_url: 強制URL（指定した場合、URL自動判別をスキップ）
        
        Returns:
            tuple[bool, Optional[str]]: (成功フラグ, 使用したログインURL)
        """
        start_time = datetime.now()
        logger.info(f"Starting login for user: {username}")
        
        try:
            # URL自動判別
            if force_url:
                login_url = force_url
                logger.info(f"Using forced URL: {login_url}")
            else:
                login_url = await self._detect_available_url(page)
                if not login_url:
                    raise LoginError("No available login URL found")
            
            # ログイン実行
            success = await self._perform_login(page, login_url, username, password)
            
            if success:
                execution_time = (datetime.now() - start_time).total_seconds()
                logger.info(f"Login successful for {username} (URL: {login_url}, time: {execution_time:.2f}s)")
                return True, login_url
            else:
                logger.error(f"Login failed for {username}")
                return False, login_url
                
        except Exception as e:
            logger.error(f"Login error for {username}: {e}")
            raise LoginError(f"Login failed: {e}")
    
    async def _detect_available_url(self, page: Page) -> Optional[str]:
        """
        利用可能なログインURLを自動検出
        
        Args:
            page: ページオブジェクト
        
        Returns:
            Optional[str]: 利用可能なURL（見つからない場合None）
        """
        logger.info("Detecting available login URL...")
        
        for url in self.login_urls:
            try:
                logger.debug(f"Trying URL: {url}")
                
                # URLにアクセス
                response = await page.goto(url, wait_until='domcontentloaded', timeout=10000)
                
                # レスポンスチェック
                if response and response.status == 200:
                    # ログインページの要素が存在するかチェック
                    is_login_page = await self._verify_login_page(page)
                    
                    if is_login_page:
                        logger.info(f"Available URL found: {url}")
                        return url
                    else:
                        logger.debug(f"Not a login page: {url}")
                else:
                    logger.debug(f"URL returned status {response.status if response else 'None'}: {url}")
                
            except PlaywrightTimeoutError:
                logger.debug(f"Timeout accessing URL: {url}")
                continue
            except Exception as e:
                logger.debug(f"Error accessing URL {url}: {e}")
                continue
        
        logger.warning("No available login URL found")
        return None
    
    async def _verify_login_page(self, page: Page) -> bool:
        """
        ログインページかどうかを検証
        
        Args:
            page: ページオブジェクト
        
        Returns:
            bool: ログインページの場合True
        """
        try:
            # ログインフォームの要素をチェック
            # ID/パスワード入力欄、ログインボタンが存在するか
            
            # 一般的なログインフォーム要素
            selectors = [
                'input[type="text"]',
                'input[type="password"]',
                'button[type="submit"]',
                'input[type="submit"]',
            ]
            
            checks = await asyncio.gather(
                *[page.query_selector(selector) for selector in selectors],
                return_exceptions=True
            )
            
            # テキスト入力、パスワード入力、送信ボタンが全て存在すればログインページ
            has_required_elements = all(
                check is not None and not isinstance(check, Exception)
                for check in checks[:3]
            )
            
            if has_required_elements:
                logger.debug("Verified as login page")
                return True
            
            # フォーム要素が見つからない場合、URLやタイトルで判断
            url = page.url
            title = await page.title()
            
            if 'login' in url.lower() or 'ログイン' in title:
                logger.debug("Detected login page by URL/title")
                return True
            
            return False
            
        except Exception as e:
            logger.debug(f"Error verifying login page: {e}")
            return False
    
    async def _perform_login(
        self,
        page: Page,
        login_url: str,
        username: str,
        password: str
    ) -> bool:
        """
        ログイン処理を実行
        
        Args:
            page: ページオブジェクト
            login_url: ログインURL
            username: ユーザー名
            password: パスワード
        
        Returns:
            bool: 成功時True
        """
        logger.info(f"Performing login to {login_url}")
        
        try:
            # Step 1: ページ遷移
            await page.goto(login_url, wait_until='domcontentloaded')
            logger.debug("Navigated to login page")
            
            # Step 2: ログインフォーム入力欄を特定
            username_selector = await self._find_username_field(page)
            password_selector = await self._find_password_field(page)
            
            if not username_selector or not password_selector:
                raise LoginError("Login form fields not found")
            
            # Step 3: ユーザー名入力
            await page.fill(username_selector, username)
            logger.debug("Filled username")
            
            # 短い待機（人間らしい操作）
            await asyncio.sleep(0.5)
            
            # Step 4: パスワード入力
            await page.fill(password_selector, password)
            logger.debug("Filled password")
            
            await asyncio.sleep(0.5)
            
            # Step 5: ログインボタンをクリック
            submit_selector = await self._find_submit_button(page)
            
            if submit_selector:
                # ナビゲーション待機を設定してクリック
                async with page.expect_navigation(timeout=15000, wait_until='domcontentloaded'):
                    await page.click(submit_selector)
                logger.debug("Clicked login button")
            else:
                # ボタンが見つからない場合はEnterキーで送信
                await page.press(password_selector, 'Enter')
                await page.wait_for_load_state('domcontentloaded', timeout=15000)
                logger.debug("Submitted form with Enter key")
            
            # Step 6: ログイン成功を確認
            success = await self._verify_login_success(page)
            
            if success:
                logger.info("Login verification successful")
                return True
            else:
                # エラーメッセージをチェック
                error_msg = await self._get_error_message(page)
                if error_msg:
                    logger.error(f"Login failed with error: {error_msg}")
                    raise LoginError(f"Login failed: {error_msg}")
                else:
                    logger.error("Login failed: Unknown error")
                    raise LoginError("Login failed: Unknown error")
            
        except PlaywrightTimeoutError as e:
            logger.error(f"Login timeout: {e}")
            raise TimeoutError(f"Login timeout: {e}")
        except Exception as e:
            logger.error(f"Login error: {e}")
            raise LoginError(f"Login error: {e}")
    
    async def _find_username_field(self, page: Page) -> Optional[str]:
        """ユーザー名入力欄を検出"""
        selectors = [
            'input[name="username"]',
            'input[name="user"]',
            'input[name="login"]',
            'input[name="email"]',
            'input[id*="user"]',
            'input[id*="login"]',
            'input[type="text"]',
        ]
        
        for selector in selectors:
            element = await page.query_selector(selector)
            if element:
                logger.debug(f"Found username field: {selector}")
                return selector
        
        logger.warning("Username field not found")
        return None
    
    async def _find_password_field(self, page: Page) -> Optional[str]:
        """パスワード入力欄を検出"""
        selector = 'input[type="password"]'
        element = await page.query_selector(selector)
        
        if element:
            logger.debug(f"Found password field: {selector}")
            return selector
        
        logger.warning("Password field not found")
        return None
    
    async def _find_submit_button(self, page: Page) -> Optional[str]:
        """ログインボタンを検出"""
        selectors = [
            'button[type="submit"]',
            'input[type="submit"]',
            'button:has-text("ログイン")',
            'button:has-text("Login")',
            'button:has-text("Sign In")',
            'a:has-text("ログイン")',
        ]
        
        for selector in selectors:
            element = await page.query_selector(selector)
            if element:
                logger.debug(f"Found submit button: {selector}")
                return selector
        
        logger.warning("Submit button not found")
        return None
    
    async def _verify_login_success(self, page: Page) -> bool:
        """
        ログイン成功を確認
        
        Args:
            page: ページオブジェクト
        
        Returns:
            bool: ログイン成功の場合True
        """
        try:
            # URLが変わったかチェック
            current_url = page.url
            logger.debug(f"Current URL after login: {current_url}")
            
            # ログインページから移動していればOK
            if 'login' not in current_url.lower():
                return True
            
            # ダッシュボードやホーム要素が存在するかチェック
            success_indicators = [
                'text=ダッシュボード',
                'text=ホーム',
                'text=マイページ',
                '[class*="dashboard"]',
                '[class*="home"]',
            ]
            
            for indicator in success_indicators:
                element = await page.query_selector(indicator)
                if element:
                    logger.debug(f"Found success indicator: {indicator}")
                    return True
            
            # エラーメッセージが無ければ成功とみなす
            error_element = await page.query_selector('[class*="error"]')
            if not error_element:
                logger.debug("No error message found, assuming success")
                return True
            
            return False
            
        except Exception as e:
            logger.debug(f"Error verifying login success: {e}")
            return False
    
    async def _get_error_message(self, page: Page) -> Optional[str]:
        """
        エラーメッセージを取得
        
        Args:
            page: ページオブジェクト
        
        Returns:
            Optional[str]: エラーメッセージ
        """
        try:
            error_selectors = [
                '[class*="error"]',
                '[class*="alert"]',
                '[role="alert"]',
                '.error-message',
                '.alert-danger',
            ]
            
            for selector in error_selectors:
                element = await page.query_selector(selector)
                if element:
                    text = await element.text_content()
                    if text and text.strip():
                        return text.strip()
            
            return None
            
        except Exception as e:
            logger.debug(f"Error getting error message: {e}")
            return None
    
    async def logout(self, page: Page) -> bool:
        """
        ログアウト実行
        
        Args:
            page: ページオブジェクト
        
        Returns:
            bool: 成功時True
        """
        logger.info("Performing logout")
        
        try:
            # ログアウトボタンを検出
            logout_selectors = [
                'button:has-text("ログアウト")',
                'a:has-text("ログアウト")',
                'button:has-text("Logout")',
                'a:has-text("Logout")',
                '[href*="logout"]',
            ]
            
            for selector in logout_selectors:
                element = await page.query_selector(selector)
                if element:
                    await element.click()
                    await page.wait_for_load_state('domcontentloaded', timeout=5000)
                    logger.info("Logout successful")
                    return True
            
            logger.warning("Logout button not found")
            return False
            
        except Exception as e:
            logger.error(f"Logout error: {e}")
            return False
    
    async def is_logged_in(self, page: Page) -> bool:
        """
        ログイン状態を確認
        
        Args:
            page: ページオブジェクト
        
        Returns:
            bool: ログイン中の場合True
        """
        try:
            # ログインページにいないことを確認
            current_url = page.url
            
            if 'login' in current_url.lower():
                return False
            
            # ダッシュボード要素が存在するか
            success = await self._verify_login_success(page)
            return success
            
        except Exception as e:
            logger.debug(f"Error checking login status: {e}")
            return False

