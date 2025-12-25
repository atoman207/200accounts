"""
セッション履歴リポジトリ

セッション競合検知履歴関連のデータベース操作を提供します。
"""

from typing import List, Optional
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import and_, desc

from src.database.models import SessionHistory, DetectionType
from src.database.repositories.base import BaseRepository
from src.core.logger import logger


class SessionHistoryRepository(BaseRepository[SessionHistory]):
    """
    セッション履歴リポジトリ
    
    セッション競合検知履歴に関する全てのデータベース操作を提供します。
    
    使用例:
        with db.get_session() as session:
            repo = SessionHistoryRepository(session)
            repo.create_history(
                account_id=account.id,
                detection_type='TOKEN_CHANGE',
                is_manual_operation=True
            )
    """
    
    def __init__(self, session: Session):
        """初期化"""
        super().__init__(session, SessionHistory)
    
    def create_history(
        self,
        account_id: str,
        detection_type: str,
        is_manual_operation: bool = False,
        conflict_detected: bool = False,
        action_taken: str = None,
        session_token: str = None,
        detection_data: dict = None
    ) -> SessionHistory:
        """
        セッション履歴を作成
        
        Args:
            account_id: アカウントID
            detection_type: 検知タイプ
            is_manual_operation: 手動操作フラグ
            conflict_detected: 競合検知フラグ
            action_taken: 実行したアクション
            session_token: セッショントークン
            detection_data: 検知データ
        
        Returns:
            SessionHistory: 作成された履歴
        """
        try:
            history = self.create(
                account_id=account_id,
                detection_type=detection_type,
                is_manual_operation=is_manual_operation,
                conflict_detected=conflict_detected,
                action_taken=action_taken,
                session_token=session_token,
                detection_data=detection_data
            )
            logger.debug(f"Created session history: {detection_type} for account {account_id}")
            return history
        except Exception as e:
            logger.error(f"Error creating session history: {e}")
            raise
    
    def get_by_account(
        self,
        account_id: str,
        limit: int = 100,
        offset: int = 0
    ) -> List[SessionHistory]:
        """
        アカウントのセッション履歴を取得
        
        Args:
            account_id: アカウントID
            limit: 取得件数
            offset: オフセット
        
        Returns:
            List[SessionHistory]: セッション履歴リスト
        """
        try:
            histories = self.session.query(SessionHistory).filter_by(
                account_id=account_id
            ).order_by(
                desc(SessionHistory.created_at)
            ).limit(limit).offset(offset).all()
            
            logger.debug(f"Retrieved {len(histories)} session histories for account {account_id}")
            return histories
        except Exception as e:
            logger.error(f"Error getting session histories by account: {e}")
            raise
    
    def get_recent_conflicts(
        self,
        account_id: str = None,
        hours: int = 24,
        limit: int = 50
    ) -> List[SessionHistory]:
        """
        最近の競合を取得
        
        Args:
            account_id: アカウントID（Noneの場合は全アカウント）
            hours: 過去何時間分を取得
            limit: 取得件数
        
        Returns:
            List[SessionHistory]: 競合履歴リスト
        """
        try:
            cutoff_time = datetime.utcnow() - timedelta(hours=hours)
            
            query = self.session.query(SessionHistory).filter(
                and_(
                    SessionHistory.conflict_detected == True,
                    SessionHistory.created_at >= cutoff_time
                )
            )
            
            if account_id:
                query = query.filter_by(account_id=account_id)
            
            histories = query.order_by(
                desc(SessionHistory.created_at)
            ).limit(limit).all()
            
            logger.debug(f"Retrieved {len(histories)} recent conflicts")
            return histories
        except Exception as e:
            logger.error(f"Error getting recent conflicts: {e}")
            raise
    
    def get_manual_operations(
        self,
        account_id: str = None,
        hours: int = 24,
        limit: int = 50
    ) -> List[SessionHistory]:
        """
        手動操作履歴を取得
        
        Args:
            account_id: アカウントID（Noneの場合は全アカウント）
            hours: 過去何時間分を取得
            limit: 取得件数
        
        Returns:
            List[SessionHistory]: 手動操作履歴リスト
        """
        try:
            cutoff_time = datetime.utcnow() - timedelta(hours=hours)
            
            query = self.session.query(SessionHistory).filter(
                and_(
                    SessionHistory.is_manual_operation == True,
                    SessionHistory.created_at >= cutoff_time
                )
            )
            
            if account_id:
                query = query.filter_by(account_id=account_id)
            
            histories = query.order_by(
                desc(SessionHistory.created_at)
            ).limit(limit).all()
            
            logger.debug(f"Retrieved {len(histories)} manual operations")
            return histories
        except Exception as e:
            logger.error(f"Error getting manual operations: {e}")
            raise
    
    def get_by_detection_type(
        self,
        detection_type: str,
        account_id: str = None,
        limit: int = 100
    ) -> List[SessionHistory]:
        """
        検知タイプで履歴を取得
        
        Args:
            detection_type: 検知タイプ
            account_id: アカウントID（Noneの場合は全アカウント）
            limit: 取得件数
        
        Returns:
            List[SessionHistory]: セッション履歴リスト
        """
        try:
            query = self.session.query(SessionHistory).filter_by(
                detection_type=detection_type
            )
            
            if account_id:
                query = query.filter_by(account_id=account_id)
            
            histories = query.order_by(
                desc(SessionHistory.created_at)
            ).limit(limit).all()
            
            logger.debug(f"Retrieved {len(histories)} histories for detection type {detection_type}")
            return histories
        except Exception as e:
            logger.error(f"Error getting histories by detection type: {e}")
            raise
    
    def get_statistics(
        self,
        account_id: str = None,
        start_date: datetime = None,
        end_date: datetime = None
    ) -> dict:
        """
        セッション履歴統計を取得
        
        Args:
            account_id: アカウントID（Noneの場合は全アカウント）
            start_date: 開始日時
            end_date: 終了日時
        
        Returns:
            dict: 統計情報
        """
        try:
            query = self.session.query(SessionHistory)
            
            if account_id:
                query = query.filter_by(account_id=account_id)
            
            if start_date:
                query = query.filter(SessionHistory.created_at >= start_date)
            
            if end_date:
                query = query.filter(SessionHistory.created_at <= end_date)
            
            all_histories = query.all()
            
            stats = {
                'total': len(all_histories),
                'manual_operations': sum(1 for h in all_histories if h.is_manual_operation),
                'conflicts': sum(1 for h in all_histories if h.conflict_detected),
                'by_detection_type': {},
                'by_action_taken': {}
            }
            
            # 検知タイプ別集計
            for detection_type in [DetectionType.TOKEN_CHANGE, DetectionType.DOM_MUTATION, DetectionType.NETWORK_ACTIVITY]:
                stats['by_detection_type'][detection_type] = sum(
                    1 for h in all_histories if h.detection_type == detection_type
                )
            
            # アクション別集計
            action_counts = {}
            for history in all_histories:
                if history.action_taken:
                    action_counts[history.action_taken] = action_counts.get(history.action_taken, 0) + 1
            stats['by_action_taken'] = action_counts
            
            logger.debug(f"Generated session statistics: {stats['total']} total histories")
            return stats
        except Exception as e:
            logger.error(f"Error getting session statistics: {e}")
            raise
    
    def delete_old_histories(self, days: int = 90) -> int:
        """
        古い履歴を削除
        
        Args:
            days: 何日前より古い履歴を削除
        
        Returns:
            int: 削除件数
        """
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=days)
            
            count = self.session.query(SessionHistory).filter(
                SessionHistory.created_at < cutoff_date
            ).delete()
            
            self.session.flush()
            logger.info(f"Deleted {count} session histories older than {days} days")
            return count
        except Exception as e:
            logger.error(f"Error deleting old session histories: {e}")
            raise
    
    def has_recent_conflict(self, account_id: str, minutes: int = 5) -> bool:
        """
        最近競合があったかチェック
        
        Args:
            account_id: アカウントID
            minutes: 過去何分以内をチェック
        
        Returns:
            bool: 競合があった場合True
        """
        try:
            cutoff_time = datetime.utcnow() - timedelta(minutes=minutes)
            
            conflict = self.session.query(SessionHistory).filter(
                and_(
                    SessionHistory.account_id == account_id,
                    SessionHistory.conflict_detected == True,
                    SessionHistory.created_at >= cutoff_time
                )
            ).first()
            
            return conflict is not None
        except Exception as e:
            logger.error(f"Error checking recent conflict: {e}")
            raise

