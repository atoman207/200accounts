"""
ログ解析モジュール

ログファイルを解析し、統計情報やエラーパターンを抽出します。
"""

import re
import json
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from collections import defaultdict, Counter

from src.core.logger import logger


class LogAnalyzer:
    """
    ログ解析クラス
    
    ログファイルを解析し、統計情報やエラーパターンを抽出します。
    
    使用例:
        analyzer = LogAnalyzer('logs/automation_2024-12-25.log')
        stats = analyzer.get_statistics()
        errors = analyzer.get_error_summary()
    """
    
    # ログレベルのパターン
    LOG_LEVEL_PATTERN = r'\[(DEBUG|INFO|WARNING|ERROR|CRITICAL)\]'
    
    # タイムスタンプのパターン
    TIMESTAMP_PATTERN = r'(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})'
    
    # アカウントIDのパターン
    ACCOUNT_ID_PATTERN = r'account[=:]([a-zA-Z0-9-]+)'
    
    def __init__(self, log_file_path: str):
        """
        初期化
        
        Args:
            log_file_path: ログファイルのパス
        """
        self.log_file_path = Path(log_file_path)
        self.log_lines = []
        self.parsed_logs = []
        
        if self.log_file_path.exists():
            self._load_log_file()
    
    def _load_log_file(self):
        """ログファイルを読み込む"""
        try:
            with open(self.log_file_path, 'r', encoding='utf-8') as f:
                self.log_lines = f.readlines()
            logger.debug(f"Loaded {len(self.log_lines)} lines from {self.log_file_path}")
        except Exception as e:
            logger.error(f"Error loading log file: {e}")
            raise
    
    def parse_logs(self) -> List[Dict[str, Any]]:
        """
        ログを解析してパース
        
        Returns:
            List[Dict]: パースされたログのリスト
        """
        if self.parsed_logs:
            return self.parsed_logs
        
        for line in self.log_lines:
            parsed = self._parse_log_line(line)
            if parsed:
                self.parsed_logs.append(parsed)
        
        logger.debug(f"Parsed {len(self.parsed_logs)} log entries")
        return self.parsed_logs
    
    def _parse_log_line(self, line: str) -> Optional[Dict[str, Any]]:
        """
        1行のログをパース
        
        Args:
            line: ログ行
        
        Returns:
            Optional[Dict]: パースされたログ情報
        """
        # タイムスタンプ抽出
        timestamp_match = re.search(self.TIMESTAMP_PATTERN, line)
        timestamp = None
        if timestamp_match:
            try:
                timestamp = datetime.strptime(timestamp_match.group(1), '%Y-%m-%d %H:%M:%S')
            except:
                pass
        
        # ログレベル抽出
        level_match = re.search(self.LOG_LEVEL_PATTERN, line)
        level = level_match.group(1) if level_match else 'UNKNOWN'
        
        # アカウントID抽出
        account_match = re.search(self.ACCOUNT_ID_PATTERN, line)
        account_id = account_match.group(1) if account_match else None
        
        return {
            'timestamp': timestamp,
            'level': level,
            'account_id': account_id,
            'message': line.strip(),
            'raw': line
        }
    
    def get_statistics(self) -> Dict[str, Any]:
        """
        ログ統計を取得
        
        Returns:
            Dict: 統計情報
        """
        if not self.parsed_logs:
            self.parse_logs()
        
        # レベル別カウント
        level_counts = Counter(log['level'] for log in self.parsed_logs)
        
        # アカウント別カウント
        account_counts = Counter(
            log['account_id'] for log in self.parsed_logs if log['account_id']
        )
        
        # 時間帯別カウント（1時間ごと）
        hourly_counts = defaultdict(int)
        for log in self.parsed_logs:
            if log['timestamp']:
                hour = log['timestamp'].hour
                hourly_counts[hour] += 1
        
        stats = {
            'total_logs': len(self.parsed_logs),
            'by_level': dict(level_counts),
            'by_account': dict(account_counts.most_common(10)),  # Top 10 accounts
            'by_hour': dict(sorted(hourly_counts.items())),
            'error_rate': level_counts.get('ERROR', 0) / len(self.parsed_logs) if self.parsed_logs else 0,
        }
        
        logger.debug(f"Generated statistics: {stats['total_logs']} logs analyzed")
        return stats
    
    def get_error_summary(self, limit: int = 20) -> List[Dict[str, Any]]:
        """
        エラーログのサマリーを取得
        
        Args:
            limit: 取得件数
        
        Returns:
            List[Dict]: エラーログのリスト
        """
        if not self.parsed_logs:
            self.parse_logs()
        
        errors = [
            log for log in self.parsed_logs
            if log['level'] in ['ERROR', 'CRITICAL']
        ]
        
        errors = sorted(errors, key=lambda x: x['timestamp'], reverse=True)
        
        logger.debug(f"Found {len(errors)} error logs")
        return errors[:limit]
    
    def get_account_activity(self, account_id: str) -> List[Dict[str, Any]]:
        """
        特定アカウントの活動ログを取得
        
        Args:
            account_id: アカウントID
        
        Returns:
            List[Dict]: アカウントのログリスト
        """
        if not self.parsed_logs:
            self.parse_logs()
        
        account_logs = [
            log for log in self.parsed_logs
            if log['account_id'] == account_id
        ]
        
        logger.debug(f"Found {len(account_logs)} logs for account {account_id}")
        return account_logs
    
    def find_patterns(self, pattern: str) -> List[Dict[str, Any]]:
        """
        正規表現パターンでログを検索
        
        Args:
            pattern: 正規表現パターン
        
        Returns:
            List[Dict]: マッチしたログのリスト
        """
        if not self.parsed_logs:
            self.parse_logs()
        
        regex = re.compile(pattern, re.IGNORECASE)
        matched = [
            log for log in self.parsed_logs
            if regex.search(log['message'])
        ]
        
        logger.debug(f"Found {len(matched)} logs matching pattern '{pattern}'")
        return matched
    
    def get_time_range_logs(
        self,
        start_time: datetime,
        end_time: datetime
    ) -> List[Dict[str, Any]]:
        """
        時間範囲でログを取得
        
        Args:
            start_time: 開始時刻
            end_time: 終了時刻
        
        Returns:
            List[Dict]: ログのリスト
        """
        if not self.parsed_logs:
            self.parse_logs()
        
        filtered = [
            log for log in self.parsed_logs
            if log['timestamp'] and start_time <= log['timestamp'] <= end_time
        ]
        
        logger.debug(f"Found {len(filtered)} logs in time range")
        return filtered
    
    def detect_anomalies(self) -> Dict[str, Any]:
        """
        異常パターンを検出
        
        Returns:
            Dict: 検出された異常のサマリー
        """
        if not self.parsed_logs:
            self.parse_logs()
        
        anomalies = {
            'high_error_rate_accounts': [],
            'repeated_errors': [],
            'timeout_errors': [],
            'login_failures': []
        }
        
        # アカウント別エラー率
        account_error_counts = defaultdict(lambda: {'total': 0, 'errors': 0})
        for log in self.parsed_logs:
            if log['account_id']:
                account_error_counts[log['account_id']]['total'] += 1
                if log['level'] in ['ERROR', 'CRITICAL']:
                    account_error_counts[log['account_id']]['errors'] += 1
        
        # エラー率が50%以上のアカウント
        for account_id, counts in account_error_counts.items():
            if counts['total'] >= 5:  # 最低5ログ
                error_rate = counts['errors'] / counts['total']
                if error_rate >= 0.5:
                    anomalies['high_error_rate_accounts'].append({
                        'account_id': account_id,
                        'error_rate': error_rate,
                        'total_logs': counts['total'],
                        'error_count': counts['errors']
                    })
        
        # 繰り返しエラーパターン
        error_messages = [
            log['message'] for log in self.parsed_logs
            if log['level'] in ['ERROR', 'CRITICAL']
        ]
        error_counter = Counter(error_messages)
        for message, count in error_counter.most_common(5):
            if count >= 3:  # 3回以上繰り返し
                anomalies['repeated_errors'].append({
                    'message': message[:200],  # 最初の200文字
                    'count': count
                })
        
        # タイムアウトエラー
        timeout_logs = [
            log for log in self.parsed_logs
            if 'timeout' in log['message'].lower()
        ]
        anomalies['timeout_errors'] = len(timeout_logs)
        
        # ログイン失敗
        login_failure_logs = [
            log for log in self.parsed_logs
            if 'login' in log['message'].lower() and log['level'] in ['ERROR', 'CRITICAL']
        ]
        anomalies['login_failures'] = len(login_failure_logs)
        
        logger.debug(f"Detected anomalies: {len(anomalies['high_error_rate_accounts'])} high-error accounts")
        return anomalies
    
    def export_summary(self, output_path: str):
        """
        解析結果をJSONファイルにエクスポート
        
        Args:
            output_path: 出力ファイルパス
        """
        summary = {
            'analysis_date': datetime.utcnow().isoformat(),
            'log_file': str(self.log_file_path),
            'statistics': self.get_statistics(),
            'errors': self.get_error_summary(50),
            'anomalies': self.detect_anomalies()
        }
        
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output, 'w', encoding='utf-8') as f:
            json.dump(summary, f, ensure_ascii=False, indent=2, default=str)
        
        logger.info(f"Exported log analysis to {output_path}")


def analyze_latest_log(log_dir: str = 'logs', logger_name: str = 'automation') -> Dict[str, Any]:
    """
    最新のログファイルを解析
    
    Args:
        log_dir: ログディレクトリ
        logger_name: ロガー名
    
    Returns:
        Dict: 統計情報
    """
    log_path = Path(log_dir)
    
    # 最新のログファイルを検索
    log_files = sorted(
        log_path.glob(f"{logger_name}_*.log"),
        key=lambda p: p.stat().st_mtime,
        reverse=True
    )
    
    if not log_files:
        logger.warning(f"No log files found in {log_dir}")
        return {}
    
    latest_log = log_files[0]
    analyzer = LogAnalyzer(str(latest_log))
    
    return analyzer.get_statistics()

