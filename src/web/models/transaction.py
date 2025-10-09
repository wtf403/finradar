from datetime import datetime, timedelta, timezone
from typing import Optional, Literal

from pydantic import BaseModel, Field, constr, field_validator, ConfigDict


class TransactionRequest(BaseModel):
    """Модель запроса транзакции"""

    model_config = ConfigDict(
        json_encoders={
            datetime: lambda v: v.isoformat()  # Convert datetime to ISO string
        }
    )

    amount: float = Field(..., gt=0, lt=1e9, description="Сумма транзакции (0 < amount < 1e9)")
    sender_account: constr(strip_whitespace=True, min_length=1, max_length=64,
                           pattern=r'^[A-Za-z0-9_-]+$') = Field(..., description="Счёт отправителя")
    receiver_account: constr(strip_whitespace=True, min_length=1, max_length=64,
                             pattern=r'^[A-Za-z0-9_-]+$') = Field(..., description="Счёт получателя")
    timestamp: datetime = Field(..., description="Время транзакции (ISO 8601)")
    transaction_type: Literal['transfer', 'payment', 'withdrawal'] = Field(default="transfer")
    merchant_category: Optional[str] = Field(default=None, max_length=128, description="Категория мерчанта")
    location: Optional[str] = Field(default=None, max_length=128, description="Местоположение")
    device_used: Optional[str] = Field(default="web", max_length=128, description="Используемое устройство")
    payment_channel: Optional[str] = Field(default="card", max_length=128, description="Канал платежа")
    ip_address: Optional[str] = Field(default=None, max_length=128, description="IP адрес клиента")
    device_hash: Optional[str] = Field(default=None, max_length=128, description="Хэш устройства")

    @field_validator('timestamp')
    def timestamp_within_two_days(cls, v: datetime):
        now = datetime.now(timezone.utc)
        if not (now - timedelta(days=2) <= v <= now + timedelta(days=2)):
            raise ValueError('timestamp must be within ±2 days from current time')
        return v
