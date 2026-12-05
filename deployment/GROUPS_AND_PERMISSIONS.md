# Groups and permissions (Django admin > Authentication and Authorization > Groups)

**Rule of thumb: give people GROUPS, never individual permissions.** When we add a feature, its permissions are added to the
groups automatically after `python manage.py migrate` (or `python manage.py setup_content_roles`). People who were given
permissions one by one never receive the new ones - that is why "Thought of the Day" did not appear in an approver's queue.

## The four roles
| Role | Who | What they can do |
|---|---|---|
| **Requester** (group `Requester`) | Anyone who writes content | Create content, **edit** it, save drafts and **submit for approval**. Cannot publish. |
| **Approver** (group `Approver`) | The people who sign off | Everything a requester can do, **and edit other people's content**, see the Approval Queue, approve, request changes, **publish directly**, schedule, archive and restore. |
| **Admin** (group `Content Admin`) | The 1-2 people who run Content Manager | Everything an approver can do, plus **delete**, the canteen menu, Applications, Helpful links and Birthdays. |
| **Super Admin** (Django superuser) | IT | Everything, including Django admin (`/admin/`) where groups are given. Create one with `python manage.py createsuperuser`. |

Give a role to a person (they must have signed in once, or exist in Django admin):

    python manage.py set_cm_role 90002500 admin
    python manage.py set_cm_role 90001234 approver
    python manage.py set_cm_role 90005678 requester
    python manage.py set_cm_role 90005678 none        (removes the role)

The role is shown under the person's name at the top right of Content Manager. Older releases called these groups
*Content Authors / Content Approvers / Content Administrators*; `migrate` renames them in place, nobody loses access.

## Groups that are created for you
| Group | What members can do |
|---|---|
| **Requester** (was Content Authors) | Create and edit everything (news, circulars, documents, jobs, joiners, events, thoughts, polls/quizzes/surveys). They can save drafts and **submit for approval**. They cannot publish. |
| **Approver** (was Content Approvers) | Everything above plus **approve / request changes / publish / archive**. See the Approval Queue. Approvers publish directly (they do not submit). |
| **Canteen Managers** | Edit the canteen menu (this week + next week). |
| **Site Settings Managers** | Manage Applications (name, link, order, logo) and Helpful links. |
| **Content Admin** (was Content Administrators) | Everything above, including delete. Use for the 1-2 people who run Content Manager. |
| Reception / HR / Administration | Department authors (kept from earlier releases; Reception and Administration also edit the canteen menu). |
| Reception Approvers / HR Approvers / Administration Approvers | Department approvers. Put a person in the matching author group **and** the approver group. |
| Policy Editors | Policies only, no approval. Created by `python manage.py setup_step11_roles`. |

Typical set-up:
- Everyone who writes content: **Requester** (or their department group).
- The person(s) who approve: **Approver**.
- Your own admin account (if it is not a superuser): run `python manage.py make_content_admin <username>`
  (puts you in Authors + Approvers + Canteen + Site Settings).
- Do not make normal staff superusers.

## When do you need a NEW group?
Create one in Django admin when a team should only touch part of Content Manager. Examples:
1. **Communications Team** - add + change + view for *Announcement*, *Event*; plus *approve* if they sign off themselves.
2. **Learning & Development** - *Resource* (training videos, brochures) and *Activity* (quizzes, polls, surveys).
3. **Benefits Desk (HR)** - *Resource* only. (Use Policy Editors if they must be limited to policies.)
4. **Survey Owners** - *Activity* only.
5. **Reception** - *Event* + canteen.

Steps: Django admin > Groups > **Add group** > name it > in "Available permissions" search for the model name
(for example `contenthub | activity`) and add `Can add`, `Can change`, `Can view` (+ `Can approve Activity content` for approvers) >
Save. Then Users > open the person > choose the group > Save. The person signs out and in once.

Permission names to look for:
- `contenthub | announcement` (news, announcements, leadership messages, circulars) - add / change / view / delete / **Can approve Announcement content**
- `contenthub | resource` (policies, documents, videos, brochures, benefits, bank offers) - ... / **Can approve Resource content**
- `contenthub | event` (events, Weekly Connect, meetings) - ... / **Can approve Event content**
- `contenthub | daily thought` (thought of the day) - ... / **Can approve DailyThought content**
- `contenthub | activity` (polls, surveys, quizzes) - ... / **Can approve Activity content**
- `contenthub | job opening`, `contenthub | new joiner` - ... / Can approve ...
- `contenthub | canteen day` - **Can manage daily canteen menu**
- `portal | company application`, `portal | helpful link`

Approval rules to remember:
- A person with **approve** permission for a section can publish directly and **cannot** "Submit for approval" in that section.
- A person without it can only draft/submit. Submitted items appear in the approvers' Approval Queue and trigger a notification.
- Approvers need the **view/change** permission too, otherwise the section does not appear for them.

## Quick check for a person
Django admin > Users > the person > "User permissions" and "Groups". If they can author but never see items in the Approval
Queue, they are missing the matching *approve* permission - add them to **Approver**.
