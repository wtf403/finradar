from prometheus_client import Counter, Histogram, Gauge, start_http_server


class PrometheusService:

    def __init__(self):
        # Метрики Prometheus
        self.transactions_processed = Counter('worker_transactions_processed_total', 'Total processed transactions')
        self.transactions_alerted = Counter('worker_transactions_alerted_total', 'Total alerted transactions')
        self.rule_executions = Counter('worker_rule_executions_total', 'Total rule executions', ['rule_id', 'rule_type'])
        self.rule_triggers = Counter('worker_rule_triggers_total', 'Total rule triggers', ['rule_id'])
        self.processing_time = Histogram('worker_processing_seconds', 'Transaction processing time')
        self.rule_execution_time = Histogram('worker_rule_execution_seconds', 'Rule execution time', ['rule_id'])
        self.queue_size = Gauge('worker_queue_size', 'Current queue size')
        self.active_rules = Gauge('worker_active_rules', 'Number of active rules')
