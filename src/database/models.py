"""
データベースモデル定義

このモジュールは200アカウント管理システムのデータベーススキーマを定義します。
SQLAlchemyを使用してORMパターンで実装されています。
"""

from sqlalchemy import Column, String, Boolean, Integer, Float, JSON, ForeignKey, DateTime, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid

# UUIDサポート（SQLiteとPostgreSQL両対応）
try:
    from sqlalchemy.dialects.postgresql import UUID
    uuid_column = UUID(as_uuid=True)
except ImportError:
    # SQLiteの場合は文字列として保存
    uuid_column = String(36)

Base = declarative_base()


class Account(Base):
    """
    アカウントモデル
    
    責務:
    - ログイン情報の管理（暗号化パスワード）
    - 状態管理（IDLE, PROCESSING, ERROR等）
    - セッション情報の保持
    - エラーカウント管理
    
    使用例:
        account = Account(
            username="szo22_25794",
            password_encrypted=encrypt("password123"),
            store_name="テスト店舗"
        )
        session.add(account)
        session.commit()
    """
    
    __tablename__ = 'accounts'
    
    # 主キー
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # ログイン情報
    username = Column(String(100), unique=True, nullable=False, index=True,
                     comment="ログインID")
    password_encrypted = Column(Text, nullable=False,
                               comment="暗号化されたパスワード")
    store_name = Column(String(200), nullable=False,
                       comment="店舗名")
    login_url = Column(String(255), nullable=True,
                      comment="有効なログインURL (doors1 or doors2)")
    
    # 状態管理
    is_active = Column(Boolean, default=True, index=True,
                      comment="アカウント有効フラグ")
    status = Column(String(50), default='IDLE', index=True,
                   comment="現在の状態: IDLE, PROCESSING, ERROR, MANUAL_OPERATION, DISABLED")
    
    # セッション情報
    session_token = Column(Text, nullable=True,
                          comment="セッショントークン")
    last_login_at = Column(DateTime, nullable=True, index=True,
                          comment="最終ログイン時刻")
    last_success_at = Column(DateTime, nullable=True,
                            comment="最終成功時刻")
    
    # エラー管理
    error_count = Column(Integer, default=0,
                        comment="連続エラー回数")
    last_error = Column(Text, nullable=True,
                       comment="最終エラーメッセージ")
    
    # メタデータ
    metadata_json = Column('metadata', JSON, nullable=True,
                          comment="追加メタデータ（JSON形式）")
    
    # タイムスタンプ
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False,
                       comment="作成日時")
    updated_at = Column(DateTime, default=datetime.utcnow,
                       onupdate=datetime.utcnow, nullable=False,
                       comment="更新日時")
    
    # リレーションシップ
    logs = relationship("AccountLog", back_populates="account",
                       cascade="all, delete-orphan",
                       lazy="dynamic")
    session_histories = relationship("SessionHistory", back_populates="account",
                                    cascade="all, delete-orphan",
                                    lazy="dynamic")
    
    def __repr__(self):
        return f"<Account(id={self.id}, username={self.username}, status={self.status})>"
    
    def to_dict(self, include_sensitive=False):
        """
        辞書形式に変換
        
        Args:
            include_sensitive: Trueの場合、セッショントークンも含める
        
        Returns:
            dict: アカウント情報（パスワードは除外）
        """
        data = {
            'id': self.id,
            'username': self.username,
            'store_name': self.store_name,
            'login_url': self.login_url,
            'is_active': self.is_active,
            'status': self.status,
            'last_login_at': self.last_login_at.isoformat() if self.last_login_at else None,
            'last_success_at': self.last_success_at.isoformat() if self.last_success_at else None,
            'error_count': self.error_count,
            'last_error': self.last_error,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat(),
        }
        
        if include_sensitive:
            data['session_token'] = self.session_token
        
        return data
    
    def reset_error_count(self):
        """エラーカウントをリセット"""
        self.error_count = 0
        self.last_error = None
    
    def increment_error_count(self, error_message: str = None):
        """エラーカウントを増加"""
        self.error_count += 1
        if error_message:
            self.last_error = error_message
        
        # 3回以上のエラーで自動無効化
        if self.error_count >= 3:
            self.is_active = False
            self.status = 'DISABLED'


class AccountLog(Base):
    """
    アカウント操作ログモデル
    
    責務:
    - 全操作の記録
    - エラー詳細の保存
    - パフォーマンス追跡
    
    使用例:
        log = AccountLog(
            account_id=account.id,
            action_type='LOGIN',
            status='SUCCESS',
            execution_time=2.5
        )
        session.add(log)
        session.commit()
    """
    
    __tablename__ = 'account_logs'
    
    # 主キー
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # 外部キー
    account_id = Column(String(36), ForeignKey('accounts.id'),
                       nullable=False, index=True,
                       comment="アカウントID")
    
    # ログ情報
    action_type = Column(String(50), nullable=False, index=True,
                        comment="操作種別: LOGIN, SCHEDULE_UPDATE, WAIT_RECEPTION, etc.")
    status = Column(String(20), nullable=False, index=True,
                   comment="実行結果: SUCCESS, FAILURE, SKIPPED, TIMEOUT")
    message = Column(Text, nullable=True,
                    comment="メッセージ")
    error_detail = Column(JSON, nullable=True,
                         comment="エラー詳細（JSON形式）")
    execution_time = Column(Float, nullable=True,
                           comment="実行時間（秒）")
    request_id = Column(String(100), nullable=True, index=True,
                       comment="リクエストID（トレース用）")
    
    # タイムスタンプ
    created_at = Column(DateTime, default=datetime.utcnow,
                       nullable=False, index=True,
                       comment="実行日時")
    
    # リレーションシップ
    account = relationship("Account", back_populates="logs")
    
    def __repr__(self):
        return f"<AccountLog(action={self.action_type}, status={self.status}, time={self.execution_time})>"
    
    def to_dict(self):
        """辞書形式に変換"""
        return {
            'id': self.id,
            'account_id': self.account_id,
            'action_type': self.action_type,
            'status': self.status,
            'message': self.message,
            'error_detail': self.error_detail,
            'execution_time': self.execution_time,
            'request_id': self.request_id,
            'created_at': self.created_at.isoformat(),
        }


class SessionHistory(Base):
    """
    セッション履歴モデル
    
    責務:
    - セッション競合の記録
    - 手動操作検知の履歴
    - 統計情報の提供
    
    使用例:
        history = SessionHistory(
            account_id=account.id,
            detection_type='TOKEN_CHANGE',
            is_manual_operation=True,
            conflict_detected=True,
            action_taken='SKIP'
        )
        session.add(history)
        session.commit()
    """
    
    __tablename__ = 'session_histories'
    
    # 主キー
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # 外部キー
    account_id = Column(String(36), ForeignKey('accounts.id'),
                       nullable=False, index=True,
                       comment="アカウントID")
    
    # セッション情報
    session_token = Column(Text, nullable=True,
                          comment="セッショントークン")
    detection_type = Column(String(50), nullable=False,
                           comment="検知タイプ: TOKEN_CHANGE, DOM_MUTATION, NETWORK_ACTIVITY")
    is_manual_operation = Column(Boolean, default=False, index=True,
                                comment="手動操作フラグ")
    conflict_detected = Column(Boolean, default=False, index=True,
                              comment="競合検知フラグ")
    action_taken = Column(String(50), nullable=True,
                         comment="実行したアクション: SKIP, RETRY, WAIT, ABORT")
    detection_data = Column(JSON, nullable=True,
                           comment="検知データ（JSON形式）")
    
    # タイムスタンプ
    created_at = Column(DateTime, default=datetime.utcnow,
                       nullable=False, index=True,
                       comment="検知日時")
    
    # リレーションシップ
    account = relationship("Account", back_populates="session_histories")
    
    def __repr__(self):
        return f"<SessionHistory(type={self.detection_type}, conflict={self.conflict_detected})>"
    
    def to_dict(self):
        """辞書形式に変換"""
        return {
            'id': self.id,
            'account_id': self.account_id,
            'session_token': self.session_token[:10] + '...' if self.session_token else None,
            'detection_type': self.detection_type,
            'is_manual_operation': self.is_manual_operation,
            'conflict_detected': self.conflict_detected,
            'action_taken': self.action_taken,
            'detection_data': self.detection_data,
            'created_at': self.created_at.isoformat(),
        }


class SystemConfig(Base):
    """
    システム設定モデル
    
    責務:
    - 動的設定の管理
    - 機能のON/OFF制御
    - パラメータ調整
    
    使用例:
        config = SystemConfig(
            key='schedule_update_enabled',
            value=True,
            description='スケジュール自動更新の有効/無効'
        )
        session.add(config)
        session.commit()
    """
    
    __tablename__ = 'system_configs'
    
    # 主キー
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    
    # 設定情報
    key = Column(String(100), unique=True, nullable=False, index=True,
                comment="設定キー")
    value = Column(JSON, nullable=False,
                  comment="設定値（JSON形式）")
    description = Column(Text, nullable=True,
                        comment="説明")
    is_system = Column(Boolean, default=False,
                      comment="システム設定フラグ（ユーザー変更不可）")
    
    # タイムスタンプ
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False,
                       comment="作成日時")
    updated_at = Column(DateTime, default=datetime.utcnow,
                       onupdate=datetime.utcnow, nullable=False,
                       comment="更新日時")
    
    def __repr__(self):
        return f"<SystemConfig(key={self.key}, value={self.value})>"
    
    def to_dict(self):
        """辞書形式に変換"""
        return {
            'id': self.id,
            'key': self.key,
            'value': self.value,
            'description': self.description,
            'is_system': self.is_system,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat(),
        }


# ステータス定数
class AccountStatus:
    """アカウントステータス定数"""
    IDLE = 'IDLE'  # 待機中
    PROCESSING = 'PROCESSING'  # 処理中
    ERROR = 'ERROR'  # エラー状態
    MANUAL_OPERATION = 'MANUAL_OPERATION'  # 手動操作中
    DISABLED = 'DISABLED'  # 無効化


class ActionType:
    """操作種別定数"""
    LOGIN = 'LOGIN'
    LOGOUT = 'LOGOUT'
    SCHEDULE_UPDATE = 'SCHEDULE_UPDATE'
    WAIT_RECEPTION = 'WAIT_RECEPTION'
    STATUS_CHECK = 'STATUS_CHECK'
    ERROR_RECOVERY = 'ERROR_RECOVERY'


class LogStatus:
    """ログステータス定数"""
    SUCCESS = 'SUCCESS'
    FAILURE = 'FAILURE'
    SKIPPED = 'SKIPPED'
    TIMEOUT = 'TIMEOUT'


class DetectionType:
    """検知タイプ定数"""
    TOKEN_CHANGE = 'TOKEN_CHANGE'
    DOM_MUTATION = 'DOM_MUTATION'
    NETWORK_ACTIVITY = 'NETWORK_ACTIVITY'
    USER_INPUT = 'USER_INPUT'

