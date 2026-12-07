#!/bin/bash
# Run any Django "manage.py" command for the live service, as the same user, Python and settings the service uses.
# Install once:   sudo install -m 755 deployment/vone-manage.sh /usr/local/bin/vone-manage
# Use:            sudo vone-manage migrate   |   sudo vone-manage check   |   sudo vone-manage vone_preflight
# Everything is read from the systemd unit (default name "vishakha-one"): its WorkingDirectory, User, the Python next to gunicorn and its
# Environment= lines. Secrets stay in the app's .env.production, which the settings load by themselves. Override with
# VONE_SERVICE / VONE_APP_DIR / VONE_USER / VONE_PYTHON if your layout differs.
set -euo pipefail
SERVICE="${VONE_SERVICE:-vishakha-one}"
show() { systemctl show "$SERVICE" -p "$1" --value 2>/dev/null; }
APP="${VONE_APP_DIR:-$(show WorkingDirectory)}"
RUN_USER="${VONE_USER:-$(show User)}"
GUNICORN="$(show ExecStart | sed -n 's/.*path=\([^ ;]*\).*/\1/p')"
PY="${VONE_PYTHON:-$(dirname "${GUNICORN:-/usr/bin/gunicorn}")/python}"
UNIT_ENV="$(show Environment)"
[ -n "$APP" ] && [ -d "$APP" ] || { echo "vone-manage: cannot find the app folder (is the service '$SERVICE' installed? set VONE_APP_DIR)" >&2; exit 1; }
[ -x "$PY" ] || { echo "vone-manage: cannot find Python at $PY (set VONE_PYTHON)" >&2; exit 1; }
cd "$APP"
# shellcheck disable=SC2086
exec sudo -u "${RUN_USER:-root}" env $UNIT_ENV "$PY" manage.py "$@"
