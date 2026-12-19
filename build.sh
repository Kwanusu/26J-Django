#!/usr/bin/env bash
# Render build step: runs on every deploy. Exit on the first error.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input
