import uuid
import json
import logging
from datetime import datetime
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field
from src.web.models.transaction import TransactionRequest
from src.web.services.rabbitmq_service import RabbitMQService

rabbitmq_service = RabbitMQService()


class MockTransactionPublisher:
    """Мок-издатель транзакций для локальной разработки"""

    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.published_transactions = []

    def publish_transaction(self, transaction: TransactionRequest) -> Dict[str, Any]:
        """Опубликовать транзакцию в мок-очереди"""
        try:
            # Генерировать ID
            transaction_id = f"TXN-{1000 + len(self.published_transactions):06d}"
            correlation_id = str(uuid.uuid4())

            # Создать запись транзакции
            transaction_record = {
                "transaction_id": transaction_id,
                "correlation_id": correlation_id,
                "timestamp": datetime.now().isoformat(),
                "sender_account": transaction.sender_account,
                "receiver_account": transaction.receiver_account,
                "amount": transaction.amount,
                "transaction_type": transaction.transaction_type,
                "merchant_category": transaction.merchant_category,
                "location": transaction.location,
                "device_used": transaction.device_used,
                "payment_channel": transaction.payment_channel,
                "ip_address": transaction.ip_address,
                "device_hash": transaction.device_hash,
                "is_fraud": False,
                "fraud_type": None,
                "time_since_last_transaction": 0.0,
                "spending_deviation_score": 0,
                "velocity_score": 0.0,
                "geo_anomaly_score": 0.0,
                "status": "PENDING"
            }

            # Сохранить в мок-очереди
            self.published_transactions.append(transaction_record)

            self.logger.info(f"Транзакция опубликована", extra={
                'transaction_id': transaction_id,
                'correlation_id': correlation_id,
                'amount': transaction.amount
            })

            return {
                "transaction_id": transaction_id,
                "correlation_id": correlation_id,
                "status": "accepted",
                "message": "Транзакция поставлена в очередь на обработку"
            }

        except Exception as e:
            self.logger.error(f"Ошибка публикации транзакции: {e}")
            raise
