"""
データベース接続管理

このモジュールはデータベース接続を一元管理し、セッション管理を提供します。
シングルトンパターンで実装され、アプリケーション全体で1つのEngineを共有します。
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import QueuePool
from contextlib import contextmanager
from typing import Generator, Optional
import os

from config.config import settings
from src.core.logger import logger


class DatabaseConnection:
    """
    データベース接続マネージャー（シングルトン）
    
    責務:
    - Engine の作成と管理
    - セッションファクトリの提供
    - コネクションプールの管理
    - トランザクション管理
    
    使用例:
        # セッションを使用
        db = DatabaseConnection()
        with db.get_session() as session:
            account = session.query(Account).first()
            # 自動的にコミット/ロールバック/クローズ
    """
    
    _instance: Optional['DatabaseConnection'] = None
    _engine = None
    _session_factory = None
    _initialized = False
    
    def __new__(cls):
        """シングルトンパターン実装"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        """初期化（1回のみ実行）"""
        if not self._initialized:
            self._initialize()
            DatabaseConnection._initialized = True
    
    def _initialize(self):
        """Engine とセッションファクトリを初期化"""
        
        database_url = settings.DATABASE_URL
        logger.info(f"Initializing database connection: {database_url}")
        
        # SQLiteの場合はパスを解決
        if database_url.startswith('sqlite:///'):
            db_path = database_url.replace('sqlite:///', '')
            db_dir = os.path.dirname(db_path)
            if db_dir and not os.path.exists(db_dir):
                os.makedirs(db_dir, exist_ok=True)
                logger.info(f"Created database directory: {db_dir}")
        
        # Engine 作成
        engine_kwargs = {
            'echo': settings.DEBUG,  # SQLログ出力（デバッグ時）
            'future': True,  # SQLAlchemy 2.0 スタイル
        }
        
        # SQLite以外の場合はコネクションプール設定
        if not database_url.startswith('sqlite'):
            engine_kwargs.update({
                'poolclass': QueuePool,
                'pool_size': 10,  # 通常時の接続数
                'max_overflow': 20,  # 負荷時の追加接続数
                'pool_pre_ping': True,  # 接続チェック
                'pool_recycle': 3600,  # 1時間で接続リサイクル
            })
        else:
            # SQLiteの場合
            engine_kwargs.update({
                'connect_args': {'check_same_thread': False}  # マルチスレッド対応
            })
        
        self._engine = create_engine(database_url, **engine_kwargs)
        
        # セッションファクトリ作成
        self._session_factory = sessionmaker(
            bind=self._engine,
            autocommit=False,  # 手動コミット
            autoflush=False,  # 手動フラッシュ
            expire_on_commit=False,  # コミット後もオブジェクトを使用可能
        )
        
        logger.info("Database connection initialized successfully")
    
    @property
    def engine(self):
        """Engine を取得"""
        if self._engine is None:
            raise RuntimeError("Database not initialized")
        return self._engine
    
    @contextmanager
    def get_session(self) -> Generator[Session, None, None]:
        """
        セッションを取得（コンテキストマネージャー）
        
        使用例:
            with db.get_session() as session:
                account = session.query(Account).first()
                # 自動的にコミット/ロールバック/クローズ
        
        Yields:
            Session: SQLAlchemy セッション
        
        Raises:
            Exception: データベースエラー
        """
        if self._session_factory is None:
            raise RuntimeError("Database not initialized")
        
        session = self._session_factory()
        
        try:
            yield session
            session.commit()  # 成功時はコミット
            logger.debug("Database transaction committed")
            
        except Exception as e:
            session.rollback()  # エラー時はロールバック
            logger.error(f"Database error, rolling back: {e}")
            raise
            
        finally:
            session.close()  # 必ずクローズ
            logger.debug("Database session closed")
    
    def create_all_tables(self):
        """
        全テーブルを作成
        
        注意: 本番環境では使用せず、マイグレーションツールを使用すること
        """
        from src.database.models import Base
        
        logger.info("Creating all database tables...")
        Base.metadata.create_all(self._engine)
        logger.info("All tables created successfully")
    
    def drop_all_tables(self):
        """
        全テーブルを削除（開発用）
        
        警告: 全データが削除されます
        """
        from src.database.models import Base
        
        logger.warning("Dropping all database tables...")
        Base.metadata.drop_all(self._engine)
        logger.warning("All tables dropped")
    
    def check_connection(self) -> bool:
        """
        データベース接続をチェック
        
        Returns:
            bool: 接続成功時True
        """
        try:
            with self.get_session() as session:
                session.execute("SELECT 1")
            logger.info("Database connection check: OK")
            return True
        except Exception as e:
            logger.error(f"Database connection check failed: {e}")
            return False
    
    def get_table_info(self) -> dict:
        """
        テーブル情報を取得
        
        Returns:
            dict: テーブル名とレコード数の辞書
        """
        from src.database.models import Account, AccountLog, SessionHistory, SystemConfig
        
        info = {}
        
        try:
            with self.get_session() as session:
                info['accounts'] = session.query(Account).count()
                info['account_logs'] = session.query(AccountLog).count()
                info['session_histories'] = session.query(SessionHistory).count()
                info['system_configs'] = session.query(SystemConfig).count()
            
            logger.info(f"Table info: {info}")
            return info
            
        except Exception as e:
            logger.error(f"Failed to get table info: {e}")
            return {}
    
    def close(self):
        """
        データベース接続をクローズ
        
        注意: アプリケーション終了時のみ呼び出すこと
        """
        if self._engine:
            self._engine.dispose()
            logger.info("Database connection closed")
            DatabaseConnection._initialized = False
            DatabaseConnection._instance = None


# グローバルインスタンス
db = DatabaseConnection()


# ヘルパー関数
def get_db_session() -> Generator[Session, None, None]:
    """
    データベースセッションを取得（ヘルパー関数）
    
    使用例:
        with get_db_session() as session:
            account = session.query(Account).first()
    
    Yields:
        Session: SQLAlchemy セッション
    """
    with db.get_session() as session:
        yield session


def init_database():
    """
    データベースを初期化
    
    - テーブル作成
    - 初期データ投入
    """
    logger.info("Initializing database...")
    
    # テーブル作成
    db.create_all_tables()
    
    # 初期データ投入
    from src.database.migrations.init_db import insert_default_data
    insert_default_data()
    
    logger.info("Database initialization completed")


def check_database_health() -> dict:
    """
    データベースの健全性をチェック
    
    Returns:
        dict: 健全性情報
    """
    health = {
        'status': 'unknown',
        'connection': False,
        'tables': {},
        'errors': []
    }
    
    try:
        # 接続チェック
        health['connection'] = db.check_connection()
        
        if health['connection']:
            # テーブル情報取得
            health['tables'] = db.get_table_info()
            health['status'] = 'healthy'
        else:
            health['status'] = 'connection_failed'
            health['errors'].append('Database connection failed')
            
    except Exception as e:
        health['status'] = 'error'
        health['errors'].append(str(e))
        logger.error(f"Database health check failed: {e}")
    
    return health

