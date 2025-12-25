"""
競合検知モジュール

複数の監視手法を統合し、セッション競合を判定します。
"""

import asyncio
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta
from playwright.async_api import Page

from config.config import settings
from src.core.logger import logger
from src.core.exceptions import SessionConflictError, ManualOperationDetectedError
from src.session.session_monitor import SessionMonitor, DOMMonitor, NetworkMonitor
from src.database.connection import db
from src.database.repositories.session import SessionHistoryRepository


class ConflictDetector:
    """
    競合検知クラス
    
    3つの監視手法を統合し、手動操作を検知します。
    
    使用例:
        detector = ConflictDetector(page, account_id="123")
        conflict = await detector.detect_conflict()
    """
    
    def __init__(self, page: Page, account_id: str):
        """
        初期化
        
        Args:
            page: ページオブジェクト
            account_id: アカウントID
        """
        self.page = page
        self.account_id = account_id
        
        # 各モニターを初期化
        self.session_monitor = SessionMonitor(page, account_id)
        self.dom_monitor = DOMMonitor(page, account_id)
        self.network_monitor = NetworkMonitor(page, account_id)
        
        # 検知履歴
        self.detection_history: List[Dict[str, Any]] = []
        self.last_detection_time: Optional[datetime] = None
        
        # 検知フラグ
        self.is_manual_operation = False
    
    async def initialize(self) -> bool:
        """
        検知システムを初期化
        
        Returns:
            bool: 成功時True
        """
        try:
            logger.info(f"Initializing conflict detector for account {self.account_id}")
            
            # セッショントークンを初期化
            await self.session_monitor.initialize_token()
            
            # DOM監視をセットアップ
            await self.dom_monitor.setup_mutation_observer()
            
            # ネットワーク監視を開始
            await self.network_monitor.start_monitoring()
            
            logger.info(f"Conflict detector initialized for account {self.account_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error initializing conflict detector: {e}")
            return False
    
    async def detect_conflict(self) -> Dict[str, Any]:
        """
        競合を検知
        
        Returns:
            Dict: 検知結果
                {
                    'conflict_detected': bool,
                    'detection_types': List[str],
                    'confidence_score': float,
                    'details': Dict
                }
        """
        detection_types = []
        details = {}
        
        try:
            # 1. セッショントークン変更チェック
            token_changed = await self.session_monitor.check_token_change()
            if token_changed:
                detection_types.append('TOKEN_CHANGE')
                details['token_change'] = True
                logger.debug(f"Token change detected for account {self.account_id}")
            
            # 2. DOM変更チェック
            unexpected_dom = await self.dom_monitor.check_unexpected_changes()
            if unexpected_dom:
                detection_types.append('DOM_MUTATION')
                details['dom_mutation'] = True
                logger.debug(f"Unexpected DOM changes detected for account {self.account_id}")
            
            # 3. ネットワークリクエストチェック
            unexpected_network = await self.network_monitor.check_unexpected_requests()
            if unexpected_network:
                detection_types.append('NETWORK_ACTIVITY')
                details['network_activity'] = True
                logger.debug(f"Unexpected network activity detected for account {self.account_id}")
            
            # 統合判定: 2つ以上の指標で検知された場合、競合と判定
            conflict_detected = len(detection_types) >= 2
            
            # 信頼度スコア計算
            confidence_score = len(detection_types) / 3.0
            
            result = {
                'conflict_detected': conflict_detected,
                'detection_types': detection_types,
                'confidence_score': confidence_score,
                'details': details,
                'timestamp': datetime.now().isoformat()
            }
            
            # 検知履歴に追加
            if conflict_detected:
                self.detection_history.append(result)
                self.last_detection_time = datetime.now()
                self.is_manual_operation = True
                
                logger.warning(
                    f"Conflict detected for account {self.account_id} "
                    f"(types: {detection_types}, confidence: {confidence_score:.2f})"
                )
                
                # データベースに記録
                await self._record_conflict(result)
            
            return result
            
        except Exception as e:
            logger.error(f"Error detecting conflict: {e}")
            return {
                'conflict_detected': False,
                'detection_types': [],
                'confidence_score': 0.0,
                'details': {'error': str(e)},
                'timestamp': datetime.now().isoformat()
            }
    
    async def _record_conflict(self, result: Dict[str, Any]):
        """
        競合をデータベースに記録
        
        Args:
            result: 検知結果
        """
        try:
            with db.get_session() as session:
                repo = SessionHistoryRepository(session)
                
                # 各検知タイプについて記録
                for detection_type in result['detection_types']:
                    repo.create_history(
                        account_id=self.account_id,
                        detection_type=detection_type,
                        is_manual_operation=True,
                        conflict_detected=True,
                        action_taken='SKIP',
                        detection_data=result['details']
                    )
            
            logger.debug(f"Conflict recorded to database for account {self.account_id}")
            
        except Exception as e:
            logger.error(f"Error recording conflict: {e}")
    
    async def is_in_manual_operation(self) -> bool:
        """
        手動操作中かどうかをチェック
        
        Returns:
            bool: 手動操作中の場合True
        """
        # 最近検知があったかチェック
        if self.last_detection_time:
            time_since_detection = datetime.now() - self.last_detection_time
            manual_window = timedelta(seconds=settings.MANUAL_OPERATION_DETECTION_WINDOW)
            
            if time_since_detection < manual_window:
                logger.debug(f"Account {self.account_id} is still in manual operation window")
                return True
            else:
                # 手動操作ウィンドウを過ぎた
                self.is_manual_operation = False
                logger.info(f"Manual operation window expired for account {self.account_id}")
        
        return self.is_manual_operation
    
    async def wait_for_manual_operation_end(
        self,
        max_wait: int = 300,
        check_interval: int = 5
    ) -> bool:
        """
        手動操作の終了を待機
        
        Args:
            max_wait: 最大待機時間（秒）
            check_interval: チェック間隔（秒）
        
        Returns:
            bool: 手動操作が終了した場合True
        """
        logger.info(f"Waiting for manual operation to end for account {self.account_id}")
        
        elapsed = 0
        
        while elapsed < max_wait:
            # 競合をチェック
            result = await self.detect_conflict()
            
            # 新しい競合が検知されない場合、手動操作終了とみなす
            if not result['conflict_detected']:
                logger.info(f"Manual operation ended for account {self.account_id}")
                self.is_manual_operation = False
                return True
            
            await asyncio.sleep(check_interval)
            elapsed += check_interval
        
        logger.warning(f"Manual operation timeout for account {self.account_id}")
        return False
    
    def get_detection_history(
        self,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        検知履歴を取得
        
        Args:
            limit: 取得件数
        
        Returns:
            List[Dict]: 検知履歴
        """
        return self.detection_history[-limit:]
    
    def clear_detection_history(self):
        """
        検知履歴をクリア
        """
        self.detection_history = []
        logger.debug(f"Cleared detection history for account {self.account_id}")
    
    def reset_manual_operation_flag(self):
        """
        手動操作フラグをリセット
        """
        self.is_manual_operation = False
        self.last_detection_time = None
        logger.info(f"Reset manual operation flag for account {self.account_id}")


class ConflictResolver:
    """
    競合解決クラス
    
    競合検知時の対応を決定します。
    
    使用例:
        resolver = ConflictResolver()
        action = resolver.decide_action(conflict_result)
    """
    
    # アクションタイプ
    ACTION_SKIP = 'SKIP'
    ACTION_WAIT = 'WAIT'
    ACTION_RETRY = 'RETRY'
    ACTION_ABORT = 'ABORT'
    
    def __init__(self):
        """初期化"""
        pass
    
    def decide_action(
        self,
        conflict_result: Dict[str, Any],
        account_status: str = 'IDLE'
    ) -> str:
        """
        実行するアクションを決定
        
        Args:
            conflict_result: 競合検知結果
            account_status: アカウント状態
        
        Returns:
            str: 実行すべきアクション
        """
        if not conflict_result['conflict_detected']:
            return self.ACTION_RETRY
        
        confidence = conflict_result['confidence_score']
        
        # 信頼度が高い場合はスキップ
        if confidence >= 0.67:  # 2/3以上の指標で検知
            logger.info(f"High confidence conflict detected, action: {self.ACTION_SKIP}")
            return self.ACTION_SKIP
        
        # 中程度の信頼度の場合は待機
        elif confidence >= 0.33:  # 1/3以上の指標で検知
            logger.info(f"Medium confidence conflict detected, action: {self.ACTION_WAIT}")
            return self.ACTION_WAIT
        
        # 低信頼度の場合はリトライ
        else:
            logger.info(f"Low confidence conflict detected, action: {self.ACTION_RETRY}")
            return self.ACTION_RETRY
    
    def get_wait_time(
        self,
        conflict_result: Dict[str, Any]
    ) -> int:
        """
        待機時間を決定
        
        Args:
            conflict_result: 競合検知結果
        
        Returns:
            int: 待機時間（秒）
        """
        confidence = conflict_result['confidence_score']
        
        # 信頼度に応じた待機時間
        if confidence >= 0.67:
            return settings.MANUAL_OPERATION_DETECTION_WINDOW
        elif confidence >= 0.33:
            return settings.MANUAL_OPERATION_DETECTION_WINDOW // 2
        else:
            return 10


def create_conflict_detector(page: Page, account_id: str) -> ConflictDetector:
    """
    競合検知器を作成
    
    Args:
        page: ページオブジェクト
        account_id: アカウントID
    
    Returns:
        ConflictDetector: 競合検知器
    """
    detector = ConflictDetector(page, account_id)
    return detector

