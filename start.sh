#!/bin/bash
# Starts the app with Gunicorn on 127.0.0.1:8000 (Nginx proxies port 80 here).
# systemd runs this on boot (deploy/aplin-law.service).
#
# On a fresh clone it also does the one-time setup, so `./start.sh` is all you need:
#   1. creates the Python virtual environment and installs requirements.txt
#   2. creates or upgrades the SQLite database (manage_db.py upgrade)
#   3. creates the first staff account if ADMIN_EMAIL and ADMIN_PASSWORD are set
set -e
cd "$(dirname "$0")"

if [ ! -x venv/bin/gunicorn ]; then
    echo "=== First run: creating virtual environment and installing requirements ==="
    python3 -m venv venv
    venv/bin/pip install --upgrade pip
    venv/bin/pip install -r requirements.txt
fi
source venv/bin/activate

mkdir -p app/instance app/static/uploads/pdfs
python3 manage_db.py upgrade

if [ -n "$ADMIN_EMAIL" ] && [ -n "$ADMIN_PASSWORD" ]; then
    python3 manage_db.py create-admin
fi

echo "=== Starting Gunicorn on ${HOST:-127.0.0.1}:${PORT:-8000} ==="
exec gunicorn --workers 2 --bind "${HOST:-127.0.0.1}:${PORT:-8000}" run:app