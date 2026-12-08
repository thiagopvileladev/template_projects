#!/usr/bin/env bash
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt

python manage.py collectstatic --noinput

python manage.py migrate --noinput

python manage.py createcachetable

python manage.py check --deploy --fail-level ERROR

if [ -n "${DJANGO_SUPERUSER_EMAIL:-}" ]; then
    python manage.py createsuperuser --noinput || echo "Superusuário já existe."
fi

if [ "${POPULAR_DEMO:-false}" = "true" ]; then
    python manage.py popular_demo
fi

python manage.py buscar_capas
