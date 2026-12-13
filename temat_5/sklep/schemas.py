"""Schematy wejścia API (pydantic v2).

Pydantic sprawdza kształt danych: typy, długości, zakresy, formaty.
Poprawność samej konfiguracji lampionu (czy opcja istnieje w katalogu)
sprawdza normalize_config z warstwy domeny, bo zna katalog.
"""

import json
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from .models import Event

EVENT_TYPES = tuple(Event.Type.values)
MAX_PAYLOAD_BYTES = 2000


class Item(BaseModel):
    # Dodatkowe pola (np. 'unit' z przeglądarki) są ignorowane – cenę liczy serwer.
    config: dict[str, Any]
    qty: int = Field(ge=1, le=500)


class Customer(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    email: str = Field(max_length=254, pattern=r'^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$')
    phone: str = Field(default='', max_length=20, pattern=r'^(\+?[0-9 ]{9,19})?$')
    street: str = Field(min_length=3, max_length=120)
    postalCode: str = Field(pattern=r'^\d{2}-\d{3}$')
    city: str = Field(min_length=2, max_length=80)

    @field_validator('name', 'street', 'city', 'email', 'phone', mode='before')
    @classmethod
    def przytnij(cls, wartosc):
        return wartosc.strip() if isinstance(wartosc, str) else wartosc


class QuoteIn(BaseModel):
    items: list[Item] = Field(min_length=1, max_length=50)


class OrderIn(BaseModel):
    items: list[Item] = Field(min_length=1, max_length=50)
    customer: Customer
    acceptTerms: Literal[True]
    sessionId: str = Field(default='', max_length=64)


class EventIn(BaseModel):
    sessionId: str = Field(min_length=1, max_length=64)
    type: Literal[EVENT_TYPES]
    payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator('payload')
    @classmethod
    def ogranicz_rozmiar(cls, payload):
        if len(json.dumps(payload)) > MAX_PAYLOAD_BYTES:
            raise ValueError(f'payload może mieć najwyżej {MAX_PAYLOAD_BYTES} bajtów')
        return payload


class FeedbackIn(BaseModel):
    orderId: str | None = Field(default=None, max_length=40)
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default='', max_length=1000)


class PaymentIn(BaseModel):
    """Rozbudowa 9: symulowana płatność. Token z odpowiedzi POST /api/orders
    pilnuje, żeby nikt nie „opłacił” cudzego zamówienia po samym numerze."""
    token: str = Field(min_length=10, max_length=64)
    method: Literal['blik', 'przelew']
    blikCode: str = Field(default='', pattern=r'^(\d{6})?$')

    @model_validator(mode='after')
    def kod_blik_wymagany(self):
        if self.method == 'blik' and not self.blikCode:
            raise ValueError('Kod BLIK jest wymagany')
        return self
