import json
import logging
import os
import time

import pika

logger = logging.getLogger(__name__)


# Класс для реализации работы с RabbitMQ
class RabbitMQService:

    def __init__(self):
        self.connection = None
        self.channel = None
        self.queue_name = os.getenv('QUEUE_NAME', 'transactions')
        self.get_connection()

    def get_connection(self, max_retries=5):
        # Singleton
        if self.connection is None or self.connection.is_closed:
            """Подключение к RabbitMQ с ретраями"""
            credentials = pika.PlainCredentials(
                os.getenv('RABBITMQ_USER', 'admin'),
                os.getenv('RABBITMQ_PASSWORD', 'changeme_rabbitmq_password')
            )

            parameters = pika.ConnectionParameters(
                host=os.getenv('RABBITMQ_HOST', 'localhost'),
                port=int(os.getenv('RABBITMQ_PORT', '5672')),
                virtual_host=os.getenv('RABBITMQ_VHOST', '/'),
                credentials=credentials,
                heartbeat=600,
                blocked_connection_timeout=300
            )

            for attempt in range(max_retries):
                try:
                    self.connection = pika.BlockingConnection(parameters)
                    self.channel = self.connection.channel()

                    queue_name = os.getenv('QUEUE_NAME', 'transactions')
                    self.channel.queue_declare(queue=queue_name, durable=True)

                    logger.info(f'Успешное подключение к RabbitMQ, очередь: {queue_name}')
                    return self.connection, self.channel
                except Exception as e:
                    wait_time = 2 ** attempt
                    logger.error(f'Ошибка подключения к RabbitMQ (попытка {attempt + 1}/{max_retries}): {e}')
                    if attempt < max_retries - 1:
                        time.sleep(wait_time)

            raise Exception('Не удалось подключиться к RabbitMQ')
        else:
            return self.connection, self.channel

    def publish_transaction(self, transaction: dict, correlation_id: str):
        """Publish a transaction to RabbitMQ"""
        if not self.channel or self.connection.is_closed:
            self.get_connection()
        print(transaction)
        self.channel.basic_publish(
            exchange='',
            routing_key=self.queue_name,
            body=json.dumps(transaction),
            properties=pika.BasicProperties(
                delivery_mode=2,  # persistent
                correlation_id=correlation_id
            )
        )
        print("transaction published")

    def close_connection(self):
        self.channel.close()
        self.connection.close()
