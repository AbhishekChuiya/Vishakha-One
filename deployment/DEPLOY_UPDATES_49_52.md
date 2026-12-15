# Updates 49 - 52

**Migrations** (run automatically by `sudo vone-deploy`):
- `portal.0023_admin_mfa_session_limit` + `portal.0024_remove_admin_mfa` - the first adds, the second removes the admin two-step sign-in table and session-hours column (the feature was dropped; both files must stay so history matches servers that applied 0023).
- `contenthub.0024_event_requires_rsvp` - events ask people to attend/decline only when an administrator chooses.
- `contenthub.0025_notification_rule` - the Notification settings page.

**What changed**
- 49: sign out everyone else / sign out one person (Sign-in Security, Team access).
- 50: R&R scrolling cards and like animation, who liked, event participant names, wrong-password names, aligned Content Manager buttons, exact-item notification links, bell on the employee home.
- 51: pop-up notification card, Company policies scroller with icons, menu highlight, avatar colour fix.
- 52: approval queue actions and cleaner filters, 3D bell / card / company-notice strip with chime, Content Manager pop-up card, unlike animation, Notification settings.

**After deploying** press Ctrl+F5, then check: bell rings and a card slides in when an approval request arrives; Approve / Request changes / Delete in the approval queue; Content Manager -> Notification settings saves.

**Update 53**
- Migration `contenthub.0026_pushed_content` (remembers which items were already announced).
- Notification settings gains New joiners, Events, Policies, Documents/brochures/videos, Job openings, Polls/quizzes/surveys and Thought of the day (all start OFF).
- 3D buttons, dropdown arrows, aligned action buttons and status pills, working like/unlike animation on R&R and birthdays, notification chime that wakes on the first click or tap.
