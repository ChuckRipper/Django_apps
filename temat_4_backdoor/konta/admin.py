"""
Rejestracja modelu użytkownika w panelu administracyjnym Django.

Do panelu admina mają dostęp tylko konta z flagą is_staff (zwykle
utworzone przez `createsuperuser`). Zwykli użytkownicy aplikacji
nie mają tam wstępu.
"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Uzytkownik


@admin.register(Uzytkownik)
class UzytkownikAdmin(UserAdmin):
    list_display = ("username", "email", "rola", "is_active", "is_staff")
    list_filter = ("rola", "is_active", "is_staff")
    search_fields = ("username", "email")

    # Dokładamy pole `rola` do formularzy edycji i tworzenia w adminie.
    fieldsets = UserAdmin.fieldsets + (("Rola w aplikacji", {"fields": ("rola",)}),)
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Dane dodatkowe", {"fields": ("email", "rola")}),
    )
