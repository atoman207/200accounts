"""
Supabase Database Connection Module

Supabase PostgreSQLへの接続管理を行います。
"""
import os
from contextlib import contextmanager
from typing import Generator, Optional
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import QueuePool
from config.config import settings
from src.core.logger import logger


class DatabaseConnection:
    """
    Supabaseデータベース接続マネージャー（シングルトン）
    
    責務:
    - SQLAlchemy Engine の作成と管理
    - セッションファクトリの提供
    - コネクションプールの管理
    - トランザクション管理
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
        
        logger.info(f"Connecting to Supabase database...")
        logger.debug(f"Database URL: {database_url.split('@')[0]}@***")  # Hide password
        
        engine_kwargs = {
            'echo': settings.DEBUG,
            'future': True,
            'poolclass': QueuePool,
            'pool_size': settings.DB_POOL_SIZE,
            'max_overflow': settings.DB_MAX_OVERFLOW,
            'pool_timeout': settings.DB_POOL_TIMEOUT,
            'pool_pre_ping': True,  # 接続チェック
            'pool_recycle': 3600,    # 1時間で接続リサイクル
            'connect_args': {
                'connect_timeout': 10,
                'application_name': '200accounts_automation'
            }
        }
        
        try:
            self._engine = create_engine(database_url, **engine_kwargs)
            
            # セッションファクトリ作成
            self._session_factory = sessionmaker(
                bind=self._engine,
                autocommit=False,
                autoflush=False,
                expire_on_commit=False,
            )
            
            logger.info("Database connection initialized successfully")
            
        except Exception as e:
            logger.error(f"❌ Failed to initialize database connection: {e}")
            raise
    
    @contextmanager
    def get_session(self) -> Generator[Session, None, None]:
        """
        セッションを取得（コンテキストマネージャー）
        
        自動的に:
        - 成功時: commit()
        - エラー時: rollback()
        - 常に: close()
        
        使用例:
            with db.get_session() as session:
                account = session.query(Account).first()
                account.status = 'PROCESSING'
                # 自動コミット
        """
        session = self._session_factory()
        
        try:
            yield session
            session.commit()
            logger.debug("Database transaction committed")
            
        except Exception as e:
            session.rollback()
            logger.error(f"Database error, rolling back: {e}")
            raise
            
        finally:
            session.close()
            logger.debug("Database session closed")
    
    def test_connection(self) -> bool:
        """
        データベース接続をテスト
        
        Returns:
            bool: 接続成功時True
        """
        try:
            with self._engine.connect() as conn:
                result = conn.execute(text("SELECT 1"))
                return result.fetchone()[0] == 1
        except Exception as e:
            logger.error(f"Connection test failed: {e}")
            return False
    
    def close(self):
        """全接続を閉じる"""
        if self._engine:
            self._engine.dispose()
            logger.info("Database connections closed")


# グローバルインスタンス
db = DatabaseConnection()


# ヘルパー関数
def get_session():
    """セッションを取得（ショートカット）"""
    return db.get_session()


def init_database():
    """
    データベースを初期化（テーブル作成）
    
    注意: SupabaseではSQL Editorでスキーマを実行する必要があります。
    この関数は既存のテーブルに基づいてモデルを確認するだけです。
    """
    from src.database.models import Base
    
    try:
        # テーブルが存在するか確認
        with db._engine.connect() as conn:
            result = conn.execute(text("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public'
                AND table_name IN ('accounts', 'account_logs', 'session_histories', 'system_configs')
            """))
            
            existing_tables = [row[0] for row in result.fetchall()]
            
            if len(existing_tables) == 4:
                logger.info(f"✅ All required tables exist: {existing_tables}")
            else:
                missing = set(['accounts', 'account_logs', 'session_histories', 'system_configs']) - set(existing_tables)
                logger.warning(f"⚠️  Missing tables: {missing}")
                logger.warning("Please run the SQL schema in Supabase SQL Editor!")
                
    except Exception as e:
        logger.error(f"Database initialization check failed: {e}")
        raise


def test_connection() -> bool:
    """
    データベース接続をテスト（ショートカット）
    
    Returns:
        bool: 接続成功時True
    """
    return db.test_connection()


def check_database_health() -> dict:
    """
    データベースの健全性をチェック
    
    Returns:
        dict: ヘルスチェック結果
    """
    health = {
        'connected': False,
        'tables_exist': False,
        'connection_pool': {
            'size': 0,
            'checked_in': 0,
            'overflow': 0
        }
    }
    
    try:
        # 接続テスト
        health['connected'] = db.test_connection()
        
        if health['connected']:
            # テーブル存在確認
            with db._engine.connect() as conn:
                result = conn.execute(text("""
                    SELECT COUNT(*) 
                    FROM information_schema.tables 
                    WHERE table_schema = 'public'
                    AND table_name IN ('accounts', 'account_logs', 'session_histories', 'system_configs')
                """))
                
                table_count = result.fetchone()[0]
                health['tables_exist'] = (table_count == 4)
            
            # コネクションプール情報
            pool = db._engine.pool
            health['connection_pool'] = {
                'size': pool.size(),
                'checked_in': pool.checkedin(),
                'overflow': pool.overflow(),
            }
        
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        health['error'] = str(e)
    
    return health

