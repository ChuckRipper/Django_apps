"""Modele sklepu z lampionami. Wszystkie kwoty są w groszach (int, brutto)."""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = 'oczekuje_na_platnosc', 'Oczekuje na płatność'
        PAID = 'oplacone', 'Opłacone'
        CANCELLED = 'anulowane', 'Anulowane'

    id = models.CharField(primary_key=True, max_length=40)      # np. LMP-20261203-AB12
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.PENDING)
    # kwoty w groszach
    gross = models.IntegerField('brutto przed rabatem')
    discount = models.IntegerField('rabat')
    total = models.IntegerField('do zapłaty')
    net = models.IntegerField('netto')
    vat = models.IntegerField('VAT')
    # dane klienta
    customer_name = models.CharField('imię i nazwisko', max_length=120)
    email = models.EmailField('e-mail', max_length=254)
    phone = models.CharField('telefon', max_length=20, blank=True)
    street = models.CharField('ulica i numer', max_length=120)
    postal_code = models.CharField('kod pocztowy', max_length=6)
    city = models.CharField('miasto', max_length=80)
    session_id = models.CharField(max_length=64, blank=True)
    # rozbudowa 9: symulacja płatności
    payment_token = models.CharField(max_length=64, blank=True, editable=False)
    payment_method = models.CharField('metoda płatności', max_length=16, blank=True)
    paid_at = models.DateTimeField('opłacono', null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'zamówienie'
        verbose_name_plural = 'zamówienia'

    def __str__(self):
        return self.id


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    config = models.JSONField('konfiguracja')
    qty = models.PositiveIntegerField('ilość', validators=[MinValueValidator(1)])
    unit_price = models.IntegerField('cena jednostkowa')
    value = models.IntegerField('wartość')

    class Meta:
        verbose_name = 'pozycja zamówienia'
        verbose_name_plural = 'pozycje zamówienia'
        constraints = [
            models.CheckConstraint(condition=models.Q(qty__gte=1), name='pozycja_ilosc_min_1'),
        ]

    def __str__(self):
        return f'{self.order_id} × {self.qty}'


class Event(models.Model):
    """Zdarzenie analityczne z konfiguratora (lejek sprzedaży w panelu)."""

    class Type(models.TextChoices):
        CONFIG_STARTED = 'config_started', 'Rozpoczęcie konfiguracji'
        PRESET_CHOSEN = 'preset_chosen', 'Wybór presetu'
        OPTION_CHANGED = 'option_changed', 'Zmiana opcji'
        ADDED_TO_CART = 'added_to_cart', 'Dodanie do koszyka'
        ORDER_PLACED = 'order_placed', 'Złożenie zamówienia'

    type = models.CharField(max_length=32, choices=Type.choices)
    session_id = models.CharField(max_length=64)
    payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'zdarzenie'
        verbose_name_plural = 'zdarzenia'
        indexes = [
            # panel filtruje po typie i zakresie dat
            models.Index(fields=['type', 'created_at'], name='zdarzenie_typ_data_idx'),
        ]

    def __str__(self):
        return f'{self.type} ({self.session_id[:8]})'


class Feedback(models.Model):
    order = models.ForeignKey(
        Order, on_delete=models.SET_NULL, null=True, blank=True, related_name='feedback',
    )
    rating = models.PositiveSmallIntegerField(
        'ocena', validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    comment = models.TextField('komentarz', max_length=1000, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'opinia'
        verbose_name_plural = 'opinie'
        constraints = [
            # walidatory działają tylko w formularzach – baza pilnuje zakresu zawsze
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5), name='opinia_ocena_1_5',
            ),
        ]

    def __str__(self):
        return f'{self.rating}/5'
