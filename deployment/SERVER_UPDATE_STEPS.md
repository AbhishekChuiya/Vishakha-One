# Updating the server (GitHub is not reachable from the server, so we copy a ZIP)

Server layout assumed (from your setup): app `/srv/vishakha-one/app`, virtualenv `/srv/vishakha-one/venv`,
service `vishakha-one`, env file `/etc/vishakha-one/staging.env`, media `/srv/vishakha-one/media`,
static `/srv/vishakha-one/staticfiles`, service user `vone`. Change the paths below if yours differ.
Do this in a quiet moment (about 10 minutes, the site is down for ~1 minute).

## 0. What you need on your PC
`vishakha_one_FULL_for_server.zip` (the complete application code - it contains NO database, NO uploaded files and NO secrets).
Test everything on your PC first (`python manage.py test` -> OK).

## 1. Copy it to the server (PowerShell on your PC)
    scp D:\path\to\vishakha_one_FULL_for_server.zip YOUR_USER@27.109.18.116:/home/YOUR_USER/
    scp D:\Projects\VishakhaOne\deployment\vone-manage.sh YOUR_USER@27.109.18.116:/home/YOUR_USER/

## 2. On the server - back up first (so you can always go back)
    sudo mkdir -p /srv/backups
    sudo cp -a /srv/vishakha-one/app /srv/backups/app_$(date +%F_%H%M)
    sudo tar czf /srv/backups/media_$(date +%F_%H%M).tgz -C /srv/vishakha-one media
    # database: find its name/user in the env file (the password is hidden here)
    sudo grep -i -E "db_|database|postgres" /etc/vishakha-one/staging.env | sed -E 's/(PASSWORD|SECRET)=.*/\1=********/I'
    sudo -u postgres pg_dump DB_NAME | gzip | sudo tee /srv/backups/db_$(date +%F_%H%M).sql.gz > /dev/null

## 3. Install the helper and the new code
    sudo install -m 755 ~/vone-manage.sh /usr/local/bin/vone-manage
    sudo unzip -o ~/vishakha_one_FULL_for_server.zip -d /srv/vishakha-one/app
    sudo chown -R vone:www-data /srv/vishakha-one/app
(`unzip -o` replaces code files and keeps everything that is not in the ZIP: `.env`, uploads, the database.)

## 4. New Python libraries
    sudo -u vone /srv/vishakha-one/venv/bin/pip install -r /srv/vishakha-one/app/requirements.txt
If the server cannot reach pypi.org, ask IT to allow it for this step (or install from a wheel folder prepared on a PC).

## 5. Settings to add to /etc/vishakha-one/staging.env (browser notifications)
    sudo vone-manage generate_vapid_keys        # prints 3 lines
Put the 3 `VONE_VAPID_...` lines into the env file (`sudo nano /etc/vishakha-one/staging.env`). The private key is a secret.
Optional: `VONE_REGULAR_SNACKS=Maggie, Bhel, Sandwich`.

## 6. Database update, roles, static files
    sudo vone-manage migrate
    sudo vone-manage setup_content_roles
    sudo vone-manage collectstatic --noinput
    sudo mkdir -p /srv/vishakha-one/media/{employee_photos,app_logos,content}
    sudo chown -R vone:www-data /srv/vishakha-one/media && sudo chmod -R g+rwX /srv/vishakha-one/media
    sudo vone-manage make_content_admin YOUR_USERNAME      # gives your own account full Content Manager access by groups
    sudo vone-manage check

## 7. Restart and check
    sudo systemctl restart vishakha-one
    sleep 3; curl -s http://127.0.0.1:8101/healthz/       # expect {"status":"ok"}
    sudo journalctl -u vishakha-one -n 30 --no-pager      # no red errors
Open the site, sign in, hard-refresh once (Ctrl+F5) and check: home page, Events, Birthdays, My profile (photo/password),
Content Manager (canteen, birthdays upload, approvals).

## 8. Scheduled jobs and keep-running (one time)
Follow `deployment/SCHEDULED_JOBS.md` (event reminders, scheduled notice pushes, daily archive) and
`deployment/keep_running/README.md` (auto-restart and watchdog). Push notifications also need a trusted HTTPS certificate -
see `deployment/PUSH_NOTIFICATIONS.md`.

## 9. If something goes wrong
    sudo systemctl stop vishakha-one
    sudo rm -rf /srv/vishakha-one/app && sudo cp -a /srv/backups/app_YYYY-MM-DD_HHMM /srv/vishakha-one/app
    # database: restore the dump only if `migrate` had already run
    sudo -u postgres psql -c "DROP DATABASE DB_NAME;" -c "CREATE DATABASE DB_NAME OWNER DB_USER;"
    gunzip -c /srv/backups/db_YYYY-MM-DD_HHMM.sql.gz | sudo -u postgres psql DB_NAME
    sudo systemctl start vishakha-one
(Replace DB_NAME / DB_USER / dates. Ask before running the DROP line if you are unsure.)

## 10. Moving old content onto the server
Content already on the server stays. To load content from your PC (for example old documents) see
`deployment/MOVE_CONTENT_FROM_OLD_VERSION.md` (copy the zip with `scp`, then `sudo vone-manage import_content /home/YOUR_USER/old_content.zip`; uploaded files go to the media folder).
