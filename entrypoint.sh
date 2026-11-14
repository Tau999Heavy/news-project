#!/bin/sh
set -eu

echo "Waiting for the configured database..."
python manage.py wait_for_db --timeout "${DB_WAIT_TIMEOUT:-60}"

echo "Applying database migrations..."
python manage.py migrate --noinput

echo "Configuring role permissions..."
python manage.py setup_roles

if [ "$#" -eq 0 ]; then
    set -- python manage.py runserver 0.0.0.0:8000 --noreload
fi

echo "Starting application command..."
exec "$@"
