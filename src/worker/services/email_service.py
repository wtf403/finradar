import logging
import smtplib
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
import os
import pytz

class EmailService:

    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.from_email = os.getenv('YANDEX_EMAIL_FROM', 'dzuba4ar@yandex.ru')
        self.password = os.getenv('YANDEX_APP_PASSWORD', 'drmkquhhvuuudemm')
        self.to_email = os.getenv('YANDEX_EMAIL_TO', 'artemdzuba330@gmail.com')
        self.file_path = 'daily_report_2025-10-26.txt'

    def send_mail_yandex(self, body, file_path=None):
        try:
            self.logger.info("Формируем письмо...")

            moscow_tz = pytz.timezone('Europe/Moscow')
            adjusted_time = datetime.now(moscow_tz) + timedelta(hours=2, minutes=30)
            today_str = adjusted_time.strftime('%Y-%m-%d')
            subject = f'Отчет по подозрительным операциям за {today_str}'

            msg = MIMEMultipart()
            msg['From'] = self.from_email
            msg['To'] = self.to_email
            msg['Subject'] = subject

            msg.attach(MIMEText(body, 'plain'))

            if file_path and os.path.isfile(file_path):
                self.logger.info(f"Прикрепляем файл: {file_path}")
                with open(file_path, 'rb') as attachment:
                    part = MIMEBase('application', 'octet-stream')
                    part.set_payload(attachment.read())
                encoders.encode_base64(part)
                part.add_header('Content-Disposition', f'attachment; filename={os.path.basename(file_path)}')
                msg.attach(part)

            with smtplib.SMTP('smtp.yandex.com', 587) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(self.from_email, self.password)
                server.sendmail(self.from_email, self.to_email, msg.as_string())
            self.logger.info("Письмо успешно отправлено!")
        except Exception as e:
            self.logger.exception(f"Ошибка при отправке письма: {e}")
