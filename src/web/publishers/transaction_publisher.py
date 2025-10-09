import uuid
import json
import logging
from datetime import datetime
from typing import Dict, Any
from src.web.models.transaction import TransactionRequest
from src.web.services.rabbitmq_service import RabbitMQService

rabbitmq_service = RabbitMQService()


class TransactionPublisher:
    """Издатель транзакций — отправляет сообщения в RabbitMQ"""

    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.queue_name = "transactions"

    def publish_transaction(self, transaction: TransactionRequest) -> Dict[str, Any]:
        """Публикует транзакцию в очередь RabbitMQ"""
        try:
            # Генерация идентификаторов
            transaction_id = f"TXN-{uuid.uuid4().hex[:10].upper()}"
            correlation_id = str(uuid.uuid4())

            # Формируем тело сообщения
            transaction_record = {
                "transaction_id": transaction_id,
                "correlation_id": correlation_id,
                "timestamp": transaction.timestamp.isoformat(),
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

            rabbitmq_service.publish_transaction(transaction_record, correlation_id)

            self.logger.info(
                f"Transaction published to RabbitMQ queue '{self.queue_name}'",
                extra={
                    'transaction_id': transaction_id,
                    'correlation_id': correlation_id,
                    'amount': transaction.amount
                }
            )

            return {
                "transaction_id": transaction_id,
                "correlation_id": correlation_id,
                "status": "accepted",
                "message": "Транзакция отправлена в очередь RabbitMQ"
            }

        except Exception as e:
            self.logger.error(f"Ошибка публикации транзакции: {e}")
            raise
