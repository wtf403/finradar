from datetime import datetime, timedelta
from collections import defaultdict, deque
from typing import Dict, Deque, Any
import statistics

from pydantic import BaseModel

from src.web.models.transaction import TransactionRequest


class MetricCollectorService:
    """Efficient in-memory service for tracking per-user transaction metrics."""

    def __init__(self, window_days: int = 7):
        self.window_days = window_days
        self.users: Dict[str, Dict[str, Any]] = defaultdict(self._init_user_state)

    def _init_user_state(self) -> Dict[str, Any]:
        """Initial structure for a new user."""
        return {
            "transactions": deque(),     # (timestamp, amount)
            "total_amount": 0.0,
            "count": 0,
            "avg_daily_amount": 0.0,
            "last_tx_time": None,
            "device_history": set(),
            "location_history": set(),
            "ip_history": set(),
        }

    def add_transaction(self, tx: TransactionRequest):
        """Record a new transaction and update user metrics efficiently."""
        user_id = tx.sender_account
        state = self.users[user_id]
        now = tx.timestamp

        # Remove outdated transactions (older than window_days)
        cutoff = now - timedelta(days=self.window_days)
        while state["transactions"] and state["transactions"][0][0] < cutoff:
            old_ts, old_amt = state["transactions"].popleft()
            state["total_amount"] -= old_amt
            state["count"] -= 1

        # 2️⃣ Add the new transaction
        state["transactions"].append((now, tx.amount))
        state["total_amount"] += tx.amount
        state["count"] += 1

        # 3️⃣ Update basic stats
        days_active = max(1, (now - state["transactions"][0][0]).days + 1)
        state["avg_daily_amount"] = state["total_amount"] / days_active

        # 4️⃣ Update behavioral info
        state["last_tx_time"] = now
        if tx.device_used:
            state["device_history"].add(tx.device_used)
        if tx.location:
            state["location_history"].add(tx.location)
        if tx.ip_address:
            state["ip_history"].add(tx.ip_address)

        # 5️⃣ Derived metrics
        state["unique_devices"] = len(state["device_history"])
        state["unique_locations"] = len(state["location_history"])
        state["unique_ips"] = len(state["ip_history"])

    def get_user_metrics(self, user_id: str) -> Dict[str, Any]:
        """Return computed metrics for a given user."""
        state = self.users.get(user_id)
        if not state or not state["count"]:
            return {}

        amounts = [amt for _, amt in state["transactions"]]
        last_amount = amounts[-1] if amounts else 0
        avg_amount = statistics.mean(amounts)
        std_amount = statistics.pstdev(amounts) if len(amounts) > 1 else 0.0

        metrics = {
            "transaction_count": state["count"],
            "avg_daily_amount": round(state["avg_daily_amount"], 2),
            "avg_transaction_amount": round(avg_amount, 2),
            "std_transaction_amount": round(std_amount, 2),
            "last_transaction_time": state["last_tx_time"],
            "unique_devices": state["unique_devices"],
            "unique_locations": state["unique_locations"],
            "unique_ips": state["unique_ips"],
            "sudden_spike_flag": last_amount > avg_amount * 5 if avg_amount > 0 else False,
        }
        return metrics

    def get_all_users(self):
        """Get list of all tracked users."""
        return list(self.users.keys())
