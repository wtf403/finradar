"""
Сервис транзакций для обработки публикации и обработки транзакций
Мок-реализация для локальной разработки без RabbitMQ
"""
import logging
from typing import Optional

from fastapi.exceptions import RequestValidationError

from src.web.publishers.mock_transaction_publisher import MockTransactionPublisher

# Глобальный экземпляр издателя
_transaction_publisher: Optional[MockTransactionPublisher] = None

logger = logging.getLogger(__name__)


class TransactionService:

    def get_transaction_publisher(self) -> MockTransactionPublisher:
        """Получить или создать экземпляр издателя транзакций"""
        global _transaction_publisher
        if _transaction_publisher is None:
            _transaction_publisher = MockTransactionPublisher()
        return _transaction_publisher

    async def create_error_msg_400(self, exc: RequestValidationError):
        errors = {}
        for err in exc.errors():
            loc = err["loc"]
            msg = err["msg"]

            # Define context-aware messages
            if loc[0] == "body":
                errors[loc[-1]] = msg
            elif loc[0] == "query":
                errors[f"query_{loc[-1]}"] = msg
            elif loc[0] == "path":
                errors[f"path_{loc[-1]}"] = msg
            else:
                errors["_general"] = msg
        logger.error("Validation error: " + exc.errors()[0]["msg"])
        return errors
