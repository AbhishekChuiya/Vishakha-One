#!/bin/bash
# Run any Django "manage.py" command on the server with the same settings and secrets as the service.
# Install once:   sudo install -m 755 vone-manage.sh /usr/local/bin/vone-manage
# Use:            sudo vone-manage migrate        |   sudo vone-manage collectstatic --noinput   |   sudo vone-manage setup_content_roles
# Change the three lines below if your folders or env file are named differently.
set -euo pipefail
ENV_FILE="${VONE_ENV_FILE:-/etc/vishakha-one/staging.env}"
APP="${VONE_APP_DIR:-/srv/vishakha-one/app}"
PY="${VONE_PYTHON:-/srv/vishakha-one/venv/bin/python}"
exec sudo -u vone env DJANGO_SETTINGS_MODULE=config.settings_deploy bash -c 'set -a; . "$0"; set +a; cd "$1"; shift; exec "$@"' "$ENV_FILE" "$APP" "$PY" manage.py "$@"
