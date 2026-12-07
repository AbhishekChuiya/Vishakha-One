# Updating the live server (what worked on 7 Dec 2026)

This server: app `/srv/vishakha-one/app`, virtualenv `/srv/vishakha-one/.vishakha_one_venv`, service `vishakha-one` (user `vishakha`, port 8001,
`config.settings_deploy`, `VONE_ENV=production`), settings in `/srv/vishakha-one/app/.env.production`, PostgreSQL, static `/srv/vishakha-one/staticfiles`,
media `/srv/vishakha-one/media`. Other applications run on the same server (for example Shiksha): these steps only touch Vishakha One.

## From the PC: make a clean copy, then copy it (no secrets, no database, no media)
    robocopy D:\Projects\VishakhaOne D:\Projects\VishakhaOne_upload /E /XD vishakha_one_venv venv .venv .git __pycache__ media staticfiles screenshots /XF .env .env.development .env.staging .env.production .vapid_dev.json db.sqlite3 *.log translation_status.json *.pyc *.zip UPDATE_*_README.txt /NFL /NDL
    scp -r D:\Projects\VishakhaOne_upload vishakha@192.168.21.246:/home/vishakha/vone_stage

## On the server (as root)
1. Back up (the dump must be more than a few KB):
       mkdir -p /srv/backups
       while IFS='=' read -r k v; do case "$k" in PG*) export "$k=$v";; esac; done < /srv/vishakha-one/app/.env.production
       pg_dump -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -Fc -f /srv/backups/vone_db_$(date +%F_%H%M).dump "$PGDATABASE"
       cp -a /srv/vishakha-one/app /srv/backups/app_$(date +%F_%H%M)
       ls -lh /srv/backups
2. Install the helper once: `install -m 755 /home/vishakha/vone_stage/deployment/vone-manage.sh /usr/local/bin/vone-manage` and test `vone-manage check`.
3. Stop, copy the code, libraries, database, static files:
       systemctl stop vishakha-one
       cp -a /home/vishakha/vone_stage/. /srv/vishakha-one/app/
       chown -R vishakha:vishakha /srv/vishakha-one/app
       sudo -u vishakha /srv/vishakha-one/.vishakha_one_venv/bin/pip install -r /srv/vishakha-one/app/requirements.txt
       vone-manage migrate --plan
       vone-manage migrate
       vone-manage setup_content_roles
       vone-manage collectstatic --noinput
       vone-manage vone_preflight
       systemctl start vishakha-one
4. Check: `systemctl is-active vishakha-one`, `journalctl -u vishakha-one -n 20 --no-pager`, then open the site and press Ctrl+F5.

## Go back (only if the site is really broken, and only BEFORE `migrate`; after `migrate` fix forward instead)
       systemctl stop vishakha-one
       mv /srv/vishakha-one/app /srv/vishakha-one/app_failed_$(date +%H%M)
       cp -a /srv/backups/app_YYYY-MM-DD_HHMM /srv/vishakha-one/app
       systemctl start vishakha-one
(The database dump is restored only if you must undo `migrate`; ask first.)

## Settings that live in .env.production
`VONE_REQUIRE_CONSENT=0|1` (privacy screen), `VONE_VAPID_*` (push keys, created with `vone-manage generate_vapid_keys`),
optional `AUTO_TRANSLATE`, `HF_TOKEN`, `HF_HOME`, `LOCAL_TRANSLATE_THREADS` (Hindi translation, see below).

## Hindi translation (optional)
The service has `MemoryMax=2G` and `CPUQuota=100%` in its systemd unit; the translator needs about 3 GB, so raise the limits for THIS service only:
       systemctl edit vishakha-one          # add the two lines below, save, exit
           [Service]
           MemoryMax=6G
           CPUQuota=200%
       systemctl daemon-reload
Then install and configure:
       sudo -u vishakha /srv/vishakha-one/.vishakha_one_venv/bin/pip install -r /srv/vishakha-one/app/requirements-translate.txt
       mkdir -p /srv/vishakha-one/hf_cache && chown vishakha:vishakha /srv/vishakha-one/hf_cache
       read -rsp "Paste the Hugging Face token: " T; echo
       printf '\nAUTO_TRANSLATE=local\nHF_TOKEN=%s\nHF_HOME=/srv/vishakha-one/hf_cache\nLOCAL_TRANSLATE_THREADS=2\n' "$T" >> /srv/vishakha-one/app/.env.production; unset T
       systemctl restart vishakha-one
Then Content Manager > Hindi translation > "Translate everything that is missing now". The first run downloads about 1 GB (the server must reach huggingface.co
and pypi.org). Watch it: `tail -f /srv/vishakha-one/app/translation.log`.
