# Browser push notifications - how it works and what to do

## What employees experience
1. After signing in, a small card asks "Get notified on this device?" (shown 2-3 seconds after the page loads).
   - **Turn on**  -> the browser shows its own "Allow notifications?" box -> Allow.
   - **Not now**  -> we do not ask again for 7 days. They can also switch it on later in My profile > Notifications.
2. From then on a pop-up appears on that device (even when the tab is closed) for:
   - **Approval requested** - to approvers, when someone submits content for approval
   - **Content approved** / **Changes requested** - to the person who submitted it
   - **Company news, Announcements, Leadership messages and Circulars** - to everyone, when published
   - **Event / meeting reminders** - before an event starts (see SCHEDULED_JOBS.md), to people who registered or to everyone, as chosen on the event
   Tapping the pop-up opens the right page. Each item notifies once (editing it later does not notify again).
3. Signing out stops that browser receiving that person's notifications.

## One-time setup (administrator)
1. Install the new libraries (once): `pip install -r requirements.txt`
2. Make the keys (once):  `python manage.py generate_vapid_keys`
   Put the three lines it prints into the environment file used by the service (e.g. `/etc/vishakha-one/staging.env`):
       VONE_VAPID_PUBLIC_KEY=...
       VONE_VAPID_PRIVATE_KEY=...        <- secret: never share or commit
       VONE_VAPID_SUBJECT=mailto:it-support@vishakha.com
   Restart the application. Without these keys push stays quietly switched off.
3. Scheduled notices and event reminders need two small cron jobs - see SCHEDULED_JOBS.md:
       python manage.py send_due_notice_pushes
       python manage.py send_event_reminders
4. Optional daily tidy-up: `python manage.py archive_expired_content`

## Requirements the browser enforces (important)
- The site must be opened over **HTTPS with a certificate the browser trusts** (or on `localhost` for testing).
  A self-signed certificate (typical for an address like https://27.109.18.116:8443) will NOT work: browsers refuse
  push for untrusted certificates. Use a proper hostname with a real certificate (for example the planned
  one.vishakha.live) before rolling push out.
- The server must be able to reach the push services of the browsers over HTTPS:
  fcm.googleapis.com (Chrome/Edge/Android), updates.push.services.mozilla.com (Firefox),
  *.push.apple.com (Safari / iPhone), *.notify.windows.com. Ask IT to allow these outbound.
- iPhone/iPad: works only after "Add to Home Screen" (iOS 16.4 or newer).
- If a person blocked notifications in the browser, only they can unblock it (padlock icon in the address bar).

## Testing
1. Sign in, turn notifications on (My profile > Notifications).
2. In Content Manager, publish a Circular. A pop-up should arrive within seconds.
3. Submit something for approval from one account; the approver's browser gets "Approval requested".

## Check that it is working (update 22)

    python manage.py push_status

It says whether the keys are set, how many devices are registered and whether reminders went out. It never prints a secret.
Then open **My profile -> Notifications**, press **Turn on notifications**, allow it in the browser, and press **Send me a test**.
If the browser never asks for permission, the keys are missing on the server (`push_status` says NO).

## Testing push on a tablet or phone over your office network (before the real https address)
Browsers only allow notifications on https:// pages or on localhost, so `http://192.168.21.155:8080` shows "your browser only allows notifications on a secure address".
On an **Android tablet/phone with Chrome**, for testing only:
1. Open `chrome://flags/#unsafely-treat-insecure-origin-as-secure` in Chrome on the tablet.
2. Type the address exactly, for example `http://192.168.21.155:8080`, set the flag to **Enabled**, tap **Relaunch**.
3. Open the site again, sign in, then My profile -> Notifications -> Turn on, and Send me a test.
This works only on that device and only for that address. iPhones/iPads cannot do this; they need the https:// address (the live site) and the app added to the Home Screen.
On the live site (https://one.vishakha.live:8443) none of this is needed: the certificate is trusted, so every device can turn notifications on.

## "It works sometimes" - what was fixed in update 39, and what is still outside our control
Fixed in the app:
- A push that hit a short network or push-service problem used to be lost for good. Each device is now tried up to 3 times, and messages are sent as
  high urgency so Chrome/Android deliver them right away instead of batching them while the device is idle.
- A company notice that reached **nobody** is put back in the queue and tried again (up to 3 times, one minute apart).
- The push is sent only after the notice is saved to the database.
- The service worker re-registers the device by itself if the browser replaces its push registration, and a repeated notice (same tag) now always alerts.
- Devices are contacted in parallel, so one slow phone no longer delays everyone behind it.

Still decided by the device (check these first when one person does not get a notification):
1. **The browser must be running.** Chrome on a PC receives push only while Chrome is open (or "Continue running background apps when Google Chrome is closed" is on).
2. **Windows Focus assist / Do not disturb** hides pop-ups; they appear later in the notification centre.
3. **Site permission**: the lock icon in the address bar > Notifications must be Allow. On a tablet also check Android > Settings > Apps > Chrome > Notifications.
4. **Battery saver / "Pause app activity if unused"** on Android can delay or drop push for a Chrome that has not been opened for weeks.
5. A device that stays offline for more than a day misses the notice (it is still in the bell and on the Notices page).
6. Run `python manage.py push_status` on the server to see how many devices are registered and when each last received a message.
