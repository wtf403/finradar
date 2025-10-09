"""
Transaction Controller - Handles transaction-related API endpoints
"""
import logging
import os

from fastapi import HTTPException
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.status import HTTP_400_BAD_REQUEST

from src.web.models.transaction import TransactionRequest
from src.web.services.IdempotentService import IdempotentService
from src.web.services.transaction_service import TransactionService
from src.web.publishers.transaction_publisher import TransactionPublisher
from src.worker.repositories.transaction_repository import TransactionRepository

logger = logging.getLogger(__name__)
transaction_service = TransactionService()
idempotence_service = IdempotentService()


class TransactionController:
    """Controller for transaction operations"""

    def __init__(self):
        self.transaction_repository = TransactionRepository()
        #self.publisher = transaction_service.get_transaction_publisher()
        self.publisher = TransactionPublisher()

    async def create_transaction(self, transaction: TransactionRequest):
        """
        Create a new transaction - publishes to RabbitMQ queue for processing
        """
        try:
            """
            Getting idempotence result (if we processed this transaction before, just repeat answer)
            """
            result_repetition = idempotence_service.idempotent_get(transaction)
            result = self.publisher.publish_transaction(transaction)
            if result_repetition is None:
                logger.info(f'Transaction created', extra={
                    'correlation_id': result['correlation_id'],
                    'transaction_id': result['transaction_id']
                })
                tr_result = JSONResponse(
                    status_code=202,  # Accepted
                    content=result
                )
                idempotence_service.idempotent_write_transaction(transaction, tr_result)
                return tr_result
            elif result_repetition == "Error":
                raise Exception
            else:
                return result_repetition
        except Exception as e:
            logger.error(f'Error creating transaction: {e}')
            idempotence_service.idempotent_write_transaction(transaction, "Error")
            raise HTTPException(
                status_code=500,
                detail=f"Failed to process transaction: {str(e)}"
            )

    async def get_transactions(self, tab: str = "all", cursor: str = "", limit: int = 50):
        """
        Get transactions with cursor-based pagination
        """
        # Map tab to status filter
        status_filter = None
        if tab == "alerts":
            status_filter = "ALERT"
        elif tab == "errors":
            status_filter = "ERROR"

        all_transactions = self.transaction_repository.get_transactions(count=1000, status_filter=status_filter)

        if cursor:
            cursor_index = next(
                (i for i, t in enumerate(all_transactions) if t['timestamp'] < cursor),
                len(all_transactions)
            )
        else:
            cursor_index = 0

        page_transactions = all_transactions[cursor_index:cursor_index + limit]

        has_more = cursor_index + limit < len(all_transactions)
        next_cursor = page_transactions[-1]['timestamp'] if page_transactions and has_more else None

        return {
            "transactions": page_transactions,
            "has_more": has_more,
            "next_cursor": next_cursor,
            "total_count": len(all_transactions)
        }

    async def get_transaction_detail(self, transaction_id: str):
        """Get transaction by ID"""
        transaction = self.transaction_repository.get_transaction_by_id(transaction_id)

        if transaction:
            return transaction
        return JSONResponse(status_code=404, content={"error": "Transaction not found"})

    async def refresh_cache(self):
        """Refresh data cache"""
        if hasattr(self.transaction_repository, 'refresh_cache'):
            self.data_source.refresh_cache()
        return {"status": "ok", "message": "Cache refreshed"}

    async def make_validation_error(self, request: Request, exc: RequestValidationError):
        tr_result = JSONResponse(
            status_code=HTTP_400_BAD_REQUEST,
            content={
                "error": "validation_failed",
                "details": await transaction_service.create_error_msg_400(exc)
            },
        )
        # Writing for memorizing in idempotent
        key = idempotence_service.make_key_json(await request.json())
        idempotence_service.idempotent_write_key(key, tr_result)

        return tr_result
