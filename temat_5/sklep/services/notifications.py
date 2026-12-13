"""Rozbudowa 9: powiadomienia e-mail. W trybie deweloperskim trafiają do konsoli
(EMAIL_BACKEND = console), na produkcji wystarczy podmienić backend na SMTP."""

from django.core.mail import send_mail


def _zl(grosze):
    return f'{grosze // 100},{grosze % 100:02d} zł'


def order_received(zamowienie):
    send_mail(
        subject=f'Zamówienie {zamowienie.id} przyjęte',
        message=(
            f'Dzień dobry {zamowienie.customer_name},\n\n'
            f'dziękujemy za zamówienie {zamowienie.id} na kwotę {_zl(zamowienie.total)}.\n'
            f'Zamówienie czeka na płatność.\n'
        ),
        from_email=None,
        recipient_list=[zamowienie.email],
    )


def payment_confirmed(zamowienie):
    send_mail(
        subject=f'Płatność za zamówienie {zamowienie.id} potwierdzona',
        message=(
            f'Dzień dobry {zamowienie.customer_name},\n\n'
            f'otrzymaliśmy płatność {_zl(zamowienie.total)} ({zamowienie.payment_method}). '
            f'Lampiony trafiają do produkcji.\n'
        ),
        from_email=None,
        recipient_list=[zamowienie.email],
    )
