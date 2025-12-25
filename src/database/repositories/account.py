"""
アカウントリポジトリ

アカウント関連のデータベース操作を提供します。
"""

from typing import List, Optional
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_

from src.database.models import Account, AccountStatus
from src.database.repositories.base import BaseRepository
from src.core.logger import logger


class AccountRepository(BaseRepository[Account]):
    """
    アカウントリポジトリ
    
    アカウントに関する全てのデータベース操作を提供します。
    
    使用例:
        with db.get_session() as session:
            repo = AccountRepository(session)
            account = repo.get_by_username("szo22_25794")
    """
    
    def __init__(self, session: Session):
        """初期化"""
        super().__init__(session, Account)
    
    def get_by_username(self, username: str) -> Optional[Account]:
        """
        ユーザー名でアカウントを取得
        
        Args:
            username: ユーザー名
        
        Returns:
            Optional[Account]: アカウント（存在しない場合None）
        """
        try:
            account = self.session.query(Account).filter_by(username=username).first()
            if account:
                logger.debug(f"Found account: {username}")
            else:
                logger.debug(f"Account not found: {username}")
            return account
        except Exception as e:
            logger.error(f"Error getting account by username {username}: {e}")
            raise
    
    def get_active_accounts(self, limit: Optional[int] = None) -> List[Account]:
        """
        有効なアカウントを取得
        
        Args:
            limit: 取得件数制限
        
        Returns:
            List[Account]: 有効なアカウントリスト
        """
        try:
            query = self.session.query(Account).filter_by(is_active=True)
            
            if limit:
                query = query.limit(limit)
            
            accounts = query.all()
            logger.debug(f"Found {len(accounts)} active accounts")
            return accounts
        except Exception as e:
            logger.error(f"Error getting active accounts: {e}")
            raise
    
    def get_by_status(self, status: str, is_active: bool = True) -> List[Account]:
        """
        ステータスでアカウントを取得
        
        Args:
            status: ステータス（IDLE, PROCESSING, ERROR等）
            is_active: 有効なアカウントのみ取得
        
        Returns:
            List[Account]: アカウントリスト
        """
        try:
            filters = {'status': status}
            if is_active:
                filters['is_active'] = True
            
            accounts = self.session.query(Account).filter_by(**filters).all()
            logger.debug(f"Found {len(accounts)} accounts with status {status}")
            return accounts
        except Exception as e:
            logger.error(f"Error getting accounts by status {status}: {e}")
            raise
    
    def get_idle_accounts(self, limit: Optional[int] = None) -> List[Account]:
        """
        IDLEステータスのアカウントを取得
        
        Args:
            limit: 取得件数制限
        
        Returns:
            List[Account]: IDLEアカウントリスト
        """
        return self.get_by_status(AccountStatus.IDLE)[:limit] if limit else self.get_by_status(AccountStatus.IDLE)
    
    def get_error_accounts(self) -> List[Account]:
        """
        エラー状態のアカウントを取得
        
        Returns:
            List[Account]: エラーアカウントリスト
        """
        return self.get_by_status(AccountStatus.ERROR)
    
    def update_status(self, account_id: str, status: str) -> bool:
        """
        アカウントステータスを更新
        
        Args:
            account_id: アカウントID
            status: 新しいステータス
        
        Returns:
            bool: 更新成功時True
        """
        try:
            account = self.update(account_id, status=status, updated_at=datetime.utcnow())
            if account:
                logger.info(f"Updated account status: {account.username} -> {status}")
                return True
            return False
        except Exception as e:
            logger.error(f"Error updating account status {account_id}: {e}")
            raise
    
    def update_login_info(self, account_id: str, session_token: str, login_url: str = None) -> bool:
        """
        ログイン情報を更新
        
        Args:
            account_id: アカウントID
            session_token: セッショントークン
            login_url: ログインURL
        
        Returns:
            bool: 更新成功時True
        """
        try:
            update_data = {
                'session_token': session_token,
                'last_login_at': datetime.utcnow(),
                'status': AccountStatus.IDLE,
                'error_count': 0,
                'last_error': None,
                'updated_at': datetime.utcnow()
            }
            
            if login_url:
                update_data['login_url'] = login_url
            
            account = self.update(account_id, **update_data)
            if account:
                logger.info(f"Updated login info for account: {account.username}")
                return True
            return False
        except Exception as e:
            logger.error(f"Error updating login info {account_id}: {e}")
            raise
    
    def increment_error_count(self, account_id: str, error_message: str = None) -> bool:
        """
        エラーカウントを増加
        
        Args:
            account_id: アカウントID
            error_message: エラーメッセージ
        
        Returns:
            bool: 更新成功時True
        """
        try:
            account = self.get_by_id(account_id)
            if account:
                account.increment_error_count(error_message)
                self.session.flush()
                logger.warning(f"Incremented error count for {account.username}: {account.error_count}")
                return True
            return False
        except Exception as e:
            logger.error(f"Error incrementing error count {account_id}: {e}")
            raise
    
    def reset_error_count(self, account_id: str) -> bool:
        """
        エラーカウントをリセット
        
        Args:
            account_id: アカウントID
        
        Returns:
            bool: リセット成功時True
        """
        try:
            account = self.get_by_id(account_id)
            if account:
                account.reset_error_count()
                self.session.flush()
                logger.info(f"Reset error count for {account.username}")
                return True
            return False
        except Exception as e:
            logger.error(f"Error resetting error count {account_id}: {e}")
            raise
    
    def update_last_success(self, account_id: str) -> bool:
        """
        最終成功時刻を更新
        
        Args:
            account_id: アカウントID
        
        Returns:
            bool: 更新成功時True
        """
        try:
            account = self.update(
                account_id,
                last_success_at=datetime.utcnow(),
                error_count=0,
                last_error=None,
                status=AccountStatus.IDLE,
                updated_at=datetime.utcnow()
            )
            if account:
                logger.info(f"Updated last success for {account.username}")
                return True
            return False
        except Exception as e:
            logger.error(f"Error updating last success {account_id}: {e}")
            raise
    
    def search(self, query: str, is_active: bool = None) -> List[Account]:
        """
        アカウントを検索
        
        Args:
            query: 検索クエリ（ユーザー名または店舗名）
            is_active: 有効フラグでフィルタリング
        
        Returns:
            List[Account]: 検索結果
        """
        try:
            filters = or_(
                Account.username.contains(query),
                Account.store_name.contains(query)
            )
            
            if is_active is not None:
                filters = and_(filters, Account.is_active == is_active)
            
            accounts = self.session.query(Account).filter(filters).all()
            logger.debug(f"Search '{query}' found {len(accounts)} accounts")
            return accounts
        except Exception as e:
            logger.error(f"Error searching accounts: {e}")
            raise
    
    def get_manual_operation_accounts(self) -> List[Account]:
        """
        手動操作中のアカウントを取得
        
        Returns:
            List[Account]: 手動操作中のアカウントリスト
        """
        return self.get_by_status(AccountStatus.MANUAL_OPERATION)
    
    def bulk_update_status(self, account_ids: List[str], status: str) -> int:
        """
        複数アカウントのステータスを一括更新
        
        Args:
            account_ids: アカウントIDリスト
            status: 新しいステータス
        
        Returns:
            int: 更新件数
        """
        try:
            count = self.session.query(Account).filter(
                Account.id.in_(account_ids)
            ).update(
                {'status': status, 'updated_at': datetime.utcnow()},
                synchronize_session=False
            )
            self.session.flush()
            logger.info(f"Bulk updated {count} accounts to status {status}")
            return count
        except Exception as e:
            logger.error(f"Error bulk updating account status: {e}")
            raise

