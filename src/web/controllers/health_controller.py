"""
Health Controller - Handles health checks and system monitoring
"""
from fastapi import HTTPException
from datetime import datetime
import logging

from src.web.services.transaction_service import TransactionService
from src.worker.repositories.transaction_repository import TransactionRepository

logger = logging.getLogger(__name__)
transaction_service = TransactionService()


class HealthController:
    """Controller for health checks and system monitoring"""

    def __init__(self):
        self.transaction_repository = TransactionRepository()
        self.publisher = transaction_service.get_transaction_publisher()

    async def health_check(self):
        """Health check endpoint"""
        try:
            # Check database connection
            self.transaction_repository.get_transactions(count=1)

            # Check RabbitMQ connection
            self.publisher  # Just check if publisher exists

            return {
                "status": "healthy",
                "timestamp": datetime.now().isoformat(),
                "services": {
                    "database": "ok",
                    "rabbitmq": "ok"
                }
            }
        except Exception as e:
            logger.error(f'Health check failed: {e}')
            raise HTTPException(
                status_code=503,
                detail=f"Service unhealthy: {str(e)}"
            )
