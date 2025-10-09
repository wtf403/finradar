import logging
import os
from datetime import datetime
from typing import Dict

logger = logging.getLogger(__name__)


# Класс для работы с сообщениями
class MessageService:

    def send_notification(self, db_conn, tx: Dict, result: Dict):
        """Отправка уведомления в очередь"""
        try:
            with db_conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO notifications
                    (transaction_id, channel, destination, status, next_attempt_at)
                    VALUES (%s, %s, %s, %s, %s)
                """, (
                    tx['transaction_id'],
                    'email',  # или webhook, telegram
                    os.getenv('ALERT_EMAIL_TO', 'analyst@company.com'),
                    'NEW',
                    datetime.now()
                ))
            db_conn.commit()
        except Exception as e:
            logger.error(f'Ошибка создания уведомления: {e}')
