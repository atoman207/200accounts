"""
アカウントキュー管理モジュール

並列処理のためのアカウントキューを管理します。
"""

import asyncio
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum

from config.config import settings
from src.core.logger import logger


class AccountQueueStatus(str, Enum):
    """アカウントキューのステータス"""
    PENDING = 'PENDING'
    PROCESSING = 'PROCESSING'
    COMPLETED = 'COMPLETED'
    FAILED = 'FAILED'
    SKIPPED = 'SKIPPED'


class AccountQueueItem:
    """
    アカウントキューアイテム
    
    キューに格納される個々のアカウント情報
    """
    
    def __init__(
        self,
        account_id: str,
        username: str,
        priority: int = 0,
        metadata: Dict[str, Any] = None
    ):
        """
        初期化
        
        Args:
            account_id: アカウントID
            username: ユーザー名
            priority: 優先度（高いほど優先）
            metadata: メタデータ
        """
        self.account_id = account_id
        self.username = username
        self.priority = priority
        self.metadata = metadata or {}
        self.status = AccountQueueStatus.PENDING
        self.created_at = datetime.now()
        self.started_at: Optional[datetime] = None
        self.completed_at: Optional[datetime] = None
        self.error_message: Optional[str] = None
        self.retry_count = 0
    
    def __lt__(self, other):
        """優先度比較（高い方が優先）"""
        return self.priority > other.priority
    
    def start_processing(self):
        """処理開始"""
        self.status = AccountQueueStatus.PROCESSING
        self.started_at = datetime.now()
        logger.debug(f"Queue item started: {self.username}")
    
    def complete(self):
        """処理完了"""
        self.status = AccountQueueStatus.COMPLETED
        self.completed_at = datetime.now()
        logger.debug(f"Queue item completed: {self.username}")
    
    def fail(self, error_message: str):
        """処理失敗"""
        self.status = AccountQueueStatus.FAILED
        self.completed_at = datetime.now()
        self.error_message = error_message
        logger.debug(f"Queue item failed: {self.username} - {error_message}")
    
    def skip(self, reason: str):
        """処理スキップ"""
        self.status = AccountQueueStatus.SKIPPED
        self.completed_at = datetime.now()
        self.error_message = reason
        logger.debug(f"Queue item skipped: {self.username} - {reason}")
    
    def increment_retry(self):
        """リトライカウント増加"""
        self.retry_count += 1
    
    def get_execution_time(self) -> Optional[float]:
        """実行時間を取得（秒）"""
        if self.started_at and self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return None
    
    def to_dict(self) -> Dict[str, Any]:
        """辞書形式に変換"""
        return {
            'account_id': self.account_id,
            'username': self.username,
            'priority': self.priority,
            'status': self.status.value,
            'created_at': self.created_at.isoformat(),
            'started_at': self.started_at.isoformat() if self.started_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
            'execution_time': self.get_execution_time(),
            'retry_count': self.retry_count,
            'error_message': self.error_message,
            'metadata': self.metadata
        }


class AccountQueue:
    """
    アカウントキュークラス
    
    並列処理のためのアカウントキューを管理します。
    
    使用例:
        queue = AccountQueue(max_concurrent=10)
        await queue.add_account(account_id="123", username="user1")
        item = await queue.get_next()
    """
    
    def __init__(self, max_concurrent: int = None):
        """
        初期化
        
        Args:
            max_concurrent: 最大並列処理数
        """
        self.max_concurrent = max_concurrent or settings.MAX_CONCURRENT_ACCOUNTS
        self.queue: asyncio.PriorityQueue = asyncio.PriorityQueue()
        self.processing: Dict[str, AccountQueueItem] = {}
        self.completed: List[AccountQueueItem] = []
        self.failed: List[AccountQueueItem] = []
        self.skipped: List[AccountQueueItem] = []
        self._lock = asyncio.Lock()
    
    async def add_account(
        self,
        account_id: str,
        username: str,
        priority: int = 0,
        metadata: Dict[str, Any] = None
    ) -> AccountQueueItem:
        """
        アカウントをキューに追加
        
        Args:
            account_id: アカウントID
            username: ユーザー名
            priority: 優先度
            metadata: メタデータ
        
        Returns:
            AccountQueueItem: キューアイテム
        """
        async with self._lock:
            item = AccountQueueItem(
                account_id=account_id,
                username=username,
                priority=priority,
                metadata=metadata
            )
            
            await self.queue.put(item)
            logger.debug(f"Added to queue: {username} (priority={priority})")
            
            return item
    
    async def add_accounts(
        self,
        accounts: List[Dict[str, Any]]
    ) -> List[AccountQueueItem]:
        """
        複数アカウントを一括追加
        
        Args:
            accounts: アカウントリスト
                [
                    {'account_id': '...', 'username': '...', 'priority': 0},
                    ...
                ]
        
        Returns:
            List[AccountQueueItem]: キューアイテムリスト
        """
        items = []
        
        for account in accounts:
            item = await self.add_account(
                account_id=account['account_id'],
                username=account['username'],
                priority=account.get('priority', 0),
                metadata=account.get('metadata')
            )
            items.append(item)
        
        logger.info(f"Added {len(items)} accounts to queue")
        return items
    
    async def get_next(self, timeout: float = None) -> Optional[AccountQueueItem]:
        """
        次のアカウントを取得
        
        Args:
            timeout: タイムアウト（秒）
        
        Returns:
            Optional[AccountQueueItem]: キューアイテム（キューが空の場合None）
        """
        # 並列処理数チェック
        if len(self.processing) >= self.max_concurrent:
            logger.debug("Max concurrent limit reached, waiting...")
            return None
        
        try:
            if timeout:
                item = await asyncio.wait_for(self.queue.get(), timeout=timeout)
            else:
                item = await self.queue.get()
            
            async with self._lock:
                item.start_processing()
                self.processing[item.account_id] = item
            
            logger.debug(f"Got next from queue: {item.username}")
            return item
            
        except asyncio.TimeoutError:
            return None
        except asyncio.QueueEmpty:
            return None
    
    async def complete_account(self, account_id: str):
        """
        アカウント処理を完了
        
        Args:
            account_id: アカウントID
        """
        async with self._lock:
            if account_id in self.processing:
                item = self.processing.pop(account_id)
                item.complete()
                self.completed.append(item)
                logger.debug(f"Completed: {item.username}")
    
    async def fail_account(self, account_id: str, error_message: str):
        """
        アカウント処理を失敗
        
        Args:
            account_id: アカウントID
            error_message: エラーメッセージ
        """
        async with self._lock:
            if account_id in self.processing:
                item = self.processing.pop(account_id)
                item.fail(error_message)
                self.failed.append(item)
                logger.warning(f"Failed: {item.username} - {error_message}")
    
    async def skip_account(self, account_id: str, reason: str):
        """
        アカウント処理をスキップ
        
        Args:
            account_id: アカウントID
            reason: スキップ理由
        """
        async with self._lock:
            if account_id in self.processing:
                item = self.processing.pop(account_id)
                item.skip(reason)
                self.skipped.append(item)
                logger.info(f"Skipped: {item.username} - {reason}")
    
    async def retry_account(self, account_id: str, max_retry: int = 3) -> bool:
        """
        アカウント処理をリトライ
        
        Args:
            account_id: アカウントID
            max_retry: 最大リトライ回数
        
        Returns:
            bool: リトライキューに追加した場合True
        """
        async with self._lock:
            if account_id in self.processing:
                item = self.processing.pop(account_id)
                
                if item.retry_count < max_retry:
                    item.increment_retry()
                    item.status = AccountQueueStatus.PENDING
                    await self.queue.put(item)
                    logger.info(f"Retry queued: {item.username} (attempt {item.retry_count + 1})")
                    return True
                else:
                    item.fail(f"Max retry count ({max_retry}) reached")
                    self.failed.append(item)
                    logger.error(f"Max retry reached: {item.username}")
                    return False
        
        return False
    
    def get_queue_size(self) -> int:
        """キューサイズを取得"""
        return self.queue.qsize()
    
    def get_processing_count(self) -> int:
        """処理中のアカウント数を取得"""
        return len(self.processing)
    
    def get_completed_count(self) -> int:
        """完了したアカウント数を取得"""
        return len(self.completed)
    
    def get_failed_count(self) -> int:
        """失敗したアカウント数を取得"""
        return len(self.failed)
    
    def get_skipped_count(self) -> int:
        """スキップしたアカウント数を取得"""
        return len(self.skipped)
    
    def get_statistics(self) -> Dict[str, Any]:
        """
        統計情報を取得
        
        Returns:
            Dict: 統計情報
        """
        total = self.get_queue_size() + self.get_processing_count() + \
                self.get_completed_count() + self.get_failed_count() + \
                self.get_skipped_count()
        
        # 平均実行時間
        execution_times = [
            item.get_execution_time()
            for item in self.completed
            if item.get_execution_time()
        ]
        avg_execution_time = sum(execution_times) / len(execution_times) if execution_times else 0
        
        return {
            'total': total,
            'pending': self.get_queue_size(),
            'processing': self.get_processing_count(),
            'completed': self.get_completed_count(),
            'failed': self.get_failed_count(),
            'skipped': self.get_skipped_count(),
            'success_rate': self.get_completed_count() / total if total > 0 else 0,
            'avg_execution_time': avg_execution_time,
            'max_concurrent': self.max_concurrent
        }
    
    def is_empty(self) -> bool:
        """
        キューが空かチェック
        
        Returns:
            bool: 空の場合True
        """
        return self.queue.empty() and len(self.processing) == 0
    
    async def clear(self):
        """キューをクリア"""
        async with self._lock:
            # 新しいキューを作成
            self.queue = asyncio.PriorityQueue()
            self.processing.clear()
            self.completed.clear()
            self.failed.clear()
            self.skipped.clear()
            logger.info("Queue cleared")

