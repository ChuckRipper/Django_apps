from django.apps import AppConfig


class KontaConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'konta'

    def ready(self):
        from . import sygnaly  # noqa: F401 – rejestracja sygnałów
