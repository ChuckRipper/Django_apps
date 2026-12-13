#!/bin/sh
# Migracje przy każdym starcie kontenera – baza w wolumenie przeżywa przebudowę obrazu.
set -e
python manage.py migrate --noinput
exec "$@"
