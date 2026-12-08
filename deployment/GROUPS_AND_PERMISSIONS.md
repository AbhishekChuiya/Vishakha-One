# Who can manage what in Content Manager

**The simple way:** sign in as Super Admin, open **Content Manager > Administration > Team access**, search for a person and tick
their department. No Django admin needed.

## The groups (only four)
| Group | Meaning |
|---|---|
| **Administration** | A department. Manages the sections ticked for it in the table below. |
| **HR** | A department. |
| **Reception** | A department. |
| **Approver** | An add-on. Together with a department it lets the person approve, request changes, publish, schedule and archive what that department manages. An Approver with no department can do nothing. |

Without **Approver**, a person writes content, saves drafts and **submits for approval**. With **Approver** they publish directly.
A person can be in several departments (for example HR + Reception).

## What each department manages
| Section | Administration | HR | Reception |
|---|:-:|:-:|:-:|
| News & Announcements | yes | yes | yes |
| Policies & Documents | yes | yes | yes |
| Job Openings | | yes | |
| New Joiners | | yes | |
| Events | yes | yes | yes |
| Polls, Quizzes & Surveys | yes | yes | yes |
| Thought of the Day | yes | yes | yes |
| Birthdays | | yes | |
| Canteen Menu | yes | | |
| Applications & Helpful links | yes | yes | yes |
| Rewards & Recognition | | yes | |
| Employee Feedback (read and reply) | | yes | |

## Super Admin (a Django superuser)
On **Team access** a Super Admin can tick **Make Super Admin** for another person. **That role can never be removed from the portal**: not on Team access,
not in Django admin (the boxes are locked and delete is blocked), and not by another Super Admin. Only IT, on the server, can end one (set
`VONE_ALLOW_SUPERADMIN_REVOKE=1` for that one command). So grant it carefully.

A Super Admin sees everything and is the only role that can: **delete** content, see **Who is online**, open **Team access**, **Send Notification**,
**Usage Reports**, **Privacy & Consent**, **Hindi translation** and **Sign-in Security**. Create one with
`python manage.py createsuperuser`. Do not make normal staff superusers.

## From the command line (optional)
    python manage.py set_cm_role 90002500 --department hr --approver
    python manage.py set_cm_role 90001234 --department reception --department administration
    python manage.py set_cm_role 90005678 --department none          (removes all access)

## Retire the old groups (once, after updating)
Older releases had Requester, Content Admin, Canteen Managers, Site Settings Managers and "<Department> Approvers". They are replaced
by the four groups above.

    python manage.py tidy_groups            (shows what would happen, changes nothing)
    python manage.py tidy_groups --apply    (moves people over and deletes the old groups)

| Old group | Becomes |
|---|---|
| Content Admin | Administration + Approver |
| Canteen Managers, Site Settings Managers | Administration |
| HR Approvers / Reception Approvers / Administration Approvers | that department + Approver |
| Requester | nothing automatic: choose their department on **Team access** (the command lists these people) |

## Good to know
- The four groups are reset to exactly this table every time you run `migrate` or `setup_content_roles`. A permission you add to one of
  them by hand in Django admin is removed again. To give someone different access, choose their department(s) on Team access.
- Give people GROUPS, never individual permissions: new features then reach them automatically.
- After a change the person reloads the page; no sign-out is needed.
- **Policy Editors** (policies only, no approval) is a separate group made by `python manage.py setup_step11_roles`; it is untouched.

## Employee feedback
Every employee has a **Feedback** page (idea, problem, content, appreciation, optional star rating, optional anonymous). Super Admin and HR are notified, read it in
**Content Manager > Employee Feedback**, set a status and reply; the employee sees the reply under *My feedback*. Anonymous feedback stores no name and cannot be answered.
To change who may read it, edit the HR line in `contenthub/roles.py` (`group_specs`), or tick the Feedback permissions on another group.
