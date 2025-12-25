"""
自動化パッケージ

ブラウザ自動化に関連する機能を提供します。
"""

from src.automation.browser_manager import BrowserManager, BrowserPool
from src.automation.login_manager import LoginManager
from src.automation.page_navigator import PageNavigator
from src.automation.element_handler import ElementHandler
from src.automation.crash_detector import CrashDetector, AppRecovery

__all__ = [
    'BrowserManager',
    'BrowserPool',
    'LoginManager',
    'PageNavigator',
    'ElementHandler',
    'CrashDetector',
    'AppRecovery',
]
