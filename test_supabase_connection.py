"""
Test Supabase Connection

Supabaseデータベース接続をテストします
"""
from src.database.connection import db, test_connection, check_database_health, init_database
from src.database.models import Account, SystemConfig
from sqlalchemy import text

def test_basic_connection():
    """基本的な接続テスト"""
    print("\n" + "=" * 60)
    print("TEST 1: Basic Connection")
    print("=" * 60)
    
    if test_connection():
        print("[OK] Connection successful!")
        return True
    else:
        print("[FAIL] Connection failed!")
        return False

def test_query():
    """クエリ実行テスト"""
    print("\n" + "=" * 60)
    print("TEST 2: Query Execution")
    print("=" * 60)
    
    try:
        with db.get_session() as session:
            result = session.execute(text("""
                SELECT 
                    current_database() as database,
                    current_user as user,
                    version() as version
            """))
            row = result.fetchone()
            
            print(f"[OK] Connected to database: {row[0]}")
            print(f"[OK] Connected as user: {row[1]}")
            print(f"[OK] PostgreSQL version: {row[2][:80]}...")
            return True
            
    except Exception as e:
        print(f"[FAIL] Query failed: {e}")
        return False

def test_tables():
    """テーブル存在確認"""
    print("\n" + "=" * 60)
    print("TEST 3: Table Existence Check")
    print("=" * 60)
    
    try:
        with db.get_session() as session:
            result = session.execute(text("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public'
                ORDER BY table_name
            """))
            
            tables = [row[0] for row in result.fetchall()]
            
            print(f"[OK] Found {len(tables)} tables:")
            for table in tables:
                print(f"   - {table}")
            
            # 必須テーブルチェック
            required_tables = ['accounts', 'account_logs', 'session_histories', 'system_configs']
            missing_tables = [t for t in required_tables if t not in tables]
            
            if missing_tables:
                print(f"\n[WARNING] Missing tables: {missing_tables}")
                print("   -> Please run the SQL schema in Supabase SQL Editor!")
                return False
            else:
                print("\n[OK] All required tables exist!")
                return True
                
    except Exception as e:
        print(f"[FAIL] Table check failed: {e}")
        return False

def test_health_check():
    """ヘルスチェック"""
    print("\n" + "=" * 60)
    print("TEST 4: Health Check")
    print("=" * 60)
    
    health = check_database_health()
    
    print(f"Connected:        {health.get('connected', False)}")
    print(f"Tables Exist:     {health.get('tables_exist', False)}")
    
    if 'connection_pool' in health:
        pool = health['connection_pool']
        print(f"Pool Size:        {pool.get('size', 0)}")
        print(f"Checked In:      {pool.get('checked_in', 0)}")
        print(f"Overflow:        {pool.get('overflow', 0)}")
    
    if 'error' in health:
        print(f"Error:            {health['error']}")
        return False
    
    return health.get('connected', False) and health.get('tables_exist', False)

def main():
    """メインテスト実行"""
    print("=" * 60)
    print("SUPABASE CONNECTION TEST")
    print("=" * 60)
    
    results = []
    
    # Test 1: Basic connection
    results.append(("Basic Connection", test_basic_connection()))
    
    # Test 2: Query execution
    results.append(("Query Execution", test_query()))
    
    # Test 3: Table existence
    results.append(("Table Existence", test_tables()))
    
    # Test 4: Health check
    results.append(("Health Check", test_health_check()))
    
    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)
    
    for test_name, result in results:
        status = "[PASSED]" if result else "[FAILED]"
        print(f"{test_name:.<40} {status}")
    
    all_passed = all(result for _, result in results)
    
    print("=" * 60)
    if all_passed:
        print("[SUCCESS] ALL TESTS PASSED!")
        print("[OK] Supabase connection is working correctly!")
    else:
        print("[FAIL] SOME TESTS FAILED")
        print("[WARNING] Please check your configuration and database setup")
    print("=" * 60)
    
    return all_passed

if __name__ == "__main__":
    import sys
    success = main()
    sys.exit(0 if success else 1)

