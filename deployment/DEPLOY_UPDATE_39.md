# Updates 39 + 40 - team access, who is online, push, Super Admin role, employee feedback

Contains two new migrations (`portal.0018_user_presence`, `portal.0019_feedback_and_signed_out`). Follow the same procedure as `DEPLOY_UPDATES_22_32.md`
(backup, stop, copy, `vone-manage migrate`, `collectstatic`, start), then run these ONCE:

    vone-manage tidy_groups            # shows who would move where - read it
    vone-manage tidy_groups --apply    # moves people to Administration / HR / Reception + Approver, deletes the old groups

`migrate` also resets the groups Administration, HR, Reception and Approver to the new access table.
Then sign in as Super Admin > Content Manager > **Team access** and give the people on the "needs a department" list their department.

Check afterwards:
1. Content Manager > Team access opens for the Super Admin and gives a 403 for everyone else.
2. Content Manager > Who is online lists the people who have the portal open.
3. An HR login does not see Canteen Menu; a Reception login does not see Job Openings, New Joiners, Birthdays, Canteen or Rewards & Recognition.
4. Publish a test announcement and confirm the push arrives on two devices.

5. Update 40: the employee menu has **Feedback**; a test message arrives in Content Manager > Employee Feedback for Super Admin and HR.
6. Update 40: Django admin > Users > a Super Admin shows the Superuser/Active boxes locked and has no Delete button.
