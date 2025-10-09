import json
import logging
import os
import time
from datetime import datetime
from typing import Dict

from psycopg2.extras import RealDictCursor

from src.web.models.transaction import TransactionRequest
from src.worker.repositories.transaction_repository import TransactionRepository
from src.worker.services.prometheus_service import PrometheusService
from src.worker.services.metric_collector import MetricCollectorService
from src.worker.services.ml_service import MLService
from src.worker.services.tg_service import TelegramService

logger = logging.getLogger(__name__)
prometheus_service = PrometheusService()
transaction_repository = TransactionRepository()
metric_collector = MetricCollectorService()
ml_service = MLService(use_gpu=os.getenv("USE_GPU", False))


class RuleEngineService:
    """Движок обработки правил"""

    def __init__(self, db_conn, tg_service: TelegramService):
        self.tg_service = tg_service
        self.db_conn = db_conn
        self.rules_cache = []
        self.last_refresh = None
        self.refresh_interval = int(os.getenv('RULES_REFRESH_SEC', '30'))
        self.refresh_rules()
        self.transaction_counter = 0
        self.educate_again = os.getenv("EDUCATE_AGAIN", 500000)


    def refresh_rules(self):
        """Горячая перезагрузка правил из БД"""
        try:
            with self.db_conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT rule_id, rule_type, name, enabled, priority, params, version
                    FROM rules
                    WHERE enabled = true
                    ORDER BY priority ASC
                """)
                new_rules = cur.fetchall()

                # Атомарная замена кэша
                self.rules_cache = new_rules
                self.last_refresh = datetime.now()
                prometheus_service.active_rules.set(len(self.rules_cache))

                logger.info(f'Правила обновлены, загружено {len(self.rules_cache)} правил')
        except Exception as e:
            logger.error(f'Ошибка загрузки правил: {e}')

    def should_refresh(self):
        """Проверка необходимости обновления правил"""
        if not self.last_refresh:
            return True
        return (datetime.now() - self.last_refresh).seconds >= self.refresh_interval

    def evaluate_transaction(self, transaction: Dict) -> Dict:
        """Применение правил к транзакции"""
        correlation_id = transaction.get('correlation_id', 'unknown')

        self.transaction_counter += 1
        if self.transaction_counter % self.educate_again == 0:
            ml_service.train_model()

        if self.should_refresh():
            self.refresh_rules()

        start_time = time.time()
        triggered_rules = []
        reasons = []

        for rule in self.rules_cache:
            try:
                rule_id = rule['rule_id']
                rule_type = rule['rule_type']
                params = rule['params']

                rule_start = time.time()
                triggered = False

                if rule_type == 'THRESHOLD':
                    triggered = self._evaluate_threshold(transaction, params)
                elif rule_type == 'PATTERN':
                    triggered = self._evaluate_pattern(transaction, params)
                elif rule_type == 'COMPOSITE':
                    triggered = self._evaluate_composite(transaction, params)
                elif rule_type == 'ML':
                    triggered = self._evaluate_ml(transaction)

                prometheus_service.rule_executions.labels(rule_id=rule_id, rule_type=rule_type).inc()
                prometheus_service.rule_execution_time.labels(rule_id=rule_id).observe(time.time() - rule_start)

                if triggered:
                    triggered_rules.append(rule_id)
                    reasons.append({
                        'rule_id': rule_id,
                        'rule_name': rule['name'],
                        'rule_type': rule_type,
                        'version': rule['version']
                    })
                    self.tg_service.send_message(
                        f"🚨 Обнаружена подозрительная транзакция!\n"
                        f"• CorrelationID транзакции: {correlation_id}\n"
                        f"• Правило: *{rule['name']}* (ID: {rule_id})\n"
                        f"• Тип правила: {rule_type}\n"
                        f"• Версия: {rule['version']}\n\n"
                        f"Рекомендуется проверить детали транзакции в системе мониторинга."
                    )
                    prometheus_service.rule_triggers.labels(rule_id=rule_id).inc()
                    logger.info(f'Правило сработало', extra={
                        'correlation_id': correlation_id,
                        'rule_id': rule_id,
                        'rule_type': rule_type
                    })

            except Exception as e:
                logger.error(f'Ошибка выполнения правила {rule_id}: {e}', extra={
                    'correlation_id': correlation_id,
                    'rule_id': rule_id
                })

        status = 'ALERT' if triggered_rules else 'OK'
        processing_duration = time.time() - start_time
        prometheus_service.processing_time.observe(processing_duration)

        return {
            'status': status,
            'rule_ids': triggered_rules,
            'reasons': reasons,
            'processing_time': int(processing_duration * 1000)  # ms
        }

    def _evaluate_threshold(self, tx: Dict, params: Dict) -> bool:
        """Оценка порогового правила"""
        field = params.get('field')
        operator = params.get('operator')
        value = params.get('value')

        if field not in tx['data']:
            return False

        tx_value = tx['data'][field]

        if operator == '>':
            return tx_value > value
        elif operator == '>=':
            return tx_value >= value
        elif operator == '<':
            return tx_value < value
        elif operator == '<=':
            return tx_value <= value
        elif operator == '==':
            return tx_value == value
        elif operator == 'between':
            return value[0] <= tx_value <= value[1]

        return False

    def _evaluate_pattern(self, tx: Dict, params: Dict) -> bool:
        """Оценка паттернового правила (окна времени)"""
        by_field = params.get('by', 'sender_account')
        window_minutes = params.get('window_minutes', 10)
        max_amount = params.get('max_amount')
        min_count = params.get('min_count', 5)

        account = tx['data'].get(by_field)

        if not account:
            return False

        try:
            with self.db_conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT COUNT(*) as cnt, SUM(amount) as sum_amount
                    FROM transactions
                    WHERE from_account = %s
                    AND timestamp > NOW() - INTERVAL '%s minutes'
                    AND amount <= %s
                """, (account, window_minutes, max_amount))

                result = cur.fetchone()
                return result['cnt'] >= min_count
        except Exception as e:
            logger.error(f'Ошибка оценки паттерна: {e}')
            return False

    def _evaluate_composite(self, tx: Dict, params: Dict) -> bool:
        """Оценка составного правила"""
        expression = params.get('expression', '')

        # Простой парсер выражений для демо
        # В проде использовать полноценный DSL парсер
        try:
            # Подготавливаем контекст
            amount = tx['data'].get('amount', 0)
            hour = tx['data']['timestamp'].hour

            # Безопасная оценка выражения
            safe_dict = {
                'amount': amount,
                'hour': hour
            }

            # Простая замена для демо
            expr = expression.replace('AND', 'and').replace('OR', 'or')
            result = eval(expr, {"__builtins__": {}}, safe_dict)
            return bool(result)
        except Exception as e:
            logger.error(f'Ошибка оценки составного правила: {e}')
            return False

    def _evaluate_ml(self, tx: Dict) -> bool:
        """Оценка ML-правила"""
        threshold = os.getenv('ML_THRESHOLD', 0.9)

        # Get result from ML
        prediction = ml_service.predict(tx)

        return prediction['probability'] >= threshold

    def process_message(self, ch, method, properties, body):
        """Обработка сообщения из очереди"""
        correlation_id = properties.correlation_id or 'unknown'

        try:
            parsed_data = json.loads(body)
            parsed_data['timestamp'] = datetime.fromisoformat(parsed_data['timestamp'])

            # Создаем dict
            transaction = {'data': parsed_data, 'original_type': type(parsed_data).__name__,
                           'correlation_id': correlation_id}

            logger.info(f'Обработка транзакции', extra={
                'correlation_id': correlation_id,
                'transaction_id': transaction['data'].get('transaction_id')
            })

            # Применяем правила
            result = self.evaluate_transaction(transaction)

            # Сохраняем результат
            transaction_repository.save_transaction_result(transaction, result)

            # Подтверждаем обработку
            ch.basic_ack(delivery_tag=method.delivery_tag)

            # Записываем метрики
            tx = TransactionRequest.model_validate_json(body)
            metric_collector.add_transaction(tx)

            prometheus_service.transactions_processed.inc()
            if result['status'] == 'ALERT':
                prometheus_service.transactions_alerted.inc()

            logger.info(f'Транзакция обработана', extra={
                'correlation_id': correlation_id,
                'status': result['status'],
                'processing_time': result['processing_time']
            })

        except Exception as e:
            logger.error(f'Ошибка обработки сообщения: {e}', extra={
                'correlation_id': correlation_id
            })
            # Nack with requeue для повтора
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)

