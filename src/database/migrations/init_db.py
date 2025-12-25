"""
データベース初期化スクリプト

このモジュールはデータベースの初期化と初期データの投入を行います。
"""

from src.database.connection import db
from src.database.models import Account, SystemConfig
from src.database.encryption import encrypt_password
from src.core.logger import logger


def initialize_database():
    """
    データベースを初期化
    
    - 全テーブルを作成
    - 初期データを投入
    """
    logger.info("Starting database initialization...")
    
    try:
        # テーブル作成
        db.create_all_tables()
        logger.info("All tables created successfully")
        
        # 初期データ投入
        insert_default_data()
        logger.info("Default data inserted successfully")
        
        logger.info("Database initialization completed successfully")
        return True
        
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        raise


def insert_default_data():
    """
    初期データを投入
    
    - システム設定のデフォルト値
    - テストアカウント（環境変数で制御）
    """
    logger.info("Inserting default data...")
    
    try:
        with db.get_session() as session:
            # システム設定が既に存在するかチェック
            existing_configs = session.query(SystemConfig).count()
            
            if existing_configs == 0:
                logger.info("Inserting default system configs...")
                
                default_configs = [
                    {
                        'key': 'schedule_update_enabled',
                        'value': True,
                        'description': 'スケジュール自動更新の有効/無効',
                        'is_system': True
                    },
                    {
                        'key': 'wait_reception_enabled',
                        'value': True,
                        'description': '待機接客自動設定の有効/無効',
                        'is_system': True
                    },
                    {
                        'key': 'max_concurrent_accounts',
                        'value': 10,
                        'description': '最大並列処理数',
                        'is_system': True
                    },
                    {
                        'key': 'session_check_interval',
                        'value': 5,
                        'description': 'セッションチェック間隔（秒）',
                        'is_system': True
                    },
                    {
                        'key': 'max_retry_count',
                        'value': 3,
                        'description': '最大リトライ回数',
                        'is_system': True
                    },
                    {
                        'key': 'min_attendance_cast',
                        'value': 3,
                        'description': '最小出勤キャスト数',
                        'is_system': True
                    },
                    {
                        'key': 'clock_out_buffer_minutes',
                        'value': 10,
                        'description': '退勤時刻バッファ（分）',
                        'is_system': True
                    },
                    {
                        'key': 'error_notification_enabled',
                        'value': True,
                        'description': 'エラー通知の有効/無効',
                        'is_system': False
                    },
                ]
                
                for config_data in default_configs:
                    config = SystemConfig(**config_data)
                    session.add(config)
                
                session.flush()
                logger.info(f"Inserted {len(default_configs)} default system configs")
            else:
                logger.info(f"System configs already exist ({existing_configs} records)")
            
            # テストアカウント投入（オプション）
            insert_test_account_if_needed(session)
            
    except Exception as e:
        logger.error(f"Error inserting default data: {e}")
        raise


def insert_test_account_if_needed(session):
    """
    テストアカウントを投入（既に存在しない場合のみ）
    
    Args:
        session: データベースセッション
    """
    test_username = "szo22_25794"
    
    # 既に存在するかチェック
    existing_account = session.query(Account).filter_by(username=test_username).first()
    
    if existing_account:
        logger.info(f"Test account already exists: {test_username}")
        return
    
    logger.info(f"Inserting test account: {test_username}")
    
    try:
        # テストアカウント作成
        test_account = Account(
            username=test_username,
            password_encrypted=encrypt_password("s89ynkXR52"),
            store_name="テスト店舗",
            is_active=True,
            status='IDLE'
        )
        
        session.add(test_account)
        session.flush()
        
        logger.info(f"Test account created successfully: {test_username}")
        
    except Exception as e:
        logger.error(f"Error creating test account: {e}")
        raise


def create_sample_accounts(count: int = 10):
    """
    サンプルアカウントを作成（開発・テスト用）
    
    Args:
        count: 作成するアカウント数
    """
    logger.info(f"Creating {count} sample accounts...")
    
    try:
        with db.get_session() as session:
            for i in range(count):
                username = f"test_account_{i+1:03d}"
                
                # 既に存在するかチェック
                existing = session.query(Account).filter_by(username=username).first()
                if existing:
                    logger.debug(f"Account already exists: {username}")
                    continue
                
                account = Account(
                    username=username,
                    password_encrypted=encrypt_password(f"password{i+1}"),
                    store_name=f"テスト店舗{i+1}",
                    is_active=True,
                    status='IDLE'
                )
                
                session.add(account)
            
            session.flush()
            logger.info(f"Sample accounts created successfully")
            
    except Exception as e:
        logger.error(f"Error creating sample accounts: {e}")
        raise


def reset_database():
    """
    データベースをリセット（全データ削除＆再作成）
    
    警告: 全データが削除されます
    """
    logger.warning("Resetting database... ALL DATA WILL BE LOST!")
    
    try:
        # 全テーブル削除
        db.drop_all_tables()
        logger.info("All tables dropped")
        
        # 再初期化
        initialize_database()
        logger.info("Database reset completed")
        
    except Exception as e:
        logger.error(f"Error resetting database: {e}")
        raise


if __name__ == '__main__':
    """スクリプトとして実行した場合"""
    import sys
    
    if len(sys.argv) > 1:
        command = sys.argv[1]
        
        if command == 'init':
            # 初期化
            initialize_database()
            print("✅ Database initialized successfully")
            
        elif command == 'reset':
            # リセット
            confirm = input("⚠️  This will DELETE ALL DATA. Continue? (yes/no): ")
            if confirm.lower() == 'yes':
                reset_database()
                print("✅ Database reset successfully")
            else:
                print("❌ Reset cancelled")
                
        elif command == 'sample':
            # サンプルアカウント作成
            count = int(sys.argv[2]) if len(sys.argv) > 2 else 10
            create_sample_accounts(count)
            print(f"✅ Created {count} sample accounts")
            
        else:
            print(f"Unknown command: {command}")
            print("Usage: python init_db.py [init|reset|sample]")
    else:
        print("Usage: python init_db.py [init|reset|sample]")

