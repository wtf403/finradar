import os
import time
import heapq
from src.web.models.transaction import TransactionRequest


class IdempotentService:
    def __init__(self):
        # {key: result} for quick lookup
        self.idempot = {}

        # [(expire_time, key)] for efficient cleanup
        self.expiry_heap = []

        self.EXPIRATION_TIME = int(os.getenv("EXPIRATION_TIME", 15 * 60))

    def _cleanup(self):
        """Lazy cleanup: pop only expired items from the heap. Using heap for efficient cleaning"""
        now = time.time()
        while self.expiry_heap and self.expiry_heap[0][0] <= now:
            expire_time, key = heapq.heappop(self.expiry_heap)
            # Might already be removed if overwritten
            if key in self.idempot:
                del self.idempot[key]

    def make_key_transaction(self, tr: TransactionRequest) -> int:
        return hash(f"{tr.sender_account}|{tr.receiver_account}|{tr.amount}|{tr.timestamp}")

    def make_key_json(self, json: dict) -> int:
        return hash(
            f"{json.get('sender_account')}|{json.get('receiver_account')}|"
            f"{json.get('amount')}|{json.get('timestamp')}"
        )

    def idempotent_get(self, tr: TransactionRequest):
        """Get cached result if still valid."""
        self._cleanup()
        key = self.make_key_transaction(tr)
        return self.idempot.get(key)

    def idempotent_write_transaction(self, tr: TransactionRequest, result):
        """Store new transaction result with expiration."""
        self._cleanup()
        key = self.make_key_transaction(tr)
        expire_time = time.time() + self.EXPIRATION_TIME
        self.idempot[key] = result
        heapq.heappush(self.expiry_heap, (expire_time, key))

    def idempotent_write_key(self, key: str, result):
        """Store by key manually."""
        self._cleanup()
        expire_time = time.time() + self.EXPIRATION_TIME
        self.idempot[key] = result
        heapq.heappush(self.expiry_heap, (expire_time, key))
