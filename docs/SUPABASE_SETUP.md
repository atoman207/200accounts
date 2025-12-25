# Supabase Database Setup Guide

## 📋 Overview

This guide will help you set up the Supabase PostgreSQL database for the 200 Accounts Automation System.

---

## ✅ Prerequisites

1. **Supabase Account**: Sign up at https://supabase.com/
2. **Python Packages**: Install required dependencies
   ```bash
   pip install -r requirements.txt
   ```

---

## 🔧 Step-by-Step Setup

### **Step 1: Create Supabase Project**

1. Go to https://supabase.com/
2. Sign up / Log in
3. Click **"New Project"**
4. Enter project details:
   - **Project name**: `200accounts-automation`
   - **Database password**: `Legendary123!@#qwe` (or your own)
   - **Region**: Choose closest to you
5. Wait for project creation (2-3 minutes)

### **Step 2: Get Connection Information**

Your Supabase credentials are already configured in `config/config.py`:

```
Project URL: https://rouefzymiarftzhedplq.supabase.co
Database URL: postgresql://postgres:Legendary123!@#qwe@db.rouefzymiarftzhedplq.supabase.co:5432/postgres
```

### **Step 3: Run SQL Schema**

1. In Supabase dashboard, go to **SQL Editor**
2. Click **"New Query"**
3. Open `docs/supabase_schema.sql` in your project
4. Copy the entire file content
5. Paste into Supabase SQL Editor
6. Click **"Run"** (or press `Ctrl+Enter`)
7. Verify: You should see **"Success. No rows returned"**

**Expected Output:**
- ✅ 4 tables created: `accounts`, `account_logs`, `session_histories`, `system_configs`
- ✅ Indexes created
- ✅ Triggers created
- ✅ Views created
- ✅ Default system configs inserted

### **Step 4: Verify Tables**

1. Go to **Table Editor** in Supabase dashboard
2. You should see 4 tables:
   - ✅ `accounts` (empty, ready for 200 accounts)
   - ✅ `account_logs` (empty)
   - ✅ `session_histories` (empty)
   - ✅ `system_configs` (6 default configs)

### **Step 5: Test Connection**

Run the connection test script:

```bash
python test_supabase_connection.py
```

**Expected Output:**
```
============================================================
SUPABASE CONNECTION TEST
============================================================
TEST 1: Basic Connection
============================================================
✅ Connection successful!

TEST 2: Query Execution
============================================================
✅ Connected to database: postgres
✅ Connected as user: postgres
✅ PostgreSQL version: PostgreSQL 15.1...

TEST 3: Table Existence Check
============================================================
✅ Found 4 tables:
   - accounts
   - account_logs
   - session_histories
   - system_configs

✅ All required tables exist!

TEST 4: Health Check
============================================================
Connected:        True
Tables Exist:     True
Pool Size:        10
Checked In:       0
Overflow:         0

============================================================
TEST SUMMARY
============================================================
Basic Connection................................... ✅ PASSED
Query Execution................................... ✅ PASSED
Table Existence................................... ✅ PASSED
Health Check...................................... ✅ PASSED
============================================================
🎉 ALL TESTS PASSED!
✅ Supabase connection is working correctly!
============================================================
```

### **Step 6: Initialize Database**

Run the initialization script to insert default data:

```bash
python src/database/migrations/init_db.py init
```

**Expected Output:**
```
============================================================
DATABASE INITIALIZATION
============================================================
Step 1: Testing database connection...
✅ Connection successful

Step 2: Checking database tables...
✅ All required tables exist: ['accounts', 'account_logs', 'session_histories', 'system_configs']

Step 3: Inserting default data...
Inserting default system configurations...
✅ Configs inserted: 0, skipped: 6

============================================================
✅ DATABASE INITIALIZATION COMPLETE
============================================================
```

---

## 🔑 Configuration

### **Environment Variables**

The database connection is configured in `config/config.py`:

```python
SUPABASE_URL = "https://rouefzymiarftzhedplq.supabase.co"
DATABASE_URL = "postgresql://postgres:Legendary123!@#qwe@db.rouefzymiarftzhedplq.supabase.co:5432/postgres"
DB_POOL_SIZE = 10
DB_MAX_OVERFLOW = 20
DB_POOL_TIMEOUT = 30
```

### **Encryption Key**

Generate an encryption key for password encryption:

```bash
python src/database/encryption.py generate
```

**Output:**
```
============================================================
ENCRYPTION KEY GENERATED
============================================================

Add this to your .env file:

ENCRYPTION_KEY=your-generated-key-here

============================================================
```

Add the key to your `.env` file:
```env
ENCRYPTION_KEY=your-generated-key-here
```

---

## 📊 Database Schema

### **Tables**

1. **accounts** - Main account information (200 accounts)
2. **account_logs** - Operation history logs
3. **session_histories** - Session conflict detection logs
4. **system_configs** - System configuration settings

### **Views**

1. **active_accounts** - All active accounts
2. **recent_logs** - Last 1000 operation logs
3. **account_statistics** - Account operation statistics

---

## 🧪 Testing

### **Test Connection**
```bash
python test_supabase_connection.py
```

### **Test Database Health**
```bash
python src/database/migrations/init_db.py test
```

### **Create Sample Accounts** (Development)
```bash
python src/database/migrations/init_db.py sample --count 10
```

---

## 💻 Usage Examples

### **1. Create Account**

```python
from src.database import db
from src.database.repositories.account import AccountRepository

with db.get_session() as session:
    repo = AccountRepository(session)
    
    account = repo.create_account(
        username="test_user",
        password="password123",
        store_name="テスト店舗",
        is_active=True
    )
    
    print(f"Created: {account.username} (ID: {account.id})")
```

### **2. Get Accounts**

```python
from src.database import db
from src.database.repositories.account import AccountRepository

with db.get_session() as session:
    repo = AccountRepository(session)
    
    # Get idle accounts
    idle_accounts = repo.get_idle_accounts(limit=10)
    
    for account in idle_accounts:
        print(f"{account.username}: {account.status}")
```

### **3. Create Log**

```python
from src.database import db
from src.database.repositories.log import AccountLogRepository
from src.database.models import ActionType, LogStatus

with db.get_session() as session:
    log_repo = AccountLogRepository(session)
    
    log_repo.create_log(
        account_id=account.id,
        action_type=ActionType.LOGIN,
        status=LogStatus.SUCCESS,
        message="ログイン成功",
        execution_time=1.234
    )
```

---

## 🔒 Security

### **Row Level Security (RLS)**

For production, enable Row Level Security in Supabase:

1. Go to **SQL Editor**
2. Run:
```sql
ALTER TABLE accounts ENABLE ROW LEVEL SECURITY;
ALTER TABLE account_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE session_histories ENABLE ROW LEVEL SECURITY;
ALTER TABLE system_configs ENABLE ROW LEVEL SECURITY;
```

### **Password Encryption**

All passwords are encrypted using AES-256-GCM (Fernet) before storage.

**Never store plain text passwords!**

---

## 🐛 Troubleshooting

### **Connection Failed**

1. Check your database password in `config/config.py`
2. Verify Supabase project is active
3. Check network connectivity

### **Tables Not Found**

1. Run the SQL schema in Supabase SQL Editor
2. Verify tables in Table Editor
3. Check table names match exactly

### **Import Errors**

1. Install dependencies: `pip install -r requirements.txt`
2. Verify Python version: `python --version` (3.14+)
3. Check virtual environment is activated

---

## 📚 Additional Resources

- **Supabase Docs**: https://supabase.com/docs
- **SQLAlchemy Docs**: https://docs.sqlalchemy.org/
- **PostgreSQL Docs**: https://www.postgresql.org/docs/

---

## ✅ Verification Checklist

- [ ] Supabase project created
- [ ] SQL schema executed successfully
- [ ] All 4 tables exist
- [ ] Connection test passes
- [ ] Database initialization completes
- [ ] Encryption key generated and added to `.env`
- [ ] Sample accounts can be created (optional)

---

**Setup Complete!** 🎉

Your Supabase database is now ready for 200 accounts automation!

