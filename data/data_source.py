import json
import random
import uuid
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Any
import os


class MockDataSource:
    """Mock data source that generates sample data for local development"""

    def __init__(self):
        self.transactions_cache = []
        self.rules_cache = []
        self.audit_logs_cache = []
        self.scenarios_cache = []
        self._generate_sample_data()

    def _generate_sample_data(self):
        """Генерировать тестовые данные для разработки"""
        # Генерировать тестовые транзакции
        self.transactions_cache = self._generate_transactions(1000)

        # Генерировать тестовые правила
        self.rules_cache = self._generate_rules()

        # Генерировать тестовые аудиторские логи
        self.audit_logs_cache = self._generate_audit_logs(500)

        # Генерировать тестовые сценарии
        self.scenarios_cache = self._generate_scenarios()


    def _generate_transactions(self, count: int) -> List[Dict]:
        """Генерировать тестовые транзакции"""
        transactions = []
        accounts = [
            "ACC877572", "ACC996662", "ACC388389", "ACC419665", "ACC123456",
            "ACC789012", "ACC345678", "ACC901234", "ACC567890", "ACC234567"
        ]
        transaction_types = ["withdrawal", "deposit", "transfer", "payment"]
        merchant_categories = ["utilities", "online", "entertainment", "travel", "grocery", "retail", "restaurant", "other"]
        locations = ["Tokyo", "London", "Sydney", "Toronto", "Berlin", "New York", "Dubai", "Singapore", "Moscow", "Paris"]
        devices = ["mobile", "atm", "pos", "web"]
        payment_channels = ["card", "ACH", "wire_transfer", "UPI"]
        fraud_types = ["identity_theft", "card_cloning", "account_takeover", "money_laundering", None]

        base_time = datetime.now() - timedelta(days=7)

        for i in range(count):
            transaction_id = f"TXN-{1000 + i:06d}"
            correlation_id = str(uuid.uuid4())

            # Случайное распределение статусов: 80% OK, 15% ALERT, 5% ERROR
            status_rand = random.random()
            if status_rand < 0.8:
                status = "OK"
                is_fraud = False
                fraud_type = None
            elif status_rand < 0.95:
                status = "ALERT"
                is_fraud = True
                fraud_type = random.choice([f for f in fraud_types if f is not None])
            else:
                status = "ERROR"
                is_fraud = False
                fraud_type = None

            # Генерировать rule_ids для ALERT транзакций
            rule_ids = []
            if status == "ALERT":
                rule_ids = random.sample(["R-001", "R-002", "R-003", "R-004"],
                                       random.randint(1, 3))
            elif status == "ERROR":
                rule_ids = ["R-ERROR"]

            # Генерировать все поля с реальными данными
            sender_acc = random.choice(accounts)
            receiver_acc = random.choice(accounts)
            # Убедиться что отправитель и получатель разные
            while receiver_acc == sender_acc:
                receiver_acc = random.choice(accounts)

            transaction = {
                "timestamp": (base_time + timedelta(minutes=i*5)).isoformat(),
                "transaction_id": transaction_id,
                "correlation_id": correlation_id,
                "sender_account": sender_acc,
                "receiver_account": receiver_acc,
                "amount": round(random.uniform(100, 1000000), 2),
                "transaction_type": random.choice(transaction_types),
                "merchant_category": random.choice(merchant_categories),
                "location": random.choice(locations),
                "device_used": random.choice(devices),
                "is_fraud": is_fraud,
                "fraud_type": fraud_type,
                "time_since_last_transaction": round(random.uniform(-2, 24), 2),
                "spending_deviation_score": random.randint(0, 50),
                "velocity_score": round(random.uniform(0, 1), 2),
                "geo_anomaly_score": round(random.uniform(0, 1), 2),
                "payment_channel": random.choice(payment_channels),
                "ip_address": f"{random.randint(1,255)}.{random.randint(1,255)}.{random.randint(1,255)}.{random.randint(1,255)}",
                "device_hash": f"D{random.randint(1000000, 9999999)}",
                "status": status,
                "rule_ids": ",".join(rule_ids) if rule_ids else "",
                "processing_time": round(random.uniform(10, 500), 2),
                "risk_score": round(random.uniform(0, 1), 3) if status == "ALERT" else 0.0
            }
            transactions.append(transaction)

        # Сортировать по убыванию времени
        transactions.sort(key=lambda x: x["timestamp"], reverse=True)

        # Debug: print first transaction to see what's being generated
        if transactions:
            print("=== DEBUG: First generated transaction ===")
            first_tx = transactions[0]
            for key, value in first_tx.items():
                print(f"  {key}: {value}")
            print("=== END DEBUG ===")

        return transactions

    def _generate_rules(self) -> List[Dict]:
        """Генерировать тестовые правила"""
        return [
            {
                "id": "R-001",
                "name": "Большая сумма",
                "type": "threshold",
                "enabled": True,
                "priority": 1,
                "description": "Транзакции свыше 500,000 рублей",
                "params": {"field": "amount", "operator": ">", "value": 500000},
                "created_at": "2024-01-01T00:00:00",
                "updated_at": "2024-01-15T10:30:00"
            },
            {
                "id": "R-002",
                "name": "Ночные транзакции",
                "type": "pattern",
                "enabled": True,
                "priority": 2,
                "description": "Транзакции между 23:00 и 06:00",
                "params": {"time_start": "23:00", "time_end": "06:00"},
                "created_at": "2024-01-02T00:00:00",
                "updated_at": "2024-01-16T14:20:00"
            },
            {
                "id": "R-003",
                "name": "Частые переводы",
                "type": "pattern",
                "enabled": True,
                "priority": 3,
                "description": "Более 5 транзакций за 10 минут",
                "params": {"window_minutes": 10, "max_count": 5},
                "created_at": "2024-01-03T00:00:00",
                "updated_at": "2024-01-17T09:15:00"
            },
            {
                "id": "R-004",
                "name": "ML Модель",
                "type": "ml",
                "enabled": True,
                "priority": 4,
                "description": "Машинное обучение для выявления аномалий",
                "params": {"model_version": "v1.2", "threshold": 0.7},
                "created_at": "2024-01-04T00:00:00",
                "updated_at": "2024-01-18T16:45:00"
            },
            {
                "id": "R-005",
                "name": "Заблокированное правило",
                "type": "threshold",
                "enabled": False,
                "priority": 5,
                "description": "Тестовое отключенное правило",
                "params": {"field": "amount", "operator": ">", "value": 1000000},
                "created_at": "2024-01-05T00:00:00",
                "updated_at": "2024-01-19T11:30:00"
            }
        ]

    def _generate_audit_logs(self, count: int) -> List[Dict]:
        """Генерировать тестовые аудиторские логи"""
        logs = []
        actions = ["CREATE", "UPDATE", "DELETE", "ENABLE", "DISABLE"]
        users = ["admin", "analyst", "operator"]
        entities = ["rule", "transaction", "user", "config"]

        base_time = datetime.now() - timedelta(days=3)

        for i in range(count):
            log = {
                "timestamp": (base_time + timedelta(minutes=i*2)).isoformat(),
                "action": random.choice(actions),
                "entity_type": random.choice(entities),
                "entity_id": f"ENT-{random.randint(1, 100):03d}",
                "user": random.choice(users),
                "details": f"Действие {random.choice(actions)} для {random.choice(entities)}",
                "ip_address": f"10.0.{random.randint(1,255)}.{random.randint(1,255)}"
            }
            logs.append(log)

        # Сортировать по убыванию времени
        logs.sort(key=lambda x: x["timestamp"], reverse=True)
        return logs

    def _generate_scenarios(self) -> List[Dict]:
        """Генерировать тестовые сценарии"""
        return [
            {
                "id": "SCN-001",
                "name": "Большая транзакция",
                "description": "Отправка крупной суммы",
                "type": "threshold",
                "enabled": True
            },
            {
                "id": "SCN-002",
                "name": "Ночной перевод",
                "description": "Транзакция в ночное время",
                "type": "pattern",
                "enabled": True
            },
            {
                "id": "SCN-003",
                "name": "Серия мелких переводов",
                "description": "Множественные небольшие транзакции",
                "type": "pattern",
                "enabled": True
            }
        ]

    def get_transactions(self, count: int = 100, status_filter: Optional[str] = None) -> List[Dict]:
        """Получить транзакции с необязательным фильтром статуса"""
        transactions = self.transactions_cache.copy()

        if status_filter:
            transactions = [t for t in transactions if t["status"] == status_filter]

        return transactions[:count]

    def get_transaction_by_id(self, transaction_id: str) -> Optional[Dict]:
        """Получить транзакцию по ID"""
        for transaction in self.transactions_cache:
            if transaction["transaction_id"] == transaction_id:
                return transaction
        return None

    def get_rules(self, enabled_filter: Optional[str] = None) -> List[Dict]:
        """Получить правила с необязательным фильтром enabled"""
        rules = self.rules_cache.copy()

        if enabled_filter is not None:
            enabled = enabled_filter.lower() == "true"
            rules = [r for r in rules if r["enabled"] == enabled]

        return rules

    def get_rule_by_id(self, rule_id: str) -> Optional[Dict]:
        """Получить правило по ID"""
        for rule in self.rules_cache:
            if rule["id"] == rule_id:
                return rule
        return None

    def get_audit_logs(self, count: int = 100) -> List[Dict]:
        """Получить аудиторские логи"""
        return self.audit_logs_cache[:count]

    def get_scenarios(self) -> List[Dict]:
        """Получить тестовые сценарии"""
        return self.scenarios_cache

    def refresh_cache(self):
        """Обновить кэш данных"""
        self._generate_sample_data()


def create_data_source(data_source_type: str = "json"):
    """Фабричная функция создания источника данных"""
    if data_source_type == "json":
        return MockDataSource()
    else:
        # Для других типов пока возвращается mock
        return MockDataSource()
