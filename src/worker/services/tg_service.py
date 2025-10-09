import os
import logging
import time
import threading
from datetime import datetime, timedelta
import pytz
import telebot
import schedule

from src.worker.services.email_service import EmailService


class TelegramService:
    """Telegram bot service for alerts and daily reports."""

    def __init__(self):
        # Load configuration
        self.BOT_TOKEN = os.getenv('BOT_TOKEN', "8336693930:AAEtKLxCxE_t-kfx1rdYeVC9FY9EVgh5_XQ")
        self.CHAT_ID = os.getenv('CHAT_ID', "812294333")
        self.moscow_tz = pytz.timezone('Europe/Moscow')
        self.email_service = EmailService()

        # Init bot
        self.bot = telebot.TeleBot(self.BOT_TOKEN)
        self._register_handlers()

        # Logging
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s - %(levelname)s - %(message)s"
        )
        logging.info("TelegramService initialized.")

        # Schedule daily job
        schedule.every().day.at("23:59").do(self.job_send_and_create_new_report)

    # ==========================================================
    #                      TELEGRAM HANDLERS
    # ==========================================================

    def send_message(self, text: str, chat_id: str = None):
        """Send a custom message to Telegram."""
        chat_id = chat_id or self.CHAT_ID
        try:
            self.bot.send_message(chat_id, text)
            logging.info(f"📨 Sent message to chat {chat_id}: {text}")
        except Exception as e:
            logging.error(f"❌ Failed to send message: {e}")

    def _register_handlers(self):
        @self.bot.message_handler(commands=['start'])
        def start(message):
            self.bot.send_message(
                message.chat.id,
                "Привет! Сюда будут приходить уведомления о подозрительных операциях."
            )
            logging.info(f"User started bot. Chat ID: {message.chat.id}")
            self.bot.send_message(message.chat.id, f"Ваш chat_id: {message.chat.id}")

        @self.bot.message_handler(commands=['report'])
        def manual_report(message):
            today_str = datetime.now(self.moscow_tz).strftime('%Y-%m-%d')
            filename = f'daily_report_{today_str}.txt'
            if os.path.exists(filename):
                self.send_daily_report(filename, today_str, message.chat.id)
            else:
                self.bot.send_message(message.chat.id, "Отчёт за сегодня ещё не создан.")

    # ==========================================================
    #                      PUBLIC METHODS
    # ==========================================================

    def start(self):
        """Start Telegram bot and scheduler in background threads."""
        logging.info("Starting Telegram service...")

        # Start polling in background
        bot_thread = threading.Thread(target=self._run_bot, daemon=True)
        bot_thread.start()

        # Start scheduler in background
        scheduler_thread = threading.Thread(target=self._run_scheduler, daemon=True)
        scheduler_thread.start()

        # Keep service alive
        logging.info("TelegramService running. Press Ctrl+C to stop.")
        try:
            while True:
                time.sleep(5)
        except KeyboardInterrupt:
            logging.info("TelegramService stopped manually.")

    def send_fraud_summary(self, low_count: int, middle_count: int, high_count: int):
        """Send hourly fraud summary message."""
        text = (
            f'За последний час поступило {low_count + middle_count + high_count} подозрительных операций:\n'
            f'\t⬜ {low_count} операций\n'
            f'\t🟨 {middle_count} операций\n'
            f'\t🟥 {high_count} операций'
        )
        self.bot.send_message(self.CHAT_ID, text)
        logging.info("Sent fraud summary to Telegram.")

    def send_daily_report(self, file_name: str, date_label: str, chat_id: str = None):
        """Send a daily report file to Telegram."""
        chat_id = chat_id or self.CHAT_ID
        if not os.path.exists(file_name):
            logging.warning(f"Report file {file_name} not found.")
            return
        with open(file_name, 'rb') as doc:
            self.bot.send_document(chat_id, doc, caption=f"Отчёт за {date_label}")
            self.email_service.send_mail_yandex("")
        logging.info(f"Отправлен ежедневный отчёт за {date_label}")

    def append_to_current_file(self, transaction_id: str):
        """Append a suspicious transaction to the current daily report."""
        today_str = datetime.now(self.moscow_tz).strftime('%Y-%m-%d')
        filename = self.create_daily_file(today_str)
        with open(filename, 'r', encoding='utf-8') as f:
            line_count = sum(1 for _ in f)
        with open(filename, 'a', encoding='utf-8') as f:
            text = f'{line_count}) Транзакция {transaction_id} признана подозрительной.\n'
            f.write(text)
        logging.info(f"Добавлено в файл {filename}: {text.strip()}")

    # ==========================================================
    #                  INTERNAL HELPER METHODS
    # ==========================================================

    def create_daily_file(self, date_str: str):
        """Create or return existing daily report file."""
        filename = f'daily_report_{date_str}.txt'
        if not os.path.exists(filename):
            with open(filename, 'w', encoding='utf-8') as f:
                f.write(f"Ежедневный отчёт за {date_str}\n")
            logging.info(f"Создан файл {filename}")
        return filename

    def job_send_and_create_new_report(self):
        """Send today’s report and create tomorrow’s report file."""
        today_date = datetime.now(self.moscow_tz).date()
        today_str = today_date.strftime('%Y-%m-%d')
        today_filename = f'daily_report_{today_str}.txt'

        logging.info("Начинаю отправку отчёта за сегодня")
        self.send_daily_report(today_filename, today_str)

        next_day_date = today_date + timedelta(days=1)
        next_day_str = next_day_date.strftime('%Y-%m-%d')
        self.create_daily_file(next_day_str)
        logging.info("Создан файл для завтрашнего дня")

    def _run_bot(self):
        """Run Telegram bot polling loop."""
        while True:
            try:
                self.bot.polling(non_stop=True, timeout=60)
            except Exception as e:
                logging.error(f"Ошибка в polling: {e}")
                time.sleep(5)

    def _run_scheduler(self):
        """Run the scheduler loop in background."""
        while True:
            schedule.run_pending()
            time.sleep(30)



