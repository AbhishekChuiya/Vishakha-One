# Nightly backups for Vishakha One

Run these on the server once (as root):

    install -m 750 /srv/vishakha-one/app/deployment/backup/vone-backup.sh /usr/local/bin/vone-backup
    install -m 644 /srv/vishakha-one/app/deployment/backup/vone-backup.service /etc/systemd/system/
    install -m 644 /srv/vishakha-one/app/deployment/backup/vone-backup.timer   /etc/systemd/system/
    systemctl daemon-reload
    systemctl enable --now vone-backup.timer
    vone-backup                    # first backup right now
    vone-backup --restore-test     # proves the newest backup can really be restored (uses a scratch database)

* Saved to `/srv/backups/nightly`: `db_<date>.dump` (database) and `media_<date>.tar.gz` (uploaded photos and documents). The last 14 days are kept.
* Check the log: `journalctl -t vone-backup --since "2 days ago"`.
* Set `VONE_ALERT_EMAIL=you@vishakha.com` in `/etc/systemd/system/vone-backup.service` (an `Environment=` line) to be emailed on failure (needs the `mail` command).
* Copy `/srv/backups/nightly` to another machine or drive from time to time: a backup on the same disk does not survive a disk failure.
* Run a restore drill about once a month.
