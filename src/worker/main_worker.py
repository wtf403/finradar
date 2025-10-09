"""
Воркер для обработки транзакций через rule engine
"""
import logging
import os
import signal
import sys
from threading import Thread

from prometheus_client import start_http_server
from pythonjsonlogger import jsonlogger

from src.worker.repositories.transaction_repository import TransactionRepository
from src.web.services.rabbitmq_service import RabbitMQService
from src.worker.services.rule_engine_service import RuleEngineService
from src.worker.services.tg_service import TelegramService

transaction_repository = TransactionRepository()
rabbitmq_service = RabbitMQService()

# Глобальные переменные
shutdown_flag = False
db_conn = None
mq_connection = None
mq_channel = None
rule_engine = None

# Logging configuration
logger = logging.getLogger(__name__)
handler = logging.StreamHandler(sys.stdout)
formatter = jsonlogger.JsonFormatter(
    '%(timestamp)s %(level)s %(name)s %(correlation_id)s %(message)s'
)
handler.setFormatter(formatter)
logger.addHandler(handler)
logger.setLevel(logging.INFO)


def signal_handler(signum, frame):
    """Обработка сигналов для graceful shutdown"""
    global shutdown_flag
    logger.info(f'Получен сигнал {signum}, начинаем graceful shutdown')
    shutdown_flag = True


signal.signal(signal.SIGTERM, signal_handler)
signal.signal(signal.SIGINT, signal_handler)


def main():
    """Основной цикл воркера"""
    global db_conn, mq_connection, mq_channel, rule_engine

    worker_id = os.getenv('WORKER_ID', 'unknown')
    logger.info(f'Запуск воркера {worker_id}')

    # Запуск Prometheus метрик
    start_http_server(9091)

    # Подключение к БД
    db_conn = transaction_repository.get_db_connection()

    # Инициализация и запуск Telegram-сервиса в отдельном потоке
    tg_service = TelegramService()
    tg_thread = Thread(target=tg_service.start, daemon=True)
    tg_thread.start()

    # Инициализация rule engine
    rule_engine = RuleEngineService(db_conn, tg_service)

    # Подключение к RabbitMQ
    mq_connection, mq_channel = rabbitmq_service.get_connection()

    queue_name = os.getenv('QUEUE_NAME', 'transactions')

    def callback_wrapper(ch, method, properties, body):
        rule_engine.process_message(ch, method, properties, body)

    # Настройка consumer
    mq_channel.basic_qos(prefetch_count=1)
    mq_channel.basic_consume(
        queue=queue_name,
        on_message_callback=callback_wrapper
    )

    logger.info(f'Воркер готов к обработке сообщений из очереди {queue_name}')

    try:
        # Основной цикл потребления
        while not shutdown_flag:
            mq_connection.process_data_events(time_limit=1)
    except KeyboardInterrupt:
        logger.info('Получен сигнал прерывания')
    finally:
        logger.info('Завершение работы воркера')
        if mq_channel:
            mq_channel.close()
        if mq_connection:
            mq_connection.close()
        if db_conn:
            db_conn.close()


if __name__ == '__main__':
    main()
