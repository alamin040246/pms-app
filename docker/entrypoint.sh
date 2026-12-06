#!/bin/sh
set -e

python manage.py migrate --noinput
python manage.py collectstatic --noinput

exec daphne \
    -b 0.0.0.0 \
    -p 8000 \
    --proxy-headers \
    --verbosity 1 \
    config.asgi:application
