"""
アカウントログリポジトリ

アカウント操作ログ関連のデータベース操作を提供します。
"""

from typing import List, Optional
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import and_, desc

from src.database.models import AccountLog, LogStatus, ActionType
from src.database.repositories.base import BaseRepository
from src.core.logger import logger


class AccountLogRepository(BaseRepository[AccountLog]):
    """
    アカウントログリポジトリ
    
    アカウント操作ログに関する全てのデータベース操作を提供します。
    
    使用例:
        with db.get_session() as session:
            repo = AccountLogRepository(session)
            repo.create_log(account_id=account.id, action_type='LOGIN', status='SUCCESS')
    """
    
    def __init__(self, session: Session):
        """初期化"""
        super().__init__(session, AccountLog)
    
    def create_log(
        self,
        account_id: str,
        action_type: str,
        status: str,
        message: str = None,
        error_detail: dict = None,
        execution_time: float = None,
        request_id: str = None
    ) -> AccountLog:
        """
        ログを作成
        
        Args:
            account_id: アカウントID
            action_type: 操作種別
            status: 実行結果
            message: メッセージ
            error_detail: エラー詳細
            execution_time: 実行時間（秒）
            request_id: リクエストID
        
        Returns:
            AccountLog: 作成されたログ
        """
        try:
            log = self.create(
                account_id=account_id,
                action_type=action_type,
                status=status,
                message=message,
                error_detail=error_detail,
                execution_time=execution_time,
                request_id=request_id
            )
            logger.debug(f"Created log: {action_type} - {status} for account {account_id}")
            return log
        except Exception as e:
            logger.error(f"Error creating log: {e}")
            raise
    
    def get_logs_by_account(
        self,
        account_id: str,
        limit: int = 100,
        offset: int = 0
    ) -> List[AccountLog]:
        """
        アカウントのログを取得
        
        Args:
            account_id: アカウントID
            limit: 取得件数
            offset: オフセット
        
        Returns:
            List[AccountLog]: ログリスト
        """
        try:
            logs = self.session.query(AccountLog).filter_by(
                account_id=account_id
            ).order_by(
                desc(AccountLog.created_at)
            ).limit(limit).offset(offset).all()
            
            logger.debug(f"Retrieved {len(logs)} logs for account {account_id}")
            return logs
        except Exception as e:
            logger.error(f"Error getting logs by account: {e}")
            raise
    
    def get_logs_by_date(
        self,
        start_date: datetime,
        end_date: datetime = None,
        action_type: str = None,
        status: str = None
    ) -> List[AccountLog]:
        """
        日付範囲でログを取得
        
        Args:
            start_date: 開始日時
            end_date: 終了日時（Noneの場合は現在時刻）
            action_type: 操作種別でフィルタ
            status: ステータスでフィルタ
        
        Returns:
            List[AccountLog]: ログリスト
        """
        try:
            if end_date is None:
                end_date = datetime.utcnow()
            
            query = self.session.query(AccountLog).filter(
                and_(
                    AccountLog.created_at >= start_date,
                    AccountLog.created_at <= end_date
                )
            )
            
            if action_type:
                query = query.filter_by(action_type=action_type)
            
            if status:
                query = query.filter_by(status=status)
            
            logs = query.order_by(desc(AccountLog.created_at)).all()
            logger.debug(f"Retrieved {len(logs)} logs for date range")
            return logs
        except Exception as e:
            logger.error(f"Error getting logs by date: {e}")
            raise
    
    def get_error_logs(
        self,
        account_id: str = None,
        hours: int = 24,
        limit: int = 100
    ) -> List[AccountLog]:
        """
        エラーログを取得
        
        Args:
            account_id: アカウントID（Noneの場合は全アカウント）
            hours: 過去何時間分を取得
            limit: 取得件数
        
        Returns:
            List[AccountLog]: エラーログリスト
        """
        try:
            cutoff_time = datetime.utcnow() - timedelta(hours=hours)
            
            query = self.session.query(AccountLog).filter(
                and_(
                    AccountLog.status == LogStatus.FAILURE,
                    AccountLog.created_at >= cutoff_time
                )
            )
            
            if account_id:
                query = query.filter_by(account_id=account_id)
            
            logs = query.order_by(
                desc(AccountLog.created_at)
            ).limit(limit).all()
            
            logger.debug(f"Retrieved {len(logs)} error logs")
            return logs
        except Exception as e:
            logger.error(f"Error getting error logs: {e}")
            raise
    
    def get_logs_by_request_id(self, request_id: str) -> List[AccountLog]:
        """
        リクエストIDでログを取得（トレース用）
        
        Args:
            request_id: リクエストID
        
        Returns:
            List[AccountLog]: ログリスト
        """
        try:
            logs = self.session.query(AccountLog).filter_by(
                request_id=request_id
            ).order_by(AccountLog.created_at).all()
            
            logger.debug(f"Retrieved {len(logs)} logs for request {request_id}")
            return logs
        except Exception as e:
            logger.error(f"Error getting logs by request ID: {e}")
            raise
    
    def get_recent_logs(
        self,
        action_type: str = None,
        status: str = None,
        limit: int = 50
    ) -> List[AccountLog]:
        """
        最近のログを取得
        
        Args:
            action_type: 操作種別でフィルタ
            status: ステータスでフィルタ
            limit: 取得件数
        
        Returns:
            List[AccountLog]: ログリスト
        """
        try:
            query = self.session.query(AccountLog)
            
            if action_type:
                query = query.filter_by(action_type=action_type)
            
            if status:
                query = query.filter_by(status=status)
            
            logs = query.order_by(
                desc(AccountLog.created_at)
            ).limit(limit).all()
            
            logger.debug(f"Retrieved {len(logs)} recent logs")
            return logs
        except Exception as e:
            logger.error(f"Error getting recent logs: {e}")
            raise
    
    def get_statistics(
        self,
        account_id: str = None,
        start_date: datetime = None,
        end_date: datetime = None
    ) -> dict:
        """
        ログ統計を取得
        
        Args:
            account_id: アカウントID（Noneの場合は全アカウント）
            start_date: 開始日時
            end_date: 終了日時
        
        Returns:
            dict: 統計情報
        """
        try:
            query = self.session.query(AccountLog)
            
            if account_id:
                query = query.filter_by(account_id=account_id)
            
            if start_date:
                query = query.filter(AccountLog.created_at >= start_date)
            
            if end_date:
                query = query.filter(AccountLog.created_at <= end_date)
            
            all_logs = query.all()
            
            stats = {
                'total': len(all_logs),
                'success': sum(1 for log in all_logs if log.status == LogStatus.SUCCESS),
                'failure': sum(1 for log in all_logs if log.status == LogStatus.FAILURE),
                'skipped': sum(1 for log in all_logs if log.status == LogStatus.SKIPPED),
                'timeout': sum(1 for log in all_logs if log.status == LogStatus.TIMEOUT),
                'by_action_type': {},
                'avg_execution_time': 0.0
            }
            
            # アクションタイプ別集計
            for action_type in [ActionType.LOGIN, ActionType.SCHEDULE_UPDATE, ActionType.WAIT_RECEPTION]:
                stats['by_action_type'][action_type] = sum(
                    1 for log in all_logs if log.action_type == action_type
                )
            
            # 平均実行時間
            execution_times = [log.execution_time for log in all_logs if log.execution_time]
            if execution_times:
                stats['avg_execution_time'] = sum(execution_times) / len(execution_times)
            
            logger.debug(f"Generated statistics: {stats['total']} total logs")
            return stats
        except Exception as e:
            logger.error(f"Error getting log statistics: {e}")
            raise
    
    def delete_old_logs(self, days: int = 30) -> int:
        """
        古いログを削除
        
        Args:
            days: 何日前より古いログを削除
        
        Returns:
            int: 削除件数
        """
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=days)
            
            count = self.session.query(AccountLog).filter(
                AccountLog.created_at < cutoff_date
            ).delete()
            
            self.session.flush()
            logger.info(f"Deleted {count} logs older than {days} days")
            return count
        except Exception as e:
            logger.error(f"Error deleting old logs: {e}")
            raise

