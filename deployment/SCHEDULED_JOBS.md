# Scheduled jobs (cron) for Vishakha One

Run these from the application folder with the same environment as the service. Example crontab (adjust paths; `crontab -e` as the service user):

    # every 5 minutes: reminders before events/meetings/weekly activities
    */5 * * * * cd /srv/vishakha-one/app && /srv/vishakha-one/venv/bin/python manage.py send_event_reminders >> /var/log/vone-cron.log 2>&1
    # every 5 minutes: push scheduled notices whose time has come
    */5 * * * * cd /srv/vishakha-one/app && /srv/vishakha-one/venv/bin/python manage.py send_due_notice_pushes >> /var/log/vone-cron.log 2>&1
    # daily at 02:30: file away items that expired more than 30 days ago
    30 2 * * * cd /srv/vishakha-one/app && /srv/vishakha-one/venv/bin/python manage.py archive_expired_content >> /var/log/vone-cron.log 2>&1

(Use `DJANGO_SETTINGS_MODULE=config.settings_deploy` and `VONE_ENV=...` exactly as the service does, for example by sourcing the env file first.)

Event reminders and notice pushes need the VAPID keys (see PUSH_NOTIFICATIONS.md); without them they do nothing.
