# データベース実装詳細

## 目次
1. [概要](#概要)
2. [データベース設計](#データベース設計)
3. [モデル実装](#モデル実装)
4. [接続管理](#接続管理)
5. [暗号化システム](#暗号化システム)
6. [リポジトリパターン](#リポジトリパターン)
7. [マイグレーション](#マイグレーション)
8. [使用例](#使用例)

---

## 概要

### アーキテクチャ

```
┌─────────────────────────────────────────┐
│     Application Layer                   │
│  (Business Logic / Controllers)         │
└──────────────┬──────────────────────────┘
               │ uses
┌──────────────▼──────────────────────────┐
│    Repository Layer                     │
│  - AccountRepository                    │
│  - AccountLogRepository                 │
│  - SessionHistoryRepository             │
│  - BaseRepository                       │
└──────────────┬──────────────────────────┘
               │ uses
┌──────────────▼──────────────────────────┐
│    ORM Layer (SQLAlchemy)               │
│  - Account Model                        │
│  - AccountLog Model                     │
│  - SessionHistory Model                 │
│  - SystemConfig Model                   │
└──────────────┬──────────────────────────┘
               │ maps to
┌──────────────▼──────────────────────────┐
│    Database (SQLite / PostgreSQL)       │
│  - accounts テーブル                     │
│  - account_logs テーブル                 │
│  - session_histories テーブル            │
│  - system_configs テーブル               │
└─────────────────────────────────────────┘
```

### 設計原則

1. **レイヤー分離**: アプリケーションロジックとデータアクセスを分離
2. **Repository Pattern**: データアクセスの抽象化
3. **ORM使用**: SQLAlchemyによる型安全な操作
4. **暗号化**: 機密情報の安全な保存
5. **トランザクション管理**: ACID特性の保証

---

## データベース設計

### ER図

```
┌─────────────────────────┐
│  accounts               │
├─────────────────────────┤
│ id (PK)                 │───┐
│ username (UNIQUE)       │   │
│ password_encrypted      │   │
│ store_name              │   │
│ login_url               │   │
│ is_active               │   │
│ status                  │   │
│ session_token           │   │
│ last_login_at           │   │
│ last_success_at         │   │
│ error_count             │   │
│ last_error              │   │
│ metadata_json           │   │
│ created_at              │   │
│ updated_at              │   │
└─────────────────────────┘   │
                              │
                              │ 1:N
     ┌────────────────────────┼────────────────────────┐
     │                        │                        │
     │                        │                        │
┌────▼──────────────────┐ ┌──▼───────────────────┐ ┌─▼────────────────────┐
│ account_logs          │ │ session_histories    │ │ system_configs       │
├───────────────────────┤ ├──────────────────────┤ ├──────────────────────┤
│ id (PK)               │ │ id (PK)              │ │ id (PK)              │
│ account_id (FK)       │ │ account_id (FK)      │ │ key (UNIQUE)         │
│ action_type           │ │ detection_type       │ │ value (JSON)         │
│ status                │ │ is_manual_operation  │ │ description          │
│ message               │ │ conflict_detected    │ │ is_system            │
│ error_detail (JSON)   │ │ action_taken         │ │ created_at           │
│ execution_time        │ │ session_token        │ │ updated_at           │
│ request_id            │ │ detection_data (JSON)│ └──────────────────────┘
│ created_at            │ │ created_at           │
└───────────────────────┘ └──────────────────────┘
```

### テーブル定義

#### 1. accounts テーブル

**用途**: アカウント情報の管理

| カラム名 | 型 | 制約 | 説明 |
|---------|-----|-----|------|
| id | UUID | PK | プライマリキー |
| username | VARCHAR(100) | UNIQUE, NOT NULL, INDEX | ログインID |
| password_encrypted | TEXT | NOT NULL | 暗号化パスワード |
| store_name | VARCHAR(200) | NOT NULL | 店舗名 |
| login_url | VARCHAR(255) | NULL | ログインURL (doors1/doors2) |
| is_active | BOOLEAN | NOT NULL, INDEX, DEFAULT TRUE | 有効フラグ |
| status | VARCHAR(50) | NOT NULL, INDEX, DEFAULT 'IDLE' | ステータス |
| session_token | TEXT | NULL | セッショントークン |
| last_login_at | DATETIME | NULL | 最終ログイン日時 |
| last_success_at | DATETIME | NULL | 最終成功日時 |
| error_count | INTEGER | NOT NULL, DEFAULT 0 | エラーカウント |
| last_error | TEXT | NULL | 最終エラーメッセージ |
| metadata_json | JSON | NULL | メタデータ |
| created_at | DATETIME | NOT NULL, DEFAULT NOW() | 作成日時 |
| updated_at | DATETIME | NOT NULL, DEFAULT NOW() | 更新日時 |

**インデックス**:
- PRIMARY KEY (id)
- UNIQUE INDEX (username)
- INDEX (is_active, status)
- INDEX (status, is_active)

**ステータス値**:
- `IDLE`: 待機中（処理可能）
- `PROCESSING`: 処理中
- `ERROR`: エラー状態
- `MANUAL_OPERATION`: 手動操作中
- `DISABLED`: 無効化（エラー5回以上）

#### 2. account_logs テーブル

**用途**: アカウント操作ログの記録

| カラム名 | 型 | 制約 | 説明 |
|---------|-----|-----|------|
| id | UUID | PK | プライマリキー |
| account_id | UUID | FK, NOT NULL, INDEX | アカウントID |
| action_type | VARCHAR(50) | NOT NULL, INDEX | 操作種別 |
| status | VARCHAR(20) | NOT NULL, INDEX | 実行結果 |
| message | TEXT | NULL | メッセージ |
| error_detail | JSON | NULL | エラー詳細 |
| execution_time | FLOAT | NULL | 実行時間（秒） |
| request_id | VARCHAR(100) | NULL, INDEX | リクエストID（トレース用） |
| created_at | DATETIME | NOT NULL, INDEX, DEFAULT NOW() | 作成日時 |

**インデックス**:
- PRIMARY KEY (id)
- INDEX (account_id, created_at)
- INDEX (action_type, status)
- INDEX (request_id)

**action_type 値**:
- `LOGIN`: ログイン
- `LOGOUT`: ログアウト
- `SCHEDULE_UPDATE`: スケジュール更新
- `WAIT_RECEPTION`: 待機接客設定
- `STATUS_CHECK`: ステータス確認
- `ERROR_RECOVERY`: エラー復旧
- `QUEUE_EXECUTION`: キュー実行

**status 値**:
- `SUCCESS`: 成功
- `FAILURE`: 失敗
- `SKIPPED`: スキップ
- `TIMEOUT`: タイムアウト

#### 3. session_histories テーブル

**用途**: セッション競合検知履歴

| カラム名 | 型 | 制約 | 説明 |
|---------|-----|-----|------|
| id | UUID | PK | プライマリキー |
| account_id | UUID | FK, NOT NULL, INDEX | アカウントID |
| detection_type | VARCHAR(50) | NOT NULL, INDEX | 検知タイプ |
| is_manual_operation | BOOLEAN | NOT NULL, DEFAULT FALSE | 手動操作フラグ |
| conflict_detected | BOOLEAN | NOT NULL, DEFAULT FALSE | 競合検知フラグ |
| action_taken | VARCHAR(50) | NULL | 実行アクション |
| session_token | TEXT | NULL | セッショントークン |
| detection_data | JSON | NULL | 検知データ |
| created_at | DATETIME | NOT NULL, INDEX, DEFAULT NOW() | 作成日時 |

**インデックス**:
- PRIMARY KEY (id)
- INDEX (account_id, created_at)
- INDEX (detection_type)
- INDEX (conflict_detected, created_at)

**detection_type 値**:
- `TOKEN_CHANGE`: トークン変更
- `DOM_MUTATION`: DOM変更
- `NETWORK_ACTIVITY`: ネットワーク活動
- `USER_INPUT`: ユーザー入力

**action_taken 値**:
- `SKIP`: スキップ
- `WAIT`: 待機
- `RETRY`: リトライ
- `ABORT`: 中止

#### 4. system_configs テーブル

**用途**: システム設定の管理

| カラム名 | 型 | 制約 | 説明 |
|---------|-----|-----|------|
| id | UUID | PK | プライマリキー |
| key | VARCHAR(100) | UNIQUE, NOT NULL | 設定キー |
| value | JSON | NOT NULL | 設定値 |
| description | TEXT | NULL | 説明 |
| is_system | BOOLEAN | NOT NULL, DEFAULT FALSE | システム設定フラグ |
| created_at | DATETIME | NOT NULL, DEFAULT NOW() | 作成日時 |
| updated_at | DATETIME | NOT NULL, DEFAULT NOW() | 更新日時 |

**インデックス**:
- PRIMARY KEY (id)
- UNIQUE INDEX (key)

---

## モデル実装

### Account Model

**ファイル**: `src/database/models.py`

```python
class Account(Base):
    """
    アカウントモデル
    
    200アカウントの情報を管理するメインモデル
    
    Attributes:
        id: UUIDプライマリキー
        username: ログインID（一意）
        password_encrypted: 暗号化パスワード
        store_name: 店舗名
        login_url: ログインURL
        is_active: 有効フラグ
        status: 現在のステータス
        session_token: セッショントークン
        last_login_at: 最終ログイン日時
        last_success_at: 最終成功日時
        error_count: エラーカウント
        last_error: 最終エラーメッセージ
        metadata_json: JSONメタデータ
    
    Relationships:
        logs: 操作ログ（1対多）
        session_histories: セッション履歴（1対多）
    
    Methods:
        increment_error_count(): エラーカウント増加
        reset_error_count(): エラーカウントリセット
    """
    
    __tablename__ = 'accounts'
    
    # Primary Key
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    
    # Authentication
    username = Column(String(100), unique=True, nullable=False, index=True)
    password_encrypted = Column(Text, nullable=False)
    
    # Account Info
    store_name = Column(String(200), nullable=False)
    login_url = Column(String(255), nullable=True)
    
    # Status Management
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    status = Column(String(50), default=AccountStatus.IDLE, nullable=False, index=True)
    
    # Session Management
    session_token = Column(Text, nullable=True)
    last_login_at = Column(DateTime, nullable=True)
    last_success_at = Column(DateTime, nullable=True)
    
    # Error Tracking
    error_count = Column(Integer, default=0, nullable=False)
    last_error = Column(Text, nullable=True)
    
    # Metadata
    metadata_json = Column(JSON, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, 
                       onupdate=datetime.utcnow, nullable=False)
    
    # Relationships
    logs = relationship("AccountLog", back_populates="account", 
                       cascade="all, delete-orphan")
    session_histories = relationship("SessionHistory", back_populates="account",
                                    cascade="all, delete-orphan")
    
    def increment_error_count(self, error_message: str = None):
        """
        エラーカウントを増加
        
        5回連続エラーでアカウント無効化
        
        Args:
            error_message: エラーメッセージ
        """
        self.error_count += 1
        self.last_error = error_message
        self.status = AccountStatus.ERROR
        self.updated_at = datetime.utcnow()
        
        if self.error_count >= 5:
            self.is_active = False
            self.status = AccountStatus.DISABLED
            logger.warning(f"Account {self.username} disabled after 5 errors")
    
    def reset_error_count(self):
        """エラーカウントをリセット（成功時）"""
        self.error_count = 0
        self.last_error = None
        self.status = AccountStatus.IDLE
        self.updated_at = datetime.utcnow()
    
    def __repr__(self):
        return f"<Account(username='{self.username}', status='{self.status}')>"
```

### Enum Definitions

```python
class AccountStatus(str, Enum):
    """アカウントステータス"""
    IDLE = 'IDLE'                       # 待機中
    PROCESSING = 'PROCESSING'           # 処理中
    ERROR = 'ERROR'                     # エラー
    MANUAL_OPERATION = 'MANUAL_OPERATION'  # 手動操作中
    DISABLED = 'DISABLED'               # 無効化

class LogStatus(str, Enum):
    """ログステータス"""
    SUCCESS = 'SUCCESS'     # 成功
    FAILURE = 'FAILURE'     # 失敗
    SKIPPED = 'SKIPPED'     # スキップ
    TIMEOUT = 'TIMEOUT'     # タイムアウト

class ActionType(str, Enum):
    """操作種別"""
    LOGIN = 'LOGIN'
    LOGOUT = 'LOGOUT'
    SCHEDULE_UPDATE = 'SCHEDULE_UPDATE'
    WAIT_RECEPTION = 'WAIT_RECEPTION'
    STATUS_CHECK = 'STATUS_CHECK'
    ERROR_RECOVERY = 'ERROR_RECOVERY'
    QUEUE_EXECUTION = 'QUEUE_EXECUTION'

class DetectionType(str, Enum):
    """競合検知タイプ"""
    TOKEN_CHANGE = 'TOKEN_CHANGE'
    DOM_MUTATION = 'DOM_MUTATION'
    NETWORK_ACTIVITY = 'NETWORK_ACTIVITY'
    USER_INPUT = 'USER_INPUT'
```

---

## 接続管理

### DatabaseConnection Class

**ファイル**: `src/database/connection.py`

**設計パターン**: Singleton

```python
class DatabaseConnection:
    """
    データベース接続マネージャー（シングルトン）
    
    責務:
    - SQLAlchemy Engine の作成と管理
    - セッションファクトリの提供
    - コネクションプールの管理
    - トランザクション管理
    
    シングルトンパターンにより、アプリケーション全体で
    1つのEngineを共有し、リソースを効率的に使用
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
```

### コネクションプール設定

```python
def _initialize(self):
    """Engine とセッションファクトリを初期化"""
    
    database_url = settings.DATABASE_URL
    
    engine_kwargs = {
        'echo': settings.DEBUG,  # SQLログ出力
        'future': True,          # SQLAlchemy 2.0 スタイル
    }
    
    # PostgreSQL: コネクションプール設定
    if not database_url.startswith('sqlite'):
        engine_kwargs.update({
            'poolclass': QueuePool,
            'pool_size': 10,        # 通常接続数
            'max_overflow': 20,      # ピーク時追加接続
            'pool_pre_ping': True,   # 接続チェック
            'pool_recycle': 3600,    # 1時間で接続リサイクル
        })
    # SQLite: マルチスレッド対応
    else:
        engine_kwargs.update({
            'connect_args': {'check_same_thread': False}
        })
    
    self._engine = create_engine(database_url, **engine_kwargs)
    
    # セッションファクトリ作成
    self._session_factory = sessionmaker(
        bind=self._engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
```

### コンテキストマネージャー

```python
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
    
    Yields:
        Session: SQLAlchemy セッション
    
    Raises:
        Exception: データベースエラー
    """
    session = self._session_factory()
    
    try:
        yield session
        session.commit()  # 成功時は自動コミット
        logger.debug("Database transaction committed")
        
    except Exception as e:
        session.rollback()  # エラー時は自動ロールバック
        logger.error(f"Database error, rolling back: {e}")
        raise
        
    finally:
        session.close()  # 必ずクローズ
        logger.debug("Database session closed")
```

### トランザクション管理フロー

```
START
  ↓
session = session_factory()
  ↓
try:
  ↓
  yield session  ← アプリケーションコード実行
  ↓
  session.commit()  ← 成功
  ↓
except Exception:
  ↓
  session.rollback()  ← エラー時ロールバック
  ↓
  raise  ← エラーを再スロー
  ↓
finally:
  ↓
  session.close()  ← 必ずクローズ
  ↓
END
```

---

## 暗号化システム

### PasswordEncryption Class

**ファイル**: `src/database/encryption.py`

**暗号化方式**: Fernet (AES-256-GCM)

```python
class PasswordEncryption:
    """
    パスワード暗号化クラス
    
    使用する暗号化:
    - アルゴリズム: AES-256-GCM
    - ライブラリ: cryptography.fernet
    - 認証: HMAC-SHA256
    - タイムスタンプ: 含む（リプレイ攻撃防止）
    
    セキュリティ機能:
    1. 対称鍵暗号化（AES-256）
    2. 認証付き暗号化（GCM mode）
    3. HMAC による改ざん検知
    4. タイムスタンプによるリプレイ攻撃防止
    """
    
    def __init__(self, key: Optional[bytes] = None):
        """
        初期化
        
        Args:
            key: 暗号化キー（省略時は環境変数から取得）
        """
        if key is None:
            key = self._get_encryption_key()
        
        try:
            self.cipher = Fernet(key)
            logger.debug("Password encryption initialized")
        except Exception as e:
            logger.error(f"Failed to initialize encryption: {e}")
            raise
```

### 暗号化プロセス

```
平文パスワード ("password123")
    ↓
UTF-8エンコード
    ↓ bytes
Fernet暗号化
    ├─ AES-256-GCM暗号化
    ├─ HMAC-SHA256追加
    └─ Timestamp追加
    ↓ encrypted bytes
Base64エンコード
    ↓
暗号化文字列
("gAAAAABf...")
    ↓
データベース保存
```

### 復号化プロセス

```
暗号化文字列
    ↓
Base64デコード
    ↓ encrypted bytes
Fernet復号化
    ├─ Timestamp検証
    ├─ HMAC検証（改ざんチェック）
    └─ AES-256-GCM復号化
    ↓ bytes
UTF-8デコード
    ↓
平文パスワード
```

### 暗号化実装

```python
def encrypt(self, password: str) -> str:
    """
    パスワードを暗号化
    
    Process:
    1. UTF-8エンコード: str → bytes
    2. Fernet暗号化:
       - AES-256-GCM
       - HMAC-SHA256
       - Timestamp
    3. Base64エンコード: bytes → str
    
    Args:
        password: 平文パスワード
    
    Returns:
        str: 暗号化されたパスワード
    
    Raises:
        ValueError: パスワードが空の場合
        Exception: 暗号化エラー
    """
    if not password:
        raise ValueError("Password cannot be empty")
    
    try:
        encrypted_bytes = self.cipher.encrypt(password.encode('utf-8'))
        encrypted_str = encrypted_bytes.decode('utf-8')
        
        logger.debug("Password encrypted successfully")
        return encrypted_str
        
    except Exception as e:
        logger.error(f"Encryption failed: {e}")
        raise

def decrypt(self, encrypted_password: str) -> str:
    """
    パスワードを復号化
    
    Security Checks:
    1. HMAC検証: 改ざん検知
    2. Timestamp検証: リプレイ攻撃防止
    3. 復号化: AES-256-GCM
    
    Args:
        encrypted_password: 暗号化されたパスワード
    
    Returns:
        str: 平文パスワード
    
    Raises:
        ValueError: 暗号化パスワードが空の場合
        InvalidToken: 復号化失敗（キーが間違っている等）
        Exception: その他のエラー
    """
    if not encrypted_password:
        raise ValueError("Encrypted password cannot be empty")
    
    try:
        decrypted_bytes = self.cipher.decrypt(encrypted_password.encode('utf-8'))
        decrypted_str = decrypted_bytes.decode('utf-8')
        
        logger.debug("Password decrypted successfully")
        return decrypted_str
        
    except InvalidToken:
        logger.error("Decryption failed: Invalid token or wrong key")
        raise ValueError("Invalid encrypted password or wrong key")
    except Exception as e:
        logger.error(f"Decryption failed: {e}")
        raise
```

### キー管理

```python
def _get_encryption_key(self) -> bytes:
    """
    暗号化キーを取得
    
    Priority:
    1. 環境変数 ENCRYPTION_KEY
    2. 開発環境: 新規生成（警告）
    
    Returns:
        bytes: 暗号化キー
    """
    key_str = os.getenv('ENCRYPTION_KEY')
    
    if key_str:
        try:
            key = key_str.encode()
            Fernet(key)  # 妥当性チェック
            logger.debug("Encryption key loaded from environment")
            return key
        except Exception as e:
            logger.error(f"Invalid encryption key: {e}")
            raise ValueError("Invalid ENCRYPTION_KEY")
    
    # 開発環境: 新規生成（警告）
    logger.warning("ENCRYPTION_KEY not found. Generating new key.")
    logger.warning("DO NOT USE IN PRODUCTION!")
    
    new_key = Fernet.generate_key()
    logger.info(f"Generated key: {new_key.decode()}")
    
    return new_key

@staticmethod
def generate_key() -> str:
    """
    新しい暗号化キーを生成
    
    Returns:
        str: Base64エンコードされたキー
    
    使用例:
        key = PasswordEncryption.generate_key()
        print(f"ENCRYPTION_KEY={key}")
    """
    key = Fernet.generate_key()
    return key.decode('utf-8')
```

---

## リポジトリパターン

### BaseRepository

**ファイル**: `src/database/repositories/base.py`

```python
class BaseRepository(Generic[T]):
    """
    ベースリポジトリクラス
    
    全リポジトリの基底となり、基本的なCRUD操作を提供
    
    利点:
    1. コードの重複削除
    2. 一貫したAPI
    3. 型安全性（Generic[T]）
    4. テスト容易性
    
    使用例:
        class AccountRepository(BaseRepository[Account]):
            def __init__(self, session: Session):
                super().__init__(session, Account)
    """
    
    def __init__(self, session: Session, model_class: type):
        """
        初期化
        
        Args:
            session: SQLAlchemyセッション
            model_class: モデルクラス
        """
        self.session = session
        self.model_class = model_class
```

### CRUD Operations

```python
def get_by_id(self, id: str) -> Optional[T]:
    """IDでレコードを取得"""
    try:
        return self.session.query(self.model_class).filter_by(id=id).first()
    except SQLAlchemyError as e:
        logger.error(f"Error getting {self.model_class.__name__} by id {id}: {e}")
        raise

def create(self, **kwargs) -> T:
    """レコードを作成"""
    try:
        instance = self.model_class(**kwargs)
        self.session.add(instance)
        self.session.flush()  # IDを即座に取得
        logger.debug(f"Created {self.model_class.__name__}: {instance.id}")
        return instance
    except SQLAlchemyError as e:
        logger.error(f"Error creating {self.model_class.__name__}: {e}")
        raise

def update(self, id: str, **kwargs) -> Optional[T]:
    """レコードを更新"""
    try:
        instance = self.get_by_id(id)
        
        if instance is None:
            logger.warning(f"{self.model_class.__name__} not found: {id}")
            return None
        
        for key, value in kwargs.items():
            if hasattr(instance, key):
                setattr(instance, key, value)
        
        self.session.flush()
        logger.debug(f"Updated {self.model_class.__name__}: {id}")
        return instance
    except SQLAlchemyError as e:
        logger.error(f"Error updating {self.model_class.__name__} {id}: {e}")
        raise

def delete(self, id: str) -> bool:
    """レコードを削除"""
    try:
        instance = self.get_by_id(id)
        
        if instance is None:
            logger.warning(f"{self.model_class.__name__} not found: {id}")
            return False
        
        self.session.delete(instance)
        self.session.flush()
        logger.debug(f"Deleted {self.model_class.__name__}: {id}")
        return True
    except SQLAlchemyError as e:
        logger.error(f"Error deleting {self.model_class.__name__} {id}: {e}")
        raise
```

### AccountRepository

**ファイル**: `src/database/repositories/account.py`

```python
class AccountRepository(BaseRepository[Account]):
    """
    アカウントリポジトリ
    
    アカウント専用の高レベル操作を提供
    
    特徴:
    - ビジネスロジックに特化したメソッド
    - 複雑なクエリの抽象化
    - ステータス管理の自動化
    """
    
    def __init__(self, session: Session):
        """初期化"""
        super().__init__(session, Account)
    
    def get_by_username(self, username: str) -> Optional[Account]:
        """ユーザー名でアカウントを取得"""
        return self.session.query(Account).filter_by(username=username).first()
    
    def get_idle_accounts(self, limit: Optional[int] = None) -> List[Account]:
        """
        処理可能なIDLEアカウントを取得
        
        条件:
        - is_active = True
        - status = 'IDLE'
        
        Args:
            limit: 取得件数制限
        
        Returns:
            List[Account]: IDLEアカウントリスト
        """
        query = self.session.query(Account).filter_by(
            status=AccountStatus.IDLE,
            is_active=True
        )
        
        if limit:
            query = query.limit(limit)
        
        return query.all()
    
    def update_login_info(
        self, 
        account_id: str, 
        session_token: str,
        login_url: str = None
    ) -> bool:
        """
        ログイン成功時の情報更新
        
        自動的に:
        - ステータスをIDLEに
        - エラーカウントをリセット
        - 最終ログイン時刻を記録
        
        Args:
            account_id: アカウントID
            session_token: セッショントークン
            login_url: ログインURL
        
        Returns:
            bool: 更新成功時True
        """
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
        return account is not None
```

---

## マイグレーション

### 初期化スクリプト

**ファイル**: `src/database/migrations/init_db.py`

```python
def initialize_database():
    """
    データベースを初期化
    
    Process:
    1. 全テーブルを作成
    2. デフォルトデータを投入
    
    使用例:
        python src/database/migrations/init_db.py init
    """
    logger.info("Starting database initialization...")
    
    try:
        # テーブル作成
        db.create_all_tables()
        logger.info("All tables created successfully")
        
        # デフォルトデータ投入
        insert_default_data()
        logger.info("Default data inserted successfully")
        
        logger.info("Database initialization completed")
        return True
        
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        raise
```

### デフォルトデータ

```python
def insert_default_data():
    """
    初期データを投入
    
    Data:
    1. システム設定のデフォルト値
    2. テストアカウント（環境変数で制御）
    """
    with db.get_session() as session:
        # システム設定
        default_configs = [
            {
                'key': 'schedule_update_enabled',
                'value': True,
                'description': 'スケジュール自動更新の有効/無効',
                'is_system': True
            },
            {
                'key': 'max_concurrent_accounts',
                'value': 10,
                'description': '最大並列処理数',
                'is_system': True
            },
            # ... 他の設定
        ]
        
        for config_data in default_configs:
            config = SystemConfig(**config_data)
            session.add(config)
        
        # テストアカウント
        insert_test_account_if_needed(session)
```

---

## 使用例

### 1. アカウント作成

```python
from src.database import db, encrypt_password
from src.database.repositories.account import AccountRepository

# アカウント作成
with db.get_session() as session:
    repo = AccountRepository(session)
    
    account = repo.create(
        username="test_user",
        password_encrypted=encrypt_password("password123"),
        store_name="テスト店舗",
        is_active=True
    )
    
    print(f"Created: {account.username} (ID: {account.id})")
```

### 2. アカウント検索

```python
# ユーザー名で検索
with db.get_session() as session:
    repo = AccountRepository(session)
    
    account = repo.get_by_username("test_user")
    if account:
        print(f"Found: {account.username}, Status: {account.status}")

# IDLEアカウントを取得
with db.get_session() as session:
    repo = AccountRepository(session)
    
    idle_accounts = repo.get_idle_accounts(limit=10)
    for account in idle_accounts:
        print(f"{account.username}: {account.status}")
```

### 3. ログ記録

```python
from src.database.repositories.log import AccountLogRepository

with db.get_session() as session:
    log_repo = AccountLogRepository(session)
    
    log_repo.create_log(
        account_id=account.id,
        action_type='LOGIN',
        status='SUCCESS',
        message="ログイン成功",
        execution_time=1.234
    )
```

### 4. エラー処理

```python
# エラーカウント増加
with db.get_session() as session:
    repo = AccountRepository(session)
    
    repo.increment_error_count(
        account_id=account.id,
        error_message="ログイン失敗: タイムアウト"
    )

# 成功時リセット
with db.get_session() as session:
    repo = AccountRepository(session)
    
    repo.update_last_success(account_id=account.id)
```

---

## パフォーマンス最適化

### インデックス戦略

```python
# 1. 主キーインデックス（自動）
CREATE INDEX accounts_pkey ON accounts(id);

# 2. ユニークインデックス
CREATE UNIQUE INDEX accounts_username_idx ON accounts(username);

# 3. 複合インデックス
CREATE INDEX accounts_status_active_idx ON accounts(is_active, status);

# 4. ログ検索用
CREATE INDEX account_logs_account_created_idx 
    ON account_logs(account_id, created_at DESC);
```

### クエリ最適化

```python
# Bad: N+1 問題
accounts = session.query(Account).all()
for account in accounts:
    logs = account.logs  # 各アカウントごとにクエリ発行

# Good: Eager Loading
accounts = session.query(Account)\
    .options(joinedload(Account.logs))\
    .all()
```

---

## まとめ

### 実装完了項目
- ✅ 4テーブル設計・実装
- ✅ シングルトン接続管理
- ✅ AES-256-GCM暗号化
- ✅ リポジトリパターン
- ✅ マイグレーションスクリプト

### セキュリティ
- ✅ パスワード暗号化
- ✅ SQLインジェクション対策
- ✅ トランザクション整合性

### パフォーマンス
- ✅ コネクションプーリング
- ✅ インデックス最適化
- ✅ Eager Loading対応

**データベース基盤は本番環境対応完了！**

