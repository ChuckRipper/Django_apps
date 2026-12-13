# Rozbudowa 14: obraz produkcyjny – gunicorn + WhiteNoise, baza SQLite w wolumenie /data
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_DEBUG=0 \
    DJANGO_DB_PATH=/data/db.sqlite3

WORKDIR /app

# zależności osobno – warstwa z pakietami nie przebudowuje się przy każdej zmianie kodu
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# collectstatic potrzebuje tylko poprawnej konfiguracji, nie prawdziwych sekretów
RUN DJANGO_SECRET_KEY=tylko-do-budowania-obrazu-nie-uzywac-na-produkcji-0123456789 \
    ADMIN_TOKEN=tylko-do-budowania \
    python manage.py collectstatic --noinput \
 && useradd --create-home --uid 10001 lampiony \
 && mkdir /data && chown lampiony /data \
 && chmod +x docker-entrypoint.sh

USER lampiony
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/catalog', timeout=4)"

ENTRYPOINT ["./docker-entrypoint.sh"]
CMD ["gunicorn", "lampiony.wsgi", "--bind", "0.0.0.0:8000", "--workers", "2", "--access-logfile", "-"]
