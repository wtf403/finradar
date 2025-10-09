"""
Admin Controller - Handles admin panel and dashboard pages
"""
import logging
from datetime import datetime

from fastapi import Request

from src.worker.repositories.transaction_repository import TransactionRepository

logger = logging.getLogger(__name__)


class AdminController:
    """Controller for admin panel operations"""

    def __init__(self, templates):
        self.transaction_repository = TransactionRepository()
        self.templates = templates

    def get_columns(self):
        """Get column definitions for tables"""
        return [
            {'key': 'timestamp', 'label': 'Время'},
            {'key': 'transaction_id', 'label': 'ID транзакции'},
            {'key': 'correlation_id', 'label': 'Correlation ID'},
            {'key': 'sender_account', 'label': 'Счёт отправителя'},
            {'key': 'receiver_account', 'label': 'Счёт получателя'},
            {'key': 'amount', 'label': 'Сумма'},
            {'key': 'transaction_type', 'label': 'Тип транзакции'},
            {'key': 'merchant_category', 'label': 'Категория мерчанта'},
            {'key': 'location', 'label': 'Местоположение'},
            {'key': 'device_used', 'label': 'Устройство'},
            {'key': 'is_fraud', 'label': 'Мошенничество'},
            {'key': 'fraud_type', 'label': 'Тип мошенничества'},
            {'key': 'time_since_last_transaction', 'label': 'Время с последней'},
            {'key': 'spending_deviation_score', 'label': 'Отклонение трат'},
            {'key': 'velocity_score', 'label': 'Скорость'},
            {'key': 'geo_anomaly_score', 'label': 'Гео-аномалия'},
            {'key': 'payment_channel', 'label': 'Канал платежа'},
            {'key': 'ip_address', 'label': 'IP адрес'},
            {'key': 'device_hash', 'label': 'Хэш устройства'},
            {'key': 'status', 'label': 'Статус'},
            {'key': 'rule_ids', 'label': 'Правила'},
            {'key': 'risk_score', 'label': 'Риск'},
            {'key': 'processing_time', 'label': 'Время обработки'}
        ]

    async def index(self, request: Request):
        """Main dashboard page"""
        initial_transactions = self.transaction_repository.get_transactions(count=100)
        all_transactions = self.transaction_repository.get_transactions(count=10000)
        return self.templates.TemplateResponse(
            "transactions.html",
            {
                "request": request,
                "active_page": "transactions",
                "active_tab": "all",
                "view_type": "all",
                "columns": self.get_columns(),
                "transactions": initial_transactions,
                "total_count": len(all_transactions),
                "showing_count": len(initial_transactions),
                "last_update": datetime.now().strftime("%H:%M:%S")
            }
        )

    async def transactions_page(self, request: Request, tab: str = "all"):
        """Transactions page with filtering"""
        status_filter = None
        if tab == "alerts":
            status_filter = "ALERT"
        elif tab == "errors":
            status_filter = "ERROR"

        initial_transactions = self.transaction_repository.get_transactions(count=100, status_filter=status_filter)
        all_transactions = self.transaction_repository.get_transactions(count=10000, status_filter=status_filter)

        return self.templates.TemplateResponse(
            "transactions.html",
            {
                "request": request,
                "active_page": "transactions",
                "active_tab": tab,
                "view_type": tab,
                "columns": self.get_columns(),
                "transactions": initial_transactions,
                "total_count": len(all_transactions),
                "showing_count": len(initial_transactions),
                "last_update": datetime.now().strftime("%H:%M:%S")
            }
        )

    async def rules_page(self, request: Request, tab: str = "list", rule: str = "R-001"):
        """Rules management page"""
        rules_data = self.transaction_repository.get_all_rules()
        rule_data = self.transaction_repository.get_rule_by_id(rule)

        if not rule_data and rules_data:
            rule_data = rules_data[0]

        return self.templates.TemplateResponse(
            "rules.html",
            {
                "request": request,
                "active_page": "rules",
                "active_tab": tab,
                "selected_rule": rule_data
            }
        )

    async def logs_page(self, request: Request, tab: str = "events"):
        """Logs and audit page"""
        return self.templates.TemplateResponse(
            "logs.html",
            {"request": request, "active_page": "logs", "active_tab": tab}
        )

    async def stats_page(self, request: Request):
        """Statistics page"""
        return self.templates.TemplateResponse(
            "stats.html",
            {"request": request, "active_page": "stats"}
        )

    async def generator_page(self, request: Request, tab: str = "manual"):
        """Transaction generator page"""
        return self.templates.TemplateResponse(
            "generator.html",
            {"request": request, "active_page": "generator", "active_tab": tab}
        )
