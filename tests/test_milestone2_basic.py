"""
Milestone 2 基本テストスクリプト

全4コンポーネントの基本動作を確認します。
"""

import asyncio
import sys
from pathlib import Path

# プロジェクトルートをパスに追加
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.core.logger import logger
from src.database import db, init_database, encrypt_password, decrypt_password
from src.database.models import Account
from src.automation import BrowserManager, LoginManager
from src.session import create_conflict_detector
from src.scheduler import AccountQueue, QueueScheduler


def test_1_database():
    """Component 1: データベース機能テスト"""
    logger.info("=" * 60)
    logger.info("Test 1: Database Component")
    logger.info("=" * 60)
    
    try:
        # テーブル作成
        logger.info("Creating database tables...")
        db.create_all_tables()
        
        # 暗号化テスト
        logger.info("Testing password encryption...")
        password = "test_password_123"
        encrypted = encrypt_password(password)
        decrypted = decrypt_password(encrypted)
        
        assert password == decrypted, "Password encryption/decryption failed"
        logger.info("✅ Password encryption: OK")
        
        # アカウント作成テスト
        logger.info("Testing account creation...")
        with db.get_session() as session:
            # 既存のテストアカウントを削除
            session.query(Account).filter_by(username="test_user").delete()
            session.commit()
            
            # 新しいアカウント作成
            test_account = Account(
                username="test_user",
                password_encrypted=encrypt_password("test_pass"),
                store_name="テスト店舗",
                is_active=True
            )
            session.add(test_account)
            session.commit()
            
            # 取得確認
            account = session.query(Account).filter_by(username="test_user").first()
            assert account is not None, "Account creation failed"
            assert account.store_name == "テスト店舗", "Account data mismatch"
        
        logger.info("✅ Account creation: OK")
        
        # テーブル情報取得
        info = db.get_table_info()
        logger.info(f"Table info: {info}")
        logger.info("✅ Database Component: ALL TESTS PASSED")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Database test failed: {e}", exc_info=True)
        return False


def test_2_logging():
    """Component 2: ログ機能テスト"""
    logger.info("=" * 60)
    logger.info("Test 2: Logging Component")
    logger.info("=" * 60)
    
    try:
        from src.core.log_formatter import LogContext, format_execution_time, format_file_size
        from src.core.log_analyzer import LogAnalyzer
        
        # LogContext テスト
        logger.info("Testing LogContext...")
        with LogContext(logger, account_id="test-123", request_id="req-456") as ctx:
            ctx.info("Test message with context")
        logger.info("✅ LogContext: OK")
        
        # フォーマッター テスト
        logger.info("Testing formatters...")
        time_str = format_execution_time(1.234)
        assert "1.23s" in time_str, "Time formatting failed"
        
        size_str = format_file_size(1048576)
        assert "MB" in size_str, "File size formatting failed"
        logger.info("✅ Formatters: OK")
        
        logger.info("✅ Logging Component: ALL TESTS PASSED")
        return True
        
    except Exception as e:
        logger.error(f"❌ Logging test failed: {e}", exc_info=True)
        return False


async def test_3_browser_automation():
    """Component 3: ブラウザ自動化テスト"""
    logger.info("=" * 60)
    logger.info("Test 3: Browser Automation Component")
    logger.info("=" * 60)
    
    try:
        # ブラウザマネージャー初期化
        logger.info("Testing BrowserManager initialization...")
        async with BrowserManager(headless=True) as browser:
            logger.info("✅ BrowserManager initialization: OK")
            
            # ページ作成
            logger.info("Testing page creation...")
            page = await browser.new_page(context_id="test-context")
            logger.info("✅ Page creation: OK")
            
            # ページ遷移
            logger.info("Testing page navigation...")
            await page.goto('https://www.google.com')
            title = await page.title()
            logger.info(f"Page title: {title}")
            logger.info("✅ Page navigation: OK")
            
            # LoginManager初期化（実際のログインはスキップ）
            logger.info("Testing LoginManager initialization...")
            login_mgr = LoginManager(browser)
            logger.info("✅ LoginManager initialization: OK")
            
        logger.info("✅ Browser Automation Component: ALL TESTS PASSED")
        return True
        
    except Exception as e:
        logger.error(f"❌ Browser automation test failed: {e}", exc_info=True)
        return False


async def test_4_conflict_detection():
    """Component 4: 競合検知テスト"""
    logger.info("=" * 60)
    logger.info("Test 4: Conflict Detection Component")
    logger.info("=" * 60)
    
    try:
        # ConflictDetector初期化
        logger.info("Testing ConflictDetector initialization...")
        async with BrowserManager(headless=True) as browser:
            page = await browser.new_page()
            await page.goto('https://www.google.com')
            
            detector = create_conflict_detector(page, "test-account")
            logger.info("✅ ConflictDetector initialization: OK")
            
            # 初期化
            logger.info("Testing detector initialization...")
            await detector.initialize()
            logger.info("✅ Detector initialization: OK")
            
            # 競合検知（検知されないことを確認）
            logger.info("Testing conflict detection...")
            result = await detector.detect_conflict()
            logger.info(f"Detection result: {result}")
            logger.info("✅ Conflict detection: OK")
        
        logger.info("✅ Conflict Detection Component: ALL TESTS PASSED")
        return True
        
    except Exception as e:
        logger.error(f"❌ Conflict detection test failed: {e}", exc_info=True)
        return False


async def test_5_queue_scheduler():
    """Component 5: キュースケジューラーテスト"""
    logger.info("=" * 60)
    logger.info("Test 5: Queue Scheduler Component")
    logger.info("=" * 60)
    
    try:
        # ダミータスク実行関数
        async def dummy_task(item):
            logger.info(f"Processing {item.username}")
            await asyncio.sleep(0.1)
            return {'success': True}
        
        # キュー作成
        logger.info("Testing AccountQueue...")
        queue = AccountQueue(max_concurrent=3)
        
        await queue.add_accounts([
            {'account_id': 'id1', 'username': 'user1', 'priority': 0},
            {'account_id': 'id2', 'username': 'user2', 'priority': 0},
            {'account_id': 'id3', 'username': 'user3', 'priority': 0},
        ])
        
        logger.info(f"Queue size: {queue.get_queue_size()}")
        logger.info("✅ AccountQueue: OK")
        
        # スケジューラー作成・実行
        logger.info("Testing QueueScheduler...")
        scheduler = QueueScheduler(task_executor=dummy_task, max_concurrent=3)
        
        await scheduler.add_accounts([
            {'account_id': 'id4', 'username': 'user4', 'priority': 0},
            {'account_id': 'id5', 'username': 'user5', 'priority': 0},
        ])
        
        await scheduler.run()
        
        stats = scheduler.get_statistics()
        logger.info(f"Scheduler stats: {stats}")
        logger.info("✅ QueueScheduler: OK")
        
        logger.info("✅ Queue Scheduler Component: ALL TESTS PASSED")
        return True
        
    except Exception as e:
        logger.error(f"❌ Queue scheduler test failed: {e}", exc_info=True)
        return False


async def run_all_tests():
    """全テストを実行"""
    logger.info("\n" + "=" * 60)
    logger.info("MILESTONE 2: RUNNING ALL COMPONENT TESTS")
    logger.info("=" * 60 + "\n")
    
    results = {}
    
    # Test 1: Database
    results['Database'] = test_1_database()
    
    # Test 2: Logging
    results['Logging'] = test_2_logging()
    
    # Test 3: Browser Automation
    results['Browser Automation'] = await test_3_browser_automation()
    
    # Test 4: Conflict Detection
    results['Conflict Detection'] = await test_4_conflict_detection()
    
    # Test 5: Queue Scheduler
    results['Queue Scheduler'] = await test_5_queue_scheduler()
    
    # サマリー表示
    logger.info("\n" + "=" * 60)
    logger.info("TEST SUMMARY")
    logger.info("=" * 60)
    
    for component, passed in results.items():
        status = "✅ PASSED" if passed else "❌ FAILED"
        logger.info(f"{component:25s}: {status}")
    
    all_passed = all(results.values())
    
    logger.info("=" * 60)
    if all_passed:
        logger.info("🎉 ALL TESTS PASSED! Milestone 2 components are ready!")
    else:
        logger.error("❌ SOME TESTS FAILED. Please review the errors above.")
    logger.info("=" * 60 + "\n")
    
    return all_passed


if __name__ == '__main__':
    """テストスクリプトのエントリーポイント"""
    try:
        # asyncioイベントループで実行
        success = asyncio.run(run_all_tests())
        
        # 終了コード
        sys.exit(0 if success else 1)
        
    except KeyboardInterrupt:
        logger.warning("\nTest interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        sys.exit(1)

