"""
Panel administracyjny dla treści.

Model `Wiadomosc` CELOWO nie jest tu rejestrowany. Wiadomości są prywatną
korespondencją użytkowników – nawet obsługa techniczna z dostępem do
panelu admina nie powinna ich czytać (zasada minimalnego dostępu, RODO).
"""

from django.contrib import admin

from .models import Post


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ("tytul", "autor", "minimalna_rola", "utworzono")
    list_filter = ("minimalna_rola",)
    search_fields = ("tytul",)
    readonly_fields = ("utworzono", "zmieniono")
