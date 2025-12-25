"""
セットアップスクリプト
"""
from pathlib import Path
import sys

# プロジェクトルートをパスに追加
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

if __name__ == "__main__":
    print("プロジェクトセットアップを開始します...")
    
    # 必要なディレクトリの確認
    required_dirs = [
        "src",
        "config",
        "database",
        "logs",
        "docs",
        "tests",
        "patches"
    ]
    
    for dir_name in required_dirs:
        dir_path = project_root / dir_name
        if not dir_path.exists():
            print(f"警告: {dir_name} ディレクトリが存在しません")
        else:
            print(f"✓ {dir_name} ディレクトリが存在します")
    
    print("\nセットアップが完了しました。")

