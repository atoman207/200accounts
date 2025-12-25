# Milestone 2: Quick Start Guide 🚀

**Status**: ✅ All 4 components implemented  
**Date**: December 25, 2024  
**Total Code**: 25+ files, ~6,500 lines

---

## 📋 What's Been Built

### ✅ 4 Major Components

1. **Account Management Database** - 200アカウントの管理・暗号化・ログ記録
2. **Log Infrastructure** - カラーログ・JSON形式・統計・異常検知
3. **Browser Automation** - Playwright自動ログイン・URL判別・クラッシュ検知
4. **Conflict Detection & Queue** - セッション競合検知・並列10アカウント処理

詳細は `docs/milestone2/IMPLEMENTATION_COMPLETE.md` を参照

---

## 🚀 Quick Start

### Step 1: 環境設定

```bash
# 1. 依存パッケージがインストール済みか確認
pip list | grep -E "playwright|sqlalchemy|cryptography|colorlog"

# 2. Playwrightブラウザをインストール（まだの場合）
playwright install chromium

# 3. 暗号化キーを生成
python src/database/encryption.py
```

**出力例:**
```
Generating new encryption key...

Add this line to your .env file:
ENCRYPTION_KEY=aBcD1234EfGh5678IjKl9012MnOp3456==

Keep this key secret and never commit it to version control!
```

### Step 2: .env ファイル作成

プロジェクトルートに `.env` ファイルを作成:

```env
# データベース
DATABASE_URL=sqlite:///database/accounts.db

# 暗号化キー（Step 1で生成したキーを設定）
ENCRYPTION_KEY=aBcD1234EfGh5678IjKl9012MnOp3456==

# ブラウザ設定
BROWSER_HEADLESS=true
BROWSER_TIMEOUT=30000

# ログ設定
LOG_LEVEL=INFO

# 並列処理
MAX_CONCURRENT_ACCOUNTS=10

# セッション管理
SESSION_CHECK_INTERVAL=5
MANUAL_OPERATION_DETECTION_WINDOW=30
```

### Step 3: データベース初期化

```bash
# データベースを初期化（テーブル作成・初期データ投入）
python src/database/migrations/init_db.py init
```

**出力例:**
```
INFO - Creating all database tables...
INFO - All tables created successfully
INFO - Inserting default system configs...
INFO - Test account created successfully: szo22_25794
✅ Database initialized successfully
```

### Step 4: 基本テスト実行

```bash
# 全コンポーネントの基本動作をテスト
python tests/test_milestone2_basic.py
```

**期待される出力:**
```
=============================================================
MILESTONE 2: RUNNING ALL COMPONENT TESTS
=============================================================

Test 1: Database Component
✅ Password encryption: OK
✅ Account creation: OK
✅ Database Component: ALL TESTS PASSED

Test 2: Logging Component
✅ LogContext: OK
✅ Formatters: OK
✅ Logging Component: ALL TESTS PASSED

Test 3: Browser Automation Component
✅ BrowserManager initialization: OK
✅ Page creation: OK
✅ Page navigation: OK
✅ Browser Automation Component: ALL TESTS PASSED

Test 4: Conflict Detection Component
✅ ConflictDetector initialization: OK
✅ Detector initialization: OK
✅ Conflict detection: OK
✅ Conflict Detection Component: ALL TESTS PASSED

Test 5: Queue Scheduler Component
✅ AccountQueue: OK
✅ QueueScheduler: OK
✅ Queue Scheduler Component: ALL TESTS PASSED

=============================================================
TEST SUMMARY
=============================================================
Database                 : ✅ PASSED
Logging                  : ✅ PASSED
Browser Automation       : ✅ PASSED
Conflict Detection       : ✅ PASSED
Queue Scheduler          : ✅ PASSED
=============================================================
🎉 ALL TESTS PASSED! Milestone 2 components are ready!
=============================================================
```

---

## 📖 Usage Examples

### Example 1: データベース操作

```python
from src.database import db, encrypt_password
from src.database.repositories.account import AccountRepository
from src.database.models import Account

# アカウント作成
with db.get_session() as session:
    repo = AccountRepository(session)
    
    account = repo.create(
        username="new_user",
        password_encrypted=encrypt_password("password123"),
        store_name="新規店舗",
        is_active=True
    )
    
    print(f"Created account: {account.username}")

# アカウント検索
with db.get_session() as session:
    repo = AccountRepository(session)
    
    # 有効なアカウントを全取得
    active_accounts = repo.get_active_accounts()
    
    # IDLEステータスのアカウントを取得
    idle_accounts = repo.get_idle_accounts(limit=10)
    
    print(f"Active accounts: {len(active_accounts)}")
    print(f"Idle accounts: {len(idle_accounts)}")
```

### Example 2: ブラウザ自動化

```python
import asyncio
from src.automation import BrowserManager, LoginManager

async def auto_login_example():
    """自動ログインの例"""
    
    # ブラウザ起動
    async with BrowserManager(headless=False) as browser:
        
        # ページ作成
        page = await browser.new_page(context_id="account_123")
        
        # ログインマネージャー作成
        login_mgr = LoginManager(browser)
        
        # 自動ログイン（URL自動判別付き）
        success, login_url = await login_mgr.login(
            page=page,
            username="szo22_25794",
            password="s89ynkXR52"
        )
        
        if success:
            print(f"✅ Login successful!")
            print(f"Used URL: {login_url}")
            
            # セッション保存（次回高速化）
            await browser.save_context_state(
                context_id="account_123",
                storage_path="accounts_data/account_123_session.json"
            )
        else:
            print(f"❌ Login failed")

# 実行
asyncio.run(auto_login_example())
```

### Example 3: 競合検知

```python
import asyncio
from src.automation import BrowserManager
from src.session import create_conflict_detector

async def conflict_detection_example():
    """競合検知の例"""
    
    async with BrowserManager() as browser:
        page = await browser.new_page()
        await page.goto('https://shinchakun.net/')
        
        # 競合検知器を作成
        detector = create_conflict_detector(page, "account_123")
        
        # 初期化
        await detector.initialize()
        
        # 競合検知ループ
        for i in range(5):
            await asyncio.sleep(5)  # 5秒待機
            
            result = await detector.detect_conflict()
            
            if result['conflict_detected']:
                print(f"⚠️  Conflict detected!")
                print(f"Detection types: {result['detection_types']}")
                print(f"Confidence: {result['confidence_score']:.2%}")
                
                # 手動操作中の場合、処理をスキップ
                if await detector.is_in_manual_operation():
                    print("🚫 Skipping automatic processing...")
                    break
            else:
                print(f"✅ No conflict (check {i+1}/5)")

asyncio.run(conflict_detection_example())
```

### Example 4: キュー並列処理

```python
import asyncio
from src.scheduler import QueueScheduler
from src.database import db
from src.database.repositories.account import AccountRepository

# タスク実行関数
async def process_account_task(queue_item):
    """
    各アカウントの処理を実行
    
    Args:
        queue_item: AccountQueueItem
    
    Returns:
        dict: {'success': bool, 'skipped': bool, 'error': str}
    """
    print(f"Processing account: {queue_item.username}")
    
    # ここに実際の処理を書く
    # 例: スケジュール更新、待機接客設定など
    
    await asyncio.sleep(2)  # 処理のシミュレーション
    
    return {'success': True}

async def parallel_processing_example():
    """並列処理の例"""
    
    # データベースからアカウントを取得
    with db.get_session() as session:
        repo = AccountRepository(session)
        accounts = repo.get_idle_accounts(limit=20)
    
    # アカウントリストを作成
    account_list = [
        {
            'account_id': str(acc.id),
            'username': acc.username,
            'priority': 0
        }
        for acc in accounts
    ]
    
    # スケジューラー作成
    scheduler = QueueScheduler(
        task_executor=process_account_task,
        max_concurrent=10,  # 最大10並列
        max_retry=3
    )
    
    # アカウントを追加
    await scheduler.add_accounts(account_list)
    
    # 実行
    print(f"Starting parallel processing of {len(account_list)} accounts...")
    await scheduler.run()
    
    # 統計表示
    stats = scheduler.get_statistics()
    print(f"\n統計情報:")
    print(f"  完了: {stats['completed']}")
    print(f"  失敗: {stats['failed']}")
    print(f"  スキップ: {stats['skipped']}")
    print(f"  成功率: {stats['success_rate']:.2%}")
    print(f"  平均実行時間: {stats['avg_execution_time']:.2f}秒")

asyncio.run(parallel_processing_example())
```

---

## 🔧 Troubleshooting

### 問題1: `ModuleNotFoundError: No module named 'playwright'`

**解決策:**
```bash
pip install playwright>=1.40.0
playwright install chromium
```

### 問題2: `ENCRYPTION_KEY is not set`

**解決策:**
```bash
# 1. キーを生成
python src/database/encryption.py

# 2. 出力されたキーを .env に追加
# ENCRYPTION_KEY=<生成されたキー>
```

### 問題3: `Database connection failed`

**解決策:**
```bash
# データベースディレクトリを作成
mkdir -p database

# データベースを初期化
python src/database/migrations/init_db.py init
```

### 問題4: `Browser launch failed`

**解決策:**
```bash
# Playwrightブラウザを再インストール
playwright install --force chromium
```

---

## 📁 Project Structure

```
E:\My project\200account\200 account automation\
├── .env                           # 環境変数設定（作成必要）
├── config/
│   └── config.py                  # 設定管理
├── src/
│   ├── database/                  # Component 1: Database
│   ├── core/                      # Component 2: Logging
│   ├── automation/                # Component 3: Browser
│   ├── session/                   # Component 4a: Conflict
│   └── scheduler/                 # Component 4b: Queue
├── docs/
│   └── milestone2/
│       └── IMPLEMENTATION_COMPLETE.md  # 実装完了レポート
├── tests/
│   └── test_milestone2_basic.py   # 基本テスト
├── database/                      # SQLiteデータベース（自動作成）
├── logs/                          # ログファイル（自動作成）
└── accounts_data/                 # セッションデータ（作成推奨）
```

---

## ✅ Next Steps

1. **テスト実行**: `python tests/test_milestone2_basic.py`
2. **テストアカウントでログイン確認**: Example 2を実行
3. **200アカウント登録**: CSVインポート機能を追加
4. **Milestone 3へ進む**: スケジュール自動更新の実装

---

## 📞 Support

実装中の質問や問題があれば随時対応します。

**重要事項:**
- `.env` ファイルは `.gitignore` に追加してください
- `ENCRYPTION_KEY` は絶対に共有・コミットしないでください
- 本番環境では `BROWSER_HEADLESS=true` に設定してください

---

**🎉 Milestone 2の基盤実装が完了しました！**

