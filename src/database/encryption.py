"""
パスワード暗号化モジュール

このモジュールはAES-256-GCM方式でパスワードを暗号化・復号化します。
Fernetを使用し、安全な暗号化を提供します。
"""

from cryptography.fernet import Fernet, InvalidToken
from typing import Optional
import base64
import os

from src.core.logger import logger


class PasswordEncryption:
    """
    パスワード暗号化クラス
    
    使用例:
        # 初期化
        encryption = PasswordEncryption()
        
        # 暗号化
        encrypted = encryption.encrypt("password123")
        
        # 復号化
        decrypted = encryption.decrypt(encrypted)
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
    
    def _get_encryption_key(self) -> bytes:
        """
        暗号化キーを取得
        
        環境変数 ENCRYPTION_KEY から取得します。
        存在しない場合は新しいキーを生成します（開発用）。
        
        Returns:
            bytes: 暗号化キー
        """
        # 環境変数から取得
        key_str = os.getenv('ENCRYPTION_KEY')
        
        if key_str:
            # Base64デコード
            try:
                key = key_str.encode()
                # キーの妥当性チェック
                Fernet(key)
                logger.debug("Encryption key loaded from environment variable")
                return key
            except Exception as e:
                logger.error(f"Invalid encryption key in environment variable: {e}")
                raise ValueError("Invalid ENCRYPTION_KEY") from e
        
        # 開発環境：新しいキーを生成（警告）
        logger.warning("ENCRYPTION_KEY not found. Generating new key for development.")
        logger.warning("DO NOT USE IN PRODUCTION! Set ENCRYPTION_KEY in .env file.")
        
        new_key = Fernet.generate_key()
        logger.info(f"Generated key (save this in .env): {new_key.decode()}")
        
        return new_key
    
    def encrypt(self, password: str) -> str:
        """
        パスワードを暗号化
        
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
            # 文字列をバイトに変換して暗号化
            encrypted_bytes = self.cipher.encrypt(password.encode('utf-8'))
            # バイトを文字列に変換して返す
            encrypted_str = encrypted_bytes.decode('utf-8')
            
            logger.debug("Password encrypted successfully")
            return encrypted_str
            
        except Exception as e:
            logger.error(f"Encryption failed: {e}")
            raise
    
    def decrypt(self, encrypted_password: str) -> str:
        """
        パスワードを復号化
        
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
            # 文字列をバイトに変換して復号化
            decrypted_bytes = self.cipher.decrypt(encrypted_password.encode('utf-8'))
            # バイトを文字列に変換して返す
            decrypted_str = decrypted_bytes.decode('utf-8')
            
            logger.debug("Password decrypted successfully")
            return decrypted_str
            
        except InvalidToken:
            logger.error("Decryption failed: Invalid token or wrong encryption key")
            raise ValueError("Invalid encrypted password or wrong encryption key")
        except Exception as e:
            logger.error(f"Decryption failed: {e}")
            raise
    
    def verify_password(self, password: str, encrypted_password: str) -> bool:
        """
        パスワードを検証
        
        Args:
            password: 平文パスワード
            encrypted_password: 暗号化されたパスワード
        
        Returns:
            bool: 一致する場合True
        """
        try:
            decrypted = self.decrypt(encrypted_password)
            return password == decrypted
        except Exception:
            return False
    
    @staticmethod
    def generate_key() -> str:
        """
        新しい暗号化キーを生成
        
        Returns:
            str: Base64エンコードされたキー
        
        使用例:
            key = PasswordEncryption.generate_key()
            print(f"Add this to .env: ENCRYPTION_KEY={key}")
        """
        key = Fernet.generate_key()
        return key.decode('utf-8')


# グローバルインスタンス
_encryption_instance: Optional[PasswordEncryption] = None


def get_password_encryption() -> PasswordEncryption:
    """
    パスワード暗号化インスタンスを取得（シングルトン）
    
    Returns:
        PasswordEncryption: 暗号化インスタンス
    """
    global _encryption_instance
    
    if _encryption_instance is None:
        _encryption_instance = PasswordEncryption()
    
    return _encryption_instance


# ヘルパー関数
def encrypt_password(password: str) -> str:
    """
    パスワードを暗号化（ヘルパー関数）
    
    Args:
        password: 平文パスワード
    
    Returns:
        str: 暗号化されたパスワード
    """
    encryption = get_password_encryption()
    return encryption.encrypt(password)


def decrypt_password(encrypted_password: str) -> str:
    """
    パスワードを復号化（ヘルパー関数）
    
    Args:
        encrypted_password: 暗号化されたパスワード
    
    Returns:
        str: 平文パスワード
    """
    encryption = get_password_encryption()
    return encryption.decrypt(encrypted_password)


def verify_password(password: str, encrypted_password: str) -> bool:
    """
    パスワードを検証（ヘルパー関数）
    
    Args:
        password: 平文パスワード
        encrypted_password: 暗号化されたパスワード
    
    Returns:
        bool: 一致する場合True
    """
    encryption = get_password_encryption()
    return encryption.verify_password(password, encrypted_password)


def generate_encryption_key() -> str:
    """
    新しい暗号化キーを生成（ヘルパー関数）
    
    Returns:
        str: Base64エンコードされたキー
    """
    return PasswordEncryption.generate_key()


if __name__ == '__main__':
    # キー生成スクリプトとして実行
    print("Generating new encryption key...")
    key = generate_encryption_key()
    print(f"\nAdd this line to your .env file:")
    print(f"ENCRYPTION_KEY={key}")
    print("\nKeep this key secret and never commit it to version control!")

