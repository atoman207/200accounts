"""
要素操作モジュール

ページ要素の操作（クリック、入力、取得）機能を提供します。
"""

import asyncio
from typing import Optional, List
from playwright.async_api import Page, ElementHandle

from src.core.logger import logger
from src.core.exceptions import AutomationError


class ElementHandler:
    """
    要素操作クラス
    
    ページ要素の検索、クリック、入力、取得を行います。
    
    使用例:
        handler = ElementHandler(page)
        await handler.click('button.submit')
        text = await handler.get_text('.result')
    """
    
    def __init__(self, page: Page):
        """
        初期化
        
        Args:
            page: ページオブジェクト
        """
        self.page = page
    
    async def click(
        self,
        selector: str,
        timeout: int = 5000,
        force: bool = False
    ) -> bool:
        """
        要素をクリック
        
        Args:
            selector: CSSセレクター
            timeout: タイムアウト（ミリ秒）
            force: 強制クリック（visible判定をスキップ）
        
        Returns:
            bool: 成功時True
        """
        try:
            logger.debug(f"Clicking element: {selector}")
            await self.page.click(selector, timeout=timeout, force=force)
            logger.debug(f"Clicked element: {selector}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to click element {selector}: {e}")
            return False
    
    async def fill(
        self,
        selector: str,
        text: str,
        timeout: int = 5000
    ) -> bool:
        """
        入力欄にテキストを入力
        
        Args:
            selector: CSSセレクター
            text: 入力テキスト
            timeout: タイムアウト（ミリ秒）
        
        Returns:
            bool: 成功時True
        """
        try:
            logger.debug(f"Filling element: {selector}")
            await self.page.fill(selector, text, timeout=timeout)
            logger.debug(f"Filled element: {selector}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to fill element {selector}: {e}")
            return False
    
    async def type_text(
        self,
        selector: str,
        text: str,
        delay: int = 100
    ) -> bool:
        """
        テキストをタイプ（キーボード入力をシミュレート）
        
        Args:
            selector: CSSセレクター
            text: 入力テキスト
            delay: 文字間の遅延（ミリ秒）
        
        Returns:
            bool: 成功時True
        """
        try:
            logger.debug(f"Typing into element: {selector}")
            await self.page.type(selector, text, delay=delay)
            logger.debug(f"Typed into element: {selector}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to type into element {selector}: {e}")
            return False
    
    async def get_text(self, selector: str) -> Optional[str]:
        """
        要素のテキストを取得
        
        Args:
            selector: CSSセレクター
        
        Returns:
            Optional[str]: テキスト（要素が見つからない場合None）
        """
        try:
            element = await self.page.query_selector(selector)
            if element:
                text = await element.text_content()
                logger.debug(f"Got text from {selector}: {text}")
                return text.strip() if text else ""
            
            logger.debug(f"Element not found: {selector}")
            return None
            
        except Exception as e:
            logger.error(f"Failed to get text from {selector}: {e}")
            return None
    
    async def get_attribute(
        self,
        selector: str,
        attribute: str
    ) -> Optional[str]:
        """
        要素の属性を取得
        
        Args:
            selector: CSSセレクター
            attribute: 属性名
        
        Returns:
            Optional[str]: 属性値（要素/属性が見つからない場合None）
        """
        try:
            element = await self.page.query_selector(selector)
            if element:
                value = await element.get_attribute(attribute)
                logger.debug(f"Got attribute {attribute} from {selector}: {value}")
                return value
            
            logger.debug(f"Element not found: {selector}")
            return None
            
        except Exception as e:
            logger.error(f"Failed to get attribute from {selector}: {e}")
            return None
    
    async def get_all_text(self, selector: str) -> List[str]:
        """
        複数要素のテキストを取得
        
        Args:
            selector: CSSセレクター
        
        Returns:
            List[str]: テキストリスト
        """
        try:
            elements = await self.page.query_selector_all(selector)
            texts = []
            
            for element in elements:
                text = await element.text_content()
                if text:
                    texts.append(text.strip())
            
            logger.debug(f"Got {len(texts)} texts from {selector}")
            return texts
            
        except Exception as e:
            logger.error(f"Failed to get texts from {selector}: {e}")
            return []
    
    async def select_option(
        self,
        selector: str,
        value: str = None,
        label: str = None,
        index: int = None
    ) -> bool:
        """
        セレクトボックスでオプションを選択
        
        Args:
            selector: CSSセレクター
            value: 値で選択
            label: ラベルで選択
            index: インデックスで選択
        
        Returns:
            bool: 成功時True
        """
        try:
            logger.debug(f"Selecting option in {selector}")
            
            if value:
                await self.page.select_option(selector, value=value)
            elif label:
                await self.page.select_option(selector, label=label)
            elif index is not None:
                await self.page.select_option(selector, index=index)
            else:
                logger.warning("No selection criteria provided")
                return False
            
            logger.debug(f"Selected option in {selector}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to select option in {selector}: {e}")
            return False
    
    async def check(self, selector: str) -> bool:
        """
        チェックボックスをチェック
        
        Args:
            selector: CSSセレクター
        
        Returns:
            bool: 成功時True
        """
        try:
            logger.debug(f"Checking checkbox: {selector}")
            await self.page.check(selector)
            logger.debug(f"Checked checkbox: {selector}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to check checkbox {selector}: {e}")
            return False
    
    async def uncheck(self, selector: str) -> bool:
        """
        チェックボックスのチェックを外す
        
        Args:
            selector: CSSセレクター
        
        Returns:
            bool: 成功時True
        """
        try:
            logger.debug(f"Unchecking checkbox: {selector}")
            await self.page.uncheck(selector)
            logger.debug(f"Unchecked checkbox: {selector}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to uncheck checkbox {selector}: {e}")
            return False
    
    async def is_checked(self, selector: str) -> bool:
        """
        チェックボックスがチェックされているか確認
        
        Args:
            selector: CSSセレクター
        
        Returns:
            bool: チェックされている場合True
        """
        try:
            return await self.page.is_checked(selector)
        except Exception as e:
            logger.debug(f"Error checking checkbox state: {e}")
            return False
    
    async def hover(self, selector: str) -> bool:
        """
        要素にマウスオーバー
        
        Args:
            selector: CSSセレクター
        
        Returns:
            bool: 成功時True
        """
        try:
            logger.debug(f"Hovering over element: {selector}")
            await self.page.hover(selector)
            logger.debug(f"Hovered over element: {selector}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to hover over {selector}: {e}")
            return False
    
    async def focus(self, selector: str) -> bool:
        """
        要素にフォーカス
        
        Args:
            selector: CSSセレクター
        
        Returns:
            bool: 成功時True
        """
        try:
            logger.debug(f"Focusing element: {selector}")
            await self.page.focus(selector)
            logger.debug(f"Focused element: {selector}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to focus {selector}: {e}")
            return False
    
    async def press_key(self, key: str) -> bool:
        """
        キーを押下
        
        Args:
            key: キー名（'Enter', 'Escape', 'Tab'など）
        
        Returns:
            bool: 成功時True
        """
        try:
            logger.debug(f"Pressing key: {key}")
            await self.page.keyboard.press(key)
            logger.debug(f"Pressed key: {key}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to press key {key}: {e}")
            return False
    
    async def upload_file(
        self,
        selector: str,
        file_path: str
    ) -> bool:
        """
        ファイルをアップロード
        
        Args:
            selector: ファイル入力欄のセレクター
            file_path: アップロードするファイルのパス
        
        Returns:
            bool: 成功時True
        """
        try:
            logger.debug(f"Uploading file to {selector}: {file_path}")
            await self.page.set_input_files(selector, file_path)
            logger.debug(f"File uploaded to {selector}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to upload file to {selector}: {e}")
            return False
    
    async def execute_script(self, script: str, *args) -> any:
        """
        JavaScriptを実行
        
        Args:
            script: JavaScriptコード
            *args: スクリプトへの引数
        
        Returns:
            any: 実行結果
        """
        try:
            logger.debug(f"Executing script: {script[:50]}...")
            result = await self.page.evaluate(script, *args)
            logger.debug("Script executed successfully")
            return result
            
        except Exception as e:
            logger.error(f"Failed to execute script: {e}")
            return None
    
    async def wait_and_click(
        self,
        selector: str,
        timeout: int = 5000
    ) -> bool:
        """
        要素を待機してクリック
        
        Args:
            selector: CSSセレクター
            timeout: タイムアウト（ミリ秒）
        
        Returns:
            bool: 成功時True
        """
        try:
            logger.debug(f"Waiting and clicking: {selector}")
            await self.page.wait_for_selector(selector, timeout=timeout)
            await asyncio.sleep(0.2)  # 短い待機
            await self.page.click(selector)
            logger.debug(f"Waited and clicked: {selector}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to wait and click {selector}: {e}")
            return False
    
    async def get_element_count(self, selector: str) -> int:
        """
        マッチする要素の数を取得
        
        Args:
            selector: CSSセレクター
        
        Returns:
            int: 要素数
        """
        try:
            elements = await self.page.query_selector_all(selector)
            count = len(elements)
            logger.debug(f"Found {count} elements for {selector}")
            return count
            
        except Exception as e:
            logger.error(f"Failed to count elements {selector}: {e}")
            return 0

