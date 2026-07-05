#!/bin/sh

echo "Waiting 5 secobnds for MariaDB to become available..."
sleep 5

echo "Applying database migrations..."
python manage.py migrate

echo "Starting Django development server..."
exec python manage.py runserver 0.0.0.0:8000