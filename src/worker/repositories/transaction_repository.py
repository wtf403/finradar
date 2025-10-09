import logging
import os
import re
import time
from typing import Dict, List

import psycopg2

from src.worker.services.message_service import MessageService

logger = logging.getLogger(__name__)


# Класс для обработки запросов к бд
class TransactionRepository:

    def __init__(self):
        self.msg_service = MessageService()
        self.db_conn = None

    # Get connection to database using singleton design pattern
    def get_db_connection(self, max_retries=5):
        if self.db_conn is None:
            """Подключение к БД с ретраями"""
            db_config = {
                'host': os.getenv('DB_HOST', 'localhost'),
                'port': int(os.getenv('DB_PORT', '5432')),
                'database': os.getenv('DB_NAME', 'financial_radar'),
                'user': os.getenv('DB_USER', 'postgres'),
                'password': os.getenv('DB_PASSWORD', 'Kl_1298ughR')
            }

            for attempt in range(max_retries):
                try:
                    self.db_conn = psycopg2.connect(**db_config)
                    self.db_conn.autocommit = False
                    logger.info('Успешное подключение к БД')
                    return self.db_conn
                except Exception as e:
                    wait_time = 2 ** attempt
                    logger.error(f'Ошибка подключения к БД (попытка {attempt + 1}/{max_retries}): {e}')
                    if attempt < max_retries - 1:
                        time.sleep(wait_time)

            raise Exception('Не удалось подключиться к БД')
        else:
            return self.db_conn

    def save_transaction_result(self, tx: Dict, result: Dict):
        """Сохранение результата обработки в БД"""
        try:
            tx = tx['data']
            self.get_db_connection()
            with self.db_conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO transactions
                    (transaction_id, correlation_id, timestamp, from_account, from_name,
                     to_account, to_name, amount, currency, status, rule_ids, processing_time,
                     ip_address, country, city, channel, description, risk_score)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (transaction_id, timestamp) DO UPDATE SET
                        status = EXCLUDED.status,
                        rule_ids = EXCLUDED.rule_ids,
                        processing_time = EXCLUDED.processing_time
                """, (
                    tx['transaction_id'],
                    tx['correlation_id'],
                    tx['timestamp'],
                    tx['sender_account'],
                    tx.get('from_name'),
                    tx['receiver_account'],
                    tx.get('to_name'),
                    tx['amount'],
                    tx.get('currency', 'RUB'),
                    result['status'],
                    result['rule_ids'],
                    result['processing_time'],
                    tx.get('ip_address'),
                    tx.get('country'),
                    tx.get('city'),
                    tx.get('channel'),
                    tx.get('description'),
                    tx.get('risk_score')
                ))

            self.db_conn.commit()
            logger.info("Transaction committed " + tx['correlation_id'])

            # Если ALERT, отправляем в очередь уведомлений
            if result['status'] == 'ALERT':
                self.msg_service.send_notification(self.get_db_connection(), tx, result)

        except Exception as e:
            self.db_conn.rollback()
            logger.error(f'Ошибка сохранения результата: {e}', extra={
                'correlation_id': tx.get('correlation_id')
            })
            raise

    def get_transactions(self, count: int, status_filter: str = None):
        """
        Получить последние 'count' транзакций из таблицы transactions (по убыванию timestamp)
        :param count: количество транзакций для выборки
        :param status_filter: опциональный фильтр по статусу (например, 'ALERT', 'OK', 'SUSPICIOUS')
        """
        try:
            self.get_db_connection()
            with self.db_conn.cursor() as cur:
                if status_filter:
                    # Фильтрация по статусу
                    cur.execute("""
                        SELECT transaction_id, correlation_id, timestamp, from_account, from_name,
                               to_account, to_name, amount, currency, status, rule_ids,
                               processing_time, ip_address, country, city, channel, description, risk_score
                        FROM transactions
                        WHERE status = %s
                        ORDER BY timestamp DESC
                        LIMIT %s
                    """, (status_filter, count))
                else:
                    # Без фильтра — все транзакции
                    cur.execute("""
                        SELECT transaction_id, correlation_id, timestamp, from_account, from_name,
                               to_account, to_name, amount, currency, status, rule_ids,
                               processing_time, ip_address, country, city, channel, description, risk_score
                        FROM transactions
                        ORDER BY timestamp DESC
                        LIMIT %s
                    """, (count,))

                columns = [desc[0] for desc in cur.description]
                rows = cur.fetchall()

            transactions = [dict(zip(columns, row)) for row in rows]
            logger.info(f"Получено {len(transactions)} транзакций из БД (статус: {status_filter or 'ВСЕ'})")

            return transactions

        except Exception as e:
            logger.error(f'Ошибка при получении транзакций: {e}')
            raise

    def get_all_transactions(self, status_filter: str = None):
        """
        Получить последние 'count' транзакций из таблицы transactions (по убыванию timestamp)
        :param count: количество транзакций для выборки
        :param status_filter: опциональный фильтр по статусу (например, 'ALERT', 'OK', 'SUSPICIOUS')
        """
        try:
            self.get_db_connection()
            with self.db_conn.cursor() as cur:
                if status_filter:
                    # Фильтрация по статусу
                    cur.execute("""
                        SELECT transaction_id, correlation_id, timestamp, from_account, from_name,
                               to_account, to_name, amount, currency, status, rule_ids,
                               processing_time, ip_address, country, city, channel, description, risk_score
                        FROM transactions
                        WHERE status = %s
                        ORDER BY timestamp DESC
                    """, (status_filter, ))
                else:
                    # Без фильтра — все транзакции
                    cur.execute("""
                        SELECT transaction_id, correlation_id, timestamp, from_account, from_name,
                               to_account, to_name, amount, currency, status, rule_ids,
                               processing_time, ip_address, country, city, channel, description, risk_score
                        FROM transactions
                        ORDER BY timestamp DESC
                    """)

                columns = [desc[0] for desc in cur.description]
                rows = cur.fetchall()

            transactions = [dict(zip(columns, row)) for row in rows]
            logger.info(f"Получено {len(transactions)} транзакций из БД (статус: {status_filter or 'ВСЕ'})")

            return transactions

        except Exception as e:
            logger.error(f'Ошибка при получении транзакций: {e}')
            raise

    def get_transaction_by_id(self, transaction_id: str):
        """
        Получить транзакцию по её ID
        :param transaction_id: ID транзакции
        :return: словарь с данными транзакции или None, если не найдено
        """
        try:
            self.get_db_connection()
            with self.db_conn.cursor() as cur:
                cur.execute("""
                    SELECT transaction_id, correlation_id, timestamp, from_account, from_name,
                           to_account, to_name, amount, currency, status, rule_ids,
                           processing_time, ip_address, country, city, channel, description, risk_score
                    FROM transactions
                    WHERE transaction_id = %s
                    LIMIT 1
                """, (transaction_id,))

                row = cur.fetchone()
                if not row:
                    logger.info(f"Транзакция с ID {transaction_id} не найдена")
                    return None

                columns = [desc[0] for desc in cur.description]
                transaction = dict(zip(columns, row))
                logger.info(f"Транзакция с ID {transaction_id} получена из БД")
                return transaction

        except Exception as e:
            logger.error(f'Ошибка при получении транзакции по ID {transaction_id}: {e}')
            raise

    def update_transaction_status(self, transaction_id: str, new_status: str):
        """
        Обновить статус транзакции по её ID
        :param transaction_id: ID транзакции
        :param new_status: новый статус транзакции
        :return: True, если обновление прошло успешно, иначе False
        """
        try:
            self.get_db_connection()
            with self.db_conn.cursor() as cur:
                cur.execute("""
                    UPDATE transactions
                    SET status = %s
                    WHERE transaction_id = %s
                """, (new_status, transaction_id))

                if cur.rowcount == 0:
                    logger.info(f"Транзакция с ID {transaction_id} не найдена для обновления")
                    return False

                self.db_conn.commit()
                logger.info(f"Статус транзакции с ID {transaction_id} обновлён на '{new_status}'")
                return True

        except Exception as e:
            logger.error(f"Ошибка при обновлении статуса транзакции {transaction_id}: {e}")
            self.db_conn.rollback()
            raise

    def get_all_rules(self, enabled: bool = None):
        """
        Получить все правила из таблицы rules
        :param enabled: опциональный фильтр по статусу активности правила (True/False)
        :return: список словарей с данными правил
        """
        try:
            self.get_db_connection()
            with self.db_conn.cursor() as cur:
                if enabled is not None:
                    # Фильтрация по enabled
                    cur.execute("""
                        SELECT rule_id, rule_type, name, description, enabled, priority,
                               params, version, created_at, updated_at
                        FROM rules
                        WHERE enabled = %s
                        ORDER BY priority ASC, created_at DESC
                    """, (enabled,))
                else:
                    # Без фильтра — все правила
                    cur.execute("""
                        SELECT rule_id, rule_type, name, description, enabled, priority,
                               params, version, created_at, updated_at
                        FROM rules
                        ORDER BY priority ASC, created_at DESC
                    """)

                columns = [desc[0] for desc in cur.description]
                rows = cur.fetchall()

            rules = [dict(zip(columns, row)) for row in rows]
            logger.info(f"Получено {len(rules)} правил из БД (enabled: {enabled if enabled is not None else 'ВСЕ'})")
            return rules

        except Exception as e:
            logger.error(f'Ошибка при получении всех правил: {e}')
            raise

    def get_rule_by_id(self, rule_id: str):
        """
        Получить правило по его ID
        :param rule_id: ID правила
        :return: словарь с данными правила или None, если не найдено
        """
        try:
            self.get_db_connection()
            with self.db_conn.cursor() as cur:
                cur.execute("""
                    SELECT rule_id, rule_type, name, description, enabled, priority,
                           params, version, created_at, updated_at
                    FROM rules
                    WHERE rule_id = %s
                    LIMIT 1
                """, (rule_id,))

                row = cur.fetchone()
                if not row:
                    logger.info(f"Правило с ID {rule_id} не найдено")
                    return None

                columns = [desc[0] for desc in cur.description]
                rule = dict(zip(columns, row))
                logger.info(f"Правило с ID {rule_id} получено из БД")
                return rule

        except Exception as e:
            logger.error(f'Ошибка при получении правила по ID {rule_id}: {e}')
            raise

    def get_audit_logs(self, file_path="app.log", count: int = 100):
        """
        Получить последние N аудиторских логов из файла и распарсить их в словари.
        Формат строки:
        2025-10-25 19:44:13,514 [INFO] src.web.publishers.transaction_publisher: Message text...
        """
        log_pattern = re.compile(
            r"^(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3}) "
            r"\[(?P<level>[A-Z]+)\] "
            r"(?P<component>[^:]+): "
            r"(?P<message>.*)$"
        )

        logs = []
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                lines = f.readlines()[-count:]

            for line in lines:
                match = log_pattern.match(line.strip())
                if match:
                    logs.append(match.groupdict())

            logger.info(f"Прочитано {len(logs)} из {count} логов из {file_path}")
            return logs

        except FileNotFoundError:
            logger.error(f"Файл логов не найден: {file_path}")
            return []

        except Exception as e:
            logger.error(f"Ошибка при чтении логов: {e}")
            return []

    def create_rule(self, rule_id, name, rule_type, priority, enabled, params, description=""):
        self.get_db_connection()
        with self.db_conn.cursor() as cur:
            cur.execute("""
                INSERT INTO rules (rule_id, name, rule_type, priority, enabled, params, description)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (rule_id, name, rule_type, priority, enabled, json.dumps(params), description))
        self.db_conn.commit()
