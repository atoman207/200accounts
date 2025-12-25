"""
キュースケジューラーモジュール

アカウント処理を並列実行し、競合を管理します。
"""

import asyncio
from typing import List, Optional, Dict, Any, Callable
from datetime import datetime

from config.config import settings
from src.core.logger import logger
from src.core.log_formatter import LogContext
from src.core.exceptions import AutomationError, SessionConflictError
from src.scheduler.account_queue import AccountQueue, AccountQueueItem
from src.database.connection import db
from src.database.repositories.account import AccountRepository
from src.database.repositories.log import AccountLogRepository


class QueueScheduler:
    """
    キュースケジューラークラス
    
    アカウントキューを管理し、並列処理を実行します。
    
    使用例:
        scheduler = QueueScheduler(task_executor=process_account)
        await scheduler.add_accounts(accounts)
        await scheduler.run()
    """
    
    def __init__(
        self,
        task_executor: Callable,
        max_concurrent: int = None,
        max_retry: int = 3
    ):
        """
        初期化
        
        Args:
            task_executor: タスク実行関数（async関数）
            max_concurrent: 最大並列数
            max_retry: 最大リトライ回数
        """
        self.task_executor = task_executor
        self.max_concurrent = max_concurrent or settings.MAX_CONCURRENT_ACCOUNTS
        self.max_retry = max_retry
        self.queue = AccountQueue(max_concurrent=self.max_concurrent)
        self.running = False
        self.tasks: List[asyncio.Task] = []
    
    async def add_accounts(self, accounts: List[Dict[str, Any]]):
        """
        アカウントをキューに追加
        
        Args:
            accounts: アカウントリスト
        """
        logger.info(f"Adding {len(accounts)} accounts to scheduler")
        await self.queue.add_accounts(accounts)
    
    async def run(self):
        """
        スケジューラーを実行
        """
        if self.running:
            logger.warning("Scheduler already running")
            return
        
        self.running = True
        logger.info("Starting queue scheduler...")
        
        try:
            # ワーカータスクを起動
            workers = [
                asyncio.create_task(self._worker(worker_id=i))
                for i in range(self.max_concurrent)
            ]
            
            self.tasks = workers
            
            # 全ワーカーの完了を待機
            await asyncio.gather(*workers, return_exceptions=True)
            
            logger.info("All workers completed")
            
        except Exception as e:
            logger.error(f"Error in scheduler: {e}")
            raise
        finally:
            self.running = False
            await self._cleanup()
    
    async def _worker(self, worker_id: int):
        """
        ワーカータスク
        
        Args:
            worker_id: ワーカーID
        """
        logger.info(f"Worker {worker_id} started")
        
        while self.running or not self.queue.is_empty():
            # 次のアカウントを取得
            item = await self.queue.get_next(timeout=1.0)
            
            if item is None:
                # キューが空またはタイムアウト
                if self.queue.is_empty():
                    logger.debug(f"Worker {worker_id}: Queue is empty, exiting")
                    break
                continue
            
            # タスク実行
            await self._execute_task(item, worker_id)
        
        logger.info(f"Worker {worker_id} finished")
    
    async def _execute_task(self, item: AccountQueueItem, worker_id: int):
        """
        タスクを実行
        
        Args:
            item: キューアイテム
            worker_id: ワーカーID
        """
        with LogContext(logger, account_id=item.account_id, worker_id=worker_id) as log:
            log.info(f"Executing task for account: {item.username}")
            
            start_time = datetime.now()
            
            try:
                # タスク実行
                result = await asyncio.wait_for(
                    self.task_executor(item),
                    timeout=settings.ACCOUNT_PROCESSING_TIMEOUT
                )
                
                execution_time = (datetime.now() - start_time).total_seconds()
                
                # 結果に応じて処理
                if result.get('success'):
                    await self.queue.complete_account(item.account_id)
                    log.info(f"Task completed successfully (time: {execution_time:.2f}s)")
                    
                    # データベースに記録
                    await self._log_success(item, execution_time)
                    
                elif result.get('skipped'):
                    reason = result.get('reason', 'Unknown')
                    await self.queue.skip_account(item.account_id, reason)
                    log.info(f"Task skipped: {reason}")
                    
                    # データベースに記録
                    await self._log_skip(item, reason, execution_time)
                    
                else:
                    error = result.get('error', 'Unknown error')
                    
                    # リトライ
                    if await self.queue.retry_account(item.account_id, self.max_retry):
                        log.warning(f"Task failed, will retry: {error}")
                    else:
                        await self.queue.fail_account(item.account_id, error)
                        log.error(f"Task failed permanently: {error}")
                    
                    # データベースに記録
                    await self._log_failure(item, error, execution_time)
                
            except asyncio.TimeoutError:
                error = f"Task timeout after {settings.ACCOUNT_PROCESSING_TIMEOUT}s"
                await self.queue.fail_account(item.account_id, error)
                log.error(error)
                
                await self._log_failure(item, error, settings.ACCOUNT_PROCESSING_TIMEOUT)
                
            except Exception as e:
                error = f"Unexpected error: {str(e)}"
                await self.queue.fail_account(item.account_id, error)
                log.error(error, exc_info=True)
                
                execution_time = (datetime.now() - start_time).total_seconds()
                await self._log_failure(item, error, execution_time)
    
    async def _log_success(self, item: AccountQueueItem, execution_time: float):
        """
        成功ログを記録
        
        Args:
            item: キューアイテム
            execution_time: 実行時間
        """
        try:
            with db.get_session() as session:
                log_repo = AccountLogRepository(session)
                account_repo = AccountRepository(session)
                
                # ログ記録
                log_repo.create_log(
                    account_id=item.account_id,
                    action_type='QUEUE_EXECUTION',
                    status='SUCCESS',
                    message=f"Queue task completed for {item.username}",
                    execution_time=execution_time
                )
                
                # アカウント状態更新
                account_repo.update_last_success(item.account_id)
                
        except Exception as e:
            logger.error(f"Error logging success: {e}")
    
    async def _log_skip(self, item: AccountQueueItem, reason: str, execution_time: float):
        """
        スキップログを記録
        
        Args:
            item: キューアイテム
            reason: スキップ理由
            execution_time: 実行時間
        """
        try:
            with db.get_session() as session:
                log_repo = AccountLogRepository(session)
                account_repo = AccountRepository(session)
                
                # ログ記録
                log_repo.create_log(
                    account_id=item.account_id,
                    action_type='QUEUE_EXECUTION',
                    status='SKIPPED',
                    message=f"Queue task skipped: {reason}",
                    execution_time=execution_time
                )
                
                # アカウント状態更新
                account_repo.update_status(item.account_id, 'MANUAL_OPERATION')
                
        except Exception as e:
            logger.error(f"Error logging skip: {e}")
    
    async def _log_failure(self, item: AccountQueueItem, error: str, execution_time: float):
        """
        失敗ログを記録
        
        Args:
            item: キューアイテム
            error: エラーメッセージ
            execution_time: 実行時間
        """
        try:
            with db.get_session() as session:
                log_repo = AccountLogRepository(session)
                account_repo = AccountRepository(session)
                
                # ログ記録
                log_repo.create_log(
                    account_id=item.account_id,
                    action_type='QUEUE_EXECUTION',
                    status='FAILURE',
                    message=f"Queue task failed: {error}",
                    error_detail={'error': error},
                    execution_time=execution_time
                )
                
                # アカウント状態更新
                account_repo.increment_error_count(item.account_id, error)
                
        except Exception as e:
            logger.error(f"Error logging failure: {e}")
    
    async def stop(self):
        """
        スケジューラーを停止
        """
        logger.info("Stopping scheduler...")
        self.running = False
        
        # 実行中のタスクをキャンセル
        for task in self.tasks:
            if not task.done():
                task.cancel()
        
        # タスクの完了を待機
        if self.tasks:
            await asyncio.gather(*self.tasks, return_exceptions=True)
        
        logger.info("Scheduler stopped")
    
    async def _cleanup(self):
        """
        クリーンアップ処理
        """
        logger.info("Cleaning up scheduler...")
        
        # 統計情報を出力
        stats = self.queue.get_statistics()
        logger.info(f"Queue statistics: {stats}")
        
        # キューをクリア
        await self.queue.clear()
    
    def get_statistics(self) -> Dict[str, Any]:
        """
        統計情報を取得
        
        Returns:
            Dict: 統計情報
        """
        return self.queue.get_statistics()


class GlobalScheduler:
    """
    グローバルスケジューラー
    
    複数のタスクタイプを管理します。
    
    使用例:
        global_scheduler = GlobalScheduler()
        await global_scheduler.schedule_task('schedule_update', accounts)
    """
    
    def __init__(self):
        """初期化"""
        self.schedulers: Dict[str, QueueScheduler] = {}
        self.task_executors: Dict[str, Callable] = {}
    
    def register_task_type(
        self,
        task_type: str,
        task_executor: Callable,
        max_concurrent: int = None
    ):
        """
        タスクタイプを登録
        
        Args:
            task_type: タスクタイプ名
            task_executor: タスク実行関数
            max_concurrent: 最大並列数
        """
        self.task_executors[task_type] = task_executor
        logger.info(f"Registered task type: {task_type}")
    
    async def schedule_task(
        self,
        task_type: str,
        accounts: List[Dict[str, Any]]
    ) -> QueueScheduler:
        """
        タスクをスケジュール
        
        Args:
            task_type: タスクタイプ
            accounts: アカウントリスト
        
        Returns:
            QueueScheduler: スケジューラー
        """
        if task_type not in self.task_executors:
            raise ValueError(f"Unknown task type: {task_type}")
        
        logger.info(f"Scheduling task: {task_type} ({len(accounts)} accounts)")
        
        # スケジューラーを作成
        scheduler = QueueScheduler(
            task_executor=self.task_executors[task_type],
            max_concurrent=settings.MAX_CONCURRENT_ACCOUNTS
        )
        
        # アカウントを追加
        await scheduler.add_accounts(accounts)
        
        # スケジューラーを登録
        self.schedulers[task_type] = scheduler
        
        return scheduler
    
    async def run_task(
        self,
        task_type: str,
        accounts: List[Dict[str, Any]]
    ):
        """
        タスクを実行
        
        Args:
            task_type: タスクタイプ
            accounts: アカウントリスト
        """
        scheduler = await self.schedule_task(task_type, accounts)
        await scheduler.run()
    
    async def stop_all(self):
        """
        全スケジューラーを停止
        """
        logger.info("Stopping all schedulers...")
        
        tasks = [
            scheduler.stop()
            for scheduler in self.schedulers.values()
        ]
        
        await asyncio.gather(*tasks, return_exceptions=True)
        
        logger.info("All schedulers stopped")
    
    def get_all_statistics(self) -> Dict[str, Dict[str, Any]]:
        """
        全スケジューラーの統計情報を取得
        
        Returns:
            Dict: タスクタイプごとの統計情報
        """
        return {
            task_type: scheduler.get_statistics()
            for task_type, scheduler in self.schedulers.items()
        }


# グローバルインスタンス
global_scheduler = GlobalScheduler()

