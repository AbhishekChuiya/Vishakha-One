<div align="center">

# Vishakha ONE

**The employee digital workplace for Vishakha Group.**
Apps, news, policies, events, canteen menu, birthdays, polls and more, in one fast, friendly portal that works on desktop and phone.

![Django](https://img.shields.io/badge/Django-5.2-0C4B33?logo=django&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![PWA](https://img.shields.io/badge/PWA-installable-5A0FC8)
![SSO](https://img.shields.io/badge/SSO-Microsoft%20Entra%20ID-0078D4?logo=microsoft&logoColor=white)
![Languages](https://img.shields.io/badge/languages-English%20%7C%20%E0%A4%B9%E0%A4%BF%E0%A4%A8%E0%A5%8D%E0%A4%A6%E0%A5%80-e0262f)

<img src="docs/screenshots/01-home.jpg" alt="Vishakha One home page" width="900">

</div>

> The screenshots in this file use fictional demo data.

---

## What it is

Vishakha ONE has two parts that share one codebase but use separate sign-in and permissions:

| Part | Who uses it | Address |
|---|---|---|
| **Employee portal** | Every employee | `/` |
| **Content Manager** | Content requesters, approvers and administrators | `/content-manager/` |

Employees sign in with **Microsoft single sign-on** (Entra ID) or with Employee ID and password. Content Manager has its own login so that publishing rights never depend on employee access.

## Screenshots

<table>
<tr>
<td width="50%"><b>My Apps</b> (directory with categories, favourites, grid/list switch)<br><img src="docs/screenshots/02-apps.jpg" alt="My Apps"></td>
<td width="50%"><b>News &amp; Announcements</b><br><img src="docs/screenshots/03-news.jpg" alt="News"></td>
</tr>
<tr>
<td><b>Events &amp; Activities</b> (RSVP, reminders, repeating events)<br><img src="docs/screenshots/04-events.jpg" alt="Events"></td>
<td><b>Video Library</b> (YouTube, OneDrive and other links with thumbnails)<br><img src="docs/screenshots/05-videos.jpg" alt="Video library"></td>
</tr>
<tr>
<td><b>Dark mode</b> (animated day / night switch)<br><img src="docs/screenshots/06-dark-mode.jpg" alt="Dark mode"></td>
<td align="center"><b>On a phone</b><br><img src="docs/screenshots/07-mobile-home.jpg" alt="Mobile home" width="200"> <img src="docs/screenshots/08-mobile-menu.jpg" alt="Mobile menu" width="200"></td>
</tr>
</table>

### Content Manager

<table>
<tr>
<td width="50%"><b>Overview</b><br><img src="docs/screenshots/09-content-manager.jpg" alt="Content Manager overview"></td>
<td width="50%"><b>Create content</b> with approval workflow<br><img src="docs/screenshots/11-cm-form.jpg" alt="Content form"></td>
</tr>
<tr>
<td><b>Usage reports</b> with Excel and CSV export<br><img src="docs/screenshots/12-usage-report.jpg" alt="Usage report"></td>
<td><b>Send or schedule a notification</b><br><img src="docs/screenshots/14-send-notification.jpg" alt="Send notification"></td>
<td><b>Rewards &amp; Recognition</b><br><img src="docs/screenshots/15-recognition.jpg" alt="Rewards and Recognition"></td>
</tr>
<tr>
<td colspan="2"><b>Sign-in security</b> (lock-out, idle sign-out, unlock)<br><img src="docs/screenshots/13-security.jpg" alt="Sign-in security" width="600"></td>
</tr>
</table>

## Features

### For employees
- **Home dashboard**: company notice ticker, greeting, key numbers, today's birthdays, thought of the day, latest updates, canteen menu.
- **My Apps**: official company applications with logos, categories, favourites, instant filter and grid / list view.
- **News & Announcements**: company news, leadership messages, circulars (with attachments) and recognition; urgent and important items stand out.
- **Policies, Documents, Brochures & Brand**: searchable library with bookmarks.
- **Video Library**: link to YouTube, OneDrive, SharePoint and others; YouTube thumbnails are shown automatically.
- **Events & Activities**: one-off and repeating events, Going / Not going, reminders.
- **Polls, Quizzes & Surveys**: take part and see results.
- **Privacy notice and consent**: every employee accepts the privacy notice once (and again when it changes). Admins edit the English and Hindi text and download who accepted.
- **Pinned updates**: admins can pin a news item to the top of Home and News.
- **Spreadsheet downloads**: usage, most-opened content, polls and quizzes, event participants, recognitions and consent can all be downloaded as Excel or CSV.
- **Voice search**: tap the microphone in the search box, speak, and the search runs when you stop talking (Chrome and Edge, English and Hindi).
- **Rewards & Recognition**: a wall of recognition cards (name, designation, department, award category, short description, optional photo). Only administrators add them, in the Content Manager. On the home screen the cards scroll sideways; liking (and unliking) a card has a small animation, and administrators can see who liked each card.
- **Careers, New Joiners, Birthdays** (with likes), **Benefits & bank offers**, **Weekly canteen menu**.
- **Search everything**: forgiving of typing mistakes, grouped by type, opens the exact item.
- **Company policies**: every policy is a scrollable card on Home; policies without a picture get a matching icon (leave, travel, insurance, dress code and so on).
- **Notifications**: in-app bell plus **browser push notifications** (Chrome, Edge, Firefox, Android). When something new arrives the bell lights up in 3D and rings, a card slides in at the top right (even when browser notifications are off) and a soft chime plays (browsers only allow sound after you have clicked or tapped the page once; the speaker button on the card tests it and turns it off). Approval requests, approvals and change requests also appear in the bell and open the exact item.
- **New colleagues** on Home open their introduction document when there is one.
- **English and Hindi** interface, **dark mode**, installable **PWA**.

### For content teams and administrators
- **3D buttons and tidy dropdowns**: every button is a raised key that presses down; dropdown arrows are drawn consistently everywhere.
- **Four roles**: Requester, Approver (can also edit), Admin, and Super Admin (`createsuperuser`).
- **Approval workflow** for every content type: draft, submit, approve or request changes, schedule, publish. Clear error summary at the top of a form when something needs fixing.
- **Sections**: news and announcements, policies and documents, job openings, new joiners, events, polls and surveys, thought of the day, birthdays (spreadsheet upload), canteen menu (spreadsheet upload), applications and logos, helpful links.
- **Approval queue**: approvers can Approve, Request changes (with a comment) or Delete straight from the queue, and the filters are kept afterwards.
- **Bulk upload**: add many items at once from a spreadsheet (news, jobs, new joiners, events, recognitions and more); each row is checked and problems are listed per row.
- **Per-event Attend / Decline**: an administrator chooses which events ask people to respond; the participants list shows names.
- **Notification settings** (Super Admin): choose which kinds of content send Chrome / phone push (news, announcements, leadership messages, circulars, recognitions, new joiners, events, policies, documents, job openings, polls and quizzes, thought of the day) and which notices show in the bell and pop-up card. The newer kinds start switched off, and only content published in the last few hours is ever announced, so switching one on never replays old content.
- **Archive**: expired content is filed away automatically; admins can restore it.
- **Send notification**: write a message, send it now or schedule it; employees see it in Notifications and get a push pop-up.
- **Usage reports**: page views, unique visitors, most used sections, most read news, most active people, mobile share; export to **Excel** or **CSV**.
- **Sign-in security**: lock an account after repeated wrong passwords (the list of wrong attempts shows the person's name), sign out idle sessions, unlock from the admin screen, and sign out everyone else, or one person, on every device.

## Tech stack

- **Backend**: Python, Django 5.2, Django REST framework
- **Database**: SQLite for development, PostgreSQL in production
- **Front end**: server-rendered templates, hand-written CSS and JavaScript (no build step)
- **Single sign-on**: SAML 2.0 with Microsoft Entra ID (`python3-saml`)
- **Push notifications**: Web Push with VAPID (`pywebpush`)
- **Spreadsheets**: `openpyxl`

## Quick start (local development)

Requirements: Python 3.11 or newer and Git.

```bash
git clone <your-repository-url>
cd VishakhaOne

python -m venv vishakha_one_venv
# Windows PowerShell:
vishakha_one_venv\Scripts\Activate.ps1
# macOS / Linux:
# source vishakha_one_venv/bin/activate

pip install -r requirements.txt
```

Create your settings file from the template (real `.env.*` files are git-ignored and must never be committed):

```bash
copy .env.example .env      # Windows  (your PC; the server uses .env.production - see deployment/production.env.example)
# cp .env.example .env      # macOS / Linux
```

Then set up the database and start the server:

```bash
python manage.py migrate
python manage.py createsuperuser        # this becomes the Super Admin
python manage.py runserver
```

Open **http://localhost:8000/** (employee portal) and **http://localhost:8000/content-manager/** (Content Manager).

> Browser notifications only work on `https://` addresses or on `localhost`. On your own PC always use `http://localhost:8000`, not an IP address.

### Run the tests

```bash
python manage.py test
```

## Roles and access

| Role | Can do |
|---|---|
| **Requester** | Create and edit own content, submit it for approval |
| **Approver** | Everything a requester can, plus edit, approve, reject and publish directly |
| **Admin** | Everything above, plus delete, reports, sign-in security and send notifications |
| **Super Admin** | Full access (created with `createsuperuser`) |

```bash
python manage.py set_cm_role <username> requester|approver|admin|none
```

More detail: [`deployment/GROUPS_AND_PERMISSIONS.md`](deployment/GROUPS_AND_PERMISSIONS.md).

## Browser push notifications

1. Sign in; after a few seconds the portal asks **"Get notified on this device?"** and Chrome shows its **Allow** box.
2. Open **My profile > Notifications** and press **Send me a test** to check.
3. On a developer PC the push keys are created automatically (stored in the git-ignored `.vapid_dev.json`). On a server run `python manage.py generate_vapid_keys` and put the three lines in the environment file.

Administrators decide which kinds of content send push under Content Manager -> **Notification settings**. Check the setup any time with `python manage.py push_status`. Full guide: [`deployment/PUSH_NOTIFICATIONS.md`](deployment/PUSH_NOTIFICATIONS.md).

## Useful commands

| Command | What it does |
|---|---|
| `python manage.py push_status` | Shows whether push is configured and how many devices are registered |
| `python manage.py send_due_notice_pushes` | Sends scheduled notices that are now due (cron, every 5 minutes) |
| `python manage.py send_event_reminders` | Sends event reminders (cron, every 5 minutes) |
| `python manage.py archive_expired_content` | Files away expired content (cron, daily) |
| `python manage.py prune_usage` | Deletes old usage records (cron, weekly) |
| `python manage.py update_company_apps` | Refreshes the official application list |
| `python manage.py set_cm_role` | Gives a person a Content Manager role |

Scheduling details: [`deployment/SCHEDULED_JOBS.md`](deployment/SCHEDULED_JOBS.md).

## Project layout

```
config/          Django settings, URLs, SAML configuration
portal/          Employee portal: pages, search, apps, push, usage tracking, sign-in lock-out
employees/       Employee accounts, activation, SSO sign-in, access rules
contenthub/      Content Manager: content models, approval workflow, roles, reports, archive
ai_integration/  Placeholder for the Vishakha AI assistant
templates/       HTML templates (employee portal, Content Manager, sign-in)
static/          CSS, JavaScript, logos, fonts, PWA files
locale/hi/       Hindi translations
deployment/      Server guides: updates, scheduled jobs, nginx and service examples
docs/            Single sign-on and account setup guides, screenshots
```

## Deployment

The production setup is documented in [`deployment/SERVER_UPDATE_STEPS.md`](deployment/SERVER_UPDATE_STEPS.md) (update steps), [`deployment/nginx-vishakha-one.conf.example`](deployment/nginx-vishakha-one.conf.example) and [`deployment/vishakha-one.service.example`](deployment/vishakha-one.service.example). Single sign-on: [`docs/SSO_SETUP.md`](docs/SSO_SETUP.md).

## Security notes

- Secrets (`DJANGO_SECRET_KEY`, mail password, push private key) live only in git-ignored `.env.*` files or on the server. Never commit them.
- Repeated wrong passwords lock the account; idle sessions are signed out (both adjustable by an admin).
- Spreadsheet exports neutralise formula text; all forms are CSRF protected.
- Content Manager sign-in and permissions are separate from employee access.

## Status

Phase 1 of the Vishakha One scope is in progress. Planned: Vishakha AI assistant integration.

---

<div align="center">Built for Vishakha Group employees. Internal use.</div>


## Hindi content entry and translation (P1-44)

Every content form (news, circulars, documents, events, jobs, new joiners, thoughts, polls) has an optional **Hindi version** section
(title, summary, and full text for announcements). Content Manager -> **Hindi translation** works like Project Shiksha: with
`AUTO_TRANSLATE=local` (free, offline IndicTrans2; `pip install -r requirements-translate.txt`, `HF_TOKEN` in `.env`) the empty Hindi fields
are filled automatically after content is saved, or on demand with **Translate everything that is missing now**. Hindi you type yourself is
never overwritten. Employees who switch the portal to Hindi see the Hindi text where it exists, English otherwise.
Run by hand: `python manage.py translate_pending`. Azure (`AUTO_TRANSLATE=azure`) and Google (`google`) engines are also supported.
